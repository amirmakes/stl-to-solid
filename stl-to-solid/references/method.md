# Method notes and a worked example

## Worked example: a model turbofan blade, 3 parts

**Start.** A fan blade from a model jet engine, opened in Fusion 360 as an STL mesh
(29,626 triangles). The owner wanted 3 smooth solid bodies: the main blade, the
leading edge (split along a line that runs along each side from base to tip), and
the base (platform plus dovetail root). The reason was a paint mask for a two-colour
blade.

**What failed first:**
- Mesh Repair, Generate Face Groups, Mesh Reduce: these help you look at the mesh, but give no new geometry.
- Prismatic Convert Mesh plus a split: faceted faces.
- Organic Convert Mesh: needs Fusion's Product Design Extension, which wasn't available.

### 1. Measure

- **Orientation.** The span ran along X. The chord ran along Z: a flat trailing-edge cut sat
  at z = 0 and the round leading edge was on top. Thickness was along Y.
- **The split line** was a double wall inside the mesh. The mesh was really two closed shells
  sharing an edge. The wall turned out to be a surface z = h(x), flat across Y at every
  station. A smoothing spline fitted it within 0.006 mm.
- **The platform** had two curved faces. Each fitted x = polynomial(z) + b·y + c·y²
  within 0.06 mm. Both were parts of a surface of revolution around the rotor axis.
- **The root** was all planes and one prismatic profile:
  - stem walls and a top plane
  - rim planes through the rotor axis
  - the dovetail bulb, an outline extruded along Z
  - a 45° chamfer
- **The tip faces** were a cubic surface fit on the blade and a plane on the cap.

### 2. Sections and loft

- **Sections:** 103 cross-sections across the span, 171 points each, taken from the mesh.
- **Extensions:** where a section ran into the platform or past the tip, its surface was
  extended smoothly (thin-plate RBF fit of each side), so it could be trimmed cleanly later.
- **Loft:** through closed periodic splines, one per section. It sat 0.0025 mm from the mesh
  on average, and 95% of points were within 0.004 mm.

### 3. Assemble (order mattered)

1. Keep z ≥ 0 (the flat trailing-edge cut).
2. Cut the skin at the platform face.
3. Split at the line surface z = h(x), which gives the body and the leading-edge cap.
4. Trim the body with its tip surface, and the cap with its tip plane.
5. Build the base:
   - a slab between the 2 platform surfaces, plus the stem and dovetail
   - trimmed with the rim planes, the top and the chamfer
6. Split the blade from the base with the same platform surface used in step 2.

Trimming the tip before the split removed 26 mm of blade. Another order gave an
invalid shape.

### 4. Check

From 3,000 random mesh points:

| Area | Mean | 95% within | Max | Note |
|---|---|---|---|---|
| Airfoil | 0.003 mm | 0.012 mm | 0.17 mm | max at the tip corner |
| Base | | | 0.41 mm | all at the blade-to-platform joint, where the mesh has a ~1 mm fillet the rebuild leaves out |

Volume: 9,313 mm³ against the mesh's 9,337 mm³.

### 5. Into Fusion

- A direct STEP import into the part design failed. Going through a temporary document
  and a Base Feature worked.
- Fusion's Split Body couldn't extend the curved platform face. The split was done in
  OpenCascade instead.
- The blade-to-platform fillet failed in both OpenCascade and Fusion at every size from
  0.4 to 1.0 mm. It was left out and listed.

**Result:**

| Body | Faces | Volume |
|---|---|---|
| Blade | 6 | 6,576 mm³ |
| Base | 18 | 2,167 mm³ |
| Leading edge | 4 | 573 mm³ |

All three are watertight and valid.

## Fitting tips

- **Planes, cylinders, spheres:** `mesh_io.fit_plane / fit_cylinder / fit_sphere`. If the
  max residual is around the mesh's own noise (often 0.001–0.05 mm), treat the face as exact.
- **A curved face that is "almost flat in one direction":** fit `x = poly(z) + b*y + c*y^2`
  (or the same with the axes swapped) with `numpy.linalg.lstsq`. Try degrees 3 to 5 and
  keep the lowest one whose residual stops improving.
- **A split line or ridge:** collect the vertices on it (from a region, or from the walls
  between two shells), bin them along the main axis, and fit a smoothing spline
  (`scipy.interpolate.make_smoothing_spline`).
- **Extending a surface past the mesh:** fit each side of the section family with
  `scipy.interpolate.RBFInterpolator(kernel="thin_plate_spline", smoothing=1e-3)`, use raw
  mesh points where they exist and the fit outside, and blend at the boundary.
- **Revolved faces:** if a face's sections are circles around one axis, build it by
  revolving its profile. Otherwise, fit and check against the mesh.

## Common failures

| Symptom | Cause | Fix |
|---|---|---|
| Loft twists or folds | start points jump between sections | `--start` along a clear edge; check `sections_check.png` |
| Loft fails | a section is self-intersecting or has a stray loop | move `--from/--to` inward; `--loop` |
| Worst deviation along a sharp edge | periodic spline rounds corners | more `--points`, or trim the edge with a plane afterwards |
| Fuse gives 2 solids | the pieces only touch | extend one into the other (`--extend-*`), then fuse |
| Split leaves one piece | the tool face doesn't reach past the solid | widen the `u, v` ranges in `face_from_fn` |
| Boolean result invalid | operation order, or a near-tangent cut | change the order; move the tool surface slightly past the edge |
| Fillet fails | tiny or tapering edge | leave it out and list it |
| Fusion: STEP import fails in a part design | one component per part design | `fusion/import_step.py` (temporary document + Base Feature) |
| Fusion: Split Body fails with a curved face | it can't extend the face | split in OpenCascade, import the pieces |
