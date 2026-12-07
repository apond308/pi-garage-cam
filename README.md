# pi-garage-cam

A Raspberry Pi 4 + USB webcam that watches a garage door, mounted in a 3D-printed wall cradle.

- **Door check:** a second opinion to the door's reed switch. Home Assistant alerts you when the two disagree.
- **Close signal:** stand in the driveway with both arms up in a Y for ~3 s and the door closes (only while it's fully open).
- **Motion recording:** 1080p at 5 fps, nothing written to the SD card. The Pi keeps a RAM queue; a small receiver
  on another machine pulls the clips and files them as one folder per event, kept 30 days.

| Folder | What's in it |
|---|---|
| `hardware/` | The cradle for a Pi 4 in an aluminium heatsink case: build123d CAD source (`cad/`), printable STLs (`stl/`), renders, measurements |
| `software/` | The Pi service (`pi/`), the clip receiver (`receiver/`, Docker), the Home Assistant package, tests. Start at [software/README.md](software/README.md) |
| `docs/` | Requirements and design decisions |

Status: running on a real Pi with the receiver collecting clips and Home Assistant connected. Not yet mounted, so the
door check and close signal haven't been tuned on the real scene.

Measurement photos and third-party PDFs aren't included; the reference notes link the sources.

License: MIT (code, CAD and STLs). See [LICENSE](LICENSE).
