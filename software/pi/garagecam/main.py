"""garagecam: the Pi service. Wires capture → motion/door/pose → recorder queue, API and Home Assistant.

Run:  python -m garagecam.main --config /etc/garagecam/config.toml
"""
from __future__ import annotations

import argparse
import datetime as dt
import logging
import signal
import threading
import time
from pathlib import Path

from . import config as config_mod
from .api import serve
from .capture import Capture, Frame
from .door import DoorClassifier
from .ha import HomeAssistant
from .motion import MotionDetector
from .pose import GestureTracker, MoveNet, is_y_pose
from .recorder import Recorder

log = logging.getLogger("garagecam")


class Service:
    def __init__(self, cfg: config_mod.Config):
        self.cfg = cfg
        self.reed: str | None = None
        self.latest: Frame | None = None
        self.stop_event = threading.Event()
        self.recorder = Recorder(cfg.recording)
        self.motion = MotionDetector(cfg.motion)
        self.door = DoorClassifier(cfg.door)
        self.tracker = GestureTracker(cfg.gesture)
        self.pose: MoveNet | None = None
        if Path(cfg.gesture.model).exists():
            try:
                self.pose = MoveNet(cfg.gesture.model)
            except Exception:
                log.exception("pose model failed to load: close signal disabled")
        else:
            log.warning("no pose model at %s: close signal disabled", cfg.gesture.model)
        self.capture = Capture(cfg, self.on_frame, self.recorder.add_segment)
        self.ha = HomeAssistant(cfg.mqtt, self.set_send_everything, self.label, self.set_reed)
        self.gestures = 0

    # -- callbacks -------------------------------------------------------------------
    def on_frame(self, f: Frame) -> None:
        self.latest = f
        if self.motion.update(f.image, f.t):
            self.recorder.add_motion(f.t)
        changed = self.door.update(f.image, f.t, self.reed)
        if changed:
            log.info("door (camera): %s", changed)
            self.ha.door_state(changed)

    def set_send_everything(self, on: bool) -> None:
        if on != self.recorder.send_everything:
            log.info("send everything: %s", on)
        self.recorder.send_everything = on

    def set_reed(self, state: str) -> None:
        if state in ("open", "closed"):
            self.reed = state

    def label(self, lbl: str) -> None:
        if self.latest is not None:
            self.door.add_example(self.latest.image, lbl)

    def armed(self) -> bool:
        """The close signal only counts while the door is fully open: reed open AND camera says open."""
        return self.reed == "open" and self.door.state == "open"

    # -- status ------------------------------------------------------------------------
    def status(self) -> dict:
        s = self.recorder.stats()
        lc = s.get("last_collected")
        s.update(
            last_collected_iso=dt.datetime.fromtimestamp(lc, dt.timezone.utc).isoformat() if lc else None,
            camera_ok=self.capture.healthy(), ffmpeg_restarts=self.capture.restarts,
            door=self.door.state, door_examples=self.door.counts(), reed=self.reed,
            motion=self.motion.active(time.time()), armed=self.armed(),
            pose_model=self.pose is not None, close_signals=self.gestures,
            mqtt=self.ha.connected,
        )
        return s

    # -- loops ---------------------------------------------------------------------------
    def pose_loop(self) -> None:
        last_t = 0.0
        while not self.stop_event.is_set():
            now = time.time()
            z = self.capture.latest_zone()
            if not (self.pose and self.armed() and self.motion.active(now, 15) and z and z.t > last_t):
                if not self.armed():
                    self.tracker.hits.clear()
                self.stop_event.wait(0.2)
                continue
            last_t = z.t
            try:
                hit = is_y_pose(self.pose.keypoints(z.image), self.cfg.gesture.min_score)
            except Exception:
                log.exception("pose failed")
                self.stop_event.wait(1)
                continue
            if self.tracker.update(z.t, hit):
                self.gestures += 1
                log.info("close signal (Y held %.0f s)", self.cfg.gesture.hold_s)
                self.ha.gesture()

    def run(self) -> None:
        self.ha.start()
        serve(self.cfg.api.host, self.cfg.api.port, self.cfg.api.token, self.recorder, self.status,
              self.capture.snapshot, self.capture.healthy)
        self.capture.start()
        threading.Thread(target=self.pose_loop, name="pose", daemon=True).start()
        motion_on, last_stats, last_snap, synced_at = None, 0.0, 0.0, 0.0
        while not self.stop_event.is_set():
            now = time.time()
            self.recorder.tick(now)
            m = self.motion.active(now)
            if m != motion_on:
                motion_on = m
                log.info("motion %s", "started" if m else "stopped")
                self.ha.motion(m)
            # After every (re)connect, republish current state: anything published while offline was lost.
            # Wait 3 s first so a retained "send everything" setting from HA arrives before we announce ours.
            if self.ha.connected and synced_at != self.ha.connected_at and now - self.ha.connected_at >= 3:
                synced_at = self.ha.connected_at
                self.ha.motion(m)
                self.ha.door_state(self.door.state)
                self.ha.send_everything_state(self.recorder.send_everything)
                last_stats = last_snap = 0.0
            if now - last_stats >= 10:
                last_stats = now
                self.ha.stats(self.status())
            if now - last_snap >= self.cfg.camera.snapshot_every_s and self.capture.healthy():
                last_snap = now
                try:
                    self.ha.snapshot(self.capture.snapshot.read_bytes())
                except FileNotFoundError:
                    pass
            self.stop_event.wait(1)
        self.capture.stop()
        self.ha.stop()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="/etc/garagecam/config.toml")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    svc = Service(config_mod.load(args.config))
    signal.signal(signal.SIGTERM, lambda *a: svc.stop_event.set())
    signal.signal(signal.SIGINT, lambda *a: svc.stop_event.set())
    svc.run()


if __name__ == "__main__":
    main()
