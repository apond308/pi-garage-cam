"""One ffmpeg process owns the webcam and produces everything else:

- 5-second H.264 segment files (hardware encoder) in the RAM spool,
- small raw frames for motion detection and the door check (stdout),
- a square crop of the driveway zone for the pose model (an extra pipe),
- a JPEG snapshot (one file, rewritten every frame).

All outputs run at the full 5 fps on purpose: an output that emits rarely (e.g. fps=1/10) makes ffmpeg hold back
the other outputs until it produces, so analysis frames would arrive in bursts.

ffmpeg is restarted with backoff if it dies (camera unplugged, USB hiccup).
"""
from __future__ import annotations

import calendar
import logging
import os
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np

from .config import Config

log = logging.getLogger(__name__)
SEG_PATTERN = "%Y%m%dT%H%M%SZ.mp4"     # UTC start time: the receiver turns it into local time


def seg_start(name: str) -> float:
    return float(calendar.timegm(time.strptime(name, SEG_PATTERN)))


@dataclass
class Frame:
    image: np.ndarray   # H x W x 3, uint8, RGB
    t: float            # wall-clock seconds


def _px(norm: list[float], w: int, h: int) -> tuple[int, int, int, int]:
    x0, y0, x1, y1 = norm
    cw, ch = max(16, int((x1 - x0) * w)) // 2 * 2, max(16, int((y1 - y0) * h)) // 2 * 2
    return cw, ch, int(x0 * w) // 2 * 2, int(y0 * h) // 2 * 2


def ffmpeg_command(cfg: Config, seg_dir: Path, snapshot: Path, zone_fd: int = 3) -> list[str]:
    c, r = cfg.camera, cfg.recording
    zw, zh, zx, zy = _px(cfg.gesture.zone, c.width, c.height)
    z = c.zone_size
    graph = (
        f"[0:v]fps={c.fps},split=4[rec][ana][zone][snap];"
        f"[rec]format=yuv420p[reco];"
        f"[ana]scale={c.analysis_width}:{c.analysis_height}[anao];"
        f"[zone]crop={zw}:{zh}:{zx}:{zy},scale={z}:{z}:force_original_aspect_ratio=decrease,"
        f"pad={z}:{z}:(ow-iw)/2:(oh-ih)/2[zoneo];"
        f"[snap]scale=1280:-2[snapo]"   # every frame: a sparse output stalls the others
    )
    if c.input_args:
        inp = list(c.input_args)
    else:
        inp = ["-f", "v4l2", "-input_format", c.input_format, "-video_size", f"{c.width}x{c.height}",
               "-framerate", str(c.input_fps), "-use_wallclock_as_timestamps", "1", "-i", c.device]
    gop = c.fps * r.segment_s
    # Software x264 (tests only): no extra scene-cut keyframes (they'd make segments uneven) and no lookahead delay.
    sw = ["-sc_threshold", "0", "-tune", "zerolatency"] if c.encoder == "libx264" else []
    return [
        "ffmpeg", "-hide_banner", "-loglevel", "warning", "-nostdin", *inp,
        "-filter_complex", graph,
        # 1) recording: hardware H.264, one keyframe per segment, cut into segment files
        "-map", "[reco]", "-c:v", c.encoder, "-b:v", c.bitrate, "-maxrate", c.bitrate, "-bufsize", c.bitrate, "-g", str(gop),
        "-bf", "0", *sw, "-an",
        "-f", "segment", "-segment_time", str(r.segment_s), "-reset_timestamps", "1", "-strftime", "1",
        "-segment_format", "mp4", "-segment_list", str(seg_dir / "list.csv"), "-segment_list_type", "csv",
        str(seg_dir / SEG_PATTERN),
        # 2) analysis frames
        "-map", "[anao]", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1",
        # 3) driveway zone for the pose model
        "-map", "[zoneo]", "-f", "rawvideo", "-pix_fmt", "rgb24", f"pipe:{zone_fd}",
        # 4) snapshot (overwritten in place)
        "-map", "[snapo]", "-update", "1", "-q:v", "5", "-y", str(snapshot),
    ]


class Capture:
    def __init__(self, cfg: Config, on_frame: Callable[[Frame], None],
                 on_segment: Callable[[Path, float, float], None]):
        self.cfg = cfg
        self.on_frame = on_frame
        self.on_segment = on_segment
        self.spool = Path(cfg.recording.spool)
        self.seg_dir = self.spool / "segments"
        self.snapshot = self.spool / "snapshot.jpg"
        self.zone: Frame | None = None
        self.zone_lock = threading.Lock()
        self.running = False
        self.restarts = 0
        self.last_frame = 0.0
        self.origin: float | None = None   # wall time of stream t=0 (first analysis frame) for this ffmpeg run
        self._stop = threading.Event()
        self._proc: subprocess.Popen | None = None

    # -- public -------------------------------------------------------------
    def start(self) -> None:
        self.seg_dir.mkdir(parents=True, exist_ok=True)
        threading.Thread(target=self._supervise, name="ffmpeg", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()
        if self._proc and self._proc.poll() is None:
            self._proc.terminate()

    def latest_zone(self) -> Frame | None:
        with self.zone_lock:
            return self.zone

    def healthy(self) -> bool:
        return self.running and time.time() - self.last_frame < 10

    # -- internals ------------------------------------------------------------
    def _adopt_leftovers(self) -> None:
        """Segments finished before a restart were never decided on. Keep them (cheap and safe)."""
        for p in sorted(self.seg_dir.glob("*Z.mp4")):
            try:
                self.on_segment(p, seg_start(p.name), float(self.cfg.recording.segment_s))
            except ValueError:
                p.unlink(missing_ok=True)

    def _supervise(self) -> None:
        backoff = 1.0
        while not self._stop.is_set():
            self._adopt_leftovers()
            (self.seg_dir / "list.csv").unlink(missing_ok=True)
            started = time.time()
            self._run_once()
            if self._stop.is_set():
                break
            self.restarts += 1
            backoff = 1.0 if time.time() - started > 60 else min(backoff * 2, 30.0)
            log.warning("ffmpeg stopped; restarting in %.0f s", backoff)
            self._stop.wait(backoff)

    def _run_once(self) -> None:
        zr, zw = os.pipe()
        cmd = ffmpeg_command(self.cfg, self.seg_dir, self.snapshot, zw)
        env = dict(os.environ, TZ="UTC")
        try:
            self._proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                          pass_fds=(zw,), env=env)
        except FileNotFoundError:
            log.error("ffmpeg not installed")
            os.close(zr); os.close(zw)
            self._stop.wait(30)
            return
        os.close(zw)
        self.origin = None
        self.running = True
        c = self.cfg.camera
        threads = [
            threading.Thread(target=self._read_frames, args=(self._proc.stdout, c.analysis_width,
                             c.analysis_height, self._got_analysis), daemon=True),
            threading.Thread(target=self._read_frames, args=(os.fdopen(zr, "rb"), c.zone_size,
                             c.zone_size, self._got_zone), daemon=True),
            threading.Thread(target=self._watch_segments, daemon=True),
            threading.Thread(target=self._log_stderr, args=(self._proc.stderr,), daemon=True),
        ]
        for t in threads:
            t.start()
        self._proc.wait()
        self.running = False
        threads[2].join(timeout=3)
        log.info("ffmpeg exited with %s", self._proc.returncode)

    def _read_frames(self, stream, w: int, h: int, sink) -> None:
        size = w * h * 3
        with stream:
            while True:
                buf = stream.read(size)
                if not buf or len(buf) < size:
                    return
                sink(Frame(np.frombuffer(buf, np.uint8).reshape(h, w, 3), time.time()))

    def _got_analysis(self, f: Frame) -> None:
        self.last_frame = f.t
        if self.origin is None:
            self.origin = f.t
        try:
            self.on_frame(f)
        except Exception:
            log.exception("frame handler failed")

    def _got_zone(self, f: Frame) -> None:
        with self.zone_lock:
            self.zone = f

    def _watch_segments(self) -> None:
        listing = self.seg_dir / "list.csv"
        done = 0
        while True:
            alive = self._proc is not None and self._proc.poll() is None
            if listing.exists():
                lines = listing.read_text().splitlines()
                for line in lines[done:]:
                    parts = line.split(",")
                    if len(parts) < 3:
                        break
                    name, t0, t1 = parts[0], float(parts[1]), float(parts[2])
                    path = self.seg_dir / name
                    if path.exists():
                        # The file name is when the muxer opened it, which lags the picture by the encoder's
                        # latency. The stream clock (t0 from the segment list) is what the frames really show.
                        start = self.origin + t0 if self.origin is not None else seg_start(name)
                        try:
                            self.on_segment(path, start, max(t1 - t0, 0.1))
                        except Exception:
                            log.exception("segment handler failed for %s", name)
                    done += 1
            if not alive:
                return
            time.sleep(0.5)

    def _log_stderr(self, stream) -> None:
        with stream:
            for line in stream:
                log.warning("ffmpeg: %s", line.decode(errors="replace").rstrip())
