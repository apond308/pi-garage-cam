# What the reference photos show (2026-12-07)

Photos: `photos/01..04` (kept local, not published).

## Pi
- **Pi 4 Model B** (confirmed 2026-12-07, after first guessing Pi 5). The photos show the 3.5 mm A/V jack, 2x micro-HDMI, USB-C power.
- Decided 2026-12-07: **drop the aluminium heatsink case.** The bare board mounts on four standoffs at the standard holes.
  Cooling is now on the enclosure (vents + a stick-on heatsink, or the official Active Cooler on a Pi 5).

## Webcam
- **Amcrest AWC897** (4K/8MP, USB 2.0, UVC, <1 W). Manual: Amcrest's AWC897 user manual (amcrest.com, not included here). Official specs list **no dimensions**,
  only weight **290 g (0.46 lb)** and cable **5.9 ft (~1.8 m)**. Body width roughly 95-100 mm (estimate from photos; measure).
- A hinged monitor clip with a **1/4"-20 tripod socket** in the bottom of the clip foot (photo 03).
- The cable leaves the **right end** of the camera body with a short strain relief, and ends in a **USB-A plug**.

## Cable
- **6 ft (~1.8 m)** measured (spec: 5.9 ft), thin (est. 3-3.5 mm), round, printed "AWM ... 80°C 30V". Coils loosely into about an 80-90 mm loop.

## Layout implications (camera on top)
- With the USB ports facing **up**, the USB-A plug sticks up ~40 mm (with its bend). A hood above the board covers it
  and doubles as the shelf the camera clip sits on.
- The cable drops from the camera's right end into the hood, coils in a tray on the wall side, and comes back to a USB port.
- Mount the camera with a 1/4"-20 screw up through the shelf into the clip's socket, and/or a lip the clip can grip (keeps tilt).

## Network
- **Wi-Fi only** (2026-12-07): the hood can cover the Ethernet port.

## Weight and tape
- Camera 290 g (spec; probably including its cable) + Pi 4 ~46 g + printed case ≈ 400+ g, with the camera's weight sitting
  on top and forward of the wall. That pulls the top of the case away from the wall (peel). It needs a large flat back
  and good foam mounting tape over the whole back; keep the camera as close to the wall as the clip allows.

## Heatsink case, from photo 12 (USB end, 2026-12-07)
- The "case" is a **heatsink on the underside of the board only**. The component side is open: the USB/Ethernet stacks
  are the outermost thing on that side, and nothing frames them.
- Corrected width: **~55 mm**, **~58 mm including the audio jack** (24 x 55 x 88). "44" was a mismeasure.
- Consequences for the v2 cradle (not yet changed in `cradle.py`):
  - On the wall side only the USB stacks (bottom end) reach the wall plane, so the top of the board needs its own
    back supports, e.g. pillars at the two top mounting holes. That depends on what sits on the component side there.

## Which face goes out flips left and right (2026-12-07)
Checked against photo 01: USB ports up, fins toward the camera, the HDMI/USB-C edge is on the LEFT with USB-C near the
bottom. Turned USB-down, with the face toward the room unchanged:
- **Fins facing the room** (the v2 model as drawn): USB-C is **top right**.
- **Components facing the room** (the other option): USB-C is **top left**.
Both are correct for their orientation. Decided: fins face the room.
