"""Cheap motion detection: frame differencing on a small greyscale copy."""
from __future__ import annotations

import numpy as np

from .config import Motion as MotionCfg


def grey_small(rgb: np.ndarray, scale: int) -> np.ndarray:
    g = rgb.astype(np.float32) @ np.array([0.299, 0.587, 0.114], np.float32)
    h, w = g.shape[0] // scale * scale, g.shape[1] // scale * scale
    return g[:h, :w].reshape(h // scale, scale, w // scale, scale).mean(axis=(1, 3))


class MotionDetector:
    def __init__(self, cfg: MotionCfg):
        self.cfg = cfg
        self.prev: np.ndarray | None = None
        self.streak = 0
        self.last_motion = 0.0
        self.last_fraction = 0.0

    def update(self, rgb: np.ndarray, t: float) -> bool:
        """Feed one frame. Returns True if this frame counts as motion."""
        g = grey_small(rgb, self.cfg.scale)
        prev, self.prev = self.prev, g
        if prev is None or prev.shape != g.shape:
            return False
        frac = float((np.abs(g - prev) > self.cfg.pixel_delta).mean())
        self.last_fraction = frac
        if frac > self.cfg.light_jump:        # a light switched on/off: not motion
            self.streak = 0
            return False
        self.streak = self.streak + 1 if frac >= self.cfg.min_changed else 0
        if self.streak >= self.cfg.frames_needed:
            self.last_motion = t
            return True
        return False

    def active(self, now: float, hold_s: float = 10.0) -> bool:
        return now - self.last_motion < hold_s
