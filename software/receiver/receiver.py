"""Garage camera receiver (desktop, Docker container). Pulls motion segments off the Pi and files them as events.

Loop: ask the Pi for its queue → download each segment (oldest first, rate-capped) → check it → file it into an
event folder → tell the Pi to delete it. A segment is deleted on the Pi only after it is safely on disk here.

Events: segments less than EVENT_GAP_S apart belong to the same event (capped at EVENT_MAX_MIN). When an event ends,
its parts are joined into event.mp4 (no re-encoding) with a thumbnail. Folders: events/<date>/<HH-MM-SS>/, local time.
Old date folders are deleted after RETENTION_DAYS.

Settings come from the environment (see compose.yaml). Health: GET /health on HEALTH_PORT.
"""
from __future__ import annotations

import calendar
import datetime as dt
import json
import logging
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from zoneinfo import ZoneInfo

log = logging.getLogger("receiver")
NAME_RE = re.compile(r"^(\d{8}T\d{6}Z)(-\d+)?\.mp4$")


def env(name: str, default: str) -> str:
    return os.environ.get(name, default)


class Settings:
    def __init__(self):
        self.pi_url = env("PI_URL", "").rstrip("/")
        self.token = env("PI_TOKEN", "")
        self.data = Path(env("DATA", "/data"))
        self.retention_days = int(env("RETENTION_DAYS", "30"))
        self.rate_bps = float(env("RATE_MBPS", "8")) * 1e6 / 8
        self.poll_s = float(env("POLL_S", "2"))
        self.gap_s = float(env("EVENT_GAP_S", "20"))
        self.close_s = float(env("EVENT_CLOSE_S", "60"))
        self.max_s = float(env("EVENT_MAX_MIN", "30")) * 60
        self.keep_parts_s = float(env("KEEP_PARTS_H", "1")) * 3600
        self.tz = ZoneInfo(env("TZ", "UTC"))
        self.health_port = int(env("HEALTH_PORT", "8090"))


def seg_start(name: str) -> float:
    m = NAME_RE.match(name)
    if not m:
        raise ValueError(name)
    return float(calendar.timegm(time.strptime(m.group(1), "%Y%m%dT%H%M%SZ")))


def probe_duration(path: Path) -> float | None:
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                              str(path)], capture_output=True, text=True, timeout=30)
        return float(out.stdout.strip())
    except (ValueError, subprocess.SubprocessError):
        return None


class Events:
    """Groups segments into event folders. State survives restarts in state.json."""

    def __init__(self, s: Settings):
        self.s = s
        self.root = s.data / "events"
        self.root.mkdir(parents=True, exist_ok=True)
        self.state_file = s.data / "state.json"
        self.open: dict | None = None
        if self.state_file.exists():
            try:
                self.open = json.loads(self.state_file.read_text()).get("open")
            except json.JSONDecodeError:
                log.warning("state.json unreadable, starting fresh")

    def _save(self) -> None:
        tmp = self.state_file.with_suffix(".tmp")
        tmp.write_text(json.dumps({"open": self.open}))
        tmp.replace(self.state_file)

    def folder_for(self, start: float) -> Path:
        local = dt.datetime.fromtimestamp(start, self.s.tz)
        return self.root / local.strftime("%Y-%m-%d") / local.strftime("%H-%M-%S")

    def has(self, name: str) -> bool:
        return bool(self.open) and (Path(self.open["dir"]) / "parts" / name).exists()

    def add(self, file: Path, name: str, start: float, end: float) -> Path:
        o = self.open
        if o and (start - o["end"] > self.s.gap_s or end - o["start"] > self.s.max_s or start < o["start"]):
            self.finish()
            o = None
        if not o:
            d = self.folder_for(start)
            n = 1
            while d.exists():
                d = d.with_name(f"{d.name.split('_')[0]}_{n}")
                n += 1
            (d / "parts").mkdir(parents=True)
            o = self.open = {"dir": str(d), "start": start, "end": end, "segments": 0}
        dest = Path(o["dir"]) / "parts" / name
        file.replace(dest)
        o["end"] = max(o["end"], end)
        o["segments"] += 1
        o["added"] = time.time()
        self._save()
        return dest

    def maybe_finish(self, queue_empty: bool) -> None:
        # Over when nothing new has arrived for close_s and the Pi has nothing waiting.
        if self.open and queue_empty and time.time() - self.open.get("added", self.open["end"]) > self.s.close_s:
            self.finish()

    def finish(self) -> None:
        o, self.open = self.open, None
        self._save()
        if o:
            stitch(Path(o["dir"]), o, self.s.tz)


def stitch(d: Path, o: dict, tz) -> None:
    parts = sorted((d / "parts").glob("*.mp4"))
    if not parts:
        return
    listing = d / "parts" / "list.txt"
    listing.write_text("".join(f"file '{p.name}'\n" for p in parts))
    ok = subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
                         "-c", "copy", "-movflags", "+faststart", str(d / "event.mp4")],
                        capture_output=True, text=True, timeout=600)
    listing.unlink(missing_ok=True)
    if ok.returncode != 0:
        log.error("stitch failed for %s: %s", d, ok.stderr.strip()[-500:])
        return
    dur = probe_duration(d / "event.mp4") or 0.0
    # -ss after -i (decode, then skip): seeking on the input finds no frame in these one-keyframe-per-5-s clips.
    # The Pi's H.264 is limited-range YUV, which the JPEG encoder refuses unless converted to full range.
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(d / "event.mp4"), "-ss", f"{dur / 2:.1f}",
                    "-frames:v", "1", "-vf", "scale=640:-2:out_range=full,format=yuvj420p", str(d / "thumb.jpg")],
                   capture_output=True, timeout=300)
    meta = {
        "start": dt.datetime.fromtimestamp(o["start"], tz).isoformat(timespec="seconds"),
        "end": dt.datetime.fromtimestamp(o["end"], tz).isoformat(timespec="seconds"),
        "duration_s": round(dur, 1), "segments": len(parts),
    }
    (d / "event.json").write_text(json.dumps(meta, indent=2))
    log.info("event %s: %.0f s, %d segments", d.relative_to(d.parents[1]), dur, len(parts))


def housekeeping(s: Settings, events: Events) -> None:
    now = time.time()
    open_dir = events.open["dir"] if events.open else None
    for day in sorted(events.root.glob("*")):
        try:
            day_date = dt.date.fromisoformat(day.name)
        except ValueError:
            continue
        if (dt.datetime.now(s.tz).date() - day_date).days > s.retention_days:
            shutil.rmtree(day, ignore_errors=True)
            log.info("pruned %s", day.name)
            continue
        for ev in day.iterdir():
            parts = ev / "parts"
            if str(ev) == open_dir or not parts.is_dir():
                continue
            event_mp4 = ev / "event.mp4"
            if not event_mp4.exists():
                # stitch never ran (e.g. the receiver restarted mid-event): try again, once it's settled
                if now - max((p.stat().st_mtime for p in parts.iterdir()), default=now) > s.close_s:
                    stitch(ev, _guess(ev), s.tz)
            elif now - event_mp4.stat().st_mtime > s.keep_parts_s and probe_duration(event_mp4):
                shutil.rmtree(parts, ignore_errors=True)


def _guess(ev: Path) -> dict:
    names = sorted(p.name for p in (ev / "parts").glob("*.mp4"))
    t0, t1 = seg_start(names[0]), seg_start(names[-1]) + 5
    return {"start": t0, "end": t1}


class Pi:
    def __init__(self, s: Settings):
        self.s = s

    def _req(self, method: str, path: str, timeout: float = 15):
        r = urllib.request.Request(self.s.pi_url + path, method=method,
                                   headers={"Authorization": f"Bearer {self.s.token}"})
        return urllib.request.urlopen(r, timeout=timeout)

    def queue(self) -> list[dict]:
        with self._req("GET", "/api/queue") as r:
            return json.load(r)

    def download(self, name: str, size: int, dest: Path) -> bool:
        t0, got = time.monotonic(), 0
        with self._req("GET", f"/api/segments/{name}", timeout=60) as r, open(dest, "wb") as f:
            while chunk := r.read(64 * 1024):
                f.write(chunk)
                got += len(chunk)
                ahead = got / self.s.rate_bps - (time.monotonic() - t0)
                if ahead > 0:
                    time.sleep(ahead)
            f.flush()
            os.fsync(f.fileno())
        return got == size

    def ack(self, name: str) -> None:
        with self._req("DELETE", f"/api/segments/{name}"):
            pass


class Receiver:
    def __init__(self, s: Settings):
        self.s = s
        self.pi = Pi(s)
        self.events = Events(s)
        self.incoming = s.data / "incoming"
        self.incoming.mkdir(parents=True, exist_ok=True)
        self.health = {"pi_reachable": False, "last_ok": None, "last_segment": None, "segments": 0,
                       "errors": 0, "last_error": None, "queue_on_pi": None}
        self.stop = threading.Event()

    def collect_once(self) -> bool:
        """One pass. Returns True when the Pi's queue was empty."""
        q = self.pi.queue()
        self.health.update(pi_reachable=True, last_ok=time.time(), queue_on_pi=len(q))
        for item in q:
            name, size = item["name"], int(item["size"])
            if self.stop.is_set():
                return False
            try:
                start = seg_start(name)
            except ValueError:
                log.warning("unexpected name %s, skipping", name)
                continue
            if self.events.has(name):      # got it before but the ack was lost
                self.pi.ack(name)
                continue
            tmp = self.incoming / (name + ".part")
            if not self.pi.download(name, size, tmp):
                log.warning("short download of %s, retrying later", name)
                tmp.unlink(missing_ok=True)
                return False
            dur = probe_duration(tmp)
            if dur is None:
                log.warning("%s doesn't parse as video; keeping it anyway", name)
                dur = 5.0
            self.events.add(tmp, name, start, start + dur)
            self.pi.ack(name)
            self.health.update(last_segment=name, segments=self.health["segments"] + 1)
        return not q

    def run(self) -> None:
        if not self.s.pi_url or not self.s.token:
            log.error("PI_URL and PI_TOKEN must be set")
        last_house = 0.0
        backoff = self.s.poll_s
        while not self.stop.is_set():
            empty = False
            try:
                empty = self.collect_once()
                backoff = self.s.poll_s
            except (urllib.error.URLError, OSError, ValueError) as e:
                if self.health["pi_reachable"]:
                    log.warning("Pi unreachable: %s", e)
                self.health.update(pi_reachable=False, errors=self.health["errors"] + 1, last_error=str(e))
                backoff = min(backoff * 2, 60.0)
                empty = True
            self.events.maybe_finish(empty)
            if time.time() - last_house > 300:
                last_house = time.time()
                try:
                    housekeeping(self.s, self.events)
                except Exception:
                    log.exception("housekeeping failed")
            self.stop.wait(backoff if empty else 0)

    def serve_health(self) -> None:
        rec = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path != "/health":
                    self.send_response(404); self.end_headers(); return
                du = shutil.disk_usage(rec.s.data)
                body = dict(rec.health, open_event=rec.events.open["dir"] if rec.events.open else None,
                            disk_free_gb=round(du.free / 1e9, 1))
                data = json.dumps(body).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(data)

        srv = ThreadingHTTPServer(("0.0.0.0", self.s.health_port), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    r = Receiver(Settings())
    import signal
    signal.signal(signal.SIGTERM, lambda *a: r.stop.set())
    r.serve_health()
    r.run()
    r.events.maybe_finish(True)


if __name__ == "__main__":
    main()
