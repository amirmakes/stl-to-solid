"""Step 2: cut the mesh into matching cross-sections for a loft.

    python sections.py part.stl --axis x --from 12 --to 95 --n 60 --points 150 \
        [--start=+z] [--loop largest] [--out sections.npy]

--from/--to are positions along the axis in mm (world coordinates for x/y/z).
Keep them a little inside the ends of the freeform part: an end cap, a root or
a tip is rebuilt separately and trimmed, not lofted.

Every section gets the same number of points, starts at the same feature
(--start=+z: the point furthest in that direction, e.g. a leading edge on
top; write it with "=" so a minus sign works: --start=-y) and runs the same way round. Without that the loft twists.

Output: sections.npy (N x points x 3, mm) and sections_check.png.
"""
import argparse

import numpy as np

from mesh_io import load_mesh, slice_loops, loop_area

AX = {"x": np.array([1.0, 0, 0]), "y": np.array([0, 1.0, 0]), "z": np.array([0, 0, 1.0])}


def parse_dir(s):
    sign = -1.0 if s.startswith("-") else 1.0
    return sign * AX[s.strip("+-")]


def resample(loop, n):
    q = np.vstack([loop, loop[:1]])
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]
    t = np.linspace(0, d[-1], n, endpoint=False)
    return np.column_stack([np.interp(t, d, q[:, k]) for k in range(3)])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mesh")
    ap.add_argument("--axis", required=True, choices=["x", "y", "z"])
    ap.add_argument("--from", dest="t0", type=float, required=True)
    ap.add_argument("--to", dest="t1", type=float, required=True)
    ap.add_argument("--n", type=int, default=60, help="number of sections")
    ap.add_argument("--points", type=int, default=150, help="points per section")
    ap.add_argument("--start", default=None, help="+x/-x/+y/-y/+z/-z: where each section starts")
    ap.add_argument("--loop", default="largest", help="'largest' or an index if a cut gives several loops")
    ap.add_argument("--extend-start", type=float, default=0.0,
                    help="mm to carry the first section further out (straight), to overlap a root")
    ap.add_argument("--extend-end", type=float, default=0.0, help="same at the last section")
    ap.add_argument("--out", default="sections.npy")
    a = ap.parse_args()

    P, T = load_mesh(a.mesh)
    d = AX[a.axis]
    sdir = parse_dir(a.start) if a.start else None
    secs, prev = [], None
    for tv in np.linspace(a.t0, a.t1, a.n):
        loops = [(l, closed) for l, _, closed in slice_loops(P, T, d * tv, d)]
        closed = [l for l, c in loops if c]
        if not closed:
            raise SystemExit(f"no closed loop at {a.axis}={tv:.3f}: move --from/--to inside the part")
        if a.loop == "largest":
            loop = max(closed, key=lambda l: abs(loop_area(l, d)))
        else:
            loop = sorted(closed, key=lambda l: -abs(loop_area(l, d)))[int(a.loop)]
        if len(closed) > 1 and a.loop == "largest":
            print(f"  note: {len(closed)} loops at {tv:.3f}, using the largest")
        if loop_area(loop, d) < 0:  # same winding everywhere
            loop = loop[::-1]
        q = resample(loop, a.points * 4)  # dense, then pick the start
        if sdir is not None:
            k = int(np.argmax(q @ sdir))
        elif prev is None:
            c = q.mean(0)
            k = int(np.argmax(np.linalg.norm(q - c, axis=1)))
        else:  # nearest to the previous start, relative to each centroid
            k = int(np.argmin(np.linalg.norm((q - q.mean(0)) - prev, axis=1)))
        q = np.roll(q, -k, axis=0)
        sec = resample(q, a.points)
        prev = sec[0] - sec.mean(0)
        secs.append(sec)
    A = np.array(secs)
    # straight extensions past the ends, to overlap a root/tip that is built separately
    step = (a.t1 - a.t0) / max(a.n - 1, 1)
    if a.extend_start > 0:
        A = np.concatenate([[A[0] + (A[0] - A[1]) * a.extend_start / step], A])
    if a.extend_end > 0:
        A = np.concatenate([A, [A[-1] + (A[-1] - A[-2]) * a.extend_end / step]])
    np.save(a.out, A)
    print("sections", A.shape, "saved", a.out)

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        other = [i for i in range(3) if AX[a.axis][i] == 0]
        fig, ax = plt.subplots(figsize=(7, 7))
        for i, s in enumerate(A[:: max(1, len(A) // 12)]):
            c = plt.cm.viridis(i / 13)
            ax.plot(*np.vstack([s, s[:1]])[:, other].T, color=c, lw=0.8)
            ax.plot(*s[0, other], "o", color="red", ms=3)
            ax.plot(*s[3, other], ">", color="red", ms=3)
        ax.set_aspect("equal")
        ax.set_title("sections (red: start point and direction)")
        fig.savefig(a.out.replace(".npy", "_check.png"), dpi=130)
        print("check plot", a.out.replace(".npy", "_check.png"))
    except ImportError:
        pass


if __name__ == "__main__":
    main()
