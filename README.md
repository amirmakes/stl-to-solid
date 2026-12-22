# STL to Solid — a Claude skill

Turn an STL mesh into clean, editable solid bodies with smooth faces, without
using a mesh-conversion feature. Claude measures the mesh, then rebuilds the part
the way a designer would model it: cross-sections lofted into smooth skins, true
planes and cylinders, and fitted surfaces. Then it trims and splits the pieces into
the bodies you want, and checks the result against the mesh in millimetres.

This came out of rebuilding a model turbofan blade (about 30,000 triangles) as
3 smooth parts for painting. The rebuild matched the mesh to 0.003 mm on average.

## What's inside

```
stl-to-solid/
  SKILL.md                  the instructions Claude follows
  references/method.md      the blade worked example, fitting tips, common failures
  scripts/
    measure.py              step 1: measure the mesh
    sections.py             step 2: matching cross-sections
    loft.py                 step 2: smooth loft through them
    occ_util.py             step 3: library for trimming, splitting, joining, STEP export
    deviation.py            step 4: accuracy check against the mesh
    mesh_io.py              STL/OBJ/JSON loading, slicing, region and surface fits
    fusion/export_mesh.py   Fusion 360 script: mesh body -> JSON
    fusion/import_step.py   Fusion 360 script: STEP -> bodies in the open design
  examples/
    make_test_part.py       a synthetic twisted wing on a block
    build_test_part.py      the full rebuild of that test part
```

## Install

1. **Copy the skill.** Put the `stl-to-solid` folder in your Claude skills folder:
   - Claude Code: `~/.claude/skills/stl-to-solid/`
   - Claude apps: zip the folder and upload it under Settings → Capabilities → Skills.
2. **Python environment.** The scripts need Python 3.10+ with
   [OpenCascade](https://github.com/CadQuery/OCP) (open source):

   ```
   python -m venv occ-venv
   occ-venv/Scripts/pip install -r stl-to-solid/requirements.txt    # Windows
   occ-venv/bin/pip install -r stl-to-solid/requirements.txt        # macOS/Linux
   ```

3. **Fusion 360 (optional).** Without it, you get a STEP file you can open in any CAD
   program. With a Fusion MCP connection, Claude can run the two Fusion scripts itself;
   otherwise, run them from Utilities → Scripts and Add-Ins.

## Use

Ask Claude something like:

> Rebuild `part.stl` as solid bodies with smooth faces. Split it into the main body
> and the cap along the ridge line. Tell me the deviation in mm.

Claude will:

1. Measure the mesh and tell you what it found.
2. Ask about anything unclear.
3. Build the skin, the simple faces and the split.
4. Report the accuracy and anything it left out, such as small fillets.
5. Give you a STEP with named bodies.

## Try it on the test part

```
cd stl-to-solid/examples
python make_test_part.py
python ../scripts/measure.py test_part.stl
python ../scripts/sections.py test_part.stl --axis x --from 0.6 --to 99.9 --n 40 --points 300 --start=-y --extend-start 2
python ../scripts/loft.py sections.npy
python build_test_part.py
python ../scripts/deviation.py test_part.stl test_part_rebuild.step
```

Expected result: one valid solid, mean deviation about 0.006–0.008 mm.

The "worst points" at x = 0 (0.5 mm, sometimes about 2 mm) are a quirk of the test
file. Its wing and block are two overlapping shells, and the wing's hidden end face
sits inside the block, so those points aren't on the real surface. Real outer-surface
points are within about 0.1 mm.

## Good to know

- **It's a method, not a one-click converter.** Every part is different. Claude writes a
  short build script for each one, using the measurements.
- **Small fillets and chamfers are often left out**, and Claude lists them.
- **Licences:** a rebuilt solid is a derivative of the original model. Check the model's
  licence before you share or sell the result.

## License

MIT. See `LICENSE`.
