"""Fusion script: save a mesh body's triangles to JSON for the rebuild scripts.

Run it in Fusion (Utilities > Scripts and Add-Ins > + > pick this file > Run),
or paste the body of run() into a Fusion MCP script call.
Coordinates are written in centimetres (Fusion's internal unit); the Python
scripts convert them to mm. You can also skip this and use the original STL.
"""
import json
import os

import adsk.core
import adsk.fusion

MESH_NAME = None  # e.g. "Body1"; None = first mesh body in the design
OUT = os.path.join(os.path.expanduser("~"), "Desktop", "mesh_export.json")


def run(_context: str):
    app = adsk.core.Application.get()
    ui = app.userInterface
    des = adsk.fusion.Design.cast(app.activeProduct)
    meshes = [m for c in [des.rootComponent] + [o.component for o in des.rootComponent.allOccurrences]
              for m in c.meshBodies]
    if not meshes:
        ui.messageBox("No mesh body in this design.")
        return
    m = meshes[0] if MESH_NAME is None else [x for x in meshes if x.name == MESH_NAME][0]
    pm = m.mesh  # the original mesh, not the display mesh
    co = list(pm.nodeCoordinatesAsDouble)
    tri = list(pm.triangleNodeIndices)
    q = list(pm.quadNodeIndices)
    for i in range(0, len(q), 4):  # split quads into triangles
        a, b, c, d = q[i:i + 4]
        tri += [a, b, c, a, c, d]
    json.dump({"P": co, "I": tri, "units": "cm", "name": m.name}, open(OUT, "w"))
    ui.messageBox(f"{m.name}: {len(co)//3} nodes, {len(tri)//3} triangles\nSaved {OUT}")
