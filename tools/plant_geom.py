"""Geometry helpers of tools/make_process_plant_ifc.py: item specifications and the check shapes that go with them.

An item spec is a plain dict in the local frame of the product that owns it (origin, x axis, z axis of its placement):

    cyl   p, a, L, r [, ri]          circular (or hollow) extrusion from p along the unit axis a
    box   c, s [, ax]                box centred on c with sizes s along the axes ax (default the local axes)
    rev   prof, p, a, e [, ang]      closed 2D profile (u along e, v along a) revolved about the axis a through p
    bend  p, d1, d2, R, r            90 degree (or any angle) pipe bend from p, leaving along d1, turning towards d2
    prism pts, p, n, u, L            polygon (2D points along u and n x u) extruded by L along the unit normal n

Each spec carries a style ("st": a STYLE key or (name, rgb)) and an optional transparency ("tr").
The check shapes are the solids the self-checks of the generator test against: cylinders, boxes and unions of them. They are
slightly generous for curved parts (a dished head is checked as the cylinder that contains it).
"""
from __future__ import annotations

import math

import numpy as np


def unit(a):
    a = np.asarray(a, float)
    return a / np.linalg.norm(a)


def perp_axis(z):
    """A unit vector perpendicular to z: horizontal for a horizontal z, world X for a vertical z."""
    z = np.asarray(z, float)
    if abs(z[2]) > 0.9999:
        return np.array([1.0, 0.0, 0.0])
    return unit([-z[1], z[0], 0.0])


# ---------------------------------------------------------------- item specs

def cyl(p, a, L, r, st, ri=None, tr=0.0):
    return dict(k="cyl", p=tuple(p), a=tuple(unit(a)), L=float(L), r=float(r), ri=ri, st=st, tr=tr)


def box(c, s, st, ax=None, tr=0.0):
    return dict(k="box", c=tuple(c), s=tuple(float(v) for v in s), ax=None if ax is None else tuple(tuple(unit(v)) for v in ax),
                st=st, tr=tr)


def rev(prof, p, a, e, st, ang=2 * math.pi, tr=0.0):
    return dict(k="rev", prof=[(float(u), float(v)) for u, v in prof], p=tuple(p), a=tuple(unit(a)), e=tuple(unit(e)), ang=float(ang),
                st=st, tr=tr)


def bend(p, d1, d2, R, r, st, tr=0.0):
    d1, d2 = unit(d1), unit(d2)
    cosang = float(np.clip(d1 @ d2, -1.0, 1.0))
    return dict(k="bend", p=tuple(p), d1=tuple(d1), d2=tuple(d2), R=float(R), r=float(r), ang=math.acos(cosang), st=st, tr=tr)


def prism(pts, p, n, u, L, st, tr=0.0):
    return dict(k="prism", pts=[(float(a), float(b)) for a, b in pts], p=tuple(p), n=tuple(unit(n)), u=tuple(unit(u)), L=float(L),
                st=st, tr=tr)


def head_profile(R, depth, n=8, ratio=None, below=False):
    """Half-section of a dished end: from the rim (u = R, v = 0) over a quarter ellipse to the apex (u = 0, v = depth), closed
    along the axis. 2:1 elliptical when depth = R / 2, hemispherical when depth = R. below=True mirrors it to negative v."""
    pts = [(R, 0.0)]
    for i in range(1, n + 1):
        t = (math.pi / 2) * i / n
        pts.append((R * math.cos(t), depth * math.sin(t)))
    pts.append((0.0, 0.0))
    if below:
        pts = [(u, -v) for u, v in pts]
    return pts


# ---------------------------------------------------------------- check shapes

def shape_cyl(p0, a, length, r):
    return dict(t="cyl", p0=np.array(p0, float), a=np.array(a, float), L=float(length), r=float(r))


def shape_box(c, axes, half):
    return dict(t="box", c=np.array(c, float), ax=np.array(axes, float), h=np.array(half, float))


def shape_union(parts):
    parts = [p for p in parts if p is not None]
    flat = []
    for p in parts:
        flat.extend(p["parts"] if p["t"] == "union" else [p])
    return flat[0] if len(flat) == 1 else dict(t="union", parts=flat)


def local_shape(spec):
    """The check shape of a spec in the local frame (a cylinder, a box or a union)."""
    k = spec["k"]
    if k == "cyl":
        return shape_cyl(spec["p"], spec["a"], spec["L"], spec["r"])
    if k == "box":
        ax = np.eye(3) if spec["ax"] is None else np.array(spec["ax"], float)
        return shape_box(spec["c"], ax, np.array(spec["s"]) / 2)
    if k == "rev":
        a = np.array(spec["a"])
        vs = [v for _, v in spec["prof"]]
        us = [u for u, _ in spec["prof"]]
        lo, hi = min(vs), max(vs)
        return shape_cyl(np.array(spec["p"]) + a * lo, a, max(hi - lo, 1e-3), max(us))
    if k == "bend":
        d1, d2 = np.array(spec["d1"]), np.array(spec["d2"])
        R, r, ang = spec["R"], spec["r"], spec["ang"]
        n = unit(d2 - d1 * float(d1 @ d2))
        c = np.array(spec["p"]) + n * R

        def pt(t):
            return c + (-n * math.cos(t) + d1 * math.sin(t)) * R

        parts = []
        m = 4
        for i in range(m):
            a0, a1 = pt(ang * i / m), pt(ang * (i + 1) / m)
            ch = a1 - a0
            parts.append(shape_cyl(a0, ch / np.linalg.norm(ch), float(np.linalg.norm(ch)), r))
        return shape_union(parts)
    if k == "prism":
        n = np.array(spec["n"])
        u = np.array(spec["u"])
        v = np.cross(n, u)
        pts = np.array(spec["pts"], float)
        lo, hi = pts.min(0), pts.max(0)
        c2 = (lo + hi) / 2
        c = np.array(spec["p"]) + u * c2[0] + v * c2[1] + n * spec["L"] / 2
        return shape_box(c, [u, v, n], [(hi[0] - lo[0]) / 2, (hi[1] - lo[1]) / 2, spec["L"] / 2])
    raise ValueError(k)


def xform_shape(s, O, R):
    """Local shape -> global: R has the local axes as its columns, O is the local origin in the global frame."""
    O = np.asarray(O, float)
    R = np.asarray(R, float)
    if s["t"] == "union":
        return dict(t="union", parts=[xform_shape(q, O, R) for q in s["parts"]])
    if s["t"] == "cyl":
        return dict(t="cyl", p0=O + R @ s["p0"], a=R @ s["a"], L=s["L"], r=s["r"])
    return dict(t="box", c=O + R @ s["c"], ax=(R @ s["ax"].T).T, h=s["h"])


def ring_sector_boxes(cx, cy, z0, r_in, r_out, a0, a1, thick, st_unused=None, seg_deg=15.0):
    """Check shapes (local) for an annular sector platform plate: one box per `seg_deg` of arc."""
    n = max(1, int(math.ceil(abs(a1 - a0) / seg_deg)))
    out = []
    for i in range(n):
        t0 = math.radians(a0 + (a1 - a0) * i / n)
        t1 = math.radians(a0 + (a1 - a0) * (i + 1) / n)
        tm = (t0 + t1) / 2
        rm = (r_in + r_out) / 2
        chord = 2 * r_out * math.sin((t1 - t0) / 2)
        ax = [(-math.sin(tm), math.cos(tm), 0.0), (math.cos(tm), math.sin(tm), 0.0), (0.0, 0.0, 1.0)]
        out.append(shape_box((cx + rm * math.cos(tm), cy + rm * math.sin(tm), z0 + thick / 2), ax,
                             (chord / 2, (r_out - r_in) / 2, thick / 2)))
    return out
