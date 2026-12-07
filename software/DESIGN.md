# Software design (2026-12-07; built, see README.md)

One service on the Pi 4 reads the Amcrest webcam and does three jobs. It talks to Home Assistant over MQTT
(HA already has the MQTT integration). Home Assistant makes the decisions and drives the existing ESPHome opener.

## What it assumes in Home Assistant
Entity IDs below are examples; change them in `homeassistant/garage_camera.yaml` to match yours.
- **A garage door opener HA can press**, e.g. an ESPHome relay (ESP32) wired across the wall button: a 200 ms pulse =
  one button press.
  - `cover.garage_door`. Open, close and stop **all send the same button press** (most openers only toggle).
    Its state comes from a reed switch: **closed only when the door is fully closed**, open otherwise (half or full).
  - Optional: an auto-close timer (e.g. `switch.garage_auto_close`).
- Phone notifications through the companion app: `notify.mobile_app_phone`.

## Camera placement
Back wall of the garage, facing the door. It sees the whole garage, the door itself, and the driveway through the opening
when the door is up.

## Job 1: door state from the camera (second opinion to the reed switch)
- A small classifier on the door's region of the frame: **closed / partly open / open / too dark to tell**.
- Runs every few seconds. Cheap on a Pi 4.
- **Training data labels itself (mostly):** when the reed switch says closed, the frame is a "closed" example. "Open" and
  "partly open" need a few dozen hand-labelled snapshots.
- Publishes `garage_camera/door_state` → an HA sensor.

## Job 2: disagreement alert (in Home Assistant)
- If the reed switch and the camera disagree for more than ~2 minutes (e.g. reed says closed, camera says open or
  partly open), send a phone notification with a snapshot: "Check the garage door".
- "Too dark to tell" never counts as a disagreement (see Night below).

## Job 3: close by body signal
- **Only armed when the door is fully open** (reed open AND camera "open", and not moving). The opener only toggles, so
  pressing it while the door is moving or half open could stop or reverse it. The camera's "partly open" state is what
  makes this check possible.
- While armed and something moves, a pose model (MoveNet Lightning or MediaPipe Pose, CPU) looks for the signal:
  a person **in the driveway zone** holding **both arms raised in a Y** (decided 2026-12-07: both wrists above the head,
  spread wider than the shoulders) for **~3 seconds**.
- Publishes an event → an HA automation: conditions (door still fully open, cooldown) → press the opener button →
  phone notification "Closing (signal from the driveway)".
- Safety: the signal is only a trigger. The opener's photo-eye still reverses the door on a broken beam, exactly as
  with the wall button. This matches the existing auto-close feature.
- A Pi 4 should manage a few pose frames per second (estimate, unmeasured). A 3-second hold needs about a dozen.

## Job 4: recording (decided 2026-12-07, after the trade-off analysis below)

### Requirements
1. Nothing written to the Pi's SD card (wear).
2. Sharp footage: better than 854x480. 1080p at 5 fps.
3. Don't congest the network.
4. The desktop is a "Dropbox" of motion captures: a folder of clips.
5. Keep at least 24 h of motion (space is not a concern).
6. Robust and reliable.

Failure cases that matter for a security camera:
- **Desktop off or restarting.** Common on a desktop that also gets used for other things (updates, reboots).
- **Wi-Fi drops.**
- **Pi unplugged or stolen** by the person you want on video.
- **Motion detection misses something.**
- **Pi reboots** (power cut).

### Options compared
| | A. Stream, desktop records 24/7 | B. Stream, desktop keeps motion only | C. Pi sends each whole event after it ends | **D. Pi sends motion in 5 s pieces, queue in RAM** | E. Pi records to a USB SSD, syncs later |
|---|---|---|---|---|---|
| SD card writes | none | none | none (RAM) | none (RAM) | none (extra SSD) |
| 1080p / 5 fps | yes | yes | yes | yes | yes |
| Network | steady 2 Mbps, always | steady 2 Mbps, always | bursts after each event | 2 Mbps only during motion; backlog drains at a capped rate | bursts at sync |
| Folder of motion clips | no (index into 24/7 files) | yes | yes | yes | yes |
| Desktop off / Wi-Fi drop | **lost** | **lost** | queued (RAM limit) | **queued (~1.5 h of motion)** | queued (days) |
| Pi stolen or unplugged | lose ~0 s | lose ~0 s | **lose the whole event** | lose ≤ ~10 s | lose everything not yet synced |
| Motion missed | nothing missed | missed | missed | missed (or switch on "send everything") | missed |
| Pi power cut | n/a | n/a | queue lost | queue lost (nothing is lost if the desktop was up) | kept |
| Footage visible | live | live | after the event ends | ~10 s behind | after sync |
| Moving parts | fewest (MediaMTX + ffmpeg) | A + clip cutter | custom uploader | custom uploader + receiver | extra hardware + sync |

- **A and B** have the best theft behaviour but lose everything whenever the desktop or Wi-Fi is down, which is the
  most common failure here. Both also send 2 Mbps all day for an empty garage.
- **C** (the "send when it goes still" idea) is robust to desktop outages, but holds a whole event on the Pi, so the
  one event that matters most (someone unplugging it) is the one you lose. Footage also appears late.
- **E** survives the longest outages but adds hardware and still loses unsynced footage if the Pi is taken.
- **D** keeps C's queue but cuts the batches down to 5 seconds, so footage leaves the Pi almost immediately.
  It is the only option that does well in every failure case above.

### Chosen: D, with a "send everything" switch
**Pi (all in RAM, nothing on the SD card):**
- The hardware encoder runs all the time: 1080p H.264, 5 fps, ~2 Mbps fixed bitrate. ffmpeg cuts it into **5-second
  segment files in a RAM disk** (tmpfs).
- The uploader looks at each finished segment:
  - It keeps it if it overlaps motion, plus **one segment before** (pre-roll, ~5 s) and **two after** (post-roll).
  - Otherwise it deletes it. So the "rolling buffer" for pre-roll is just the last segment or two.
- Kept segments go into an **upload queue** (RAM disk, 700 MB, about 45 minutes of motion at 2 Mbps).
  - The **desktop pulls** them (asks every 2 s), and the Pi deletes each one only after the desktop confirms it.
    (Built as a pull, not a push: opening a port on the desktop to the LAN needs a firewall change; the Pi serving
    its own queue needs none. The guarantees are the same.)
  - Failed downloads are retried. A segment fetched twice is recognised (file names are unique).
- **When the desktop has been unreachable:** the backlog drains at a capped rate (8 Mbps), so it never
  hogs the Wi-Fi.
- **If the queue fills:** the oldest segments are dropped first, and HA sends a notification.
- **"Send everything" switch** (an HA switch over MQTT): uploads every segment, which turns D into 24/7 recording with
  the same queue. Off by default; useful if motion detection turns out to miss things.
- Motion detection uses frame differencing on a small greyscale copy. It is sensitive (a false trigger costs ~4 MB),
  and the camera's own light changes are ignored.

**Desktop (any Docker host on the LAN):**
- A small receiver container pulls segments from the Pi's API (token). Outbound only: no tunnel, no LAN port.
- It groups the segments into **one folder per event**, named by start time, with a stitched `event.mp4`
  (joined without re-encoding) and a thumbnail. This is the Dropbox.
- A pruner keeps events for **30 days** to start with (about 55 GB at 2 h of motion a day). Change it to whatever you like.
- Footage lives on the desktop's NVMe; keep it out of backups (it's video). The clips play in VLC.

**Watchdogs (all through Home Assistant):**
- The Pi publishes its queue depth, its last successful upload and whether the encoder is running.
- HA notifies if the queue passes 50% (the desktop has been unreachable a while), the encoder stops, or the Pi
  goes offline.

**What D still can't cover:**
- Motion that the detector misses. Covered by the sensitive threshold, the pre-roll and the switch.
- A Pi power cut while the desktop was also unreachable: that queue is lost.
- Theft: the last ~10 seconds before the Pi is unplugged.

The door check, the gesture close and the alerts are separate from all of this. They go from the Pi straight to Home
Assistant, so they keep working when the desktop is off.

**The Pi has 2 GB of RAM** (checked 2026-12-07). The RAM disk is 800 MB and the queue 700 MB (~45 minutes of motion at
2 Mbps). In use: ffmpeg ~240 MB, the service ~65 MB; ~1.4 GB stays available.

### Numbers (calculated 2026-12-07)
Example desktop drive: a **2 TB NVMe rated for 1,200 TB written** (typical for a 2 TB consumer drive).
Wear assumes 1.5x write amplification (virtual disk + filesystem), which is conservative.

Option D sends only the motion column (or the 24/7 columns with "send everything" on).

| Stream | Network | 24/7 per day | 24/7 per week | Years to the 1,200 TB rating (24/7) | Motion only, 2 h/day |
|---|---|---|---|---|---|
| 720p, 5 fps | 1.0 Mbps | 10.8 GB | 76 GB | ~200 | 0.9 GB/day |
| **1080p, 5 fps** | **2.0 Mbps** | **21.6 GB** | **151 GB** | **~100** | 1.8 GB/day |
| 1080p, 10 fps | 3.0 Mbps | 32.4 GB | 227 GB | ~68 | 2.7 GB/day |
| 1080p, 15 fps | 4.0 Mbps | 43.2 GB | 302 GB | ~51 | 3.6 GB/day |

- Network: 2 Mbps is a small fraction of what the Pi 4's Wi-Fi can carry. With D it only flows during motion.
- Reads only happen when you watch footage.
- Bitrates are typical figures for a mostly static scene at a fixed encoder bitrate, set on the Pi, so the sizes hold.

## Night
The AWC897 has no infrared, so in a dark garage it sees nothing. Plan: report "too dark to tell" instead of guessing,
suppress disagreement alerts while dark, and accept that the signal only works when the driveway or garage light is on.
Later option: an IR illuminator + IR-capable camera.

## Stack (as built)
- Raspberry Pi OS Lite 64-bit, one Python service under systemd. One ffmpeg process owns the webcam and makes the
  segments, the analysis frames, the driveway crop and the snapshot. Every ffmpeg output runs at the full 5 fps:
  a sparse output (e.g. a snapshot every 10 s) makes ffmpeg hold the others back, which delayed frames by 5-10 s
  in testing.
- Pose model: MoveNet SinglePose Lightning int8 (TFLite, CPU). Google's old download link is dead. install.sh
  fetches the same Apache-2.0 file from NXP's Hugging Face mirror and checks its SHA-256.
- Door check v1: k-nearest-neighbours on a normalised 32x24 grey copy of the door area. No training framework.
- MQTT to HA with discovery (sensor, event, camera snapshot).
- Recording: ffmpeg (hardware H.264) into a tmpfs RAM disk; nothing on the SD card (swap and the journal are moved
  off it too). Desktop receiver: `receiver/` (Docker, see `receiver/compose.example.yaml`).

## Open decisions
- ~~Which signal~~ Both arms up in a Y (2026-12-07). Still open: where the driveway zone is (set once the camera is mounted).
- ~~Recording~~ Option D: motion in 5 s pieces from a RAM queue to the desktop, 1080p / 5 fps, "send everything" switch off, keep 30 days (2026-12-07).
- Notifications to `notify.mobile_app_phone` only?
