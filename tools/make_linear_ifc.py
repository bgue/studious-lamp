#!/usr/bin/env python3
"""Synthetic IFC4X3 linear structure for the X-ray viewer and the partition readers (models/Linear-Bridge.ifc).

Usage: python3 tools/make_linear_ifc.py -o models/Linear-Bridge.ifc

A 240 m six-span bridge on a site: IfcBridge "Bridge 1" with six superstructure parts ("Deck span 1" .. "Deck span 6", four
girders and a deck slab each, girder 1 of span 1 contained in the bridge itself, not in its part) and seven substructure parts
("Pier P0" .. "Pier P6", two columns each); an IfcElementAssembly in span 2 with a child beam (aggregate), a signal gantry only referenced by the bridge, an IfcSpace and an
IfcZone, an IfcSystem of the girders, an IfcGrid (U axes A..G on
the pier lines, V axes 1..3 across the deck) and an IfcAlignment whose Axis representation is an IfcPolyline with a
stationing referent (start station 1000 m), running past both ends of the bridge. Metres, Z up. Deterministic: GlobalIds
come from a counter, so equal runs give equal files.

The IfcAlignment is written with ifcopenshell.api.alignment.create_as_polyline. web-ifc 0.0.78 `GetAllAlignments` returns
entries with empty `horizontal`, `vertical` and `curve3D` for it, so the viewer reads the Axis representation itself.
"""
from __future__ import annotations

import argparse
import hashlib
import math

import numpy as np

import ifcopenshell
import ifcopenshell.api
import ifcopenshell.api.alignment
import ifcopenshell.guid

SPAN = 40.0
SPANS = 6
LENGTH = SPAN * SPANS
GIRDER_Y = (-4.5, -1.5, 1.5, 4.5)
DECK_Z = 8.0      # underside of the girders
GIRDER_H = 2.0
START_STATION = 1000.0

_counter = [0]


def _guid() -> str:
    _counter[0] += 1
    h = hashlib.sha1(f"linear-bridge-{_counter[0]}".encode()).digest()
    return ifcopenshell.guid.compress(h[:16].hex())


def matrix(x: float, y: float, z: float) -> np.ndarray:
    m = np.eye(4)
    m[:3, 3] = (x, y, z)
    return m


def build(path: str, mm: bool = False) -> None:
    k = 1000.0 if mm else 1.0  # raw entity coordinates are in file units; the api calls take metres
    ifcopenshell.guid.new = _guid  # type: ignore[assignment]
    f = ifcopenshell.api.run("project.create_file", version="IFC4X3_ADD2")
    run = ifcopenshell.api.run
    project = run("root.create_entity", f, ifc_class="IfcProject", name="Linear Bridge")
    if mm:
        run("unit.assign_unit", f)  # ifcopenshell default: millimetres (the reader must scale)
    else:
        run("unit.assign_unit", f, length={"is_metric": True, "raw": "METERS"})
    model_ctx = run("context.add_context", f, context_type="Model")
    body = run("context.add_context", f, context_type="Model", context_identifier="Body", target_view="MODEL_VIEW", parent=model_ctx)

    site = run("root.create_entity", f, ifc_class="IfcSite", name="Bridge site")
    run("aggregate.assign_object", f, products=[site], relating_object=project)
    bridge = run("root.create_entity", f, ifc_class="IfcBridge", name="Bridge 1", predefined_type="GIRDER")
    run("aggregate.assign_object", f, products=[bridge], relating_object=site)

    def part(name: str, ptype: str):
        p = run("root.create_entity", f, ifc_class="IfcBridgePart", name=name, predefined_type=ptype)
        run("aggregate.assign_object", f, products=[p], relating_object=bridge)
        return p

    def box(cls: str, name: str, container, x0: float, y0: float, z0: float, dx: float, dy: float, dz: float, ptype: str | None = None):
        e = run("root.create_entity", f, ifc_class=cls, name=name, **({"predefined_type": ptype} if ptype else {}))
        prof = f.createIfcRectangleProfileDef("AREA", None, f.createIfcAxis2Placement2D(f.createIfcCartesianPoint((dx / 2 * k, dy / 2 * k)), None), dx * k, dy * k)
        rep = run("geometry.add_profile_representation", f, context=body, profile=prof, depth=dz)
        run("geometry.assign_representation", f, product=e, representation=rep)
        run("geometry.edit_object_placement", f, product=e, matrix=matrix(x0, y0, z0))
        if container is not None:
            run("spatial.assign_container", f, products=[e], relating_structure=container)
        return e

    girders = []
    deck_parts = []
    for s in range(SPANS):
        p = part(f"Deck span {s + 1}", "SUPERSTRUCTURE")
        deck_parts.append(p)
        x0 = s * SPAN
        for gi, gy in enumerate(GIRDER_Y):
            cont = bridge if (s == 0 and gi == 0) else p
            girders.append(box("IfcBeam", f"Girder {s + 1}.{gi + 1}", cont, x0, gy - 0.4, DECK_Z, SPAN, 0.8, GIRDER_H, "BEAM"))
        box("IfcSlab", f"Deck slab {s + 1}", p, x0, -6.0, DECK_Z + GIRDER_H, SPAN, 12.0, 0.3, "BASESLAB")
    for pn in range(SPANS + 1):
        p = part(f"Pier P{pn}", "SUBSTRUCTURE")
        for ci, cy in enumerate((-3.0, 3.0)):
            box("IfcColumn", f"Pier column P{pn}.{ci + 1}", p, pn * SPAN - 0.6, cy - 0.6, 0.0, 1.2, 1.2, DECK_Z, "COLUMN")

    # tied to the structure in the other two ways of the schema: a child of an assembly (no container of its own) and a reference
    assembly = run("root.create_entity", f, ifc_class="IfcElementAssembly", name="Bearing assembly")
    run("spatial.assign_container", f, products=[assembly], relating_structure=deck_parts[1])
    child = box("IfcBeam", "Bearing beam", None, 40.0, -0.4, DECK_Z - 0.6, 1.0, 0.8, 0.5, "BEAM")
    run("aggregate.assign_object", f, products=[child], relating_object=assembly)
    gantry = box("IfcBuildingElementProxy", "Signal gantry", None, 150.0, -6.5, DECK_Z + GIRDER_H + 0.3, 0.5, 13.0, 5.0)
    f.createIfcRelReferencedInSpatialStructure(_guid(), None, None, None, [gantry], bridge)

    space = run("root.create_entity", f, ifc_class="IfcSpace", name="Inspection chamber", predefined_type="INTERNAL")
    run("aggregate.assign_object", f, products=[space], relating_object=deck_parts[2])
    zone = run("root.create_entity", f, ifc_class="IfcZone", name="Inspection zone")
    run("group.assign_group", f, products=[space], group=zone)
    system = run("system.add_system", f, ifc_class="IfcSystem")
    system.Name = "Girder system"
    run("system.assign_system", f, products=girders, system=system)

    # grid: U axes A..G on the pier lines, V axes 1..3 across the deck
    # the grid is placed at x = -5 (so the reader must apply the placement); its axes are written in grid coordinates
    def pl(a, b):
        return f.createIfcPolyline([f.createIfcCartesianPoint((a[0] * k, a[1] * k)), f.createIfcCartesianPoint((b[0] * k, b[1] * k))])
    u = [f.createIfcGridAxis("ABCDEFG"[i], pl((5.0 + i * SPAN, -8.0), (5.0 + i * SPAN, 8.0)), True) for i in range(SPANS + 1)]
    v = [f.createIfcGridAxis(str(i + 1), pl((0.0, y), (LENGTH + 10.0, y)), True) for i, y in enumerate((-6.0, 0.0, 6.0))]
    gpl = f.createIfcLocalPlacement(None, f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((-5.0 * k, 0.0, 0.0)), None, None))
    grid = f.createIfcGrid(_guid(), None, "Pier grid", None, None, gpl, None, u, v, None)
    f.createIfcRelContainedInSpatialStructure(_guid(), None, None, None, [grid], site)

    # alignment: 280 m polyline, a 4 degree bend after the bridge
    pts = [f.createIfcCartesianPoint(tuple(c * k for c in p)) for p in ((-20.0, 0.0, 0.0), (LENGTH + 20.0, 0.0, 0.0), (LENGTH + 60.0, 2.8, 0.0))]
    ifcopenshell.api.alignment.create_as_polyline(f, name="Axis 1", points=pts, start_station=START_STATION)  # station is in metres: see the reader
    f.header.file_name.time_stamp = "2000-01-01T00:00:00"
    f.header.file_name.name = "Linear-Bridge.ifc"
    f.write(path)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("-o", "--out", default="models/Linear-Bridge.ifc")
    ap.add_argument("--mm", action="store_true", help="write millimetres (a test of the unit scale; the sample is in metres)")
    a = ap.parse_args()
    build(a.out, a.mm)
    print("wrote", a.out)
