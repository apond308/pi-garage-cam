# Raspberry Pi 4 Model B: dimensions for the enclosure

Source: the official drawing RP-008343-DS-1 (https://datasheets.raspberrypi.com/rpi4/raspberry-pi-4-mechanical-drawing.pdf, not included here, read 2026-12-07).
All values in mm. **Origin = the bottom-left corner of the board** as drawn: the "bottom" long edge carries USB-C, the HDMIs and audio,
and the "right" short edge carries USB + Ethernet. X runs along the 85 mm edge, Y along the 56 mm edge. Z = height above the top of the PCB.

## Board
| Item | Value |
|---|---|
| Outline | 85 x 56, corner radius 3.0 |
| PCB thickness | 1.4 (standard; not on the drawing, UNVERIFIED) |
| Mounting holes | Ø2.7 (M2.5) at (3.5, 3.5), (61.5, 3.5), (3.5, 52.5), (61.5, 52.5). Spacing 58 x 49 |
| Keep-out pad around each hole | Ø6 (standoffs must be ≤ 6 across) |

## Connectors
| Connector | Position (centre) | Z height | Notes |
|---|---|---|---|
| USB-C power | x = 11.2, bottom edge | 3.2 | 3.5 + 7.7 |
| micro-HDMI 0 | x = 26.0, bottom edge | 3.0 | +14.8 |
| micro-HDMI 1 | x = 39.5, bottom edge | 3.0 | +13.5 |
| Camera (CSI) ribbon | x ≈ 45, near bottom edge | 5.5 | 7.5 left of the audio jack |
| 3.5 mm A/V jack | x = 53.5, bottom edge | 6.0 | Barrel sticks out ~2.5 past the edge (scaled from the drawing) |
| USB 2.0 stack | y = 9, right edge | 16.0 | Overhangs the edge ~3 (scaled) |
| USB 3.0 stack | y = 27, right edge | 16.0 | Overhangs the edge ~3 (scaled) |
| Ethernet RJ45 | y = 45.75, right edge | 13.5 | Overhangs the edge ~3 (scaled) |
| 40-pin GPIO header | centre x = 32.5, y = 52.5 | 8.5 | 2 x 20, 2.54 pitch |
| Display (DSI) ribbon | near the left edge (x ≈ 4-12) | 5.5 | |
| SoC (hot spot for a heatsink) | x ≈ 29.25, y = 32.5 | 2.4 | |
| microSD | underside, left short edge | — | Not on this drawing; centre roughly mid-edge (UNVERIFIED, measure) |

## Orientation in the enclosure (camera on top)
Board vertical with components facing the room and **USB/Ethernet facing up**, i.e. the drawing turned 90° counter-clockwise:
- USB/Ethernet = **top** edge (under the hood). The plugs stick up ~16 above the PCB face and ~3 past the edge, plus the plug + bend.
- USB-C power, HDMI and audio = **right** side as seen from the front. USB-C sits **11.2 from the bottom** of the board: power enters low on the right.
- microSD = **bottom** edge, so a slot in the bottom wall gives card access without opening the case.
