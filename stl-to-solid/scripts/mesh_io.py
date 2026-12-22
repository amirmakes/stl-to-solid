"""Mesh loading, cleanup, slicing and simple surface fits (numpy only).

Used by measure.py, sections.py and deviation.py. Units: millimetres.
"""
import json
import struct
from collections import defaultdict

import numpy as np


# ---------------------------------------------------------------- loading
def load_mesh(path, json_scale=10.0):
    """Return (P, T): welded vertices (N x 3, mm) and triangles (M x 3 int).

    Reads .stl (binary or ASCII), .obj, or a .json written by
    fusion/export_mesh.py. Fusion's API works in centimetres, so JSON
    coordinates are multiplied by json_scale (10 -> mm) unless the file
    says "units": "mm".
    """
    p = str(path).lower()
    if p.endswith(".stl"):
        P, T = _read_stl(path)
    elif p.endswith(".obj"):
        P, T = _read_obj(path)
    elif p.endswith(".json"):
        d = json.load(open(path))
        co = d.get("P", d.get("co"))
        ix = d.get("I", d.get("idx"))
        P = np.array(co, float).reshape(-1, 3)
        T = np.array(ix, int).reshape(-1, 3)
        if d.get("units", "cm") != "mm":
            P = P * json_scale
    else:
        raise ValueError("Unsupported mesh file: " + str(path))
    return weld(P, T)


def _read_stl(path):
    data = open(path, "rb").read()
    if len(data) >= 84:
        n = struct.unpack("<I", data[80:84])[0]
        if 84 + 50 * n == len(data):  # binary
            rec = np.frombuffer(data[84:], dtype=np.dtype([
                ("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]), count=n)
            V = rec["v"].reshape(-1, 3).astype(float)
            return V, np.arange(len(V)).reshape(-1, 3)
    V = []
    for line in data.decode("utf8", "ignore").splitlines():
        s = line.strip().split()
        if s and s[0] == "vertex":
            V.append([float(s[1]), float(s[2]), float(s[3])])
    V = np.array(V, float)
    return V, np.arange(len(V)).reshape(-1, 3)


def _read_obj(path):
    V, F = [], []
    for line in open(path, encoding="utf8", errors="ignore"):
        s = line.split()
        if not s:
            continue
        if s[0] == "v":
            V.append([float(x) for x in s[1:4]])
        elif s[0] == "f":
            ids = [int(t.split("/")[0]) for t in s[1:]]
            ids = [i - 1 if i > 0 else len(V) + i for i in ids]
            for k in range(1, len(ids) - 1):  # fan-triangulate polygons
                F.append([ids[0], ids[k], ids[k + 1]])
    return np.array(V, float), np.array(F, int)


def weld(P, T, decimals=4):
    """Merge duplicate vertices (STL stores every triangle separately)."""
    key = np.round(P, decimals)
    u, inv = np.unique(key, axis=0, return_inverse=True)
    T = inv.ravel()[T]
    T = T[(T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 0] != T[:, 2])]
    return u, T


# ---------------------------------------------------------------- basics
def tri_normals(P, T):
    tri = P[T]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    a = np.linalg.norm(n, axis=1)
    return n / (a[:, None] + 1e-15), a / 2


def volume(P, T):
    tri = P[T]
    return float(np.einsum("ij,ij->i", tri[:, 0], np.cross(tri[:, 1], tri[:, 2])).sum() / 6)


def edge_check(T):
    """Count edges used once (holes) and more than twice (non-manifold)."""
    e = np.sort(np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), axis=1)
    _, c = np.unique(e, axis=0, return_counts=True)
    return int((c == 1).sum()), int((c > 2).sum())


def principal_axes(P, T):
    """Area-weighted PCA of triangle centroids: (centre, axes rows, extents)."""
    n, a = tri_normals(P, T)
    c = P[T].mean(1)
    w = a / a.sum()
    mu = (c * w[:, None]).sum(0)
    C = ((c - mu) * w[:, None]).T @ (c - mu)
    ev, vec = np.linalg.eigh(C)
    axes = vec[:, ::-1].T  # longest first
    proj = (P - mu) @ axes.T
    return mu, axes, proj.max(0) - proj.min(0)


# ---------------------------------------------------------------- slicing
def slice_loops(P, T, origin, normal):
    """Cut the mesh with a plane. Returns a list of closed polylines (K x 3),
    each with the triangle index of every segment: [(points, tri_ids), ...]."""
    nrm = np.asarray(normal, float)
    nrm = nrm / np.linalg.norm(nrm)
    s = (P - np.asarray(origin, float)) @ nrm
    s = np.where(np.abs(s) < 1e-9, 1e-9, s)
    st = s[T]
    hit = np.nonzero((st.min(1) < 0) & (st.max(1) > 0))[0]
    segs = []
    for t in hit:
        ids = T[t]
        pts, keys = [], []
        for i, j in ((0, 1), (1, 2), (2, 0)):
            a, b = ids[i], ids[j]
            if (s[a] > 0) != (s[b] > 0):
                w = s[a] / (s[a] - s[b])
                pts.append(P[a] + w * (P[b] - P[a]))
                keys.append((min(a, b), max(a, b)))
        if len(pts) == 2:
            segs.append((keys[0], keys[1], pts[0], pts[1], t))
    adj = defaultdict(list)
    pos = {}
    for k, (ka, kb, pa, pb, _) in enumerate(segs):
        adj[ka].append(k)
        adj[kb].append(k)
        pos[ka], pos[kb] = pa, pb
    used, loops = set(), []
    for k0 in range(len(segs)):
        if k0 in used:
            continue
        ka, kb = segs[k0][0], segs[k0][1]
        chain, tris, cur = [ka, kb], [segs[k0][4]], kb
        used.add(k0)
        while True:
            nxt = [k for k in adj[cur] if k not in used]
            if not nxt:
                break
            k = nxt[0]
            used.add(k)
            a, b = segs[k][0], segs[k][1]
            cur = b if a == cur else a
            chain.append(cur)
            tris.append(segs[k][4])
            if cur == chain[0]:
                break
        closed = chain[-1] == chain[0]
        pts = np.array([pos[c] for c in chain])
        if closed:
            pts = pts[:-1]
        loops.append((pts, np.array(tris), closed))
    return loops


def plane_basis(normal):
    n = np.asarray(normal, float)
    n = n / np.linalg.norm(n)
    a = np.array([1.0, 0, 0]) if abs(n[0]) < 0.9 else np.array([0, 1.0, 0])
    u = np.cross(n, a)
    u /= np.linalg.norm(u)
    return u, np.cross(n, u)


def loop_area(pts, normal):
    u, v = plane_basis(normal)
    x, y = pts @ u, pts @ v
    return 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


# ---------------------------------------------------------------- regions
def regions(P, T, angle_deg=20.0):
    """Group triangles into smooth regions: neighbours join when the angle
    between their normals is below angle_deg. Returns a label per triangle."""
    n, _ = tri_normals(P, T)
    e = np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    owner = np.tile(np.arange(len(T)), 3)
    e = np.sort(e, axis=1)
    order = np.lexsort((e[:, 1], e[:, 0]))
    e, owner = e[order], owner[order]
    same = np.all(e[1:] == e[:-1], axis=1)
    a, b = owner[:-1][same], owner[1:][same]
    ok = (n[a] * n[b]).sum(1) > np.cos(np.radians(angle_deg))
    parent = np.arange(len(T))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, j in zip(a[ok], b[ok]):
        ri, rj = find(i), find(j)
        if ri != rj:
            parent[ri] = rj
    roots = np.array([find(i) for i in range(len(T))])
    _, lab = np.unique(roots, return_inverse=True)
    return lab


def fit_plane(pts):
    c = pts.mean(0)
    _, _, vt = np.linalg.svd(pts - c)
    n = vt[-1]
    r = (pts - c) @ n
    return dict(type="plane", point=c, normal=n, rms=float(r.std()), max=float(np.abs(r).max()))


def fit_cylinder(pts, normals):
    """Axis = direction most perpendicular to all normals; then a 2D circle fit."""
    _, vec = np.linalg.eigh(normals.T @ normals)
    ax = vec[:, 0]
    u, v = plane_basis(ax)
    x, y = pts @ u, pts @ v
    M = np.column_stack([x, y, np.ones_like(x)])
    s, *_ = np.linalg.lstsq(M, x ** 2 + y ** 2, rcond=None)
    xc, yc = s[0] / 2, s[1] / 2
    R = float(np.sqrt(s[2] + xc ** 2 + yc ** 2))
    r = np.hypot(x - xc, y - yc) - R
    centre = xc * u + yc * v + ax * float((pts @ ax).mean())
    return dict(type="cylinder", axis=ax, point=centre, radius=R,
                rms=float(r.std()), max=float(np.abs(r).max()))


def fit_sphere(pts):
    M = np.column_stack([2 * pts, np.ones(len(pts))])
    s, *_ = np.linalg.lstsq(M, (pts ** 2).sum(1), rcond=None)
    c = s[:3]
    R = float(np.sqrt(s[3] + c @ c))
    r = np.linalg.norm(pts - c, axis=1) - R
    return dict(type="sphere", centre=c, radius=R, rms=float(r.std()), max=float(np.abs(r).max()))
