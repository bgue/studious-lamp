#!/usr/bin/env python3
"""IFC -> glb + model.json converter for the X-ray viewer (xray-model/1).

Usage:  python3 tools/ifc2glb.py a.ifc [b.ifc ...] -o web/public/models/name

Requires ifcopenshell (tested 0.9.0) and numpy. Works for IFC2x3 and IFC4.
"""
from __future__ import annotations

import argparse
import collections
import math
import multiprocessing
import os
import re
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import glb_common  # noqa: E402

import ifcopenshell  # noqa: E402
import ifcopenshell.geom  # noqa: E402
import ifcopenshell.util.element as ue  # noqa: E402
import ifcopenshell.util.unit as uu  # noqa: E402

SKIP_CLASSES = ("IfcOpeningElement", "IfcSpace", "IfcSite", "IfcBuilding", "IfcBuildingStorey",
                "IfcAnnotation", "IfcSpatialZone", "IfcExternalSpatialElement", "IfcGrid",
                "IfcVirtualElement")

CONCRETE = [0.62, 0.62, 0.62, 1.0]
CLASS_COLORS = {
    "IfcWall": CONCRETE, "IfcWallStandardCase": CONCRETE, "IfcSlab": CONCRETE, "IfcBeam": CONCRETE,
    "IfcColumn": CONCRETE, "IfcFooting": CONCRETE,
    "IfcDuctSegment": [0.3, 0.6, 0.9, 1.0], "IfcDuctFitting": [0.3, 0.6, 0.9, 1.0],
    "IfcPipeSegment": [0.2, 0.7, 0.4, 1.0], "IfcPipeFitting": [0.2, 0.7, 0.4, 1.0],
    "IfcCableCarrierSegment": [0.9, 0.6, 0.2, 1.0], "IfcCableCarrierFitting": [0.9, 0.6, 0.2, 1.0],
}
DEFAULT_COLOR = [0.7, 0.7, 0.7, 1.0]


def safe_is_a(ent, cls: str) -> bool:
    try:
        return bool(ent.is_a(cls))
    except Exception:
        return False


def attr(ent, name, default=None):
    try:
        return getattr(ent, name)
    except Exception:
        return default


# ---------------------------------------------------------------- geometry

def smooth_mesh(v: np.ndarray, f: np.ndarray, crease_deg: float = 30.0):
    """Vertex normals averaged only over faces within crease_deg; vertices split where they differ.

    Returns (verts, faces, normals). Degenerate triangles are dropped.
    """
    v = np.asarray(v, np.float64)
    f = np.asarray(f, np.int64)
    c = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    a2 = np.linalg.norm(c, axis=1)
    keep = a2 > 1e-14
    f, c, a2 = f[keep], c[keep], a2[keep]
    if len(f) == 0:
        return v[:0], f.astype(np.uint32), v[:0]
    un = c / a2[:, None]
    nf = len(f)
    cv = f.reshape(-1)
    cf = np.repeat(np.arange(nf), 3)
    order = np.argsort(cv, kind="stable")
    sv, sf = cv[order], cf[order]
    _, start, counts = np.unique(sv, return_index=True, return_counts=True)
    gs = np.repeat(start, counts)
    gc = np.repeat(counts, counts)
    tot = int(gc.sum())
    left = np.repeat(np.arange(len(sv)), gc)
    within = np.arange(tot) - np.repeat(np.cumsum(gc) - gc, gc)
    right = gs[left] + within
    fl, fr = sf[left], sf[right]
    ok = (un[fl] * un[fr]).sum(1) >= np.cos(np.radians(crease_deg))
    acc = np.zeros((len(sv), 3))
    for k in range(3):
        acc[:, k] = np.bincount(left[ok], weights=c[fr[ok], k], minlength=len(sv))
    ln = np.linalg.norm(acc, axis=1)
    ln[ln == 0] = 1.0
    acc /= ln[:, None]
    corner_n = np.empty_like(acc)
    corner_n[order] = acc
    key = np.concatenate([cv[:, None].astype(np.float64), np.round(corner_n, 4)], axis=1)
    uk, inv = np.unique(key, axis=0, return_inverse=True)
    nv = v[uk[:, 0].astype(np.int64)]
    nn = uk[:, 1:4]
    nl = np.linalg.norm(nn, axis=1)
    nl[nl == 0] = 1.0
    return nv, inv.reshape(-1, 3).astype(np.uint32), nn / nl[:, None]


def style_color(geo, product_class: str):
    """RGBA from the shape's dominant (by face count) surface style; class default as fallback."""
    default = list(CLASS_COLORS.get(product_class, DEFAULT_COLOR))
    try:
        mats = list(geo.materials)
        if not mats:
            return default
        ids = np.asarray(list(geo.material_ids), dtype=np.int64)
        ids = ids[ids >= 0]
        best = int(np.bincount(ids).argmax()) if len(ids) else 0
        m = mats[min(best, len(mats) - 1)]
        col = m.get_color() if hasattr(m, "get_color") else m.diffuse
        if col is None:
            return default
        rgb = [float(col.r()), float(col.g()), float(col.b())]
        tr = float(getattr(m, "transparency", 0.0) or 0.0)
        if tr != tr:  # NaN
            tr = 0.0
        return [rgb[0], rgb[1], rgb[2], max(0.0, min(1.0, 1.0 - tr))]
    except Exception:
        return default


def make_settings(linear: float | None = None, angular: float | None = None):
    s = ifcopenshell.geom.settings()
    if linear is not None:
        s.set("mesher-linear-deflection", float(linear))
    if angular is not None:
        s.set("mesher-angular-deflection", float(angular))
    try:
        s.set("use-world-coords", True)
        s.set("weld-vertices", True)
    except Exception:  # pre-0.8 API
        s.set(s.USE_WORLD_COORDS, True)
        s.set(s.WELD_VERTICES, True)
    return s  # opening subtraction stays at its default (applied)


MARKER_NAMES = ("origin", "geo-reference")


def is_marker(p) -> bool:
    """buildingSMART Simple-Scene files carry 'origin' / 'geo-reference' proxy cubes in every file."""
    return safe_is_a(p, "IfcBuildingElementProxy") and str(attr(p, "Name") or "").strip().lower() in MARKER_NAMES


def exportable(ifc, keep_markers: bool = False) -> list:
    out = []
    for p in ifc.by_type("IfcProduct"):
        if not attr(p, "Representation"):
            continue
        if any(safe_is_a(p, c) for c in SKIP_CLASSES):
            continue
        if not keep_markers and is_marker(p):
            continue
        out.append(p)
    return out


# ---------------------------------------------------------------- IFC metadata

def storey_of(elem):
    """Walk up containers / aggregates until an IfcBuildingStorey is found."""
    seen = set()
    e = elem
    while e is not None and e.id() not in seen:
        seen.add(e.id())
        c = ue.get_container(e)
        if c is not None:
            if safe_is_a(c, "IfcBuildingStorey"):
                return c
            if safe_is_a(c, "IfcSpace"):  # element inside a space: climb via the space's container
                e = c
                continue
            # contained directly in site/building: try aggregate parent anyway
        e = ue.get_aggregate(e)
    return None


def storey_elevation(st, unit_scale: float) -> float:
    el = attr(st, "Elevation")
    if el is not None:
        return float(el) * unit_scale
    try:
        import ifcopenshell.util.placement as up
        return float(up.get_local_placement(st.ObjectPlacement)[2][3]) * unit_scale
    except Exception:
        return 0.0


def material_name(elem) -> str:
    try:
        m = ue.get_material(elem)
        if m is None:
            return ""
        n = attr(m, "Name")
        if n:
            return str(n)
        if safe_is_a(m, "IfcMaterialLayerSet") or safe_is_a(m, "IfcMaterialLayerSetUsage"):
            ls = m if safe_is_a(m, "IfcMaterialLayerSet") else m.ForLayerSet
            if attr(ls, "LayerSetName"):
                return str(ls.LayerSetName)
        names = [x.Name for x in ue.get_materials(elem) if attr(x, "Name")]
        return str(names[0]) if names else ""
    except Exception:
        return ""


def port_owner(port):
    try:
        for r in attr(port, "Nests", ()) or ():
            return r.RelatingObject
        for r in attr(port, "ContainedIn", ()) or ():  # IfcRelConnectsPortToElement (IFC2x3 / IFC4)
            return r.RelatedElement
    except Exception:
        pass
    return None


def expand_to_exported(obj, eid_by_ent: dict, depth: int = 0) -> list:
    """Element ids for obj: itself if exported, else exported descendants via IfcRelAggregates/Nests."""
    if obj.id() in eid_by_ent:
        return [eid_by_ent[obj.id()]]
    if depth > 6:
        return []
    out = []
    for rel in attr(obj, "IsDecomposedBy", ()) or ():
        for ch in rel.RelatedObjects:
            out.extend(expand_to_exported(ch, eid_by_ent, depth + 1))
    for rel in attr(obj, "IsNestedBy", ()) or ():
        for ch in rel.RelatedObjects:
            out.extend(expand_to_exported(ch, eid_by_ent, depth + 1))
    return out


# ---------------------------------------------------------------- spatial structure (docs/design/partitions.md, section 2)
# Mirrors readSpatial in web/src/model/ifcRaw.ts; the shared rules (curves, merge) live in glb_common.py.

_GROUP_CLASSES = ("IfcSystem", "IfcZone")


def _by_type(ifc, cls: str) -> list:
    """by_type that gives [] for a class the file's schema does not have (IfcAlignment in IFC4)."""
    try:
        return sorted(ifc.by_type(cls), key=lambda e: e.id())
    except Exception:
        return []


def _spatial_nodes(ifc) -> list:
    for cls in ("IfcSpatialElement", "IfcSpatialStructureElement"):  # IFC4+, then IFC2X3
        try:
            return sorted(ifc.by_type(cls), key=lambda e: e.id())
        except Exception:
            continue
    return []


def _node_parent(e):
    for r in attr(e, "Decomposes", ()) or ():
        return r.RelatingObject
    for r in attr(e, "Nests", ()) or ():
        return r.RelatingObject
    for r in attr(e, "ContainedInStructure", ()) or ():
        return r.RelatingStructure
    return None


def _num(x):
    try:
        w = x.wrappedValue if hasattr(x, "wrappedValue") else x
        return float(w)
    except Exception:
        return None


def _coord(p):
    try:
        c = [float(x) for x in p.Coordinates]
        return (c[0], c[1], c[2] if len(c) > 2 else 0.0) if len(c) >= 2 else None
    except Exception:
        return None


def _curve_points(c, depth: int = 0):
    """Local points (file units) of a curve of the kinds the viewer reads, or None."""
    if c is None or depth > 4:
        return None
    if safe_is_a(c, "IfcPolyline"):
        pts = [_coord(p) for p in c.Points]
        return pts if len(pts) >= 2 and all(p is not None for p in pts) else None
    if safe_is_a(c, "IfcIndexedPolyCurve"):
        cl = c.Points
        pts = []
        for row in attr(cl, "CoordList", ()) or ():
            row = [float(x) for x in row]
            if len(row) < 2:
                return None
            pts.append((row[0], row[1], row[2] if len(row) > 2 else 0.0))
        segs = None
        if attr(c, "Segments"):
            segs = [(s.is_a() == "IfcArcIndex", [int(i) for i in s.wrappedValue]) for s in c.Segments]
        return glb_common.indexed_poly_curve_points(pts, segs)
    if safe_is_a(c, "IfcCompositeCurve"):
        pieces, rev = [], []
        for seg in c.Segments:
            p = _curve_points(attr(seg, "ParentCurve"), depth + 1)
            if p is None:
                return None
            pieces.append(p)
            rev.append(attr(seg, "SameSense") is False)
        out = glb_common.join_pieces(pieces, rev)
        return out if len(out) >= 2 else None
    if safe_is_a(c, "IfcGradientCurve") or safe_is_a(c, "IfcSegmentedReferenceCurve"):
        return _curve_points(attr(c, "BaseCurve"), depth + 1)
    if safe_is_a(c, "IfcTrimmedCurve"):
        bl = attr(c, "BasisCurve")
        if bl is None or not safe_is_a(bl, "IfcLine"):
            return None
        org = _coord(bl.Pnt)
        v = bl.Dir
        dr = [float(x) for x in v.Orientation.DirectionRatios]
        mag = float(v.Magnitude)
        if org is None:
            return None
        dz = dr[2] if len(dr) > 2 else 0.0

        def at(t):
            return (org[0] + dr[0] * mag * t, org[1] + dr[1] * mag * t, org[2] + dz * mag * t)

        def trim(tr):
            for x in tr or ():
                if hasattr(x, "Coordinates"):
                    p = _coord(x)
                    if p:
                        return p
            for x in tr or ():
                t = _num(x)
                if t is not None:
                    return at(t)
            return None

        a, b = trim(c.Trim1), trim(c.Trim2)
        if a is None or b is None:
            return None
        return [b, a] if attr(c, "SenseAgreement") is False else [a, b]
    return None


def _world(placement, scale: float, pts) -> list:
    """Local points (file units) through an object placement, then to metres."""
    try:
        import ifcopenshell.util.placement as up
        m = up.get_local_placement(placement) if placement is not None else np.eye(4)
    except Exception:
        m = np.eye(4)
    return [tuple(float(x) * scale for x in (m @ np.array([p[0], p[1], p[2], 1.0]))[:3]) for p in pts]


def read_spatial(ifc, scale: float, exported: dict, storey_elev: dict):
    """The spatial block of one file (express ids; see glb_common.merge_spatial), or None.

    exported: express id -> product of the elements in the export. storey_elev: storey express id -> elevation (m).
    """
    nodes_e = _spatial_nodes(ifc)
    nidx = {e.id(): i for i, e in enumerate(nodes_e)}
    nodes = []
    for e in nodes_e:
        p = _node_parent(e)
        node = {"guid": str(attr(e, "GlobalId") or f"ifc{e.id()}"), "expressId": e.id(), "ifcClass": e.is_a(),
                "name": str(attr(e, "Name") or ""), "parent": nidx.get(p.id(), -1) if p is not None else -1}
        if attr(e, "LongName"):
            node["longName"] = str(e.LongName)
        pt = attr(e, "PredefinedType")
        if isinstance(pt, str) and pt != "NOTDEFINED":
            node["predefinedType"] = pt
        if e.id() in storey_elev:
            node["elevation"] = storey_elev[e.id()]
        nodes.append(node)

    contained = []
    for eid in sorted(exported):
        p = exported[eid]
        at, cur = None, p
        for depth in range(8):
            if cur is None:
                break
            for r in attr(cur, "ContainedInStructure", ()) or ():
                if r.RelatingStructure.id() in nidx:
                    at = (nidx[r.RelatingStructure.id()], "contained" if depth == 0 else "aggregate")
                    break
            if at:
                break
            par = None
            for r in list(attr(cur, "Decomposes", ()) or ()) + list(attr(cur, "Nests", ()) or ()):
                par = r.RelatingObject
                break
            if par is not None and par.id() in nidx:
                at = (nidx[par.id()], "aggregate")
                break
            cur = par
        if at is None:
            for r in attr(p, "ReferencedInStructures", ()) or ():
                if r.RelatingStructure.id() in nidx:
                    at = (nidx[r.RelatingStructure.id()], "referenced")
                    break
        if at:
            contained.append([eid, at[0], at[1]])

    grids = []
    for g in _by_type(ifc, "IfcGrid"):
        curved = False

        def axes(lst):
            nonlocal curved
            out = []
            for ax in lst or ():
                pts = _curve_points(attr(ax, "AxisCurve"))
                ax2 = glb_common.straight_axis(str(attr(ax, "AxisTag") or ""), _world(g.ObjectPlacement, scale, pts) if pts else None)
                if ax2:
                    out.append(ax2)
                else:
                    curved = True
            return out

        u, v = axes(g.UAxes), axes(g.VAxes)
        if not u and not v and not curved:
            continue
        rec = {"guid": str(g.GlobalId), "name": str(attr(g, "Name") or ""), "u": u, "v": v}
        if curved:
            rec["curved"] = True
        grids.append(rec)

    alignments = []
    for a in _by_type(ifc, "IfcAlignment"):
        pts = None
        for rep in attr(attr(a, "Representation"), "Representations", ()) or ():
            if str(attr(rep, "RepresentationIdentifier") or "") != "Axis":
                continue
            for it in rep.Items:
                pts = _curve_points(it)
                if pts:
                    break
            if pts:
                break
        if not pts and attr(a, "Axis"):
            pts = _curve_points(a.Axis)
        if not pts:
            continue
        start = 0.0
        for rel in attr(a, "IsNestedBy", ()) or ():
            done = False
            for ref in rel.RelatedObjects:
                if not safe_is_a(ref, "IfcReferent"):
                    continue
                try:
                    station = ue.get_psets(ref).get("Pset_Stationing", {}).get("Station")
                except Exception:
                    station = None
                if station is None:
                    continue
                along = 0.0
                pl = attr(ref, "ObjectPlacement")
                if pl is not None and safe_is_a(pl, "IfcLinearPlacement"):
                    try:
                        along = float(pl.RelativePlacement.Location.DistanceAlong.wrappedValue)
                    except Exception:
                        along = 0.0
                start = (float(station) - along) * scale
                done = True
                break
            if done:
                break
        alignments.append({"guid": str(a.GlobalId), "name": str(attr(a, "Name") or ""), "startStation": round(start * 1000) / 1000,
                           "points": glb_common.flat_points(_world(attr(a, "ObjectPlacement"), scale, pts))})

    groups, group_at = [], {}
    for r in ifc.by_type("IfcRelAssignsToGroup"):
        g = r.RelatingGroup
        if not any(safe_is_a(g, c) for c in _GROUP_CLASSES):
            continue
        ns, es = [], []
        for o in r.RelatedObjects:
            if o.id() in nidx:
                ns.append(nidx[o.id()])
            else:
                es.extend(_expand_express(o, exported))
        if not ns and not es:
            continue
        if g.id() not in group_at:
            group_at[g.id()] = len(groups)
            groups.append({"guid": str(attr(g, "GlobalId") or f"ifc{g.id()}"), "ifcClass": g.is_a(),
                           "name": str(attr(g, "Name") or f"System #{g.id()}"), "nodes": [], "elements": []})
        t = groups[group_at[g.id()]]
        t["nodes"].extend(n for n in ns if n not in t["nodes"])
        t["elements"].extend(e for e in es if e not in t["elements"])

    if not (nodes or grids or alignments or groups):
        return None
    return {"nodes": nodes, "contained": contained, "grids": grids, "alignments": alignments, "groups": groups}


def _expand_express(obj, exported: dict, depth: int = 0) -> list:
    """Express ids of obj if exported, else of its exported descendants through IfcRelAggregates / IfcRelNests."""
    if obj.id() in exported:
        return [obj.id()]
    if depth > 6:
        return []
    out = []
    for rel in list(attr(obj, "IsDecomposedBy", ()) or ()) + list(attr(obj, "IsNestedBy", ()) or ()):
        for ch in rel.RelatedObjects:
            out.extend(_expand_express(ch, exported, depth + 1))
    return out


# ---------------------------------------------------------------- element properties (hover info)
# Mirrors web/src/model/ifcRaw.ts readProps; the rules (keys, groups, cap, rounding) live in glb_common.py.

_PREFIX = {"EXA": 1e18, "PETA": 1e15, "TERA": 1e12, "GIGA": 1e9, "MEGA": 1e6, "KILO": 1e3, "HECTO": 1e2, "DECA": 10.0,
           "DECI": 0.1, "CENTI": 0.01, "MILLI": 0.001, "MICRO": 1e-6, "NANO": 1e-9}
_UNIT_KIND = {"LENGTHUNIT": "length", "AREAUNIT": "area", "VOLUMEUNIT": "volume", "MASSUNIT": "mass"}


_UNIT_DIM = {"length": 1, "area": 2, "volume": 3, "mass": 1}


def _si_factor(u, dim: int = 1) -> float:
    # a prefix applies to the base unit: MILLI SQUARE_METRE is a square millimetre, 1e-6 m2 (not 1e-3)
    pre = _PREFIX.get(str(attr(u, "Prefix") or ""), 1.0) ** dim
    return pre * (0.001 if str(attr(u, "Name") or "") == "GRAM" else 1.0)


def unit_scales(ifc) -> dict:
    """SI factors (m, m2, m3, kg) per file unit from the project's IfcUnitAssignment."""
    out = {"length": 1.0, "area": 1.0, "volume": 1.0, "mass": 1.0}
    try:
        proj = ifc.by_type("IfcProject")[0]
        for u in proj.UnitsInContext.Units:
            kind = _UNIT_KIND.get(str(attr(u, "UnitType") or ""))
            if kind is None:
                continue
            if safe_is_a(u, "IfcSIUnit"):
                out[kind] = _si_factor(u, _UNIT_DIM[kind])
            elif safe_is_a(u, "IfcConversionBasedUnit"):
                mwu = u.ConversionFactor
                base = mwu.UnitComponent
                out[kind] = float(mwu.ValueComponent.wrappedValue) * (_si_factor(base, _UNIT_DIM[kind]) if base is not None else 1.0)
    except Exception:
        pass
    return out


def _prop_value(nv, scales):
    if nv is None:
        return None
    try:
        w = nv.wrappedValue
        tname = nv.is_a()
    except Exception:
        return None
    if isinstance(w, bool):
        return w
    if tname in ("IfcLogical", "IfcBoolean"):
        return None
    if isinstance(w, str):
        return w if w != "" else None
    if isinstance(w, (int, float)):
        return glb_common.normalize_number(tname, w, scales)
    return None


_QTY_VALUE = {"IfcQuantityLength": ("LengthValue", "IfcLengthMeasure"), "IfcQuantityArea": ("AreaValue", "IfcAreaMeasure"),
              "IfcQuantityVolume": ("VolumeValue", "IfcVolumeMeasure"), "IfcQuantityCount": ("CountValue", "IfcCountMeasure"),
              "IfcQuantityWeight": ("WeightValue", "IfcMassMeasure"), "IfcQuantityTime": ("TimeValue", "IfcTimeMeasure")}


def parse_definition(d, mode: str, scales: dict) -> list:
    """(key, value, group) for one IfcPropertySet or IfcElementQuantity."""
    out = []
    name = str(attr(d, "Name") or "") or ("Pset" if safe_is_a(d, "IfcPropertySet") else "Qto")
    if safe_is_a(d, "IfcPropertySet"):
        group = glb_common.property_group(name, mode)
        if group is None:
            return out
        for p in attr(d, "HasProperties", ()) or ():
            pname = str(attr(p, "Name") or "")
            if not pname:
                continue
            value = None
            if safe_is_a(p, "IfcPropertySingleValue"):
                value = _prop_value(attr(p, "NominalValue"), scales)
            elif safe_is_a(p, "IfcPropertyEnumeratedValue"):
                parts = [_prop_value(x, scales) for x in (attr(p, "EnumerationValues", ()) or ())]
                parts = [x for x in parts if x is not None]
                if parts:
                    value = ", ".join(str(x) if not isinstance(x, bool) else str(x).lower() for x in parts)
            if value is not None:
                out.append((f"{name}.{pname}", value, group))
    elif safe_is_a(d, "IfcElementQuantity"):
        for q in attr(d, "Quantities", ()) or ():
            spec = next((v for k, v in _QTY_VALUE.items() if safe_is_a(q, k)), None)
            qname = str(attr(q, "Name") or "")
            if spec is None or not qname:
                continue
            group = glb_common.quantity_group(name, qname, mode)
            if group is None:
                continue
            raw = attr(q, spec[0])
            if raw is None:
                continue
            value = glb_common.normalize_number(spec[1], raw, scales)
            if value is not None:
                out.append((f"{name}.{qname}", value, group))
    return out


def collect_props(ifc, prods: list, mode: str) -> dict:
    """express id -> props dict for the exported products of one file (empty when mode is 'none')."""
    out = {}
    if mode == "none":
        return out
    scales = unit_scales(ifc)
    defs_of: dict[int, list] = collections.defaultdict(list)
    for r in sorted(ifc.by_type("IfcRelDefinesByProperties"), key=lambda r: r.id()):
        d = attr(r, "RelatingPropertyDefinition")
        if d is None or isinstance(d, tuple) or not hasattr(d, "id"):
            continue
        for o in attr(r, "RelatedObjects", ()) or ():
            defs_of[o.id()].append(d)
    cache: dict[int, list] = {}
    for p in prods:
        pt = attr(p, "PredefinedType")
        entries = glb_common.attribute_entries(
            attr(p, "ObjectType"), attr(p, "Tag"), attr(p, "Description"), pt if isinstance(pt, str) else None)
        for d in defs_of.get(p.id(), ()):
            if d.id() not in cache:
                cache[d.id()] = parse_definition(d, mode, scales)
            entries.extend(cache[d.id()])
        props = glb_common.finalize_props(entries)
        if props:
            out[p.id()] = props
    return out


# ---------------------------------------------------------------- opening bounds

def opening_bounds(ifc, settings, nthreads: int, open_host: dict, ifc_ents: dict) -> list[dict]:
    """Bounds (IFC frame, world, metres) of every opening element that voids an exported host.

    IfcOpeningElement geometry is not drawn, but its bounds go into relations.openings so tools can tell
    whether a penetration lies inside an opening. write_model converts the bounds to the glb frame.
    """
    out: list[dict] = []
    if not ifc_ents:
        return out
    it = ifcopenshell.geom.iterator(settings, ifc, nthreads, include=list(ifc_ents.values()))
    got: dict[int, np.ndarray] = {}
    if it.initialize():
        while True:
            sh = it.get()
            pid = sh.id if isinstance(sh.id, int) else sh.product.id()
            v = np.asarray(sh.geometry.verts, np.float64).reshape(-1, 3)
            if len(v):
                got[pid] = np.concatenate([v.min(0), v.max(0)])
            if not it.next():
                break
    for oid in sorted(got):
        out.append({"expressId": oid, "host": open_host[oid], "bounds": [float(x) for x in got[oid]]})
    return out


# ---------------------------------------------------------------- georeference

_SI_PREFIX = {"MILLI": 1e-3, "CENTI": 1e-2, "DECI": 1e-1, "KILO": 1e3, None: 1.0}


def _compound_deg(parts):
    """IfcCompoundPlaneAngleMeasure (degrees, minutes, seconds[, millionths]) to decimal degrees, None if unusable."""
    if not parts or len(parts) < 3:
        return None
    v = [float(x) for x in parts] + ([0.0] if len(parts) == 3 else [])
    neg = any(x < 0 for x in v)
    a = [abs(x) for x in v]
    deg = a[0] + a[1] / 60.0 + (a[2] + a[3] / 1e6) / 3600.0
    return -deg if neg else deg


def read_geo(ifc) -> dict:
    """mapConversion / siteGeo of the sidecar (src/types.ts MapConversion, SiteGeo), in project coordinates: not shifted by originShift."""
    out: dict = {}
    scale = uu.calculate_unit_scale(ifc)
    if ifc.schema != "IFC2X3":
        for m in ifc.by_type("IfcMapConversion"):
            crs = m.TargetCRS
            mu = 1.0
            unit = getattr(crs, "MapUnit", None)
            if unit is not None and unit.is_a("IfcSIUnit"):
                mu = _SI_PREFIX.get(unit.Prefix, 1.0)
            a = m.XAxisAbscissa if m.XAxisAbscissa is not None else 1.0
            o = m.XAxisOrdinate if m.XAxisOrdinate is not None else 0.0
            n = math.hypot(a, o)
            if n < 1e-9 or m.Eastings is None or m.Northings is None:
                continue
            sc = m.Scale if m.Scale and m.Scale > 0 else 1.0
            name = str(crs.Name) if crs is not None and crs.Name else None
            mm = re.search(r"(?:EPSG[:\s]*|^)(\d{4,6})$", name.strip(), re.I) if name else None
            c = {}
            if mm:
                c["epsg"] = int(mm.group(1))
            if name:
                c["name"] = name
            out["mapConversion"] = {"eastings": m.Eastings * mu, "northings": m.Northings * mu, "height": (m.OrthogonalHeight or 0.0) * mu,
                                    "xAxisAbscissa": a / n, "xAxisOrdinate": o / n, "scale": sc * mu / scale, "crs": c}
            break
    for s in ifc.by_type("IfcSite"):
        lat, lon = _compound_deg(s.RefLatitude), _compound_deg(s.RefLongitude)
        if lat is None or lon is None:
            continue
        g = {"lat": lat, "lon": lon}
        if s.RefElevation is not None:
            g["elevation"] = float(s.RefElevation) * scale
        for ctx in ifc.by_type("IfcGeometricRepresentationContext"):
            tn = getattr(ctx, "TrueNorth", None)
            if tn is not None and ctx.ContextType == "Model":
                x, y = tn.DirectionRatios[0], tn.DirectionRatios[1]
                if math.hypot(x, y) > 1e-12:
                    ang = math.degrees(math.atan2(-x, y))
                    g["trueNorth"] = 0.0 if abs(ang) < 1e-9 else ang
                break
        out["siteGeo"] = g
        break
    return out


# ---------------------------------------------------------------- main conversion

def convert(files: list[str], out_base: str, keep_markers: bool = False, config: str | None = None,
            props_mode: str = "common", linear: float | None = None, angular: float | None = None) -> dict:
    items: list[dict] = []
    storey_keys: dict[tuple, dict] = {}       # (name, elev) -> {name, elevation}
    per_file_storey: list[dict[int, tuple]] = []
    voids, fills, hosts, ports = [], [], [], []
    openings: list[dict] = []   # {expressId, host, bounds (IFC frame, converted in write_model)}
    port_seen, host_seen = set(), set()
    systems: dict[str, list[int]] = collections.OrderedDict()
    schemas = []
    n_missing = 0
    used_gids: set[str] = set()
    settings = make_settings(linear, angular)
    nthreads = max(1, multiprocessing.cpu_count())

    pending_storey_ref: list[tuple[int, tuple | None]] = []  # (item index, storey key)
    n_fallback = 0
    seen_geom: dict[str, tuple] = {}  # globalId -> (class, rounded bounds), to drop cross-file duplicates
    spatial_parts: list = []  # (raw spatial, file name, express id -> element index)

    geo_ref: dict = {}
    for path in files:
        ifc = ifcopenshell.open(path)
        schemas.append(ifc.schema)
        for k, v in read_geo(ifc).items():
            geo_ref.setdefault(k, v)
        scale = uu.calculate_unit_scale(ifc)
        fname = os.path.basename(path)
        prods = exportable(ifc, keep_markers)
        by_id = {p.id(): p for p in prods}
        file_props = collect_props(ifc, prods, props_mode)
        st_map: dict[int, tuple] = {}
        for st in ifc.by_type("IfcBuildingStorey"):
            key = (str(st.Name or ""), round(storey_elevation(st, scale), 4))
            storey_keys.setdefault(key, {"name": key[0], "elevation": key[1]})
            st_map[st.id()] = key
        file_storeys = sorted(set(st_map.values()), key=lambda k: (k[1], k[0]))
        per_file_storey.append(st_map)

        # geometry (threaded iterator; result order is not guaranteed, so sort by express id)
        results = {}
        if prods:
            it = ifcopenshell.geom.iterator(settings, ifc, nthreads, include=prods)
            if it.initialize():
                while True:
                    sh = it.get()
                    pid = sh.id if isinstance(sh.id, int) else sh.product.id()
                    results[pid] = sh
                    if not it.next():
                        break
        eid_by_ent: dict[int, int] = {}
        for pid in sorted(by_id):
            p = by_id[pid]
            sh = results.get(pid)
            if sh is None:
                n_missing += 1
                print(f"  warn: no geometry for {p.is_a()} #{pid} {attr(p, 'Name')}", file=sys.stderr)
                continue
            geo = sh.geometry
            v = np.asarray(geo.verts, np.float64).reshape(-1, 3)
            f = np.asarray(geo.faces, np.int64).reshape(-1, 3)
            if len(v) == 0 or len(f) == 0:
                n_missing += 1
                print(f"  warn: empty mesh for {p.is_a()} #{pid}", file=sys.stderr)
                continue
            v, f, n = smooth_mesh(v, f)
            if len(f) == 0:
                n_missing += 1
                print(f"  warn: degenerate mesh for {p.is_a()} #{pid}", file=sys.stderr)
                continue
            gid = str(p.GlobalId)
            sig = (p.is_a(), tuple(np.round(np.concatenate([v.min(0), v.max(0)]), 3)))
            if gid in used_gids:
                if seen_geom.get(gid) == sig:
                    print(f"  note: {p.is_a()} {gid} in {fname} duplicates an earlier file's element; skipped",
                          file=sys.stderr)
                    continue
                gid = f"{gid}~{len(items)}"
                print(f"  warn: duplicate GlobalId with different geometry, renamed {gid}", file=sys.stderr)
            used_gids.add(gid)
            seen_geom[gid] = sig
            st = storey_of(p)
            skey = st_map.get(st.id()) if st is not None else None
            if skey is None and file_storeys:
                # not contained in a storey (e.g. roof parts contained in the site): nearest storey at or
                # below the element's lowest point, else the lowest storey
                zmin = float(v[:, 2].min())
                below = [k for k in file_storeys if k[1] <= zmin + 1e-6]
                skey = below[-1] if below else file_storeys[0]
                n_fallback += 1
            eid = len(items)
            eid_by_ent[pid] = eid
            items.append({
                "globalId": gid, "expressId": pid, "ifcClass": p.is_a(), "name": attr(p, "Name") or "",
                "storey": None, "material": material_name(p),
                "color": style_color(geo, p.is_a()),
                "verts": v, "faces": f, "normals": n, "file": fname, "props": file_props.get(pid),
            })
            pending_storey_ref.append((eid, skey))

        raw_spatial = read_spatial(ifc, scale, {pid: by_id[pid] for pid in eid_by_ent}, {sid: k[1] for sid, k in st_map.items()})
        if raw_spatial:
            spatial_parts.append((raw_spatial, fname, eid_by_ent))

        # relations (per file; express ids only meaningful inside one file)
        open_host: dict[int, int] = {}
        for r in ifc.by_type("IfcRelVoidsElement"):
            h = eid_by_ent.get(r.RelatingBuildingElement.id())
            if h is None:
                continue
            oid = r.RelatedOpeningElement.id()
            open_host[oid] = h
            voids.append([h, oid])
        openings.extend(opening_bounds(ifc, settings, nthreads, open_host, ifc_ents={
            r.RelatedOpeningElement.id(): r.RelatedOpeningElement
            for r in ifc.by_type("IfcRelVoidsElement") if r.RelatedOpeningElement.id() in open_host}))
        for r in ifc.by_type("IfcRelFillsElement"):
            oid = r.RelatingOpeningElement.id()
            fe = eid_by_ent.get(r.RelatedBuildingElement.id())
            if fe is None:
                continue
            fills.append([oid, fe])
            h = open_host.get(oid)
            if h is not None and (fe, h) not in host_seen and fe != h:
                host_seen.add((fe, h))
                hosts.append([fe, h])
        for r in ifc.by_type("IfcRelConnectsPorts"):
            a = port_owner(r.RelatingPort)
            b = port_owner(r.RelatedPort)
            if a is None or b is None:
                continue
            ea, eb = eid_by_ent.get(a.id()), eid_by_ent.get(b.id())
            if ea is None or eb is None or ea == eb:
                continue
            k = (min(ea, eb), max(ea, eb))
            if k not in port_seen:
                port_seen.add(k)
                ports.append(list(k))
        for r in ifc.by_type("IfcRelAssignsToGroup"):
            g = r.RelatingGroup
            if not (safe_is_a(g, "IfcSystem") or safe_is_a(g, "IfcDistributionSystem")):
                continue
            ids = []
            for o in r.RelatedObjects:
                ids.extend(expand_to_exported(o, eid_by_ent))
            if ids:
                lst = systems.setdefault(str(g.Name or f"System #{g.id()}"), [])
                lst.extend(i for i in ids if i not in lst)

    if not items:
        raise SystemExit("no exportable geometry found")

    # storeys: merged by name+elevation, sorted by elevation
    skeys = sorted(storey_keys, key=lambda k: (k[1], k[0]))
    storeys = [{"id": i, "name": k[0], "elevation": k[1]} for i, k in enumerate(skeys)]
    sid = {k: i for i, k in enumerate(skeys)}
    for eid, skey in pending_storey_ref:
        items[eid]["storey"] = sid.get(skey) if skey is not None else None

    schema = schemas[0] if len(set(schemas)) == 1 else "+".join(sorted(set(schemas)))
    source = {"files": [os.path.basename(p) for p in files], "converter": "ifc2glb.py", "ifcSchema": schema}
    relations = {"voids": voids, "fills": fills, "hosts": hosts, "ports": ports,
                 "systems": [{"name": n, "elements": e} for n, e in systems.items()]}
    if openings:
        relations["openings"] = openings
    os.makedirs(os.path.dirname(os.path.abspath(out_base)), exist_ok=True)
    extra = glb_common.load_style_config(config) if config else {}
    extra.update(geo_ref)
    spatial = glb_common.merge_spatial(spatial_parts) if spatial_parts else None
    if spatial:
        extra["spatial"] = spatial
    side = glb_common.write_model(out_base, items, storeys, relations, source, extra)
    side["_missing"] = n_missing
    side["_fallback"] = n_fallback
    return side


def summary(side: dict, out_base: str) -> None:
    els = side["elements"]
    print(f"wrote {out_base}.glb ({os.path.getsize(out_base + '.glb')} bytes), "
          f"{out_base}.json ({os.path.getsize(out_base + '.json')} bytes)")
    print(f"schema {side['source']['ifcSchema']}, files {side['source']['files']}")
    if "styles" in side:
        print("class styles baked in:", sorted(side["styles"]), " aliases:", sorted(side.get("materialAliases", {})))
    print(f"elements: {len(els)}  (skipped without usable geometry: {side.get('_missing', 0)})")
    for c, n in sorted(collections.Counter(e["ifcClass"] for e in els).items()):
        print(f"  {c:32s} {n}")
    print("storeys:", [(s["id"], s["name"], s["elevation"]) for s in side["storeys"]],
          " elements without storey:", sum(1 for e in els if e["storey"] is None),
          " storey assigned by elevation fallback:", side.get("_fallback", 0))
    b = np.array([e["bounds"] for e in els])
    print("bounds (glb frame): min", np.round(b[:, :3].min(0), 3).tolist(), "max", np.round(b[:, 3:].max(0), 3).tolist())
    print("originShift (IFC frame, m):", side["originShift"])
    r = side["relations"]
    print("relations:", {k: len(v) for k, v in r.items()},
          " systems:", [(s["name"], len(s["elements"])) for s in r["systems"]])


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="IFC -> glb + xray-model/1 json")
    ap.add_argument("ifc", nargs="+", help="input .ifc file(s)")
    ap.add_argument("-o", "--out", required=True, help="output base path (writes .glb and .json)")
    ap.add_argument("--keep-markers", action="store_true",
                    help="keep the 'origin'/'geo-reference' IfcBuildingElementProxy marker cubes (dropped by default)")
    ap.add_argument("--config", metavar="XRAY_CONFIG_JSON",
                    help="xray-config/1 file (web/public/xray.config.json); its classStyles and materialAliases "
                         "are baked into model.json as 'styles' and 'materialAliases'")
    ap.add_argument("--props", choices=("none", "common", "all"), default="common",
                    help="element properties written to model.json for hover info: none; common (default) = "
                         "Attr.ObjectType/Tag/Description/PredefinedType, single values of Pset_*Common and the base "
                         "quantities Length..NetWeight; all = every single-value property and quantity. At most 24 per element")
    ap.add_argument("--linear-deflection", type=float, default=None, metavar="M",
                    help="mesher linear deflection in metres (ifcopenshell default 0.001): larger gives coarser curves and a smaller glb")
    ap.add_argument("--angular-deflection", type=float, default=None, metavar="RAD",
                    help="mesher angular deflection in radians (ifcopenshell default 0.5)")
    a = ap.parse_args(argv)
    side = convert(a.ifc, a.out, a.keep_markers, a.config, a.props, a.linear_deflection, a.angular_deflection)
    summary(side, a.out)


if __name__ == "__main__":
    main()
