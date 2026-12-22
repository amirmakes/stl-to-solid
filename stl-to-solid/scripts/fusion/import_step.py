"""Fusion script: bring the rebuilt STEP back into the open design as solid bodies.

Importing a STEP straight into a part design can fail (a part design holds
one component). This opens the STEP in a temporary document, copies its
bodies, closes that document without saving, and adds the copies to the
open design inside one Base Feature. The mesh body is hidden, not deleted.
Nothing is saved.
"""
import adsk.core
import adsk.fusion

STEP_PATH = r"C:\path\to\rebuild.step"  # change this
FEATURE_NAME = "Rebuilt from mesh"
HIDE_MESHES = True


def run(_context: str):
    app = adsk.core.Application.get()
    ui = app.userInterface
    orig = app.activeDocument
    im = app.importManager
    tmp = im.importToNewDocument(im.createSTEPImportOptions(STEP_PATH))
    d2 = adsk.fusion.Design.cast(tmp.products.itemByProductType("DesignProductType"))
    tb = adsk.fusion.TemporaryBRepManager.get()
    src = list(d2.rootComponent.bRepBodies) + [b for o in d2.rootComponent.allOccurrences for b in o.bRepBodies]
    names = [b.name for b in src]
    bodies = [tb.copy(b) for b in src]
    tmp.close(False)
    orig.activate()

    des = adsk.fusion.Design.cast(app.activeProduct)
    root = des.rootComponent
    before = set(b.entityToken for b in root.bRepBodies)
    if des.designType == adsk.fusion.DesignTypes.ParametricDesignType:
        bf = root.features.baseFeatures.add()
        bf.startEdit()
        for b in bodies:
            root.bRepBodies.add(b, bf)
        bf.finishEdit()
        bf.name = FEATURE_NAME
    else:
        for b in bodies:
            root.bRepBodies.add(b)
    new = [b for b in root.bRepBodies if b.entityToken not in before]
    for b, n in zip(new, names):
        b.name = n
    if HIDE_MESHES:
        for m in root.meshBodies:
            m.isLightBulbOn = False
    app.activeViewport.fit()
    ui.messageBox("\n".join(f"{b.name}: {b.faces.count} faces, {b.volume*1000:.1f} mm3, solid {b.isSolid}"
                            for b in new))
