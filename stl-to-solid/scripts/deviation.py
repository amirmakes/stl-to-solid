"""Step 5: check the rebuild against the mesh with numbers.

    python deviation.py part.stl rebuild.step [more.brep ...] [--n 3000]
        [--box xmin xmax ymin ymax zmin zmax]

Samples mesh vertices, measures the distance from each to the nearest rebuilt
surface, and prints mean, 95th and 99th percentile, maximum, and where the
worst points are. --box limits the check to one area (e.g. the freeform part
only). Also compares volumes. Saves deviation.npy (x, y, z, distance).
"""
import argparse

import numpy as np
from OCP.BRep import BRep_Builder
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
from OCP.BRepExtrema import BRepExtrema_DistShapeShape
from OCP.TopoDS import TopoDS_Compound

from mesh_io import load_mesh, volume as mesh_volume
from occ_util import P, load_shape, solids, volume


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mesh")
    ap.add_argument("shapes", nargs="+")
    ap.add_argument("--n", type=int, default=3000)
    ap.add_argument("--box", type=float, nargs=6, default=None)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()

    Pm, T = load_mesh(a.mesh)
    B = BRep_Builder()
    comp = TopoDS_Compound()
    B.MakeCompound(comp)
    vol = 0.0
    for f in a.shapes:
        sh = load_shape(f)
        B.Add(comp, sh)
        vol += sum(volume(s) for s in solids(sh))

    q = Pm
    if a.box:
        x0, x1, y0, y1, z0, z1 = a.box
        m = (q[:, 0] >= x0) & (q[:, 0] <= x1) & (q[:, 1] >= y0) & (q[:, 1] <= y1) & (q[:, 2] >= z0) & (q[:, 2] <= z1)
        q = q[m]
    rng = np.random.default_rng(a.seed)
    q = q[rng.choice(len(q), min(a.n, len(q)), replace=False)]
    d = np.array([BRepExtrema_DistShapeShape(BRepBuilderAPI_MakeVertex(P(p)).Vertex(), comp).Value() for p in q])

    print(f"points {len(d)}")
    print(f"deviation mm: mean {d.mean():.4f}  p95 {np.percentile(d, 95):.4f}  "
          f"p99 {np.percentile(d, 99):.4f}  max {d.max():.4f}")
    mv = abs(mesh_volume(Pm, T))
    if a.box is None:  # volumes only compare when the whole part is rebuilt
        print(f"volume mm3: mesh {mv:.2f}  rebuild {vol:.2f}  diff {100 * (vol - mv) / mv:+.2f}%")
    print("worst points (x, y, z, distance):")
    for i in np.argsort(d)[-10:][::-1]:
        print("  ", np.round(q[i], 3), round(float(d[i]), 4))
    np.save("deviation.npy", np.c_[q, d])


if __name__ == "__main__":
    main()
