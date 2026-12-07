"""Interference check: detailed Pi 4 + heatsink stand-in (fins out, USB down) against the cradle and cap,
at the seated position and along the drop-in path. Positions from the official Pi 4 drawing, mirrored."""
from build123d import Pos
import cradle as c
from enclosure import box, cyl

F = c.Z_CASE0                       # component-side face (stack tops)
PCB0 = F + c.PCB_FROM_FACE          # component surface of the PCB
PCB1 = PCB0 + 1.4
X = lambda yd: c.X0 + 56.0 - yd     # drawing y -> cradle x (mirrored)
Y = lambda xd: 3.0 + 85.0 - xd      # drawing x -> cradle y (USB edge at y=3, stacks overhang to 0)
up = lambda h: PCB0 - h             # component of height h reaches this z (toward the wall)

def pi():
    s = box(c.X0, 3, PCB0, c.X1, 88, PCB1)                                     # PCB
    s += box(c.X0 + 0.5, 3, PCB1, c.X1 - 0.5, 88, c.Z_CASE1)                   # heatsink ~55 wide
    for yd, w, h in ((9, 13.1, 16), (27, 13.1, 16), (45.75, 16, 13.5)):        # USB2, USB3, Ethernet
        s += box(X(yd) - w / 2, 0, up(h), X(yd) + w / 2, 21, PCB0)
    s += box(X(55), Y(58), up(8.5), X(50), Y(7), PCB0)                         # GPIO header
    for xd, w, h in ((11.2, 9, 3.2), (26, 7, 3.0), (39.5, 7, 3.0)):            # USB-C, 2x micro-HDMI
        s += box(X(7.5), Y(xd) - w / 2, up(h), X(-0.3), Y(xd) + w / 2, PCB0)
    s += box(X(11.5), Y(53.5) - 3, up(6), X(-c.JACK_OUT), Y(53.5) + 3, PCB0)   # audio jack
    return s

cr, cap = c.cradle(), c.cap()
p = pi()
for dz, where in ((0.0, "against the lips"), (-c.AIR_GAP, "against the back plate")):
    q = Pos(0, 0, dz) * p
    print(f"seated, {where}: cradle overlap {(cr & q).volume:.3f} mm3, cap overlap {(cap & q).volume:.3f} mm3")
    if dz:
        w = max(((cr & (Pos(0, dy, dz) * p)).volume, dy) for dy in range(0, 101, 2))
        print(f"  drop-in sweep, {where}: worst overlap {w[0]:.3f} mm3 (at +{w[1]} mm)")
worst = max(((cr & (Pos(0, dy, 0) * p)).volume, dy) for dy in range(0, 101, 2))
print(f"drop-in sweep 0..100 mm: worst overlap {worst[0]:.3f} mm3 (at +{worst[1]} mm)")
plug = c.usb_plug()
print(f"plug in slot: overlap {(cr & plug).volume:.3f} mm3")
