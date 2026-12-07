"""Render preview PNGs of the v2 cradle into ../renders (run: .venv/bin/python render_cradle.py)."""
from build123d import Pos

import cradle as c
from render import render

CRADLE_C, CAP_C, CASE_C, CAM_C, PLUG_C = "#5a6b7d", "#8a9bb0", "#b8bcc2", "#333333", "#222222"

if __name__ == "__main__":
    cr, cap, case, plug, cam = c.cradle(), c.cap(), c.heatsink_case(), c.usb_plug(), c.camera()
    render([(cr, CRADLE_C, 1), (cap, CAP_C, 1), (case, CASE_C, 1), (plug, PLUG_C, 1), (cam, CAM_C, 1)],
           "v2-01-assembled.png", title="Assembled")
    render([(cr, CRADLE_C, 1), (Pos(0, 70, 0) * case, CASE_C, 1), (Pos(0, 110, 0) * cap, CAP_C, 1)],
           "v2-02-drop-in.png", elev=20, azim=-55, title="Drop-in: case slides down, cap on top")
    render([(cr, CRADLE_C, 1)], "v2-03-cradle-only.png", elev=35, azim=-60,
           title="Cradle: no rails, vent slots in the back plate")
    render([(cr, CRADLE_C, 1)], "v2-04-wall-side.png", elev=10, azim=90,
           title="Wall side: tape on the solid bands and the tail")
    render([(cr, CRADLE_C, 1), (cap, CAP_C, 1), (case, CASE_C, 1), (plug, PLUG_C, 1), (cam, CAM_C, 1)],
           "v2-05-front.png", elev=0, azim=-90, title="Front view")
    print("renders written")
