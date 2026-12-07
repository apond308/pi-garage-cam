# Enclosure

## Current design: v2 vertical cradle (2026-12-07)
The Pi stays in its **aluminium heatsink case**. The case stands upright in a printed cradle that tapes to the wall,
**USB ports down**, fins facing the room.
- It drops in from the top between two side channels. Front lips hold it against the wall.
- The camera's USB-A plug sits in the **middle USB stack (lower port)** and goes down through a slot in the cradle
  floor, so the plug stops the Pi sliding sideways. The slot is open at the front, so the cable slides in sideways.
- **Fins face the room** (2026-12-07), so the board's power edge is on the right: **USB-C power** comes in
  through a window in the right wall near the top, and a full-height groove in that wall lets the audio jack slide down. The **microSD** is on top, under the cap.
- A separate **cap** sits on the wall tops (two pegs) and carries the camera's clip base, away from the hot aluminium.
- Two **cleats** on the tail, either side of the plug, take the spare cable.
- **No rails** (removed 2026-12-07 after the first print: they made the channel too shallow). The channel is 26.3 mm
  deep for the 24 mm case, so it has ~2 mm of front-back play; the openings cover the case anywhere in that range.
- **Vent slots** in the back plate behind the case: 6 slots, 4 x 68 mm (a third of that area open). Put the tape on
  the solid parts: the two side bands (~10 mm wide), the band above the slots, and the whole tail.
- Size: about **67 x 145 mm** on the wall, 30 mm deep (the cap reaches 40 mm out).
- Files: `cad/cradle.py` → `stl/cradle.stl`, `stl/cradle_cap.stl`. Renders: `cad/render_cradle.py` → `renders/v2-*.png`.

![v2](renders/v2-01-assembled.png)

**Fit check (2026-12-07):** `cad/fitcheck.py` places a detailed stand-in for the Pi 4 + heatsink, with every port
and connector from the official drawing, mirrored for fins-out. It reports zero overlap with the cradle and the cap,
seated against the lips and against the back plate, at every 2 mm along the 100 mm drop-in path, and for the plug in
the floor slot (rerun 2026-12-07 after removing the rails and adding the vents).
A deliberate-failure test (jack 2 mm further out, board 0.5 mm wider) does register overlaps, so the check works.
Inputs: case 24 x ~55 (board 56) x 88 mm, ~58 mm over the audio jack (measured); port heights from the official drawing.
Still unmeasured: the exact jack overhang and the plug's real size. The slot and groove have about 1-2 mm of margin.

---

## v1 (superseded): printed two-part case for the bare board
Kept for reference: `cad/enclosure.py`, `stl/back_plate.stl`, `stl/cover.stl`, `renders/0*.png`.

A two-part case that tapes flat to a wall. The webcam's clip base tapes onto a shelf on top, and the spare cable
wraps in a figure-8 around two cleats below the case.

![assembled](renders/01-assembled.png)

| File | What |
|---|---|
| `cad/enclosure.py` | Parametric model (build123d). All dimensions are named constants at the top |
| `cad/render.py` | Writes the preview PNGs in `renders/` |
| `stl/back_plate.stl` | Back plate: tape side, standoffs, camera shelf, cable cleats |
| `stl/cover.stl` | Cover: vented front, screw tubes, port openings |
| `reference/` | Pi 4 drawing + dimension sheet, webcam manual, photos, measurements |

## Layout
- Pi 4 mounted **landscape**, components facing the room, on 4 standoffs at the standard M2.5 holes.
- **Right side open:** USB ports. The camera cable drops down the right side from the camera's right end.
  Ethernet is exposed but unused (Wi-Fi only).
- **Bottom:** USB-C power notch (plus a notch for the audio jack, which sticks out past the board).
- **Left:** microSD slot.
- **Top:** a 46 x 40 mm shelf for the webcam clip base (~42 x 38). It has a 1/4"-20 clearance hole, so you can also
  screw the camera on from inside the case instead of taping it.
- **Below:** a 34 mm tail with two cleats, 45 mm apart, for the ~1.7 m of spare cable.
- Size: the case is **91 x 62 x 27.5 mm**. With the shelf and tail it covers **91 x 100 mm** of wall.

## Hardware
- 4x **M2.5 x 25 mm** self-tapping screws (or plain M2.5 machine screws: they cut their own thread in the 2.2 mm pilots).
  Each screw goes through the cover, its tube, the board, and into a standoff, so the same 4 screws hold everything.
- Optional: a 1/4"-20 x 1/2" screw through the shelf into the camera's socket.
- Foam double-sided mounting tape over the whole back (including the tail), and a piece for the clip base.
- Recommended: a small stick-on heatsink on the Pi 4's SoC (there's no aluminium case anymore).

## Printing (Bambu P1S, 0.6 nozzle)
- **Back plate:** back face down. The shelf and cleats print vertically. The cleat caps have 45° chamfers, so no supports.
- **Cover:** front face down, no supports. The notches open toward the build plate's top, so there are no overhangs.
- PLA or PETG, 3-4 walls. The shelf takes the camera's weight across layer lines, but the cover's top wall carries most of it.

## Not yet verified (check on the first print)
- microSD slot position (`SD_Y`): not on the official drawing; it's a guess at mid-edge.
- Camera numbers are read off ruler photos (±2 mm).
- Fit tolerances (1 mm board clearance, 0.2 mm lip gap) are untested.

## Regenerate
```bash
cd hardware/cad
python3 -m venv .venv && .venv/bin/pip install build123d matplotlib numpy
.venv/bin/python enclosure.py   # STLs
.venv/bin/python render.py      # PNGs
```
