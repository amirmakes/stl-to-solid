"""OpenCascade helpers (cadquery-ocp) for rebuilding parts from measured data.

Everything is in millimetres. Typical use in a build script:

    from occ_util import *
    skin = load_shape("loft.brep")
    skin = common(skin, box(0, 100, -50, 50, 0, 60))          # trim to a box
    skin = cut(skin, halfspace((0, 0, 0), (0, 0, -1), keep=(0, 0, 5)))  # keep z >= 0
    top, bottom = split_by(skin, [face_from_fn(f, u, v)])     # split on a fitted surface
    write_step([("Body", top), ("Cap", bottom)], "rebuild.step")
"""
import numpy as np
from OCP.BRep import BRep_Builder, BRep_Tool
from OCP.BRepAlgoAPI import BRepAlgoAPI_Common, BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse, BRepAlgoAPI_Splitter
from OCP.BRepBuilderAPI import (BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeFace,
                                BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeWire)
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.BRepGProp import BRepGProp
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeHalfSpace, BRepPrimAPI_MakePrism
from OCP.BRepTools import BRepTools
from OCP.GeomAbs import GeomAbs_C2
from OCP.GeomAPI import GeomAPI_Interpolate, GeomAPI_PointsToBSpline, GeomAPI_PointsToBSplineSurface
from OCP.GProp import GProp_GProps
from OCP.gp import gp_Dir, gp_Pln, gp_Pnt, gp_Vec
from OCP.OCP.collections import (Array1_gp_Pnt, Array2_gp_Pnt, HArray1_double, HArray1_gp_Pnt,
                                 List_TopoDS_Shape)
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Reader
from OCP.TopAbs import TopAbs_FACE, TopAbs_IN, TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS, TopoDS_Shape


# TopoDS casts are named Solid/Face in some OCP builds and Solid_s/Face_s in others
_as_solid = getattr(TopoDS, "Solid_s", None) or TopoDS.Solid
_as_face = getattr(TopoDS, "Face_s", None) or TopoDS.Face


def P(p):
    return gp_Pnt(float(p[0]), float(p[1]), float(p[2]))


# ---------------------------------------------------------------- files
def load_shape(path):
    if str(path).lower().endswith((".step", ".stp")):
        r = STEPControl_Reader()
        r.ReadFile(str(path))
        r.TransferRoots()
        return r.OneShape()
    sh = TopoDS_Shape()
    BRepTools.Read_s(sh, str(path), BRep_Builder())
    return sh


def save_brep(shape, path):
    BRepTools.Write_s(shape, str(path))


def write_step(named_shapes, path):
    """Write [(name, shape), ...] to one STEP file in mm, keeping the names."""
    from OCP.Interface import Interface_Static
    from OCP.STEPCAFControl import STEPCAFControl_Writer
    from OCP.TCollection import TCollection_ExtendedString
    from OCP.TDataStd import TDataStd_Name
    from OCP.TDocStd import TDocStd_Document
    from OCP.XCAFDoc import XCAFDoc_DocumentTool
    doc = TDocStd_Document(TCollection_ExtendedString("XmlOcaf"))
    st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    for name, sh in named_shapes:
        TDataStd_Name.Set_s(st.AddShape(sh, False), TCollection_ExtendedString(name))
    Interface_Static.SetCVal_s("write.step.unit", "MM")
    w = STEPCAFControl_Writer()
    w.SetNameMode(True)
    w.Transfer(doc, STEPControl_AsIs)
    return w.Write(str(path))


# ---------------------------------------------------------------- checks
def volume(s):
    g = GProp_GProps()
    BRepGProp.VolumeProperties_s(s, g)
    return g.Mass()


def valid(s):
    return BRepCheck_Analyzer(s).IsValid()


def solids(s):
    out, ex = [], TopExp_Explorer(s, TopAbs_SOLID)
    while ex.More():
        out.append(_as_solid(ex.Current()))
        ex.Next()
    return out


def faces(s):
    out, ex = [], TopExp_Explorer(s, TopAbs_FACE)
    while ex.More():
        out.append(_as_face(ex.Current()))
        ex.Next()
    return out


def largest(s):
    """Largest solid in a result. Boolean results often carry slivers."""
    ss = sorted(solids(s), key=volume, reverse=True)
    if not ss:
        raise RuntimeError("no solid in result")
    if len(ss) > 1 and volume(ss[1]) > 0.01 * volume(ss[0]):
        print(f"  WARNING: {len(ss)} solids, keeping the largest; the next is {volume(ss[1]):.2f} mm3."
              " Parts that should join probably don't overlap.")
    return ss[0]


def inside(solid, p):
    return BRepClass3d_SolidClassifier(solid, P(p), 1e-6).State() == TopAbs_IN


def report(name, s):
    print(f"{name:16s} valid {valid(s)}  solids {len(solids(s))}  faces {len(faces(s))}  vol {volume(s):.3f} mm3")


# ---------------------------------------------------------------- curves and surfaces
def periodic_curve(points, params=None):
    """Closed, smooth (periodic) B-spline through the points (do not repeat the first point)."""
    n = len(points)
    hp = HArray1_gp_Pnt(1, n)
    for i, p in enumerate(points):
        hp.SetValue(i + 1, P(p))
    if params is None:
        it = GeomAPI_Interpolate(hp, True, 1e-7)
    else:
        hr = HArray1_double(1, n + 1)
        for i, t in enumerate(params):
            hr.SetValue(i + 1, float(t))
        hr.SetValue(n + 1, 1.0)
        it = GeomAPI_Interpolate(hp, hr, True, 1e-7)
    it.Perform()
    return it.Curve()


def bspline(points, tol=1e-3):
    arr = Array1_gp_Pnt(1, len(points))
    for i, p in enumerate(points):
        arr.SetValue(i + 1, P(p))
    return GeomAPI_PointsToBSpline(arr, 3, 3, GeomAbs_C2, tol).Curve()


def wire_of(curve):
    return BRepBuilderAPI_MakeWire(BRepBuilderAPI_MakeEdge(curve).Edge()).Wire()


def surface_from_grid(G, tol=5e-4):
    """B-spline surface through a (nu x nv x 3) grid of points."""
    nu, nv = G.shape[:2]
    arr = Array2_gp_Pnt(1, nu, 1, nv)
    for i in range(nu):
        for j in range(nv):
            arr.SetValue(i + 1, j + 1, P(G[i, j]))
    return GeomAPI_PointsToBSplineSurface(arr, 3, 3, GeomAbs_C2, tol).Surface()


def face_from_fn(fn, u, v, tol=5e-4):
    """Face from a function fn(U, V) -> (nu, nv, 3) over 1D ranges u, v.
    Make the ranges bigger than the part: model past the edge, then trim."""
    U, V = np.meshgrid(u, v, indexing="ij")
    return BRepBuilderAPI_MakeFace(surface_from_grid(fn(U, V), tol), 1e-6).Face()


def polygon_face(points):
    pg = BRepBuilderAPI_MakePolygon()
    for p in points:
        pg.Add(P(p))
    pg.Close()
    return BRepBuilderAPI_MakeFace(pg.Wire()).Face()


# ---------------------------------------------------------------- solids and booleans
def box(x0, x1, y0, y1, z0, z1):
    return BRepPrimAPI_MakeBox(gp_Pnt(x0, y0, z0), gp_Pnt(x1, y1, z1)).Shape()


def extrude(face, vec):
    return BRepPrimAPI_MakePrism(face, gp_Vec(*map(float, vec))).Shape()


def halfspace(point, normal, keep):
    """Infinite solid on the side of the plane that contains `keep`.
    Use it with cut() to remove everything on that side."""
    f = BRepBuilderAPI_MakeFace(gp_Pln(P(point), gp_Dir(*map(float, normal)))).Face()
    return BRepPrimAPI_MakeHalfSpace(f, P(keep)).Solid()


def cut(a, b):
    r = BRepAlgoAPI_Cut(a, b)
    r.Build()
    return r.Shape()


def common(a, b):
    r = BRepAlgoAPI_Common(a, b)
    r.Build()
    return r.Shape()


def fuse(a, b):
    r = BRepAlgoAPI_Fuse(a, b)
    r.Build()
    return r.Shape()


def split_by(shape, tool_faces):
    """Split a solid with one or more faces (planes or fitted surfaces).
    The faces must reach past the solid everywhere, or the split is partial."""
    sp = BRepAlgoAPI_Splitter()
    a = List_TopoDS_Shape()
    a.Append(shape)
    sp.SetArguments(a)
    t = List_TopoDS_Shape()
    for f in tool_faces:
        t.Append(f)
    sp.SetTools(t)
    sp.Build()
    return solids(sp.Shape())


def pick(pieces, point):
    """The piece that contains a point you know is inside the part you want."""
    for s in pieces:
        if inside(s, point):
            return s
    raise RuntimeError(f"no piece contains {point}")
