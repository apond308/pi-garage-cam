"""Decides which segments to keep and holds them in the RAM upload queue until the desktop collects them.

A finished segment covering [start, end] is kept when motion happened between start - post_roll and end + pre_roll
(so the segment before motion is kept as pre-roll and the ones after as post-roll), or when "send everything" is on.
The decision waits until end + pre_roll has passed. Everything else is deleted straight away.

The queue is capped; when full, the oldest segments are dropped (and counted, so HA can warn).
A segment leaves the queue only when the desktop acknowledges it (DELETE), so nothing is lost to a failed download.
"""
from __future__ import annotations

import bisect
import logging
import shutil
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from .config import Recording

log = logging.getLogger(__name__)


@dataclass
class Pending:
    path: Path
    start: float
    end: float


class Recorder:
    def __init__(self, cfg: Recording, queue_dir: Path | None = None):
        self.cfg = cfg
        self.queue_dir = queue_dir or Path(cfg.spool) / "queue"
        self.queue_dir.mkdir(parents=True, exist_ok=True)
        self.send_everything = cfg.send_everything
        self.motion: list[float] = []          # sorted motion times
        self.pending: list[Pending] = []
        self.lock = threading.Lock()
        self.dropped = 0                       # segments thrown away because the queue was full
        self.kept = 0
        self.discarded = 0
        self.last_collected = 0.0              # last time the desktop acknowledged a segment

    # -- inputs -------------------------------------------------------------
    def add_motion(self, t: float) -> None:
        with self.lock:
            bisect.insort(self.motion, t)

    def add_segment(self, path: Path, start: float, duration: float) -> None:
        with self.lock:
            self.pending.append(Pending(path, start, start + duration))

    # -- decisions ---------------------------------------------------------------
    def _wanted(self, p: Pending) -> bool:
        if self.send_everything:
            return True
        lo, hi = p.start - self.cfg.post_roll_s, p.end + self.cfg.pre_roll_s
        i = bisect.bisect_left(self.motion, lo)
        return i < len(self.motion) and self.motion[i] <= hi

    def tick(self, now: float | None = None) -> None:
        now = time.time() if now is None else now
        with self.lock:
            ready = [p for p in self.pending if now >= p.end + self.cfg.pre_roll_s]
            self.pending = [p for p in self.pending if p not in ready]
            for p in ready:
                if not p.path.exists():
                    continue
                if self._wanted(p):
                    self._enqueue(p.path, p.start)
                else:
                    p.path.unlink(missing_ok=True)
                    self.discarded += 1
            horizon = now - 600
            self.motion = self.motion[bisect.bisect_left(self.motion, horizon):]
        self._enforce_cap()

    def _enqueue(self, path: Path, start: float) -> None:
        stem = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(start))   # named by what the picture shows
        dest = self.queue_dir / f"{stem}.mp4"
        n = 1
        while dest.exists():
            dest = self.queue_dir / f"{stem}-{n}.mp4"
            n += 1
        shutil.move(str(path), dest)
        self.kept += 1

    def _enforce_cap(self) -> None:
        cap = self.cfg.queue_mb * 1024 * 1024
        files = self.queued()
        total = sum(s for _, s in files)
        for name, size in files:
            if total <= cap:
                break
            (self.queue_dir / name).unlink(missing_ok=True)
            total -= size
            self.dropped += 1
            log.warning("queue full: dropped %s", name)

    # -- the desktop's side ------------------------------------------------------
    def queued(self) -> list[tuple[str, int]]:
        out = []
        for p in sorted(self.queue_dir.glob("*.mp4")):
            try:
                out.append((p.name, p.stat().st_size))
            except FileNotFoundError:
                pass
        return out

    def path_for(self, name: str) -> Path | None:
        if "/" in name or name.startswith(".") or not name.endswith(".mp4"):
            return None
        p = self.queue_dir / name
        return p if p.is_file() else None

    def ack(self, name: str) -> bool:
        p = self.path_for(name)
        if p is None:
            return False
        p.unlink(missing_ok=True)
        self.last_collected = time.time()
        return True

    def stats(self) -> dict:
        files = self.queued()
        used = sum(s for _, s in files)
        cap = self.cfg.queue_mb * 1024 * 1024
        return {
            "queue_segments": len(files),
            "queue_mb": round(used / 1048576, 1),
            "queue_percent": round(100 * used / cap, 1) if cap else 0.0,
            "oldest_queued": files[0][0] if files else None,
            "kept": self.kept, "discarded": self.discarded, "dropped": self.dropped,
            "last_collected": self.last_collected or None,
            "send_everything": self.send_everything,
        }
