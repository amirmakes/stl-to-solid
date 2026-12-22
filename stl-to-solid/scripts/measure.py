"""Step 1: measure the mesh before modelling anything.

    python measure.py part.stl [--axis x|y|z|pca] [--slices 40] [--angle 20]

Prints size, volume, holes, the principal axes, a section-area profile
along the chosen axis (to see where one feature ends and the next begins),
and the large smooth regions with their best simple fit (plane, cylinder,
sphere or freeform). Writes measure.json next to the mesh.
"""
import argparse
import json
import os

import numpy as np

from mesh_io import (load_mesh, volume, edge_check, principal_axes, slice_loops,
                     loop_area, regions, tri_normals, fit_plane, fit_cylinder, fit_sphere)

AX = {"x": np.array([1.0, 0, 0]), "y": np.array([0, 1.0, 0]), "z": np.array([0, 0, 1.0])}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mesh")
    ap.add_argument("--axis", default="pca", help="x, y, z or pca (longest direction)")
    ap.add_argument("--slices", type=int, default=40)
    ap.add_argument("--angle", type=float, default=20.0, help="region break angle, degrees")
    ap.add_argument("--min-region", type=float, default=0.01, help="smallest region to report, share of area")
    a = ap.parse_args()

    P, T = load_mesh(a.mesh)
    holes, nonman = edge_check(T)
    mu, axes, ext = principal_axes(P, T)
    lo, hi = P.min(0), P.max(0)
    out = dict(triangles=len(T), vertices=len(P), bbox_min=lo.tolist(), bbox_max=hi.tolist(),
               size=(hi - lo).tolist(), volume_mm3=volume(P, T),
               open_edges=holes, nonmanifold_edges=nonman,
               pca_centre=mu.tolist(), pca_axes=axes.tolist(), pca_extents=ext.tolist())
    print(f"triangles {len(T)}  vertices {len(P)}")
    print("bbox min", np.round(lo, 3), " max", np.round(hi, 3), " size", np.round(hi - lo, 3))
    print(f"volume {out['volume_mm3']:.2f} mm3   open edges {holes}   non-manifold edges {nonman}")
    if holes or nonman:
        print("  WARNING: not watertight. Sections still work; volumes and the final check are rougher.")
    for k in range(3):
        print(f"axis {k}: dir {np.round(axes[k], 4)}  extent {ext[k]:.2f}")

    # ---- section-area profile along the axis
    d = axes[0] if a.axis == "pca" else AX[a.axis]
    t = (P - mu) @ d
    ts = np.linspace(t.min(), t.max(), a.slices + 2)[1:-1]
    prof = []
    print(f"\nsection profile along {a.axis} (position along axis, loops, total area mm2):")
    for tv in ts:
        loops = slice_loops(P, T, mu + d * tv, d)
        areas = [abs(loop_area(l, d)) for l, _, closed in loops if closed]
        prof.append(dict(t=float(tv), loops=len(loops), area=float(sum(areas))))
        print(f"  {tv:9.3f}  loops {len(loops):2d}  area {sum(areas):10.3f}")
    out["profile_axis"] = d.tolist()
    out["profile"] = prof

    # ---- smooth regions and their best fit
    lab = regions(P, T, a.angle)
    n, area = tri_normals(P, T)
    tot = area.sum()
    regs = []
    print(f"\nsmooth regions (break angle {a.angle} deg), largest first:")
    for r in np.argsort(-np.bincount(lab, area)):
        m = lab == r
        share = area[m].sum() / tot
        if share < a.min_region:
            break
        vid = np.unique(T[m])
        pts = P[vid]
        cand = [fit_plane(pts)]
        if len(pts) >= 8:
            cand.append(fit_cylinder(P[T[m]].mean(1), n[m]))
            cand.append(fit_sphere(pts))
        best = min(cand, key=lambda f: f["rms"])
        kind = best["type"] if best["max"] < 0.02 * max(ext[0], 1) and best["rms"] < 0.05 else "freeform"
        info = dict(region=int(r), triangles=int(m.sum()), area_share=float(share), kind=kind,
                    fit={k: (v.tolist() if isinstance(v, np.ndarray) else v) for k, v in best.items()},
                    bbox_min=pts.min(0).tolist(), bbox_max=pts.max(0).tolist())
        regs.append(info)
        extra = ""
        if kind == "cylinder":
            extra = f" R {best['radius']:.3f} axis {np.round(best['axis'], 3)}"
        if kind == "sphere":
            extra = f" R {best['radius']:.3f}"
        if kind == "plane":
            extra = f" normal {np.round(best['normal'], 3)}"
        print(f"  region {r:4d}  {share*100:5.1f}%  {m.sum():6d} tris  {kind:9s} rms {best['rms']:.4f} max {best['max']:.4f}{extra}")
    out["regions"] = regs
    np.save(os.path.splitext(a.mesh)[0] + "_regions.npy", lab)
    path = os.path.splitext(a.mesh)[0] + "_measure.json"
    json.dump(out, open(path, "w"), indent=1)
    print("\nsaved", path)


if __name__ == "__main__":
    main()
