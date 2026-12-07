import numpy as np
import pytest

from garagecam.config import Door, Gesture, Motion, Recording, load
from garagecam.door import DoorClassifier
from garagecam.motion import MotionDetector
from garagecam.pose import GestureTracker, is_y_pose
from garagecam.recorder import Recorder


def n(t):
    import time
    return time.strftime("%Y%m%dT%H%M%SZ.mp4", time.gmtime(t))


# ---------- recorder -------------------------------------------------------------
def make_rec(tmp_path, **kw):
    cfg = Recording(spool=str(tmp_path), pre_roll_s=5, post_roll_s=10, queue_mb=1, **kw)
    return Recorder(cfg)


def seg(tmp_path, name, size=1000):
    p = tmp_path / "segments" / name
    p.parent.mkdir(exist_ok=True)
    p.write_bytes(b"x" * size)
    return p


def test_keeps_motion_with_pre_and_post_roll(tmp_path):
    r = make_rec(tmp_path)
    for i in range(8):                       # segments 0-5, 5-10, ... 35-40
        r.add_segment(seg(tmp_path, f"s{i}.mp4"), i * 5.0, 5.0)
    r.add_motion(17.0)                       # inside segment 3 (15-20)
    r.tick(now=100)
    kept = [q for q, _ in r.queued()]
    # segment 2 (10-15) = pre-roll; 3 = motion; 4, 5 (20-30) = post-roll (10 s); 6 starts 30 > 27 -> dropped
    assert kept == [n(10), n(15), n(20), n(25)]
    assert r.discarded == 4


def test_waits_for_pre_roll_before_deciding(tmp_path):
    r = make_rec(tmp_path)
    r.add_segment(seg(tmp_path, "a.mp4"), 0, 5)
    r.tick(now=8)                            # end 5 + pre 5 = 10 not reached
    assert r.pending and not r.queued()
    r.add_motion(9.0)                        # motion right after: segment a is its pre-roll
    r.tick(now=11)
    assert [q for q, _ in r.queued()] == [n(0)]


def test_send_everything(tmp_path):
    r = make_rec(tmp_path, send_everything=True)
    r.add_segment(seg(tmp_path, "a.mp4"), 0, 5)
    r.tick(now=100)
    assert r.kept == 1


def test_queue_cap_drops_oldest(tmp_path):
    r = make_rec(tmp_path, send_everything=True)     # 1 MB cap
    for i in range(3):
        r.add_segment(seg(tmp_path, f"{i}.mp4", 400_000), i * 5, 5)
    r.tick(now=100)
    assert [q for q, _ in r.queued()] == [n(5), n(10)]
    assert r.dropped == 1


def test_ack_and_path_safety(tmp_path):
    r = make_rec(tmp_path, send_everything=True)
    r.add_segment(seg(tmp_path, "a.mp4"), 0, 5)
    r.tick(now=100)
    assert r.path_for("../config.toml") is None
    assert r.ack(n(0)) and not r.queued() and r.last_collected > 0
    assert not r.ack(n(0))


# ---------- motion -------------------------------------------------------------------
def test_motion_detector():
    m = MotionDetector(Motion())
    still = np.full((360, 640, 3), 100, np.uint8)
    assert not any(m.update(still, t) for t in range(5))
    moved = []
    for t in range(5, 10):
        f = still.copy()
        f[100:160, t * 40:t * 40 + 60] = 250          # a moving block
        moved.append(m.update(f, t))
    assert any(moved)
    # lights on: whole frame jumps -> ignored
    m2 = MotionDetector(Motion())
    m2.update(still, 0)
    assert not m2.update(np.full_like(still, 200), 1)


# ---------- door -------------------------------------------------------------------------
def door_frame(open_fraction, brightness=150):
    f = np.full((360, 640, 3), brightness, np.uint8)
    rows = int(360 * open_fraction)
    f[:rows] = 30 + brightness // 3                    # opening shows the darker driveway
    f[:, ::40] = 60                                    # panel lines
    return f


def test_door_classifier(tmp_path):
    d = DoorClassifier(Door(roi=[0, 0, 1, 1], data_dir=str(tmp_path), smooth=1, every_s=0))
    assert d.classify_once(door_frame(0)) == "unknown"
    for b in (140, 160):
        d.add_example(door_frame(0, b), "closed")
        d.add_example(door_frame(0.5, b), "partly_open")
        d.add_example(door_frame(0.9, b), "open")
    assert d.classify_once(door_frame(0.02, 120)) == "closed"
    assert d.classify_once(door_frame(0.55, 170)) == "partly_open"
    assert d.classify_once(door_frame(0.88, 130)) == "open"
    assert d.classify_once(door_frame(0.5, 10)) == "dark"
    # examples persist
    assert DoorClassifier(Door(roi=[0, 0, 1, 1], data_dir=str(tmp_path))).counts() == \
        {"closed": 2, "partly_open": 2, "open": 2}


def test_door_auto_labels_closed(tmp_path):
    d = DoorClassifier(Door(roi=[0, 0, 1, 1], data_dir=str(tmp_path), every_s=0, auto_label_closed_every_s=60))
    d.update(door_frame(0), 0, "closed")
    d.update(door_frame(0), 10, "closed")             # too soon for another
    d.update(door_frame(0), 70, "open")               # reed open: never labelled closed
    assert d.counts()["closed"] == 1


# ---------- Y pose ------------------------------------------------------------------------
def kp(points):
    a = np.zeros((17, 3), np.float32)
    for i, (y, x) in points.items():
        a[i] = (y, x, 0.9)
    return a


# person facing the camera: their left side is on the image's right
BASE = {0: (0.30, 0.50), 5: (0.40, 0.56), 6: (0.40, 0.44), 11: (0.65, 0.54), 12: (0.65, 0.46)}


def test_y_pose_yes():
    p = {**BASE, 7: (0.30, 0.62), 8: (0.30, 0.38), 9: (0.18, 0.68), 10: (0.18, 0.32)}
    assert is_y_pose(kp(p))


@pytest.mark.parametrize("name,arms", [
    ("arms down", {7: (0.52, 0.58), 8: (0.52, 0.42), 9: (0.62, 0.58), 10: (0.62, 0.42)}),
    ("straight up (not spread)", {7: (0.30, 0.57), 8: (0.30, 0.43), 9: (0.15, 0.56), 10: (0.15, 0.44)}),
    ("T pose", {7: (0.40, 0.64), 8: (0.40, 0.36), 9: (0.40, 0.72), 10: (0.40, 0.28)}),
    ("one arm up (wave)", {7: (0.30, 0.62), 8: (0.52, 0.42), 9: (0.18, 0.68), 10: (0.62, 0.42)}),
])
def test_y_pose_no(name, arms):
    assert not is_y_pose(kp({**BASE, **arms})), name


def test_y_pose_low_confidence():
    p = kp({**BASE, 7: (0.30, 0.62), 8: (0.30, 0.38), 9: (0.18, 0.68), 10: (0.18, 0.32)})
    p[9, 2] = 0.1
    assert not is_y_pose(p)


def test_gesture_hold_and_cooldown():
    g = GestureTracker(Gesture(hold_s=3, min_frames=6, hit_ratio=0.7, cooldown_s=60))
    fired = [g.update(t / 4, True) for t in range(0, 16)]     # 4 fps for 4 s
    assert fired.count(True) == 1 and fired.index(True) >= 11  # only after ~3 s
    assert not any(g.update(5 + t / 4, True) for t in range(40))   # cooldown
    g2 = GestureTracker(Gesture(hold_s=3, min_frames=6, hit_ratio=0.7, cooldown_s=60))
    assert not any(g2.update(t / 4, t % 2 == 0) for t in range(40))  # flickering 50%: no


# ---------- config -----------------------------------------------------------------------------
def test_config_rejects_typos(tmp_path):
    p = tmp_path / "c.toml"
    p.write_text("[recording]\nqueue_mb = 100\n")
    assert load(p).recording.queue_mb == 100
    p.write_text("[recording]\nqueue_megabytes = 100\n")
    with pytest.raises(ValueError):
        load(p)
