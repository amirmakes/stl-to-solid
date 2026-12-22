"""Make a test STL to try the workflow on: a twisted, tapered wing on a
rectangular root block. It is synthetic, so you can share and rebuild it freely.

    python make_test_part.py   -> test_part.stl (mm)
"""
import struct

import numpy as np


def naca(t, n=120, chord=1.0):
    """Closed NACA 00tt outline, rounded nose at x=0, sharp-ish tail at x=chord."""
    b = np.linspace(0, np.pi, n // 2 + 1)
    x = (1 - np.cos(b)) / 2
    y = 5 * t * (0.2969 * np.sqrt(x) - 0.126 * x - 0.3516 * x**2 + 0.2843 * x**3 - 0.1036 * x**4)
    up = np.c_[x, y][::-1]
    lo = np.c_[x, -y][1:-1]
    return np.vstack([up, lo]) * chord


def tube(rings):
    """Triangles joining consecutive closed rings (same point count), plus end caps."""
    R = len(rings)
    n = len(rings[0])
    V = np.vstack(rings)
    F = []
    for r in range(R - 1):
        for i in range(n):
            a, b = r * n + i, r * n + (i + 1) % n
            c, d = a + n, b + n
            F += [[a, b, d], [a, d, c]]
    for r, flip in ((0, True), (R - 1, False)):
        c = len(V)
        V = np.vstack([V, rings[r].mean(0)])
        for i in range(n):
            a, b = r * n + i, r * n + (i + 1) % n
            F.append([c, b, a] if flip else [c, a, b])
    return V, np.array(F)


def box(x0, x1, y0, y1, z0, z1):
    V = np.array([[x, y, z] for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)], float)
    F = [[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1],
         [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]]
    return V, np.array(F)


def write_stl(path, parts):
    tris = np.vstack([V[F] for V, F in parts])
    with open(path, "wb") as f:
        f.write(b"test part".ljust(80, b" "))
        f.write(struct.pack("<I", len(tris)))
        for t in tris:
            n = np.cross(t[1] - t[0], t[2] - t[0])
            n = n / (np.linalg.norm(n) + 1e-15)
            f.write(struct.pack("<12fH", *n, *t.ravel(), 0))


if __name__ == "__main__":
    rings = []
    for x in np.linspace(0, 100, 81):  # span along +x, root at x=0
        s = x / 100
        chord = 40 - 15 * s
        twist = np.radians(25 * s)
        pts = naca(0.12, 120, chord) - [chord * 0.3, 0]
        c, sn = np.cos(twist), np.sin(twist)
        y = pts[:, 0] * c - pts[:, 1] * sn
        z = pts[:, 0] * sn + pts[:, 1] * c + 20
        rings.append(np.c_[np.full(len(y), x), y, z])
    wing = tube(rings)
    root = box(-15, 0.5, -20, 30, 5, 35)  # overlaps the wing by 0.5 mm, like a printed part
    write_stl("test_part.stl", [wing, root])
    print("saved test_part.stl:", len(wing[1]) + len(root[1]), "triangles")
