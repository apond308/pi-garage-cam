"""Render preview PNGs of the enclosure into ../renders (matplotlib, no GUI needed)."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from build123d import Pos
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

import enclosure as e

OUT = Path(__file__).resolve().parent.parent / "renders"
LIGHT = np.array([0.4, -0.6, 0.7])
LIGHT /= np.linalg.norm(LIGHT)


def mesh(shape, color, alpha=1.0):
    verts, tris = shape.tessellate(0.2)
    v = np.array([(p.X, -p.Z, p.Y) for p in verts])       # plot axes: x, -depth (front = -y), up
    faces = v[np.array(tris)]
    n = np.cross(faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0])
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
    shade = 0.35 + 0.65 * np.clip(np.abs(n @ LIGHT), 0, 1)
    rgb = np.array(matplotlib.colors.to_rgb(color))
    cols = np.clip(rgb[None, :] * shade[:, None], 0, 1)
    return faces, np.c_[cols, np.full(len(cols), alpha)], v


def render(parts, name, elev=18, azim=-60, title=None):
    fig = plt.figure(figsize=(8, 8), dpi=130)
    ax = fig.add_subplot(projection="3d")
    allv, allf, allc = [], [], []
    for shape, color, alpha in parts:
        f, c, v = mesh(shape, color, alpha)
        allf.append(f); allc.append(c); allv.append(v)
    # one collection so matplotlib depth-sorts every triangle together
    ax.add_collection3d(Poly3DCollection(np.vstack(allf), facecolors=np.vstack(allc), linewidths=0))
    allv = np.vstack(allv)
    lo, hi = allv.min(0), allv.max(0)
    ax.set_xlim(lo[0], hi[0]); ax.set_ylim(lo[1], hi[1]); ax.set_zlim(lo[2], hi[2])
    ax.set_box_aspect(hi - lo)
    ax.view_init(elev=elev, azim=azim)
    ax.set_axis_off()
    if title:
        ax.set_title(title)
    fig.tight_layout()
    fig.savefig(OUT / name, bbox_inches="tight", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    plate, cov, pi, cam = e.back_plate(), e.cover(), e.pi_board(), e.camera()
    PLATE_C, COVER_C, PI_C, CAM_C = "#5a6b7d", "#d9d4c7", "#2e8b57", "#333333"
    render([(plate, PLATE_C, 1), (cov, COVER_C, 1), (cam, CAM_C, 1)],
           "01-assembled.png", title="Assembled (camera base taped on the shelf)")
    render([(plate, PLATE_C, 1), (pi, PI_C, 1), (Pos(0, 0, 45) * cov, COVER_C, 1)],
           "02-exploded.png", elev=22, azim=-50, title="Exploded: back plate, Pi 4, cover")
    render([(plate, PLATE_C, 1), (pi, PI_C, 1)], "03-plate-with-pi.png", elev=30, azim=-35,
           title="Back plate + Pi (USB on the right, power at the bottom)")
    render([(cov, COVER_C, 1)], "04-cover-back.png", elev=25, azim=125,
           title="Cover from behind (tubes, notches, open right side)")
    render([(plate, PLATE_C, 1), (cov, COVER_C, 1), (cam, CAM_C, 1)], "05-front.png",
           elev=0, azim=-90, title="Front view")
    print("renders in", OUT)
