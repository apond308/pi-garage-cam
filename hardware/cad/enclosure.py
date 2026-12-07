"""Pi 4 wall case v1: back plate (tapes to the wall) + cover, camera shelf on top, cable cleats below.

Coordinates (mm): X along the wall (0 = case left outer edge), Y up (0 = case bottom outer edge,
the cleat tail is at negative Y), Z out of the wall (0 = back face that gets taped).

Board is mounted landscape with its components facing the room, as in the official drawing:
USB/Ethernet on the right, USB-C power + audio on the bottom, GPIO header along the top, microSD on the left.

Run:  .venv/bin/python enclosure.py   -> writes ../stl/*.stl
"""
from pathlib import Path

from build123d import Align, Box, Cone, Cylinder, Pos, export_stl

MIN = (Align.MIN, Align.MIN, Align.MIN)

# --- Pi 4 (official drawing RP-008343-DS-1, see ../reference/pi4-dimensions.md) ---
BOARD_L, BOARD_W, BOARD_T = 85.0, 56.0, 1.4
HOLES = [(3.5, 3.5), (61.5, 3.5), (3.5, 52.5), (61.5, 52.5)]
TALLEST = 16.0             # USB stacks above the PCB top
USBC_X, AUDIO_X = 11.2, 53.5
SD_Y = 28.0                # microSD centre on the left edge (UNVERIFIED, measure)

# --- Case parameters ---
WALL = 2.0                 # cover wall + front thickness
CLR = 1.0                  # board-to-wall clearance
PLATE = 3.0                # back plate thickness
STANDOFF_H = 4.0           # gap under the board
STANDOFF_D = 5.5
PILOT_D = 2.2              # M2.5 self-tapping pilot in the standoffs
SCREW_CLR_D = 2.9          # M2.5 clearance through the cover tubes
HEAD_D, HEAD_DEPTH = 5.5, 1.0
TUBE_D = 5.6               # cover tubes press the board onto the standoffs (keep-out is Ø6)
FRONT_GAP = 1.1            # above the tallest part
LIP_T, LIP_H, LIP_GAP = 1.2, 2.0, 0.2

# Camera shelf (the clip base is ~42 x 38 mm)
SHELF_W, SHELF_DEPTH, SHELF_T = 46.0, 40.0, 4.0
TRIPOD_D = 6.8             # 1/4"-20 clearance
TRIPOD_Z = 20.0

# Cleat tail
TAIL_H = 34.0
CLEAT_XS = (33.0, 78.0)
CLEAT_Y = -19.0
CLEAT_D, CLEAT_LEN = 10.0, 22.0
CAP_D, CAP_T, CAP_CHAMFER = 18.0, 2.5, 4.0

# --- Derived ---
IN_W = BOARD_L + 2 * CLR
IN_H = BOARD_W + 2 * CLR
OUT_W = IN_W + 2 * WALL
OUT_H = IN_H + 2 * WALL
BX, BY = WALL + CLR, WALL + CLR                    # board bottom-left corner
BZ0 = PLATE + STANDOFF_H                           # board underside
BZ1 = BZ0 + BOARD_T                                # board top
FRONT_IN = BZ1 + TALLEST + FRONT_GAP
DEPTH = FRONT_IN + WALL                            # total case depth from the wall
SCREW_LEN = (DEPTH - HEAD_DEPTH) - 1.5             # tip ends 1.5 above the back face


def box(x0, y0, z0, x1, y1, z1):
    return Pos(x0, y0, z0) * Box(x1 - x0, y1 - y0, z1 - z0, align=MIN)


def cyl(x, y, z0, z1, d):
    return Pos(x, y, z0) * Cylinder(d / 2, z1 - z0, align=(Align.CENTER, Align.CENTER, Align.MIN))


def hole_xy():
    return [(BX + hx, BY + hy) for hx, hy in HOLES]


def back_plate():
    p = box(0, -TAIL_H, 0, OUT_W, OUT_H, PLATE)
    # camera shelf: sits on the cover's top wall, overhangs the front a little
    sx0 = (OUT_W - SHELF_W) / 2
    p += box(sx0, OUT_H, 0, sx0 + SHELF_W, OUT_H + SHELF_T, SHELF_DEPTH)
    p -= Pos(OUT_W / 2, OUT_H, TRIPOD_Z) * Cylinder(
        TRIPOD_D / 2, SHELF_T * 3, rotation=(90, 0, 0))
    # locating lip inside the cover (left, top, bottom; right side is open)
    a, b = WALL + LIP_GAP, WALL + LIP_GAP + LIP_T
    p += box(a, a, PLATE, OUT_W - WALL, b, PLATE + LIP_H)                 # bottom
    p += box(a, OUT_H - b, PLATE, OUT_W - WALL, OUT_H - a, PLATE + LIP_H)  # top
    p += box(a, a, PLATE, b, OUT_H - a, PLATE + LIP_H)                     # left
    p -= box(0, BY + SD_Y - 9, PLATE, b + 0.1, BY + SD_Y + 9, PLATE + LIP_H + 0.1)
    # standoffs with pilot holes
    for x, y in hole_xy():
        p += cyl(x, y, PLATE, BZ0, STANDOFF_D)
        p -= cyl(x, y, PLATE - 2, BZ0 + 0.1, PILOT_D)
    # cable cleats
    for x in CLEAT_XS:
        z1 = PLATE + CLEAT_LEN
        p += cyl(x, CLEAT_Y, PLATE, z1, CLEAT_D)
        p += Pos(x, CLEAT_Y, z1 - CAP_CHAMFER) * Cone(
            CLEAT_D / 2, CAP_D / 2, CAP_CHAMFER, align=(Align.CENTER, Align.CENTER, Align.MIN))
        p += cyl(x, CLEAT_Y, z1, z1 + CAP_T, CAP_D)
    return p


def cover():
    c = box(0, 0, PLATE, OUT_W, OUT_H, DEPTH)
    c -= box(WALL, WALL, PLATE - 0.1, OUT_W - WALL, OUT_H - WALL, FRONT_IN)
    # right side open for USB plugs (Wi-Fi only, Ethernet unused); keep 2 mm corner posts
    c -= box(OUT_W - WALL - 0.1, WALL + 2, PLATE - 0.1, OUT_W + 0.1, OUT_H - WALL - 2, FRONT_IN)
    # bottom: USB-C power + audio jack notches, open toward the wall so the cover slides on
    c -= box(BX + USBC_X - 6.5, -0.1, PLATE - 0.1, BX + USBC_X + 6.5, WALL + 0.1, BZ1 + 6.0)
    c -= box(BX + AUDIO_X - 4.5, -0.1, PLATE - 0.1, BX + AUDIO_X + 4.5, WALL + 0.1, BZ1 + 7.5)
    # left: microSD access
    c -= box(-0.1, BY + SD_Y - 8, PLATE - 0.1, WALL + 0.1, BY + SD_Y + 8, BZ1 + 0.5)
    # front vents over the SoC/RAM
    for i in range(7):
        y = 14 + i * 5.5
        c -= box(20, y, FRONT_IN - 0.1, 72, y + 2.5, DEPTH + 0.1)
    # screw tubes that clamp the board onto the standoffs
    for x, y in hole_xy():
        c += cyl(x, y, BZ1, FRONT_IN, TUBE_D)
        c -= cyl(x, y, BZ1 - 0.1, DEPTH + 0.1, SCREW_CLR_D)
        c -= cyl(x, y, DEPTH - HEAD_DEPTH, DEPTH + 0.1, HEAD_D)
    # tripod screw hole through the top wall, lined up with the shelf hole
    c -= Pos(OUT_W / 2, OUT_H, TRIPOD_Z) * Cylinder(TRIPOD_D / 2, WALL * 3, rotation=(90, 0, 0))
    return c


# --- Reference models for renders only (not printed) ---
def pi_board():
    b = box(BX, BY, BZ0, BX + BOARD_L, BY + BOARD_W, BZ1)
    for yc, w, h in ((9, 13.1, 16), (27, 13.1, 16), (45.75, 16, 13.5)):  # USB, USB, Ethernet
        b += box(BX + BOARD_L - 17, BY + yc - w / 2, BZ1, BX + BOARD_L + 3, BY + yc + w / 2, BZ1 + h)
    b += box(BX + 7.1, BY + 50, BZ1, BX + 57.9, BY + 55, BZ1 + 8.5)                       # GPIO
    b += box(BX + USBC_X - 4.5, BY - 1, BZ1, BX + USBC_X + 4.5, BY + 6.5, BZ1 + 3.2)       # USB-C
    b += cyl(BX + AUDIO_X, BY + 4, BZ1, BZ1 + 6, 6)                                         # audio
    b += box(BX + 22, BY + 26, BZ1, BX + 37, BY + 41, BZ1 + 2.4)                           # SoC
    return b


def camera():
    """Clip base taped on the shelf, bar above it (rough, from the ruler photos)."""
    sx = OUT_W / 2
    top = OUT_H + SHELF_T
    c = box(sx - 21, top, 1, sx + 21, top + 6, 39)                    # clip base ~42 x 38
    c += box(sx - 5, top + 6, 8, sx + 5, top + 16, 16)                # hinge
    c += box(sx - 46, top + 16, 6, sx + 46, top + 39, 25)             # bar ~92 x 23 x 19
    return c


if __name__ == "__main__":
    out = Path(__file__).resolve().parent.parent / "stl"
    out.mkdir(exist_ok=True)
    export_stl(back_plate(), str(out / "back_plate.stl"))
    export_stl(cover(), str(out / "cover.stl"))
    print(f"Outer case: {OUT_W:.1f} x {OUT_H:.1f} x {DEPTH:.1f} mm (W x H x D), "
          f"with tail {OUT_W:.1f} x {OUT_H + TAIL_H + SHELF_T:.1f} mm on the wall")
    print(f"Screws: 4x M2.5 self-tapping, about {SCREW_LEN:.1f} mm long (M2.5 x 25 fits)")
    print("STLs written to", out)
