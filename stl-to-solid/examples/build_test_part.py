"""Step 4 example: assemble the test part from the loft plus measured simple faces.

Run in the folder with test_part.stl after:
    python make_test_part.py
    python ../scripts/measure.py test_part.stl
    python ../scripts/sections.py test_part.stl --axis x --from 0.6 --to 99.9 --n 40 --points 300 --start=-y --extend-start 2
    python ../scripts/loft.py sections.npy
    python build_test_part.py
    python ../scripts/deviation.py test_part.stl test_part_rebuild.step

The root block's six faces were reported by measure.py as planes; here they
are typed in from those numbers. The wing can't be sliced inside the block
(the cut would hit the block), so sections start at x=0.6 and --extend-start
carries the wing 2 mm further, into the block. The two overlap and fuse into
one solid: model past the joint, then join or trim.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
from occ_util import box, fuse, largest, load_shape, report, write_step  # noqa: E402

wing = load_shape("loft.brep")
# measure.py found planes at x -15 and 0.5, y -20/30, z 5/35.
root = box(-15, 0.5, -20, 30, 5, 35)
part = largest(fuse(root, wing))
report("wing", wing)
report("root", root)
report("part", part)
write_step([("Wing", wing), ("Root", root)], "test_part_2bodies.step")
write_step([("Test part", part)], "test_part_rebuild.step")
print("saved test_part_rebuild.step and test_part_2bodies.step")
