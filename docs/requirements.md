# Requirements

## Enclosure (hardware)
- Mounts the bare Pi on standoffs at its four standard M2.5 holes (58 x 49 mm). No heatsink case.
- Holds the webcam's extra USB cable inside, coiled. The cable is never cut or modified.
- The webcam plugs into one of the Pi's USB ports inside the enclosure.
- The camera mounts on the front (the side facing away from the wall).
- The back is flat so it can be stuck to a wall with double-sided tape.
- The only cable coming out is USB-C power.

## v1 scope (2026-12-07): keep it simple
- The case's only job is to hold the Pi and stick flat to a wall with double-sided tape.
- The camera mounts by **taping the clip's flat base (the face with the brass 1/4"-20 socket) to the top of the case**.
  The top needs a flat area at least ~42 x 38 mm.
- Spare cable: two cleats on a tail below the case, figure-8 wrap (2026-12-07).

## v2 direction (2026-12-07)
- Keep the aluminium heatsink case on. A printed **vertical drop-in cradle**, USB ports down. The camera plug in the
  middle USB stack goes through the cradle floor and helps lock the Pi in. The camera sits on a separate cap on top.
  (Supersedes the bare-board v1 case.)

## Software (objective set 2026-12-07)
1. **Door state:** the Pi 4 tells whether the garage door is open or closed (feeds Home Assistant).
2. **Close by body signal:** while the door is open, you stand in the driveway and make a deliberate signal,
   and the door closes, so you don't need the phone app.
- Constraint from background research (2026-12-06): the signal is only
  a *trigger*. The opener's photo-eye stays the safety interlock.
- Not decided: opener brand / how the Pi sends "close", camera placement, night lighting, which signal.

## Open questions
- ~~Pi model~~ Pi 4 Model B (2026-12-07). Heatsink case dropped. Dimensions: `hardware/reference/pi4-dimensions.md`.
- Webcam: Amcrest AWC897, clip with 1/4"-20 socket, 6 ft cable. Still need its measured dimensions (no official drawing exists).
- ~~Ethernet~~ Wi-Fi only (2026-12-07): the hood may cover the Ethernet port.
- ~~Layout~~ Decided 2026-12-07: **camera on top** (slim box against the wall holds the Pi + coiled cable; the webcam sits on a ledge on top, using its own clip or thread).
- Wall orientation, and which direction the USB-C cable leaves the case?
- Is microSD access needed without opening the case?
