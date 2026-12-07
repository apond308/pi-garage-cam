"""The close signal: a person in the driveway zone holding both arms up in a Y for ~3 seconds.

Pose comes from MoveNet SinglePose Lightning (TFLite, CPU), run on the driveway-zone crop. Only the geometry checks
below decide what counts as a Y, so they're unit-tested without the model.
"""
from __future__ import annotations

import logging
from collections import deque

import numpy as np

from .config import Gesture as GestureCfg

log = logging.getLogger(__name__)

NOSE, LSH, RSH, LEL, REL, LWR, RWR = 0, 5, 6, 7, 8, 9, 10


def is_y_pose(kp: np.ndarray, min_score: float = 0.3) -> bool:
    """kp: 17 x 3 (y, x, score), image coordinates (y grows downward)."""
    need = (LSH, RSH, LWR, RWR)
    if any(kp[i, 2] < min_score for i in need):
        return False
    ly, lx = kp[LSH, :2]
    ry, rx = kp[RSH, :2]
    width = abs(lx - rx)
    if width < 1e-3:
        return False
    shoulder_y, cx = (ly + ry) / 2, (lx + rx) / 2
    head_y = kp[NOSE, 0] if kp[NOSE, 2] >= min_score else shoulder_y - 0.6 * width
    for wr, sh, el in ((LWR, LSH, LEL), (RWR, RSH, REL)):
        wy, wx = kp[wr, :2]
        if wy > head_y or wy > shoulder_y - 0.5 * width:          # wrist above the head
            return False
        if abs(wx - cx) <= abs(kp[sh, 1] - cx):                    # wrist further out than its shoulder
            return False
        if kp[el, 2] >= min_score and kp[el, 0] > shoulder_y:      # elbow not below the shoulder
            return False
    return abs(kp[LWR, 1] - kp[RWR, 1]) > 1.3 * width              # spread: a Y, not arms straight up


class GestureTracker:
    """Turns per-frame Y/not-Y answers into one trigger after a steady hold."""

    def __init__(self, cfg: GestureCfg):
        self.cfg = cfg
        self.hits: deque[tuple[float, bool]] = deque()
        self.last_fire = -1e9

    def update(self, t: float, hit: bool) -> bool:
        c = self.cfg
        self.hits.append((t, hit))
        while self.hits and self.hits[0][0] < t - c.hold_s:
            self.hits.popleft()
        if t - self.last_fire < c.cooldown_s or len(self.hits) < c.min_frames:
            return False
        span = self.hits[-1][0] - self.hits[0][0]
        ratio = sum(h for _, h in self.hits) / len(self.hits)
        if span >= 0.9 * c.hold_s and ratio >= c.hit_ratio and self.hits[-1][1]:
            self.last_fire = t
            self.hits.clear()
            return True
        return False


class MoveNet:
    def __init__(self, model_path: str):
        try:
            from ai_edge_litert.interpreter import Interpreter
        except ImportError:  # older installs
            from tflite_runtime.interpreter import Interpreter
        self.interp = Interpreter(model_path=model_path, num_threads=2)
        self.interp.allocate_tensors()
        self.inp = self.interp.get_input_details()[0]
        self.out = self.interp.get_output_details()[0]
        self.size = int(self.inp["shape"][1])

    def keypoints(self, rgb: np.ndarray) -> np.ndarray:
        h, w = rgb.shape[:2]
        ys = (np.arange(self.size) * h / self.size).astype(int)
        xs = (np.arange(self.size) * w / self.size).astype(int)
        img = rgb[ys][:, xs][None].astype(self.inp["dtype"])
        self.interp.set_tensor(self.inp["index"], img)
        self.interp.invoke()
        return self.interp.get_tensor(self.out["index"])[0, 0]     # 17 x 3
