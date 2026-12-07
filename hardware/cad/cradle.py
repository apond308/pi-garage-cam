"""Enclosure v2: vertical drop-in cradle for the Pi 4 *inside its aluminium heatsink case*.

The heatsink case stands upright, USB ports DOWN, fins facing the room. It drops in from the top between two side
channels whose front lips hold it against the wall. The camera's USB-A plug sits in the middle USB stack and goes down
through a slot in the cradle floor, so the plug itself stops the Pi from sliding sideways. The slot is open at the
front, so the cable slides in sideways. Below the floor, a tail carries two cleats for the spare cable.
A separate cap sits on top of the side walls (two pegs) and carries the camera's clip base, away from the hot case.

Seen from the front (USB down, fins out), the Pi 4's edges are: USB/Ethernet bottom, USB-C power on the RIGHT near the top,
microSD on top (lift the cap to reach it).

Coordinates: X along the wall (0 = cradle left edge), Y up (0 = top face of the floor, i.e. the case's bottom),
Z out of the wall (0 = taped face).

Run:  .venv/bin/python cradle.py   -> writes ../stl/cradle.stl and ../stl/cradle_cap.stl
"""
from pathlib import Path

from build123d import Align, Cone, Pos, export_stl

from enclosure import box, cyl

# --- Heatsink case (measured 2026-12-07: 24 x 55 x 88) ---
CASE_W = 56.0          # left-right when standing: the board edge-to-edge (measured ~55; the board is 56)
JACK_OUT = 2.5         # audio jack sticks out past the board edge (~58 wide over the jack, measured)
CASE_L = 88.0          # height when standing (measured). = 85 board + ~3 USB/Ethernet overhang
CASE_H = 24.0          # thickness (measured): component-side face to fin tips
BOARD_OFFSET = 0.0     # the board edges are the case's sides
# Layers through the thickness, from photo 12 (ruler, ±1 mm), measured from the component-side face:
PCB_FROM_FACE = 16.0   # USB stacks are 16 tall (official drawing; photo 12 read ~15.5). Then PCB 1.4, then heatsink + fins ~6.6
PORT_INNER_Z = 12.0    # centre of the stack port nearest the PCB (the camera plugs in here)
# Decided 2026-12-07: FINS FACE THE ROOM, so the component side faces the wall. Seen from the front the board is MIRRORED
# compared with the official drawing: the power edge is on the RIGHT.
USB3_FROM_LEFT = 56.0 - 27.0   # middle (blue USB 3) stack centre, from the board's left edge when standing
USBC_FROM_BOTTOM = 85.0 - 11.2 + 3.0   # USB-C centre above the case bottom (stacks overhang ~3 mm)
USBC_Z = PCB_FROM_FACE - 1.6           # USB-C centre from the component face
JACK_FROM_BOTTOM = 3.0 + 85.0 - 53.5   # audio jack centre above the case bottom
PORT_ZONE = 6.5                        # power-edge parts (jack 6.0, HDMI/USB-C ~3) stand this far off the PCB

# --- Cradle parameters ---
PLATE = 3.0
AIR_GAP = 2.0          # extra depth in the channel. The ribs that used to fill it were removed (2026-12-07, they made
                       # the channel too shallow on the print), so the case can sit anywhere within this 2 mm
FIT = 0.3              # side clearance (each side) and clearance under the lips
SIDE_T = 5.0           # side walls (thick enough for the cap's peg holes)
LIP, LIP_T = 5.0, 2.0      # how far the front lips reach over the fin face (was 2.3; widened for more grip)
FLOOR_T = 3.0
PLUG_SLOT_W = 20.0     # USB-A overmold is ~16 wide
WALL_EXTRA = 2.0       # walls stand this far above the case top (the cap sits there)
USBC_WIN = 15.0

# Vent slots through the back plate, behind the case (2026-12-07). Solid bands stay for the tape: both sides
# (under the walls), top and bottom of the case area, and the whole tail.
VENT_W, VENT_WEB = 4.0, 3.5          # slot width, plastic between slots
VENT_MARGIN_X = 5.0                  # solid band inside each case edge
VENT_Y0, VENT_Y1 = 10.0, CASE_L - 10.0

PEG_D, PEG_LEN, PEG_FIT = 3.5, 6.0, 0.3
CAP_T, CAP_DEPTH = 4.0, 40.0   # clip base is ~42 x 38

TAIL_H = 48.0          # room for the plug + bend, with the cleats beside it
CLEAT_D, CLEAT_LEN = 10.0, 22.0
CAP_D, CAP_TH, CAP_CHAMFER = 18.0, 2.5, 4.0

# --- Derived ---
X0 = SIDE_T + FIT                      # case left
X1 = X0 + CASE_W                       # case right
OUT_W = X1 + FIT + SIDE_T
Y_TOP = CASE_L + WALL_EXTRA            # wall tops
Z_CASE0 = PLATE + AIR_GAP
Z_CASE1 = Z_CASE0 + CASE_H
Z_LIP0 = Z_CASE1 + FIT
Z_TOP = Z_LIP0 + LIP_T
PLUG_X = X0 + BOARD_OFFSET + USB3_FROM_LEFT
PEG_XS = (SIDE_T / 2, OUT_W - SIDE_T / 2)
PEG_Z = (PLATE + Z_TOP) / 2


def cradle():
    bottom = -FLOOR_T - TAIL_H
    p = box(0, bottom, 0, OUT_W, Y_TOP, PLATE)
    # vent slots (vertical, so they print cleanly with the back face down)
    span = (X1 - VENT_MARGIN_X) - (X0 + VENT_MARGIN_X)
    n = int((span + VENT_WEB) // (VENT_W + VENT_WEB))
    x = X0 + VENT_MARGIN_X + (span - (n * VENT_W + (n - 1) * VENT_WEB)) / 2
    for _ in range(n):
        p -= box(x, VENT_Y0, -0.1, x + VENT_W, VENT_Y1, PLATE + 0.1)
        x += VENT_W + VENT_WEB
    # side walls + front lips
    p += box(0, -FLOOR_T, PLATE, SIDE_T, Y_TOP, Z_TOP)
    p += box(OUT_W - SIDE_T, -FLOOR_T, PLATE, OUT_W, Y_TOP, Z_TOP)
    p += box(0, -FLOOR_T, Z_LIP0, X0 + LIP, Y_TOP, Z_TOP)
    p += box(X1 - LIP, -FLOOR_T, Z_LIP0, OUT_W, Y_TOP, Z_TOP)
    # floor with the plug slot, open to the front
    p += box(0, -FLOOR_T, PLATE, OUT_W, 0, Z_CASE1)
    p -= box(PLUG_X - PLUG_SLOT_W / 2, -FLOOR_T - 0.1, PLATE, PLUG_X + PLUG_SLOT_W / 2, 0.1, Z_TOP + 0.1)
    # USB-C power window in the RIGHT wall (component side faces the wall, so the board is mirrored)
    p -= box(X1 - LIP - 0.1, USBC_FROM_BOTTOM - USBC_WIN / 2, PLATE, OUT_W + 0.1,
             USBC_FROM_BOTTOM + USBC_WIN / 2, Z_TOP + 0.1)
    # relief groove in the right wall for the power edge (audio jack sticks out ~2.5 mm), full height so it
    # slides down; it sits beyond the board edge, on the component side of the PCB. Deep enough for the case
    # anywhere in its 2 mm of front-back play
    zp = Z_CASE0 + PCB_FROM_FACE
    p -= box(X1 - 0.1, 0, zp - PORT_ZONE - 0.5 - AIR_GAP, X1 + FIT + JACK_OUT + 0.5, Y_TOP + 0.1, zp + 0.3)
    # peg holes in the wall tops for the cap
    for x in PEG_XS:
        p -= Pos(x, Y_TOP - PEG_LEN - 1, PEG_Z) * cyl(0, 0, 0, PEG_LEN + 1.1, PEG_D + PEG_FIT).rotate(
            axis=__import__("build123d").Axis.X, angle=-90)
    # cleats either side of the plug, on the tail
    cy = bottom + CAP_D / 2 + 3
    for x in (CAP_D / 2 + 1, OUT_W - CAP_D / 2 - 1):
        z1 = PLATE + CLEAT_LEN
        p += cyl(x, cy, PLATE, z1, CLEAT_D)
        p += Pos(x, cy, z1 - CAP_CHAMFER) * Cone(
            CLEAT_D / 2, CAP_D / 2, CAP_CHAMFER, align=(Align.CENTER, Align.CENTER, Align.MIN))
        p += cyl(x, cy, z1, z1 + CAP_TH, CAP_D)
    return p


def cap():
    """Sits on the wall tops (pegs down), carries the camera's clip base."""
    c = box(0, Y_TOP, PLATE, OUT_W, Y_TOP + CAP_T, max(CAP_DEPTH, Z_TOP))
    for x in PEG_XS:
        c += Pos(x, Y_TOP - PEG_LEN, PEG_Z) * cyl(0, 0, 0, PEG_LEN, PEG_D).rotate(
            axis=__import__("build123d").Axis.X, angle=-90)
    return c


def heatsink_case():
    """Render-only stand-in: block with vertical fins on the front, USB stacks at the bottom."""
    fin_base = Z_CASE1 - 8
    c = box(X0, 0, Z_CASE0, X1, CASE_L, fin_base)
    for i in range(12):
        x = X0 + 4 + i * (CASE_W - 8) / 11
        c += box(x - 1.2, 0, fin_base, x + 1.2, CASE_L, Z_CASE1)
    return c


def usb_plug():
    """Render-only: USB-A plug in the middle stack's lower port, pointing down through the floor."""
    z = Z_CASE0 + PORT_INNER_Z
    return box(PLUG_X - 8, -36, z - 4.5, PLUG_X + 8, -2, z + 4.5) + \
        cyl(PLUG_X, -36, z, z + 0.01, 1) + box(PLUG_X - 1.8, -60, z - 1.8, PLUG_X + 1.8, -36, z + 1.8)


def camera():
    sx, top = OUT_W / 2, Y_TOP + CAP_T
    c = box(sx - 19, top, 2, sx + 19, top + 6, 40)
    c += box(sx - 5, top + 6, 8, sx + 5, top + 16, 16)
    c += box(sx - 46, top + 16, 6, sx + 46, top + 39, 25)
    return c


if __name__ == "__main__":
    out = Path(__file__).resolve().parent.parent / "stl"
    out.mkdir(exist_ok=True)
    for name, fn in (("cradle", cradle), ("cradle_cap", cap)):
        s = fn()
        export_stl(s, str(out / f"{name}.stl"))
        print(f"{name}: valid={s.is_valid} solids={len(s.solids())}")
    print(f"On the wall: {OUT_W:.1f} x {Y_TOP + CAP_T + FLOOR_T + TAIL_H:.1f} mm, depth {Z_TOP:.1f} mm "
          f"(cap to {max(CAP_DEPTH, Z_TOP):.0f})")
