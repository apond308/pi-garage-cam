import datetime as dt
import subprocess
import time

import pytest

import receiver as rx


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    p = tmp_path_factory.mktemp("src") / "clip.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=160x120:r=5", "-t", "5",
                    "-c:v", "libx264", "-g", "25", str(p)], check=True)
    return p


def settings(tmp_path, **env):
    import os
    os.environ.update({"DATA": str(tmp_path), "TZ": "Europe/Berlin", **{k: str(v) for k, v in env.items()}})
    return rx.Settings()


def name(t):
    return time.strftime("%Y%m%dT%H%M%SZ.mp4", time.gmtime(t))


def add(ev, tmp_path, clip, t):
    f = tmp_path / "incoming.part"
    f.write_bytes(clip.read_bytes())
    ev.add(f, name(t), t, t + 5)


def test_groups_segments_into_events(tmp_path, clip):
    ev = rx.Events(settings(tmp_path, EVENT_GAP_S=20))
    t0 = 1_765_000_000
    for t in (t0, t0 + 5, t0 + 10, t0 + 60, t0 + 65):     # gap of 45 s -> two events
        add(ev, tmp_path, clip, t)
    ev.finish()
    events = sorted(p.parent for p in (tmp_path / "events").rglob("event.mp4"))
    assert len(events) == 2
    assert len(list((events[0] / "parts").glob("*.mp4"))) == 3
    assert 14 < rx.probe_duration(events[0] / "event.mp4") < 16
    assert (events[0] / "thumb.jpg").exists()
    # folder names are local time (TZ)
    local = dt.datetime.fromtimestamp(t0, rx.ZoneInfo("Europe/Berlin"))
    assert events[0].name == local.strftime("%H-%M-%S") and events[0].parent.name == local.strftime("%Y-%m-%d")


def test_long_events_are_split(tmp_path, clip):
    ev = rx.Events(settings(tmp_path, EVENT_GAP_S=20, EVENT_MAX_MIN=0.25))   # 15 s max
    t0 = 1_765_000_000
    for i in range(6):
        add(ev, tmp_path, clip, t0 + 5 * i)
    ev.finish()
    assert len(list((tmp_path / "events").rglob("event.mp4"))) == 2      # 3 x 5 s fit in 15 s


def test_open_event_survives_restart_and_dedupes(tmp_path, clip):
    s = settings(tmp_path, EVENT_GAP_S=20)
    ev = rx.Events(s)
    t0 = 1_765_000_000
    add(ev, tmp_path, clip, t0)
    ev2 = rx.Events(s)                       # receiver restarted
    assert ev2.has(name(t0))                 # a re-offered segment is recognised (lost ack)
    add(ev2, tmp_path, clip, t0 + 5)
    ev2.finish()
    assert len(list((tmp_path / "events").rglob("event.mp4"))) == 1


def test_finish_waits_for_quiet(tmp_path, clip):
    ev = rx.Events(settings(tmp_path, EVENT_CLOSE_S=60))
    add(ev, tmp_path, clip, 1_765_000_000)   # content is old, but it just arrived
    ev.maybe_finish(queue_empty=True)
    assert ev.open is not None
    ev.open["added"] -= 61
    ev.maybe_finish(queue_empty=False)       # the Pi still has segments waiting
    assert ev.open is not None
    ev.maybe_finish(queue_empty=True)
    assert ev.open is None


def test_retention(tmp_path, clip):
    s = settings(tmp_path, RETENTION_DAYS=30)
    ev = rx.Events(s)
    old = tmp_path / "events" / (dt.date.today() - dt.timedelta(days=40)).isoformat() / "10-00-00"
    new = tmp_path / "events" / dt.date.today().isoformat() / "10-00-00"
    for d in (old, new):
        d.mkdir(parents=True)
        (d / "event.mp4").write_bytes(b"x")
    rx.housekeeping(s, ev)
    assert not old.exists() and new.exists()
