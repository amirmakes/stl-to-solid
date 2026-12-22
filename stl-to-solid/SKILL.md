---
name: stl-to-solid
description: Rebuild an STL/OBJ mesh as clean, editable solid bodies with smooth faces (STEP output, optionally back into Fusion 360), by measuring the mesh and re-modelling it from cross-sections, lofts and fitted surfaces instead of converting triangles. Use this whenever someone wants to turn an STL into a solid, "convert mesh to body", "mesh to STEP", reverse-engineer a printed or downloaded part, get smooth faces instead of a faceted Convert Mesh result, split a mesh into separate solid parts (for painting, two colours, or editing), or when Fusion's Convert Mesh / Mesh Repair didn't give usable geometry. Works on freeform shapes (blades, wings, handles, organic parts) as well as parts made of planes and cylinders.
---

# STL to solid: rebuild, don't convert

A mesh is thousands of flat triangles. Converting it triangle by triangle gives a
faceted body you can't edit. This skill rebuilds the part the way a designer
would have modelled it:

1. **Measure** the mesh: size, axes, flat faces, cylinders, where features start and end.
2. **Rebuild** each piece from what was measured: freeform areas as a loft through
   cross-sections, simple areas as planes, cylinders or fitted surfaces.
3. **Trim, split and join** them into the solids the user wants.
4. **Check** the result against the mesh with numbers.
5. **Deliver** a STEP, and put the bodies back into the user's CAD if asked.

On a 30,000-triangle model turbine blade this gave 3 watertight smooth bodies
that match the mesh to 0.003 mm on average (95% of points within 0.012 mm).

## Setup

The scripts need Python 3.10+ with OpenCascade (`cadquery-ocp`), the open-source
kernel behind CadQuery. Use a separate environment and tell the user what you install:

```
python -m venv occ-venv
occ-venv/Scripts/pip install cadquery-ocp numpy scipy matplotlib     # Windows
occ-venv/bin/pip install cadquery-ocp numpy scipy matplotlib         # macOS/Linux
```

Run every script with that Python and `scripts/` on the path (or run them from
inside `scripts/`). Work in a new folder per part; the scripts write their
output into the current folder.

| Script | Step | What it does |
|---|---|---|
| `scripts/measure.py` | 1 | Size, volume, holes, principal axes, section-area profile, smooth regions with plane/cylinder/sphere fits |
| `scripts/sections.py` | 2 | Matching cross-sections (same point count, start point and direction) |
| `scripts/loft.py` | 2 | Smooth closed loft through the sections → `loft.brep` / `loft.step` |
| `scripts/occ_util.py` | 3 | Library for the build script: boxes, half-spaces, fitted surfaces, split, cut, fuse, named STEP |
| `scripts/deviation.py` | 4 | Distance from mesh points to the rebuild: mean, p95, p99, max, worst places, volume |
| `scripts/fusion/export_mesh.py` | 0 | Fusion script: save an open mesh body to JSON |
| `scripts/fusion/import_step.py` | 5 | Fusion script: add the rebuilt STEP to the open design as bodies |
| `examples/` | | A synthetic test part and a full build, to try everything end to end |

## Step 0: Ask first

Before touching anything, find out:

- **What the user wants out.** One solid, or several (which split lines, which pieces)?
  What for: editing, painting masks, printing in two colours, machining? This decides
  how far to go.
- **Where the mesh is.** An STL/OBJ file is enough. If it's open in Fusion, the user can
  run `fusion/export_mesh.py`, or you can run it through a Fusion MCP connection if one
  is connected.
- **Whose model it is.** A rebuilt solid is a derivative of the original model. Check the
  licence before the result is shared or sold, and tell the user.
- **What not to touch.** Never save, overwrite or close the user's CAD document unless asked.

## Step 1: Measure before modelling

```
python measure.py part.stl --axis pca --slices 40
```

Read the output and tell the user, in plain words, what the part is made of:

- **Orientation:** which axis is the long one, where the ends are.
- **Section profile:** where the cross-section area jumps is where one feature ends and
  the next begins (a blade meets its root, a handle meets its head). Several loops at
  one cut means separate features overlap there.
- **Regions:** each large smooth region and its best fit.
  - `plane` / `cylinder` / `sphere` with a small rms: rebuild it exactly from the fit.
  - `freeform`: a loft (Step 2) or a fitted surface.
- **Watertightness:** open or non-manifold edges don't stop the method, but say so.
  Volumes and the final check get rougher.

Then go further by hand where it matters. Write small numpy scripts: fit a polynomial
surface to one region, find a split line, check whether a face is part of a surface of
revolution. Look for the design intent: a face that fits a plane to 0.01 mm *is* a plane.
Show the user what you found and ask about anything unclear before building.

**Never invent a dimension.** Every number in the rebuild comes from the mesh or from the user.

## Step 2: Sections and loft for the freeform part

```
python sections.py part.stl --axis x --from 12 --to 95 --n 60 --points 150 --start=+z
python loft.py sections.npy
python deviation.py part.stl loft.brep --box <x0 x1 y0 y1 z0 z1 around the freeform part>
```

- Keep `--from/--to` a little inside the freeform part, where every cut gives one clean loop.
- `--start` picks the same feature as the start of every section, e.g. the leading edge.
  Use `=` with a minus sign (`--start=-y`).
- Open `sections_check.png`. The red start dots must run along one edge without jumping.
  If they jump, the loft twists: change `--start`.
- **Model past the ends.** If the skin must meet a root, tip or cap that you build
  separately, extend it into that piece with `--extend-start` / `--extend-end` (mm, straight),
  or extend sections with a smooth fitted surface. Then fuse or trim. Two pieces that only
  touch don't join.
- About 60 sections and 150 points suit a part about 100 mm long.
  - Sharp edges come out rounded. If the deviation shows its worst points on an edge,
    raise `--points` (300+).
  - Or cut the edge back afterwards with a plane or fitted surface (best for a flat
    trailing-edge cut, for example).
- Check the loft on its own (the `--box`) before going on. On a clean mesh expect
  hundredths of a millimetre.

## Step 3: Build script — trim, split, join

Write a short `build.py` for this part with `occ_util.py` (see
`examples/build_test_part.py`). The building blocks:

- `box(...)`, `extrude(face, vec)`, `polygon_face(pts)` for prismatic pieces from measured planes.
- `halfspace(point, normal, keep)` with `cut()` to trim by a plane.
- `face_from_fn(fn, u, v)` for a fitted surface (e.g. `x = poly(z) + b*y + c*y^2`). Make its
  range bigger than the part.
- `split_by(shape, [faces])` + `pick(pieces, point_inside)` to split along a line or face and
  keep the piece you want.
- `fuse`, `common`, `largest`. `largest` warns if a result has several big solids, which
  means two parts didn't overlap.
- `write_step([("Name", shape), ...], "out.step")` keeps the body names.

Rules that save hours:

- **Order matters.** Trim the overall extent first, then split, then trim each piece's own
  ends, then join. Trimming a tip before a split once removed 26 mm of a blade. Another
  order gave an invalid solid. Check `report()` after every step: valid, number of solids,
  volume.
- **Use one tool surface for both sides of a split.** Build the split surface once and use
  it for both pieces. Then they share the face exactly.
- **Leave out small details you can't rebuild reliably** (small fillets, tiny chamfers).
  List them for the user rather than forcing them. A fillet that fails in OpenCascade often
  fails in the CAD program too.

## Step 4: Check with numbers

```
python deviation.py part.stl rebuild.step --n 3000
```

Report, per area if useful (`--box`):

- the mean, 95% and maximum deviation in mm
- where the worst points are, and why (e.g. "the mesh has a 1 mm fillet at the joint that the rebuild doesn't")
- the volume against the mesh

Don't call it done by eye.

## Step 5: Deliver

- A STEP with named bodies, in mm, plus the scripts and a short README in the work folder:
  what was measured, what was built, the accuracy, and what was left out.
- **Into Fusion:** run `scripts/fusion/import_step.py` (set `STEP_PATH`), by the user or
  through a Fusion MCP connection.
  - It imports through a temporary document. Importing a STEP straight into a part
    design can fail, because a part design holds only one component.
  - It adds the bodies to the open design in one Base Feature and hides the mesh.
  - Leave saving to the user.
- **Splitting inside Fusion:** Fusion's Split Body can fail with a curved face it has to
  extend. Do curved splits in OpenCascade and bring the pieces in.

## Why not just Convert Mesh?

- **Prismatic Convert Mesh** gives faceted faces: every triangle becomes a flat face.
- **Organic conversion** (smooth T-spline fit) needs a paid extension in Fusion. It
  still won't split the part where the user wants, or give exact planes and cylinders.
- **Mesh Repair / Face Groups** help you look at a mesh, not rebuild it.

Rebuilding takes longer, but gives smooth, editable geometry with the real design
intent: true planes, true cylinders, smooth freeform skins and exact split lines.

More detail, including the full blade worked example, is in `references/method.md`.
