"""Door state from the camera: closed / partly_open / open / dark / unknown.

v1 is deliberately simple and needs no training framework: the door's region of the frame is shrunk to 32x24 grey,
normalised (so lighting changes matter less), and compared with labelled examples (k nearest neighbours).
Examples are tiny .npy files: "closed" ones are collected automatically while the reed switch says closed;
"open" and "partly_open" come from the label buttons in Home Assistant (press while the door is in that position).
Until there are examples for a state, that state can't be answered; with none at all the answer is "unknown".
"""
from __future__ import annotations

import logging
import time
from collections import Counter, deque
from pathlib import Path

import numpy as np

from .config import Door as DoorCfg

log = logging.getLogger(__name__)
LABELS = ("closed", "partly_open", "open")
SHAPE = (24, 32)


def crop(rgb: np.ndarray, roi: list[float]) -> np.ndarray:
    h, w = rgb.shape[:2]
    x0, y0, x1, y1 = roi
    return rgb[int(y0 * h):max(int(y1 * h), int(y0 * h) + 1), int(x0 * w):max(int(x1 * w), int(x0 * w) + 1)]


def features(region: np.ndarray) -> tuple[np.ndarray, float]:
    g = region.astype(np.float32) @ np.array([0.299, 0.587, 0.114], np.float32)
    ys = np.linspace(0, g.shape[0], SHAPE[0] + 1).astype(int)
    xs = np.linspace(0, g.shape[1], SHAPE[1] + 1).astype(int)
    small = np.array([[g[ys[i]:max(ys[i + 1], ys[i] + 1), xs[j]:max(xs[j + 1], xs[j] + 1)].mean()
                       for j in range(SHAPE[1])] for i in range(SHAPE[0])], np.float32)
    mean = float(small.mean())
    v = small - mean
    v /= float(np.linalg.norm(v)) + 1e-6
    return v.ravel(), mean


class DoorClassifier:
    def __init__(self, cfg: DoorCfg):
        self.cfg = cfg
        self.dir = Path(cfg.data_dir)
        self.examples: list[tuple[np.ndarray, str]] = []
        self.recent: deque[str] = deque(maxlen=cfg.smooth)
        self.state = "unknown"
        self.last_run = 0.0
        self.last_auto_label = float("-inf")
        self._load()

    def _load(self) -> None:
        for label in LABELS:
            for f in sorted((self.dir / label).glob("*.npy")):
                try:
                    self.examples.append((np.load(f), label))
                except Exception:
                    log.warning("bad example %s", f)
        log.info("door examples: %s", dict(Counter(lbl for _, lbl in self.examples)))

    def counts(self) -> dict[str, int]:
        c = Counter(lbl for _, lbl in self.examples)
        return {lbl: c.get(lbl, 0) for lbl in LABELS}

    def add_example(self, rgb: np.ndarray, label: str) -> None:
        if label not in LABELS:
            raise ValueError(label)
        v, _ = features(crop(rgb, self.cfg.roi))
        d = self.dir / label
        d.mkdir(parents=True, exist_ok=True)
        np.save(d / f"{int(time.time() * 1000)}.npy", v)
        self.examples.append((v, label))
        log.info("door example saved: %s (%s)", label, self.counts())

    def classify_once(self, rgb: np.ndarray) -> str:
        v, mean = features(crop(rgb, self.cfg.roi))
        if mean < self.cfg.dark_below:
            return "dark"
        if not self.examples:
            return "unknown"
        mat = np.stack([e for e, _ in self.examples])
        dist = 1.0 - mat @ v                       # cosine distance (all vectors are unit length)
        k = min(self.cfg.k, len(self.examples))
        nearest = np.argsort(dist)[:k]
        votes = Counter(self.examples[i][1] for i in nearest)
        return votes.most_common(1)[0][0]

    def update(self, rgb: np.ndarray, t: float, reed: str | None) -> str | None:
        """Call for every frame. Returns the new smoothed state when it changes, else None."""
        if t - self.last_run < self.cfg.every_s:
            return None
        self.last_run = t
        raw = self.classify_once(rgb)
        # Self-labelling: while the reed switch says closed and it isn't dark, that frame is a "closed" example.
        if reed == "closed" and raw != "dark" and t - self.last_auto_label >= self.cfg.auto_label_closed_every_s:
            self.last_auto_label = t
            self.add_example(rgb, "closed")
        self.recent.append(raw)
        new = Counter(self.recent).most_common(1)[0][0]
        if new != self.state:
            self.state = new
            return new
        return None
