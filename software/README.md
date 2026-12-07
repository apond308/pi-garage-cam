# Software

Design and the reasoning behind it: [DESIGN.md](DESIGN.md). Status (2026-12-07): **running on a real Pi 4** with the
desktop receiver collecting clips and Home Assistant connected. Not yet done: mounting in the garage, door area +
driveway zone, teaching the door check, testing the Y signal outdoors.

| Folder | What | Runs on |
|---|---|---|
| `pi/` | `garagecam` service: one ffmpeg process (webcam → 1080p/5 fps H.264 segments + analysis frames), motion detection, RAM upload queue + API, door check, Y-signal pose check, MQTT to Home Assistant | the Pi (systemd) |
| `receiver/` | Pulls segments off the Pi, files them as one folder per event, joins them into `event.mp4`, prunes after 30 days | desktop (Docker): `receiver/compose.example.yaml` |
| `homeassistant/` | HA package: reed state → Pi, disagreement alert, close on the Y signal, watchdog alerts | Home Assistant, as a package (`/config/packages/`) |
| `e2e/` | Test image and `run.sh`: unit tests plus an end-to-end run with a desktop outage | desktop (Docker) |

## Tests
```bash
e2e/run.sh --unit   # 21 unit tests (recorder, motion, door, Y pose, receiver grouping), ~20 s
e2e/run.sh          # + end to end with a fake camera, MQTT broker and receiver, ~3 min
```

## Bring-up on the real hardware
1. **Pi:** flash Raspberry Pi OS Lite 64-bit (Wi-Fi, SSH, hostname `garagecam`), plug in the webcam, copy
   `software/pi` over, then `sudo ./deploy/install.sh`. It prints the API token.
2. **MQTT login:** create a login for your broker (HA user or a Mosquitto add-on login, e.g. `garagecam`). Put it in `/etc/garagecam/config.toml`
   (`[mqtt]`), then `sudo systemctl restart garagecam`. The "Garage camera" device appears in HA.
3. **Desktop:** copy `receiver/compose.example.yaml` to a folder as `compose.yaml`, create `.env` there with `PI_URL`
   (`http://<pi-ip>:8554`) and `PI_TOKEN`, then `docker compose up -d --build`. Check with `curl -s 127.0.0.1:8096/health`.
4. **Home Assistant:** change the entity IDs at the top of `homeassistant/garage_camera.yaml` to yours, add it as a
   package (`homeassistant: packages: !include_dir_named packages`), check the config, restart.
5. **After mounting:** set the door area (`[door] roi`) and the driveway (`[gesture] zone`) from a snapshot
   (`curl -H "Authorization: Bearer <token>" http://<pi>:8554/api/snapshot.jpg -o snap.jpg`).
6. **Teach the door check:** "closed" examples collect themselves while the reed switch says closed. Press
   **Label open** with the door fully open and **Label partly open** at a few heights, a few times each, in day and
   lamp light.

## Checked on the real Pi (2026-12-07)
- Pi 4 Model B **Rev 1.1, 2 GB**, Pi OS Trixie 64-bit. Rev 1.1 has the USB-C bug: "smart" (e-marked) USB-C cables
  give it no power at all. Use the official supply or a USB-A to USB-C cable.
- Webcam (USB id 0c45:6366) offers 1920x1080 MJPEG at 5 fps directly: `input_fps = 5`.
- Hardware encoder works: segments are exactly 5.0 s / 25 frames, ~1.7 Mbps (~1 MB each).
- The desktop collects each segment a few seconds after it's finished; a 60 s event joins in under a second.
- **Power:** on a phone charger it was under-voltage (`vcgencmd get_throttled` = 0x50005) and stuck at 600 MHz, with
  ffmpeg at ~1.5 cores. Use the official 15 W supply.
- Still untested: the pose model on real people at driveway distance.
