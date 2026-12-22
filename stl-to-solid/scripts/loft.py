"""Step 3: loft the sections into one smooth solid.

    python loft.py sections.npy [--out loft]

Each section becomes a closed periodic B-spline. All curves share the same
parameter values (the average spacing), which keeps the surface from
twisting between sections. Ends are closed with flat caps. Writes
loft.brep (for build scripts) and loft.step (to look at in CAD).
"""
import argparse
import time

import numpy as np
from OCP.BRepOffsetAPI import BRepOffsetAPI_ThruSections

from occ_util import periodic_curve, wire_of, report, save_brep, write_step


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sections")
    ap.add_argument("--out", default="loft")
    ap.add_argument("--ruled", action="store_true", help="straight between sections (debug only)")
    a = ap.parse_args()

    A = np.load(a.sections)
    if np.allclose(A[:, 0], A[:, -1]):
        A = A[:, :-1]  # drop a repeated closing point
    seg = np.linalg.norm(np.diff(np.concatenate([A, A[:, :1]], 1), axis=1), axis=2)
    t = np.r_[0, np.cumsum(seg.mean(0))]
    t = t[:-1] / t[-1]

    t0 = time.time()
    ts = BRepOffsetAPI_ThruSections(True, a.ruled, 1e-6)
    for sec in A:
        ts.AddWire(wire_of(periodic_curve(sec, t)))
    ts.CheckCompatibility(False)
    ts.SetSmoothing(False)
    ts.Build()
    if not ts.IsDone():
        raise SystemExit("loft failed: check sections_check.png for a flipped or jumping start point")
    sh = ts.Shape()
    print(f"loft built in {time.time() - t0:.1f} s")
    report("loft", sh)
    save_brep(sh, a.out + ".brep")
    write_step([("Loft", sh)], a.out + ".step")
    print("saved", a.out + ".brep", a.out + ".step")


if __name__ == "__main__":
    main()
