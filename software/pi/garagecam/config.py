"""Settings, loaded from a TOML file (default /etc/garagecam/config.toml). Every key has a default here."""
from __future__ import annotations

import tomllib
from dataclasses import dataclass, field, fields
from pathlib import Path


@dataclass
class Camera:
    device: str = "/dev/video0"
    input_format: str = "mjpeg"
    width: int = 1920
    height: int = 1080
    input_fps: int = 5             # the AWC897 offers 1080p MJPEG at 5 fps directly (checked 2026-12-07)
    fps: int = 5
    bitrate: str = "2M"
    encoder: str = "h264_v4l2m2m"  # Pi 4 hardware encoder. Tests use libx264
    input_args: list[str] = field(default_factory=list)  # replaces the v4l2 input when set (tests: lavfi)
    analysis_width: int = 640      # frames for motion + door check
    analysis_height: int = 360
    zone_size: int = 256           # driveway-zone crop for the pose model (square)
    snapshot_every_s: int = 10     # how often the still goes to Home Assistant


@dataclass
class Recording:
    spool: str = "/var/spool/garagecam"   # a tmpfs (RAM disk). Never point this at the SD card
    segment_s: int = 5
    pre_roll_s: float = 5.0
    post_roll_s: float = 10.0
    queue_mb: int = 700            # ~45 min of motion at 2 Mbps. The Pi has 2 GB of RAM; keep below the tmpfs size
    send_everything: bool = False         # default; HA's switch overrides it at runtime


@dataclass
class Motion:
    scale: int = 4                 # analysis frames are shrunk by this before differencing
    pixel_delta: int = 25          # grey-level change that counts a pixel as changed
    min_changed: float = 0.004     # fraction of pixels that must change (sensitive on purpose)
    frames_needed: int = 2         # consecutive frames over the threshold
    light_jump: float = 0.5        # more than this fraction changed at once = lights switched, ignored


@dataclass
class Door:
    roi: list[float] = field(default_factory=lambda: [0.2, 0.1, 0.8, 0.7])  # x0 y0 x1 y1, 0..1 of the frame
    dark_below: float = 25.0        # mean grey level under which the answer is "dark"
    every_s: float = 3.0
    k: int = 3
    smooth: int = 5                 # majority of the last N answers
    data_dir: str = "/var/lib/garagecam/door"   # tiny labelled examples (KB each), not video
    auto_label_closed_every_s: int = 900


@dataclass
class Gesture:
    zone: list[float] = field(default_factory=lambda: [0.0, 0.0, 1.0, 1.0])  # driveway, 0..1 of the frame
    model: str = "/opt/garagecam/models/movenet_lightning_int8.tflite"
    hold_s: float = 3.0
    min_frames: int = 6
    hit_ratio: float = 0.7
    cooldown_s: float = 60.0
    min_score: float = 0.3


@dataclass
class Api:
    host: str = "0.0.0.0"
    port: int = 8554
    token: str = ""


@dataclass
class Mqtt:
    host: str = ""                  # empty = no MQTT (tests)
    port: int = 1883
    username: str = ""
    password: str = ""
    base: str = "garage_camera"
    discovery: str = "homeassistant"


@dataclass
class Config:
    camera: Camera = field(default_factory=Camera)
    recording: Recording = field(default_factory=Recording)
    motion: Motion = field(default_factory=Motion)
    door: Door = field(default_factory=Door)
    gesture: Gesture = field(default_factory=Gesture)
    api: Api = field(default_factory=Api)
    mqtt: Mqtt = field(default_factory=Mqtt)


def load(path: str | Path | None) -> Config:
    cfg = Config()
    if path and Path(path).exists():
        data = tomllib.loads(Path(path).read_text())
        for f in fields(Config):
            section = getattr(cfg, f.name)
            for key, value in data.get(f.name, {}).items():
                if not hasattr(section, key):
                    raise ValueError(f"unknown setting [{f.name}] {key}")
                setattr(section, key, value)
    return cfg
