#!/usr/bin/env python3
"""Synthetic IFC4 process unit for the X-ray viewer (sample model `process-plant`).

Usage: python3 tools/make_process_plant_ifc.py -o models/Process-Plant.ifc [--seed 1]
Writes the IFC and, next to it, the ground-truth classification file (models/Process-Plant.truth.json).

A small feed / pump / heat-exchanger process unit around a two-tier steel pipe rack (60 m long plus a 5 m battery-limit
bay, 6 m bays, levels +5.0 and +8.0), a single-level platform (+3.5) with stair and railings, and a control/MCC building
(24 x 11 x 5.5 m). Metres, Z up. Four disciplines: civil (site, paving, foundations, roads, drain trench), structural
(rack columns, beams, struts, bracing, platform), architectural (control building: walls with openings, doors,
windows, floor, roof, spaces) and MEPI (equipment, process and utility piping by service with fittings, valves,
instruments, supports, cable tray, luminaires, switchboards, motors). Every element has a placement relative to its
storey, an IfcExtrudedAreaSolid body (rectangle or circle profile), a surface style per class or service, a property
set and containment in a storey. Pipes, fittings and valves are assigned to one IfcDistributionSystem per service.

Process (all equipment south of the rack, y < 17):
  crude feed -> V-301 feed drum -> P-101A/B -> E-201 (steam heater, process in the channel) -> V-302 separator ->
  P-102A/B -> E-202 (cooler, process on the shell, cooling water in the channel) -> product to the battery limit.
  Steam to E-201, condensate back; cooling water to E-202 and back; V-302 vapour to the flare header.

Battery limit: the west end of the rack (frame BL at x = -5). Every line that leaves the unit ends there on an
isolation valve and a spectacle blind at x = -5.4, on the marked battery-limit board between the two BL columns.
Flare: the flare header goes to the battery limit (off-site flare), so the unit has no stack of its own.

Deterministic: GlobalIds come from the seeded generator and the header time stamp is fixed, so the same seed gives the
same file. The model is a demo, not a design: sizes follow typical proportions, but there is no hydraulics, stress or
code work behind it. The generator checks its own result and exits with an error when a pipe end dangles, two bodies
overlap by more than the modelling tolerance, or a run is unsupported over more than 6 m.

IFC4 has no PAVEMENT class, so paving is IfcSlab (BASESLAB). IFC4 pipe fittings have BEND, CONNECTOR, JUNCTION (tee) and
TRANSITION (reducer), and valves have no GATE or GLOBE: gate valves are ISOLATING and globe control valves REGULATING.
A spectacle blind is an IfcPipeFitting USERDEFINED.

Ground truth: the discipline, sub-discipline and division of every element are passed at its creation (design
intent, from the descriptions in web/public/classification/default-schema.json). They are never derived from the
classifier rules and never written into the IFC.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import re
import sys
from collections import Counter

import numpy as np

import ifcopenshell
import ifcopenshell.guid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plant_geom as pg  # noqa: E402

SPOOL = 3.0          # pipe spool length between flanged joints (m)
BAY = 6.0            # pipe-rack bay (m)
BL_X = -5.0          # battery-limit frame (column line)
COL_X = [BL_X] + [i * BAY for i in range(11)]  # column lines: BL frame, then 0 .. 60 m
ROW_Y = (17.0, 23.0)                          # rack column rows
TILE = 6.0           # paving tile (m)
BL_END = -5.4        # x of the spectacle blinds (battery-limit line)
ZF = 0.4             # top of equipment foundations
TOL_CLASH = 0.03     # a body may sink this far into another (flange on a beam, valve on a pipe) before it counts as a clash
TOL_END = 0.02       # a pipe end must lie within this of the thing it connects to
OFFSETS = [0.0] + [sg * 0.35 * i for i in range(1, 13) for sg in (1, -1)]   # support search around the wanted spot
SPAN_MAX = 6.0       # largest unsupported length of a line (m)

GRADE, PLAT, T1, T2 = "Grade +0.0", "Platform +3.5", "Rack tier 1 +5.0", "Rack tier 2 +8.0"
STOREYS = {GRADE: 0.0, PLAT: 3.5, T1: 5.0, T2: 8.0}
RADIUS = {50: 0.04, 80: 0.05, 100: 0.06, 150: 0.09, 200: 0.11, 250: 0.14, 300: 0.165, 400: 0.21}   # outside radius by nominal diameter (mm)
BEND_K = 1.5         # long-radius bends: bend radius = 1.5 x nominal diameter
SHOE = 0.10          # height of a pipe shoe: lines on the rack ride this far above the beam top
INCH = {50: 2, 80: 3, 100: 4, 150: 6, 200: 8, 250: 10, 300: 12, 400: 16}
FW_TRUTH = "FPR/STP/21"   # fire water piping, valves and fittings (alt: division 33, site utilities)


def LINE_FMT(name, dn, ins="H"):
    """ISO style line number from the generator's line name: 150-PR-1101-A1A -> 6"-PR-1101-A1A-H (H hot, N not insulated)."""
    parts = name.split("-")
    return f'{INCH[dn]}"-{parts[1]}-{parts[2]}-{parts[3]}-{ins}'

INSULATION = {"Process - Crude feed": "Mineral wool 50 mm", "Process - Pump discharge": "Mineral wool 50 mm",
              "Process - Exchanger outlet": "Mineral wool 50 mm", "Process - Product": "Mineral wool 50 mm",
              "Cooling water supply": "None", "Cooling water return": "None", "Steam": "Mineral wool 75 mm",
              "Condensate": "Mineral wool 25 mm", "Flare": "None", "Process - Product to storage": "None",
              "Process - Tank transfer": "None", "Fuel gas": "None", "Tank vent": "None", "Tank drain": "None", "Fire water": "None"}
SERVICE_RGB = {
    "Process - Crude feed": (0.95, 0.80, 0.15), "Process - Pump discharge": (0.95, 0.80, 0.15),
    "Process - Exchanger outlet": (0.95, 0.80, 0.15), "Process - Product": (0.95, 0.80, 0.15),
    "Cooling water supply": (0.20, 0.70, 0.35), "Cooling water return": (0.10, 0.52, 0.30),
    "Steam": (0.85, 0.15, 0.15), "Condensate": (0.95, 0.55, 0.55), "Flare": (0.35, 0.35, 0.35),
    "Process - Product to storage": (0.92, 0.70, 0.12), "Process - Tank transfer": (0.88, 0.62, 0.20), "Fuel gas": (0.80, 0.45, 0.10),
    "Tank vent": (0.55, 0.58, 0.60), "Tank drain": (0.40, 0.42, 0.55), "Fire water": (0.80, 0.12, 0.10),
}
SERVICE_SYSTEM = {  # IfcDistributionSystemEnum value per service
    "Process - Crude feed": "USERDEFINED", "Process - Pump discharge": "USERDEFINED",
    "Process - Exchanger outlet": "USERDEFINED", "Process - Product": "USERDEFINED",
    "Cooling water supply": "CONDENSERWATER", "Cooling water return": "CONDENSERWATER",
    "Steam": "HEATING", "Condensate": "USERDEFINED", "Flare": "USERDEFINED",
    "Process - Product to storage": "USERDEFINED", "Process - Tank transfer": "USERDEFINED", "Fuel gas": "USERDEFINED",
    "Tank vent": "USERDEFINED", "Tank drain": "USERDEFINED", "Fire water": "FIREPROTECTION",
}
UTILITY = {"Cooling water supply", "Cooling water return", "Steam", "Condensate", "Fuel gas", "Fire water"}   # PIP/UTL; the rest is PIP/PRC
SENSOR = {  # ISA kind -> (IfcSensorTypeEnum, measurand text)
    "PT": ("PRESSURESENSOR", "Pressure transmitter"), "PG": ("PRESSURESENSOR", "Pressure gauge"),
    "TT": ("TEMPERATURESENSOR", "Temperature transmitter"), "FT": ("FLOWSENSOR", "Flow transmitter"),
    "LT": ("LEVELSENSOR", "Level transmitter"),
}

# ---- equipment layout (all south of the rack). Pumps: shaft along x, motor on the east end, suction on the west end face.
DRUM_R, SKIRT_TOP, SHELL_TOP = 1.2, 2.0, 6.4         # vertical drum: dia 2.4, skirt 0.4..2.0, shell 2.0..6.4 (4.4 tan-tan), 2:1 heads 0.6 deep
V301, V302 = (12.7, 11.0), (36.7, 11.0)   # drum axes 0.7 m beside a column line, so the rack branches clear the columns
PUMP_MX = 1.75                                       # motor start from the casing west face (casing, bearing housing, coupling space)
PUMP_R, PUMP_ZS = 0.4, 1.1                           # casing and motor radius, shaft height (0.7 above the foundation)
PUMP_GROUPS = {  # xw = casing west face; ya, yb = shaft lines of A and B; yo = discharge main y; ne = exchanger nozzle x
    "101": dict(xw=17.3, ya=8.0, yb=4.0, drum=V301, xh=15.5, zd=3.2),
    "102": dict(xw=41.3, ya=8.0, yb=4.0, drum=V302, xh=39.5, zd=3.2),
}
HX_R, HX_CH_R, HX_L, HX_ZC = 0.5, 0.55, 5.5, 1.65    # shell dia 1.0, channel dia 1.1, shell 5.5 long, axis height
E201 = dict(tag="E-201", x0=22.0, cy=10.72, saddles=(1.4, 4.6))          # channel on the west end [x0-0.6, x0], shell [x0, x0+5.5]
E202 = dict(tag="E-202", x0=49.0, cy=10.72, saddles=(2.0, 4.8))
CH_DY = 0.28                                         # channel nozzles sit at cy -/+ CH_DY on top of the channel
CH_TOP = HX_ZC + math.sqrt(HX_CH_R ** 2 - CH_DY ** 2)
NOZ_LEN, NOZ_IN = 0.2, 0.05                          # nozzle flange: 0.05 into the body, 0.15 out

# ---- georeference: a FICTIONAL placement on open farmland (Texas panhandle, plowed field with no roads, buildings or wells inside the
# 115 x 80 m plot; checked on an Esri World Imagery tile). Project origin = (lat, lon) below; plant north is turned 12 degrees from grid north.
GEO = dict(lat=34.20600, lon=-101.90280, h=1005.0, epsg=32614, rot_deg=12.0, E=232539.11, N=3788808.02)


def dms(deg):
    """Decimal degrees to an IfcCompoundPlaneAngleMeasure (degrees, minutes, seconds, millionths of a second; all with the sign)."""
    sg = -1 if deg < 0 else 1
    t = round(abs(deg) * 3600 * 1e6)
    d, rem = divmod(t, 3600 * 10 ** 6)
    m, rem = divmod(rem, 60 * 10 ** 6)
    s, u = divmod(rem, 10 ** 6)
    return [sg * int(d), sg * int(m), sg * int(s), sg * int(u)]


# ---- column area, north of the rack: column T-401 (platforms, ladders), reboiler E-401, air cooler A-401 on the rack top,
# reflux drum V-401 and reflux pumps P-401A/B
CAREA = dict(x=26.0, y=34.0, R=1.2, skirt=2.0, tl=18.0, head=0.6)
E401 = dict(tag="E-401", x0=30.5, cy=37.5, L=4.0, saddles=(1.0, 3.0), nin=1.4, nout=2.8)
AIRC = dict(tag="A-401", frames=(24.0, 30.0, 36.0, 42.0), x0=24.0, x1=42.0, y0=17.5, y1=22.5, fans=(27.0, 33.0, 39.0), in_x=26.0, out_x=40.0)
V401 = dict(tag="V-401", x=41.0, y=27.5, zc=3.0, R=0.9, L=4.6)
HUNG = {"150-PR-1511-A1A", "150-PR-1512-A1A"}       # reboiler loop: short legs on top of the reboiler, held by the column nozzles
P401 = dict(xw=45.0, ya=35.0, yb=31.0)

RING = (-37.5, 66.5, -9.5, 55.2)     # fire water ring main: x west, x east, y south, y north
TANKS = dict(R=4.0, H=8.0, bund=(49.5, 64.5, 28.0, 54.0), tanks={"T-501": (57.0, 36.0), "T-502": (57.0, 46.0)})
KPK = dict(x=5.0, y=33.0)
TK_IN = 1.3                          # the product inlet of a tank sits this far north of the tank axis
TK_OUT = {"T-501": -1.5, "T-502": -1.5}   # the transfer outlet sits this far north (negative: south) of the tank axis
XT, YW = 51.5, 24.75                 # transfer pumps P-501A/B (shaft along -y, casing face at y YW): pump A on this x, pump B 4.5 m east
PH = dict(x0=-4.0, x1=8.0, y0=6.0, y1=12.5, H=5.2, T=0.2)      # fire water pump house (12 x 6.5 m)
FWT = dict(x=-0.5, y=-0.5, R=3.2, H=5.0)                       # fire water tank T-701 south of the pump house
PAV_HOLES = {(2, 6)}                 # paving tile (row, column) left out where the fire water header goes down to the ring main
# Rack levels for a pipe of nominal size dn (pipe resting on the beam top)


def zt(tier, dn):
    return (5.0 if tier == 1 else 8.0) + SHOE + RADIUS[dn] + 0.005


# Architectural building: walls by key, endpoints (x, y); openings: (wall, t along wall, width, sill, height, kind)
BLD = (-34.0, -10.0, 5.0, 16.0)     # x0, x1, y0, y1  (24 x 11 m)
BLD_H = 5.5
WALLS = {
    "S": ((-34.0, 5.0), (-10.0, 5.0)), "N": ((-10.0, 16.0), (-34.0, 16.0)),
    "W": ((-34.0, 16.0), (-34.0, 5.0)), "E": ((-10.0, 5.0), (-10.0, 16.0)), "I": ((-22.0, 5.0), (-22.0, 16.0)),
}
OPENINGS = [
    ("S", 0.12, 1.0, 0.0, 2.1, "door"),            # control room door
    ("S", 0.78, 2.0, 0.0, 2.4, "door2"),           # MCC room double door 2.0 x 2.4
    ("S", 0.35, 1.6, 1.0, 1.2, "window"),
    ("N", 0.55, 1.6, 1.0, 1.2, "window"), ("N", 0.72, 1.6, 1.0, 1.2, "window"), ("N", 0.89, 1.6, 1.0, 1.2, "window"),
    ("W", 0.50, 1.6, 1.0, 1.2, "window"),
    ("I", 0.20, 1.0, 0.0, 2.1, "door"),            # control room to MCC room
    ("E", 7.0 / 11.0, 0.9, 4.05, 0.7, "pen"),      # cable tray penetration (MCC room east wall, z 4.4, y 12)
]

STYLE = {
    "civil": ("Civil - concrete", (0.66, 0.66, 0.66)),
    "trench": ("Civil - drain trench", (0.50, 0.50, 0.50)),
    "road": ("Civil - road", (0.40, 0.40, 0.42)),
    "steel": ("Structural - steel", (0.42, 0.50, 0.60)),
    "support": ("Piping - support steel", (0.30, 0.40, 0.30)),
    "grating": ("Structural - grating", (0.30, 0.36, 0.44)),
    "rail": ("Structural - railing", (0.55, 0.62, 0.72)),
    "wall": ("Architecture - wall", (0.90, 0.84, 0.70)),
    "roof": ("Architecture - roof slab", (0.84, 0.76, 0.62)),
    "door": ("Architecture - door", (0.55, 0.38, 0.22)),
    "window": ("Architecture - window", (0.62, 0.82, 0.95)),
    "pump": ("MEPI - pump", (0.10, 0.40, 0.85)),
    "motor": ("MEPI - motor", (0.85, 0.40, 0.05)),
    "hx": ("MEPI - heat exchanger", (0.30, 0.20, 0.70)),
    "vessel": ("MEPI - vessel", (0.10, 0.60, 0.65)),
    "board": ("MEPI - switchboard", (0.80, 0.35, 0.05)),
    "tray": ("Electrical - cable tray", (0.95, 0.60, 0.20)),
    "light": ("Electrical - luminaire", (1.00, 0.85, 0.40)),
    "sensor": ("Instrumentation - sensor", (0.60, 0.30, 0.80)),
    "space": ("Architecture - space", (0.95, 0.95, 0.80)),
    "blind": ("Piping - spectacle blind", (0.15, 0.15, 0.15)),
    "marker": ("Piping - battery limit marker", (1.00, 0.85, 0.00)),
    "gasket": ("Piping - gasket", (0.10, 0.10, 0.10)),
    "bolt": ("Piping - bolting", (0.22, 0.23, 0.26)),
    "wheel": ("Piping - handwheel", (0.80, 0.12, 0.10)),
    "actuator": ("Instrumentation - actuator", (0.18, 0.32, 0.55)),
    "guard": ("MEPI - guard", (0.95, 0.80, 0.10)),
    "shoe": ("Piping - pipe shoe", (0.32, 0.34, 0.36)),
    "paint": ("Equipment - painted steel", (0.62, 0.66, 0.70)),
    "insul": ("Equipment - insulation", (0.80, 0.82, 0.80)),
    "marker2": ("Civil - road marking", (0.92, 0.92, 0.88)),
    "fire": ("Fire - fire fighting", (0.85, 0.10, 0.10)),
    "safety": ("Safety - eye-wash", (0.10, 0.65, 0.25)),
    "pole": ("Electrical - lighting pole", (0.45, 0.47, 0.50)),
}
SKIP_TRUTH = ("IfcSpace", "IfcOpeningElement")   # products the converter (tools/ifc2glb.py) does not keep


# ---------------------------------------------------------------- vector helpers

def vadd(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def vsub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def vscale(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def vlen(a):
    return math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])


def vunit(a):
    n = vlen(a)
    return (a[0] / n, a[1] / n, a[2] / n)


def vcross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def perp(z):
    """A unit X axis perpendicular to z: horizontal for a horizontal z, world X for a vertical z."""
    if abs(z[2]) > 0.9999:
        return (1.0, 0.0, 0.0)
    return vunit((-z[1], z[0], 0.0))


def mid(a, b):
    return vscale(vadd(a, b), 0.5)


# ---------------------------------------------------------------- shapes (for the self-checks)

def shape_cyl(p0, a, length, r):
    return dict(t="cyl", p0=np.array(p0, float), a=np.array(a, float), L=float(length), r=float(r))


def shape_box(c, axes, half):
    return dict(t="box", c=np.array(c, float), ax=np.array(axes, float), h=np.array(half, float))


def shape_aabb(s):
    if s["t"] == "union":
        boxes = [shape_aabb(q) for q in s["parts"]]
        return np.min([b[0] for b in boxes], axis=0), np.max([b[1] for b in boxes], axis=0)
    if s["t"] == "cyl":
        p1 = s["p0"] + s["a"] * s["L"]
        ext = s["r"] * np.sqrt(np.maximum(0.0, 1.0 - s["a"] ** 2))
        return np.minimum(s["p0"], p1) - ext, np.maximum(s["p0"], p1) + ext
    ext = np.abs(s["ax"]).T @ s["h"]
    return s["c"] - ext, s["c"] + ext


def dist_point(p, s):
    """Distance from a point to the solid (0 inside)."""
    p = np.asarray(p, float)
    if s["t"] == "union":
        return min(dist_point(p, q) for q in s["parts"])
    if s["t"] == "cyl":
        d = p - s["p0"]
        ax = float(d @ s["a"])
        rad = float(np.linalg.norm(d - ax * s["a"]))
        return math.hypot(max(-ax, ax - s["L"], 0.0), max(rad - s["r"], 0.0))
    q = np.abs(s["ax"] @ (p - s["c"])) - s["h"]
    return float(np.linalg.norm(np.maximum(q, 0.0)))


def inside(pts, s, shrink):
    if s["t"] == "union":
        res = np.zeros(len(pts), bool)
        for q in s["parts"]:
            res |= inside(pts, q, shrink)
        return res
    if s["t"] == "cyl":
        d = pts - s["p0"]
        ax = d @ s["a"]
        rad = np.linalg.norm(d - np.outer(ax, s["a"]), axis=1)
        return (ax > shrink) & (ax < s["L"] - shrink) & (rad < s["r"] - shrink)
    loc = np.abs((pts - s["c"]) @ s["ax"].T)
    return np.all(loc < s["h"] - shrink, axis=1)


def sample_points(s):
    """Points on and in the solid, spaced about 5 cm along cylinders and 8 cm on boxes."""
    if s["t"] == "union":
        return np.concatenate([sample_points(q) for q in s["parts"]])
    if s["t"] == "cyl":
        n = max(2, int(s["L"] / 0.05) + 1)
        a = s["a"]
        u = np.cross(a, [0.0, 0.0, 1.0]) if abs(a[2]) < 0.99 else np.array([1.0, 0.0, 0.0])
        u = u / np.linalg.norm(u)
        v = np.cross(a, u)
        ring = [(0.0, 0.0)]
        for rr, k in ((s["r"], 16), (s["r"] * 0.5, 8)):
            for i in range(k):
                ang = 2 * math.pi * i / k
                ring.append((rr * math.cos(ang), rr * math.sin(ang)))
        ring = np.array(ring)
        t = np.linspace(0.0, s["L"], n)
        base = s["p0"][None, :] + t[:, None] * a[None, :]
        off = ring[:, 0:1] * u[None, :] + ring[:, 1:2] * v[None, :]
        return (base[:, None, :] + off[None, :, :]).reshape(-1, 3)
    h = s["h"]
    grids = [np.unique(np.concatenate([np.linspace(-h[i], h[i], max(2, int(2 * h[i] / 0.08) + 1)), [0.0]])) for i in range(3)]
    gx, gy, gz = np.meshgrid(*grids, indexing="ij")
    loc = np.stack([gx.ravel(), gy.ravel(), gz.ravel()], axis=1)
    on_face = np.any(np.isclose(np.abs(loc), h[None, :]), axis=1) | np.all(np.isclose(loc, 0.0), axis=1)
    return s["c"] + loc[on_face] @ s["ax"]


# ---------------------------------------------------------------- builder

class Plant:
    def __init__(self, seed: int):
        self.rnd = random.Random(seed)
        self.f = f = ifcopenshell.file(schema="IFC4")
        self.owner = f.createIfcOwnerHistory(
            f.createIfcPersonAndOrganization(f.createIfcPerson(None, "Synthetic", "Generator"),
                                             f.createIfcOrganization(None, "xray-ref", None)),
            f.createIfcApplication(f.createIfcOrganization(None, "xray-ref", None), "1", "make_process_plant_ifc",
                                   "mpp"),
            None, "ADDED", None, None, None, 0)
        unit = f.createIfcUnitAssignment([
            f.createIfcSIUnit(None, "LENGTHUNIT", None, "METRE"),
            f.createIfcSIUnit(None, "AREAUNIT", None, "SQUARE_METRE"),
            f.createIfcSIUnit(None, "VOLUMEUNIT", None, "CUBIC_METRE"),
        ])
        wcs = f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((0.0, 0.0, 0.0)), None, None)
        rot = math.radians(GEO["rot_deg"])
        # true north in the project frame: the project x axis is turned `rot` counter-clockwise from grid east (see IfcMapConversion)
        ctx = f.createIfcGeometricRepresentationContext(None, "Model", 3, 1e-5, wcs, f.createIfcDirection((math.sin(rot), math.cos(rot))))
        self.body = f.createIfcGeometricRepresentationSubContext(
            "Body", "Model", None, None, None, None, ctx, None, "MODEL_VIEW", None)
        self.origin = f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((0.0, 0.0, 0.0)), None, None)
        self.project = f.createIfcProject(self.guid(), self.owner, "Process Plant demo", None, None, None, None,
                                          [ctx], unit)
        crs = f.createIfcProjectedCRS(f"EPSG:{GEO['epsg']}", "WGS 84 / UTM zone 14N", "WGS84", None, "UTM", "14N",
                                      f.createIfcSIUnit(None, "LENGTHUNIT", None, "METRE"))
        f.createIfcMapConversion(ctx, crs, GEO["E"], GEO["N"], GEO["h"], math.cos(rot), math.sin(rot), 1.0)
        self.styles, self.rect_c, self.circ_c, self.hollow_c = {}, {}, {}, {}
        self.contained = {name: [] for name in STOREYS}
        self.aggregated = {name: [] for name in STOREYS}
        self.systems = {}          # service name -> (IfcDistributionSystemEnum, [elements])
        self.counts = Counter()
        self.storey_pl = {}
        self.storey = {}
        self.wall_el, self.wall_pl = {}, {}
        self.recs = []             # one record per product, for the checks and the truth file
        self.runs = []             # pipe runs
        self.trays = []            # cable tray runs
        self.nozzles = []
        self.tee_pairs = set()    # pairs of runs that meet at a tee (their pipes overlap there by design)
        self.nsup = Counter()
        self.schema_codes = self.load_schema()

    @staticmethod
    def load_schema():
        here = os.path.dirname(os.path.abspath(__file__))
        with open(os.path.join(here, "..", "web", "public", "classification", "default-schema.json"), encoding="utf-8") as fh:
            sch = json.load(fh)
        subs = {d["code"]: {s["code"] for s in d.get("subDisciplines", [])} for d in sch["disciplines"]}
        divs = {d["division"] for d in sch["masterformat"]["divisions"]}
        return subs, divs

    # ------------------------------------------------------------ basics
    def guid(self) -> str:
        return ifcopenshell.guid.compress("%032x" % self.rnd.getrandbits(128))

    def dir(self, v):
        return self.f.createIfcDirection(tuple(float(c) for c in v))

    def place(self, storey: str, p, z=(0.0, 0.0, 1.0), x=None):
        """Local placement in a storey frame; p is a global point."""
        a = self.f.createIfcAxis2Placement3D(
            self.f.createIfcCartesianPoint((float(p[0]), float(p[1]), float(p[2]) - STOREYS[storey])),
            self.dir(vunit(z)), self.dir(vunit(x if x is not None else perp(z))))
        return self.f.createIfcLocalPlacement(self.storey_pl[storey], a)

    def place_rel(self, rel, p, z, x):
        """Local placement relative to another placement (wall-local frames for openings, doors, windows)."""
        a = self.f.createIfcAxis2Placement3D(self.f.createIfcCartesianPoint(tuple(float(c) for c in p)),
                                             self.dir(vunit(z)), self.dir(vunit(x)))
        return self.f.createIfcLocalPlacement(rel, a)

    def style(self, key, transparency=0.0):
        name, rgb = STYLE[key] if key in STYLE else key
        if name not in self.styles:
            col = self.f.createIfcColourRgb(None, *rgb)
            rend = self.f.createIfcSurfaceStyleRendering(col, transparency, None, None, None, None, None, None, "FLAT")
            self.styles[name] = self.f.createIfcSurfaceStyle(name, "BOTH", [rend])
        return self.styles[name]

    def rect(self, w, d):
        k = (round(w, 4), round(d, 4))
        if k not in self.rect_c:
            self.rect_c[k] = self.f.createIfcRectangleProfileDef("AREA", None, None, k[0], k[1])
        return self.rect_c[k]

    def circ(self, r):
        k = round(r, 4)
        if k not in self.circ_c:
            self.circ_c[k] = self.f.createIfcCircleProfileDef("AREA", None, None, k)
        return self.circ_c[k]

    def solid(self, profile, depth, style_key, transparency=0.0):
        f = self.f
        sol = f.createIfcExtrudedAreaSolid(profile, self.origin, self.dir((0.0, 0.0, 1.0)), float(depth))
        f.createIfcStyledItem(sol, [self.style(style_key, transparency)], None)
        rep = f.createIfcShapeRepresentation(self.body, "Body", "SweptSolid", [sol])
        return f.createIfcProductDefinitionShape(None, None, [rep])

    # ---- items: several solids (cylinders, boxes, revolved heads and bends, prisms) in one product, each with its own style
    def axis2(self, p, z, x=None):
        zu = vunit(z)
        xu = vunit(x) if x is not None else perp(zu)
        return self.f.createIfcAxis2Placement3D(self.f.createIfcCartesianPoint(tuple(float(c) for c in p)), self.dir(zu), self.dir(xu))

    def hollow(self, r, ri):
        k = (round(r, 4), round(ri, 4))
        if k not in self.hollow_c:
            self.hollow_c[k] = self.f.createIfcCircleHollowProfileDef("AREA", None, None, k[0], round(k[0] - k[1], 4))
        return self.hollow_c[k]

    def item(self, spec):
        """One IfcRepresentationItem (a swept solid with its surface style) from an item spec of plant_geom."""
        f = self.f
        k = spec["k"]
        if k == "cyl":
            prof = self.hollow(spec["r"], spec["ri"]) if spec["ri"] else self.circ(spec["r"])
            sol = f.createIfcExtrudedAreaSolid(prof, self.axis2(spec["p"], spec["a"]), self.dir((0.0, 0.0, 1.0)), spec["L"])
        elif k == "box":
            sx, sy, sz = spec["s"]
            ax = spec["ax"] or ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
            base = vsub(spec["c"], vscale(ax[2], sz / 2))
            sol = f.createIfcExtrudedAreaSolid(self.rect(sx, sy), self.axis2(base, ax[2], ax[0]), self.dir((0.0, 0.0, 1.0)), sz)
        elif k == "rev":
            pts = [f.createIfcCartesianPoint((u, v)) for u, v in spec["prof"]]
            pts.append(pts[0])
            prof = f.createIfcArbitraryClosedProfileDef("AREA", None, f.createIfcPolyline(pts))
            e, a = spec["e"], spec["a"]
            pos = self.axis2(spec["p"], vcross(e, a), e)
            axis = f.createIfcAxis1Placement(f.createIfcCartesianPoint((0.0, 0.0, 0.0)), self.dir((0.0, 1.0, 0.0)))
            sol = f.createIfcRevolvedAreaSolid(prof, pos, axis, spec["ang"])
        elif k == "bend":
            d1, d2 = spec["d1"], spec["d2"]
            nrm = vunit(vsub(d2, vscale(d1, sum(a * b for a, b in zip(d1, d2)))))
            pos = self.axis2(spec["p"], d1, nrm)
            axis = f.createIfcAxis1Placement(f.createIfcCartesianPoint((spec["R"], 0.0, 0.0)), self.dir((0.0, 1.0, 0.0)))
            sol = f.createIfcRevolvedAreaSolid(self.circ(spec["r"]), pos, axis, spec["ang"])
        elif k == "prism":
            pts = [f.createIfcCartesianPoint(q) for q in spec["pts"]]
            pts.append(pts[0])
            prof = f.createIfcArbitraryClosedProfileDef("AREA", None, f.createIfcPolyline(pts))
            sol = f.createIfcExtrudedAreaSolid(prof, self.axis2(spec["p"], spec["n"], spec["u"]), self.dir((0.0, 0.0, 1.0)), spec["L"])
        else:
            raise ValueError(k)
        f.createIfcStyledItem(sol, [self.style(spec["st"], spec.get("tr", 0.0))], None)
        return sol

    def pset(self, el, name, props):
        f = self.f
        vals = []
        for k, v in props:
            if isinstance(v, bool):
                nv = f.createIfcBoolean(v)
            elif isinstance(v, (int, float)):
                nv = f.createIfcReal(float(v))
            else:
                nv = f.createIfcLabel(str(v))
            vals.append(f.createIfcPropertySingleValue(k, None, nv, None))
        ps = f.createIfcPropertySet(self.guid(), self.owner, name, None, vals)
        f.createIfcRelDefinesByProperties(self.guid(), self.owner, None, None, [el], ps)

    def make_shape(self, profile, depth, anchor, z, x):
        zu = vunit(z)
        xu = vunit(x) if x is not None else perp(zu)
        yu = vcross(zu, xu)
        if profile.is_a("IfcCircleProfileDef"):
            return shape_cyl(anchor, zu, depth, profile.Radius)
        w, d = profile.XDim, profile.YDim
        c = vadd(anchor, vscale(zu, depth / 2))
        return shape_box(c, [xu, yu, zu], (w / 2, d / 2, depth / 2))

    def elem(self, storey, cls, name, tag, obj_type, profile, depth, style, anchor=None, z=(0.0, 0.0, 1.0),
             x=None, predef=None, pset=None, props=(), service=None, pl=None, transparency=0.0,
             truth=None, alt=None, tags=(), cat="mepi", run=None, kind=None, items=None, shape=None):
        """One product: body extruded from the anchor along z (profile centred on the anchor).

        truth is the design-intent label "DISC/SUB/DIV" (see default-schema.json); alt lists the other codes a
        reasonable reviewer could give: {"subDiscipline": [...], "division": [...]}. Both go to the truth file only."""
        given_pl = pl is not None
        if pl is None:
            pl = self.place(storey, anchor, z, x)
        if items:
            reps = [self.f.createIfcShapeRepresentation(self.body, "Body", "SweptSolid", [self.item(sp) for sp in items])]
            repn = self.f.createIfcProductDefinitionShape(None, None, reps)
        else:
            repn = self.solid(profile, depth, style, transparency)
        kw = dict(GlobalId=self.guid(), OwnerHistory=self.owner, Name=name, ObjectType=obj_type,
                  ObjectPlacement=pl, Representation=repn)
        if tag is not None:
            kw["Tag"] = tag
        if predef is not None:
            kw["PredefinedType"] = predef
        el = self.f.create_entity(cls, **kw)
        if pset:
            self.pset(el, pset, list(props))
        self.counts[cls] += 1
        if cls != "IfcSpace":
            self.contained[storey].append(el)
        if service:
            self.systems.setdefault(service, (SERVICE_SYSTEM[service], []))[1].append(el)
        if items:
            if given_pl or cat == "skip":
                shape = None
            else:
                zu = vunit(z)
                xu = vunit(x) if x is not None else perp(zu)
                R = np.array([xu, vcross(zu, xu), zu]).T
                ls = [pg.local_shape(sp) for sp in items if sp.get("chk", True)]
                shape = pg.xform_shape(pg.shape_union(ls), anchor, R)
        else:
            shape = None if given_pl or cat == "skip" else self.make_shape(profile, depth, anchor, z, x)
        if cls in SKIP_TRUTH:
            truth = None
        elif truth is None:
            raise SystemExit(f"no truth label for {cls} {name}")
        rec = dict(el=el, gid=el.GlobalId, name=name, cls=cls, shape=shape, cat=cat, tags=set(tags), run=run,
                   kind=kind, truth=truth, alt=alt, aabb=shape_aabb(shape) if shape else None)
        self.recs.append(rec)
        return rec

    def group(self, service_or_name, system_enum, els):
        sysobj = self.f.createIfcDistributionSystem(self.guid(), self.owner, service_or_name, None, None, None,
                                                    system_enum)
        self.f.createIfcRelAssignsToGroup(self.guid(), self.owner, None, None, els, None, sysobj)

    def assign(self, recs, name, system_enum):
        self.group(name, system_enum, [r["el"] for r in recs])

    # ------------------------------------------------------------ spatial structure
    def spatial(self):
        f = self.f
        site_pl = f.createIfcLocalPlacement(None, self.origin)
        site = f.create_entity("IfcSite", GlobalId=self.guid(), OwnerHistory=self.owner, Name="Site",
                               ObjectPlacement=site_pl, CompositionType="ELEMENT",
                               RefLatitude=dms(GEO["lat"]), RefLongitude=dms(GEO["lon"]), RefElevation=GEO["h"])
        bld_pl = f.createIfcLocalPlacement(site_pl, self.origin)
        building = f.create_entity("IfcBuilding", GlobalId=self.guid(), OwnerHistory=self.owner,
                                   Name="Process Unit 100", ObjectPlacement=bld_pl, CompositionType="ELEMENT")
        f.createIfcRelAggregates(self.guid(), self.owner, None, None, self.project, [site])
        f.createIfcRelAggregates(self.guid(), self.owner, None, None, site, [building])
        self.building = building
        for name, z in STOREYS.items():
            pl = f.createIfcLocalPlacement(bld_pl, f.createIfcAxis2Placement3D(
                f.createIfcCartesianPoint((0.0, 0.0, z)), None, None))
            self.storey_pl[name] = pl
            self.storey[name] = f.create_entity("IfcBuildingStorey", GlobalId=self.guid(), OwnerHistory=self.owner,
                                                Name=name, ObjectPlacement=pl, CompositionType="ELEMENT",
                                                Elevation=float(z))
        f.createIfcRelAggregates(self.guid(), self.owner, None, None, building, list(self.storey.values()))

    # ------------------------------------------------------------ civil
    def civil(self):
        for ri, y in enumerate(range(-12, 54, int(TILE))):
            for ci, x in enumerate(range(-36, 66, int(TILE))):
                if (ri, ci) in PAV_HOLES:
                    continue
                self.elem(GRADE, "IfcSlab", f"Paving slab PAV-{ri + 1:02d}-{ci + 1:02d}", f"PAV-{ri + 1:02d}-{ci + 1:02d}",
                          "Paving (concrete)", self.rect(TILE, TILE), 0.3, "civil",
                          anchor=(x + TILE / 2, y + TILE / 2, -0.3), predef="BASESLAB", pset="Pset_SlabCommon",
                          props=[("Reference", "PAV-6"), ("IsExternal", True), ("LoadBearing", True)],
                          truth="CIV/PAV/32", cat="ground")
        self.elem(GRADE, "IfcSlab", "Perimeter road south", "ROAD-S", "Road (concrete)", self.rect(90.0, 4.0), 0.4,
                  "road", anchor=(21.0, -16.0, -0.4), predef="BASESLAB", pset="Pset_SlabCommon",
                  props=[("Reference", "RD-1"), ("IsExternal", True), ("LoadBearing", True)],
                  truth="CIV/PAV/32", cat="ground")
        self.elem(GRADE, "IfcSlab", "Perimeter road east", "ROAD-E", "Road (concrete)", self.rect(4.0, 52.0), 0.4,
                  "road", anchor=(70.0, 10.0, -0.4), predef="BASESLAB", pset="Pset_SlabCommon",
                  props=[("Reference", "RD-2"), ("IsExternal", True), ("LoadBearing", True)],
                  truth="CIV/PAV/32", cat="ground")
        for i in range(10):
            x = i * BAY
            self.elem(GRADE, "IfcBuildingElementProxy", f"Drain trench DT-{i + 1:02d}", f"DT-{i + 1:02d}",
                      "Drain trench (concrete channel)", self.rect(BAY, 0.6), 0.3, "trench",
                      anchor=(x + BAY / 2, -6.0, -0.3), pset="Pset_DrainTrenchCommon",
                      props=[("Reference", "DT"), ("Width", 0.6), ("Depth", 0.3), ("Medium", "Process drain")],
                      truth="CIV/DRN/33", cat="ground")

    def footing(self, x, y, w, d, tag, equipment=False, tags=()):
        name = f"Equipment foundation {tag}" if equipment else f"Footing {tag}"
        otype = f"Equipment foundation {w:.1f} x {d:.1f} m" if equipment else f"Pad footing {w:.1f} x {d:.1f} m"
        # a footing under rack or platform steel is structural; a base under equipment is civil (schema: CIV FND)
        self.elem(GRADE, "IfcFooting", name, f"F-{tag}", otype,
                  self.rect(w, d), 0.7, "civil", anchor=(x, y, -0.3), predef="PAD_FOOTING",
                  pset="Pset_FootingCommon", props=[("ConcreteGrade", "C32/40"), ("Reference", tag)],
                  truth="CIV/FND/03" if equipment else "STR/FND/03", cat="ground", tags=(tag,))

    # ------------------------------------------------------------ structural
    def structural(self):
        for x in COL_X:
            for y in ROW_Y:
                tag = f"RC-{COL_X.index(x):02d}{'A' if y == ROW_Y[0] else 'B'}"
                self.elem(GRADE, "IfcColumn", f"Rack column {tag}", tag, "UC 305x305x97", self.rect(0.305, 0.305),
                          8.0, "steel", anchor=(x, y, 0.0), predef="COLUMN",
                          pset="Pset_ColumnCommon", props=[("Reference", "UC 305x305x97"), ("LoadBearing", True)],
                          truth="STR/COL/05", cat="struct")
                self.footing(x, y, 0.8, 0.8, tag)
        bays = [(COL_X[i], COL_X[i + 1]) for i in range(len(COL_X) - 1)]    # first bay is the 5 m battery-limit bay
        for tier, z_top, storey in ((1, 5.0, T1), (2, 8.0, T2)):
            zc = z_top - 0.23
            for y in ROW_Y:
                for b, (x0, x1) in enumerate(bays):
                    tag = f"B-T{tier}-{'A' if y == ROW_Y[0] else 'B'}{b + 1:02d}"
                    self.elem(storey, "IfcBeam", f"Tier {tier} beam X {tag}", tag, "UB 457x191x67",
                              self.rect(0.19, 0.46), x1 - x0, "steel", anchor=(x0, y, zc), z=(1.0, 0.0, 0.0),
                              predef="BEAM", pset="Pset_BeamCommon",
                              props=[("Reference", "UB 457x191x67"), ("Span", x1 - x0), ("LoadBearing", True)],
                              truth="STR/BEM/05", cat="struct")
            for i, x in enumerate(COL_X):
                tag = f"B-T{tier}-X{i + 1:02d}"
                self.elem(storey, "IfcBeam", f"Tier {tier} cross beam {tag}", tag, "UB 457x191x67",
                          self.rect(0.19, 0.46), ROW_Y[1] - ROW_Y[0], "steel", anchor=(x, ROW_Y[0], zc),
                          z=(0.0, 1.0, 0.0), predef="BEAM", pset="Pset_BeamCommon",
                          props=[("Reference", "UB 457x191x67"), ("Span", ROW_Y[1] - ROW_Y[0]), ("LoadBearing", True)],
                          truth="STR/BEM/05", cat="struct")
        for b, (x0, x1) in enumerate(bays):
            tag = f"ST-{b + 1:02d}"
            self.elem(GRADE, "IfcBeam", f"Longitudinal strut {tag}", tag, "RHS 200x300", self.rect(0.2, 0.3), x1 - x0,
                      "steel", anchor=(x0, 20.0, 2.5), z=(1.0, 0.0, 0.0), predef="BEAM",
                      pset="Pset_BeamCommon", props=[("Reference", "RHS 200x300"), ("Span", x1 - x0)],
                      truth="STR/BEM/05", cat="struct")
        for y in ROW_Y:
            for b, (x0, x1) in enumerate(bays):
                p0, p1 = (x0, y, 0.3), (x1, y, 4.77)
                if b % 2:
                    p0, p1 = (p1[0], y, p0[2]), (p0[0], y, p1[2])
                tag = f"BR-{'A' if y == ROW_Y[0] else 'B'}{b + 1:02d}"
                self.elem(GRADE, "IfcMember", f"Rack bracing {tag}", tag, "CHS 150x150", self.rect(0.15, 0.15),
                          vlen(vsub(p1, p0)), "steel", anchor=p0, z=vsub(p1, p0), predef="BRACE",
                          pset="Pset_MemberCommon", props=[("Reference", "SHS 150x150"), ("LoadBearing", True)],
                          truth="STR/BRC/05", cat="struct")
        self.platform()

    def platform(self):
        px0, px1, py0, py1 = 24.0, 36.0, 24.5, 28.5
        for x in (px0, 30.0, px1):
            for y in (py0, py1):
                tag = f"PC-{int(x)}{int(y)}"
                self.elem(GRADE, "IfcColumn", f"Platform column {tag}", tag, "SHS 300x300", self.rect(0.3, 0.3), 3.2,
                          "steel", anchor=(x, y, 0.0), predef="COLUMN", pset="Pset_ColumnCommon",
                          props=[("Reference", "SHS 300x300"), ("LoadBearing", True)], truth="STR/COL/05", cat="struct")
                self.footing(x, y, 0.8, 0.8, tag)
        for y in (py0, py1):
            self.elem(PLAT, "IfcBeam", f"Platform beam {y:.0f}", f"PB-{y:.0f}", "UB 305x165x40", self.rect(0.165, 0.305),
                      px1 - px0, "steel", anchor=(px0, y, 3.2), z=(1.0, 0.0, 0.0), predef="BEAM",
                      pset="Pset_BeamCommon", props=[("Reference", "UB 305x165x40"), ("Span", px1 - px0)],
                      truth="STR/BEM/05", cat="struct")
        for x in (px0, 30.0, px1):
            self.elem(PLAT, "IfcBeam", f"Platform cross beam {x:.0f}", f"PX-{x:.0f}", "UB 305x165x40",
                      self.rect(0.165, 0.305), py1 - py0, "steel", anchor=(x, py0, 3.2), z=(0.0, 1.0, 0.0),
                      predef="BEAM", pset="Pset_BeamCommon", props=[("Reference", "UB 305x165x40"), ("Span", py1 - py0)],
                      truth="STR/BEM/05", cat="struct")
        for i in range(6):
            for j in range(2):
                cx, cy = px0 + 1 + 2 * i, py0 + 1 + 2 * j
                tag = f"GP-{i + 1}{j + 1}"
                self.elem(PLAT, "IfcSlab", f"Grating panel {tag}", tag, "Steel grating 2.0 x 2.0", self.rect(2.0, 2.0),
                          0.1, "grating", anchor=(cx, cy, 3.4), predef="FLOOR", pset="Pset_SlabCommon",
                          props=[("Reference", "GRT-25"), ("LoadBearing", True), ("IsExternal", False)],
                          truth="STR/SLB/05", cat="struct")
        rail_h = 1.0
        rails = []
        for i in range(6):
            rails.append(((px0 + 2 * i, py1, 4.0), (1.0, 0.0, 0.0), 2.0))
            rails.append(((px0 + 2 * i, py0, 4.0), (1.0, 0.0, 0.0), 2.0))
        rails.append(((px1, py0, 4.0), (0.0, 1.0, 0.0), 2.0))
        rails.append(((px1, py0 + 2, 4.0), (0.0, 1.0, 0.0), 2.0))
        rails.append(((px0, py0, 4.0), (0.0, 1.0, 0.0), 1.5))
        rails.append(((px0, py0 + 2.5, 4.0), (0.0, 1.0, 0.0), 1.5))
        for k, (p, d, length) in enumerate(rails):
            tag = f"RL-{k + 1:02d}"
            self.elem(PLAT, "IfcRailing", f"Platform railing {tag}", tag, "Handrail 1.0 m", self.rect(0.05, rail_h),
                      length, "rail", anchor=p, z=d, predef=None, pset="Pset_RailingCommon",
                      props=[("Height", rail_h), ("Reference", "RL-1")], truth="ARC/STA/05", cat="struct")
        # stair from grade (x 20) up to the platform edge at x 24
        p0, p1 = (20.0, 26.5, 0.0), (px0, 26.5, 3.5)
        self.elem(PLAT, "IfcStair", "Platform stair ST-01", "ST-01", "Straight stair 1.0 m", self.rect(1.0, 0.3),
                  vlen(vsub(p1, p0)), "steel", anchor=p0, z=vsub(p1, p0), predef="STRAIGHT_RUN_STAIR",
                  pset="Pset_StairCommon", props=[("NumberOfRiser", 12), ("RiserHeight", 0.29), ("Width", 1.0)],
                  truth="ARC/STA/05", cat="struct")

    # ------------------------------------------------------------ architectural
    def control_building(self):
        H, T = BLD_H, 0.3
        wall_el = {}
        for key, (q0, q1) in WALLS.items():
            p0, p1 = (q0[0], q0[1], 0.0), (q1[0], q1[1], 0.0)
            L = vlen(vsub(p1, p0))
            x = vunit(vsub(p1, p0))
            partition = key == "I"
            rec = self.elem(GRADE, "IfcWall", f"Control building wall {key}", f"W-{key}",
                            "Block partition 300 mm" if partition else "Masonry 300 mm",
                            self.rect(L, T), H, "wall", anchor=mid(p0, p1), z=(0.0, 0.0, 1.0), x=x,
                            predef="STANDARD", pset="Pset_WallCommon",
                            props=[("IsExternal", not partition), ("LoadBearing", not partition), ("FireRating", "EI30")],
                            truth="ARC/WAL/04" if partition else "STR/WLS/04", cat="bldg", tags=(f"W-{key}",))
            wall_el[key] = (rec["el"], L, x)
            self.wall_pl[key] = rec["el"].ObjectPlacement
        for n, (key, t, w, sill, h, kind) in enumerate(OPENINGS):
            el, L, x = wall_el[key]
            ox = (t - 0.5) * L
            wpl = self.wall_pl[key]
            frame_z, frame_x = (0.0, 1.0, 0.0), (1.0, 0.0, 0.0)
            ocenter = sill + h / 2
            opl = self.place_rel(wpl, (ox, -0.6, ocenter), frame_z, frame_x)
            op = self.f.create_entity("IfcOpeningElement", GlobalId=self.guid(), OwnerHistory=self.owner,
                                      Name=f"Opening OP-{n + 1:02d}", ObjectType="Opening",
                                      ObjectPlacement=opl, Representation=self.solid(self.rect(w, h), 1.2, "wall"),
                                      PredefinedType="OPENING")
            self.f.createIfcRelVoidsElement(self.guid(), self.owner, None, None, el, op)
            self.contained[GRADE].append(op)
            self.counts["IfcOpeningElement"] += 1
            self.recs.append(dict(el=op, gid=op.GlobalId, name=op.Name, cls="IfcOpeningElement", shape=None, cat="skip",
                                  tags=set(), run=None, kind=None, truth=None, alt=None, aabb=None))
            body_pl = self.place_rel(wpl, (ox, -0.05, ocenter), frame_z, frame_x)
            if kind in ("door", "door2"):
                tag = f"D-{n + 1:02d}"
                otype = "Double leaf 2.0 x 2.4 m" if kind == "door2" else "Single leaf 1.0 m"
                door = self.elem(GRADE, "IfcDoor", f"Door {tag}", tag, otype, self.rect(w, h), 0.1, "door",
                                 pl=body_pl, predef="DOOR", pset="Pset_DoorCommon",
                                 props=[("FireRating", "FD30"), ("IsExternal", key in ("S", "E")), ("Reference", "D-90")],
                                 truth="ARC/DOR/08", cat="skip")
                self.f.createIfcRelFillsElement(self.guid(), self.owner, None, None, op, door["el"])
            elif kind == "window":
                tag = f"WIN-{n + 1:02d}"
                win = self.elem(GRADE, "IfcWindow", f"Window {tag}", tag, "Double glazing 1.6 x 1.2", self.rect(w, h),
                                0.1, "window", pl=body_pl, predef="WINDOW", pset="Pset_WindowCommon",
                                props=[("GlazingAreaFraction", 0.8), ("IsExternal", key != "I"), ("Reference", "W-16")],
                                truth="ARC/WIN/08", cat="skip")
                self.f.createIfcRelFillsElement(self.guid(), self.owner, None, None, op, win["el"])
        # floor, roof, spaces
        cx, cy = (BLD[0] + BLD[1]) / 2, (BLD[2] + BLD[3]) / 2
        bw, bd = BLD[1] - BLD[0], BLD[3] - BLD[2]
        self.elem(GRADE, "IfcSlab", "Control building floor", "FL-CB", "Floor slab 200 mm", self.rect(bw, bd), 0.2,
                  "civil", anchor=(cx, cy, 0.0), predef="FLOOR", pset="Pset_SlabCommon",
                  props=[("IsExternal", False), ("LoadBearing", True)], truth="STR/SLB/03",
                  alt={"subDiscipline": ["FND"], "division": []}, cat="bldg")
        self.elem(GRADE, "IfcSlab", "Control building roof", "RF-CB", "Roof slab 250 mm", self.rect(bw, bd), 0.25,
                  "roof", anchor=(cx, cy, H), predef="ROOF", pset="Pset_SlabCommon",
                  props=[("IsExternal", True), ("LoadBearing", True)], truth="STR/SLB/03",
                  alt={"subDiscipline": [], "division": ["07"]}, cat="bldg")
        spaces = []
        for name, sx, tag in (("Control room", -28.0, "SP-CR"), ("MCC room", -16.0, "SP-MCC")):
            sp = self.elem(GRADE, "IfcSpace", name, None, name, self.rect(11.7, bd - 0.3), H - 0.3, "space",
                           anchor=(sx, cy, 0.0), predef="SPACE", pset="Pset_SpaceCommon",
                           props=[("Reference", tag), ("OccupancyType", "Office" if "Control" in name else "Electrical")],
                           transparency=0.85, cat="skip")
            spaces.append(sp["el"])
        self.f.createIfcRelAggregates(self.guid(), self.owner, None, None, self.storey[GRADE], spaces)
        self.aggregated[GRADE] += spaces

    def electrical_rooms(self):
        # MCC line-up along the east wall of the MCC room; the cable tray lands on its top
        self.elem(GRADE, "IfcElectricDistributionBoard", "MCC panel MCC-101 (415 V)", "MCC-101",
                  "Motor control centre 415 V", self.rect(0.8, 5.0), 2.2, "board", anchor=(-10.6, 12.0, 0.2),
                  predef="MOTORCONTROLCENTRE", pset="Pset_ElectricDistributionBoardTypeCommon",
                  props=[("Voltage", 415.0), ("RatedCurrent", 400.0), ("System", "Electrical - MCC")],
                  truth="ELE/PWR/26", tags=("MCC-101",))
        self.elem(GRADE, "IfcElectricDistributionBoard", "Lighting panel LP-101", "LP-101", "Lighting panel 230 V",
                  self.rect(0.6, 0.3), 1.8, "board", anchor=(-33.3, 15.55, 0.2), predef="DISTRIBUTIONBOARD",
                  pset="Pset_ElectricDistributionBoardTypeCommon",
                  props=[("Voltage", 230.0), ("RatedCurrent", 63.0), ("System", "Lighting")], truth="ELE/PWR/26")

    # ------------------------------------------------------------ equipment (bodies, foundations, nozzles)
    def nozzle(self, equip, p, n, dn, service, line, label, length=None, rec_kind="nozzle", truth=None):
        """A flanged nozzle on an equipment surface point p, pointing along n. Returns the free end of the flange."""
        L = length or NOZ_LEN
        rn = max(RADIUS[dn] * 1.12, 0.05)
        rf = max(RADIUS[dn] * 1.75, 0.09)
        nn = vunit(n)
        start = vsub(p, vscale(nn, NOZ_IN))
        sub = "UTL" if service in UTILITY else "PRC"
        NS = (f"Fitting - {service}", tuple(c * 0.8 for c in SERVICE_RGB[service]))
        items = [pg.cyl((0, 0, 0), (0, 0, 1), L, rn, NS), pg.cyl((0, 0, L - 0.045), (0, 0, 1), 0.045, rf, NS),
]
        rec = self.elem(GRADE, "IfcPipeFitting", f"Nozzle {label} on {equip}", f"{equip}/{label}", f"Nozzle flange DN{dn}",
                        None, None, None, anchor=start, z=nn, predef="CONNECTOR", pset="Pset_PipeFittingTypeCommon",
                        props=[("NominalDiameter", float(dn)), ("Material", "Carbon steel"), ("LineNumber", line),
                               ("Rating", "ASME 150 RF")],
                        service=service, truth=truth or f"PIP/{sub}/40",
                        alt=None if truth and truth.startswith("FPR") else
                        {"subDiscipline": [{"P": "PMP", "E": "HTX", "V": "VES", "T": "VES", "A": "HTX", "K": "PMP"}[equip[0]]], "division": []},
                        tags=(equip, line), kind="nozzle", items=items)
        self.nozzles.append((rec, equip, p))
        return vadd(p, vscale(nn, L - NOZ_IN))

    def equipment(self):
        self.nz = {}      # (equipment tag, nozzle label) -> free end point
        X, Y, Z = (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)
        for grp, g in PUMP_GROUPS.items():
            xw = g["xw"]
            for suffix, y in (("A", g["ya"]), ("B", g["yb"])):
                tag = f"P-{grp}{suffix}"
                kw = 55.0 if suffix == "A" else 37.0
                self.footing(xw + 1.5, y, 4.0, 1.6, tag, equipment=True)
                bp = [pg.box((0, s * 0.43, 0.15), (3.3, 0.14, 0.3), "steel") for s in (-1, 1)]
                bp += [pg.box((-1.4 + 0.7 * k, 0, 0.12), (0.1, 0.72, 0.24), "steel") for k in range(5)]
                bp.append(pg.box((0, 0, 0.28), (3.3, 1.0, 0.04), "steel"))
                self.elem(GRADE, "IfcBuildingElementProxy", f"Pump baseplate {tag}", f"BP-{tag}", "Pump baseplate 3.3 x 1.0 m",
                          None, None, None, anchor=(xw + 1.5, y, ZF), pset="Pset_BuildingElementProxyCommon",
                          props=[("Reference", f"BP-{tag}")], truth="PIP/PMP/43",
                          alt={"subDiscipline": ["EQP", "SUP"], "division": ["05"]}, tags=(tag,), kind="equip", items=bp)
                pump = [pg.cyl((0, 0, 0), X, 0.8, PUMP_R, "pump"),
                        pg.cyl((0.72, 0, 0), X, 0.1, PUMP_R + 0.05, "pump"),
                        pg.cyl((0.8, 0, 0), X, 0.1, 0.33, "pump"),
                        pg.cyl((0.9, 0, 0), X, 0.4, 0.17, "pump"),
                        pg.cyl((1.3, 0, 0), X, 0.1, 0.12, "pump"),
                        pg.box((0.4, 0, -0.35), (0.4, 0.3, 0.1), "pump"),
                        pg.box((1.1, 0, -0.28), (0.3, 0.22, 0.24), "pump")]
                self.elem(GRADE, "IfcPump", f"Pump {tag}", tag, "End-suction centrifugal pump", None, None, None,
                          anchor=(xw, y, PUMP_ZS), z=(0.0, 0.0, 1.0), x=X, predef="ENDSUCTION",
                          pset="Pset_PumpCommon", props=[("Duty kW", kw), ("Medium", "Crude / cooling water"),
                                                         ("Reference", tag)],
                          truth="PIP/PMP/43", tags=(tag,), kind="equip", items=pump)
                guard = [pg.box((0.2, 0, 0.0), (0.5, 0.36, 0.34), "guard")]
                guard += [pg.box((0.1 + 0.2 * i, s * 0.14, -0.285), (0.03, 0.03, 0.23), "guard") for i in range(2) for s in (-1, 1)]
                self.elem(GRADE, "IfcBuildingElementProxy", f"Coupling guard CG-{tag[2:]}", f"CG-{tag[2:]}", "Coupling guard",
                          None, None, None, anchor=(xw + 1.35, y, PUMP_ZS), pset="Pset_BuildingElementProxyCommon",
                          props=[("Reference", f"CG-{tag[2:]}")], truth="PIP/PMP/43",
                          alt={"subDiscipline": ["EQP", "SUP"], "division": []}, tags=(tag,), kind="equip", items=guard)
                motor = [pg.cyl((0, 0, 0), X, 1.1, PUMP_R, "motor"), pg.cyl((1.1, 0, 0), X, 0.2, 0.36, "motor"),
                         pg.box((0.5, -0.5, 0.05), (0.3, 0.22, 0.26), "motor"),
                         pg.box((0.25, 0, -0.35), (0.3, 0.7, 0.1), "motor"), pg.box((0.85, 0, -0.35), (0.3, 0.7, 0.1), "motor")]
                self.elem(GRADE, "IfcElectricMotor", f"Motor M-{tag[2:]}", f"M-{tag[2:]}", "Motor 3-phase 415 V", None, None, None,
                          anchor=(xw + PUMP_MX, y, PUMP_ZS), z=(0.0, 0.0, 1.0), x=X, predef="INDUCTION",
                          pset="Pset_ElectricMotorCommon", props=[("Voltage", 415.0), ("Driver", tag)], truth="PIP/PMP/43",
                          alt={"subDiscipline": [], "division": ["26"]}, tags=(tag,), kind="equip", items=motor)
        for e in (E201, E202):
            tag, x0, cy = e["tag"], e["x0"], e["cy"]
            self.footing(x0 + HX_L / 2 - 0.3, cy, HX_L + 0.9, 1.8, tag, equipment=True)
            ZB = HX_ZC - HX_R
            shell = [pg.cyl((0, 0, 0), X, HX_L, HX_R, "hx"), pg.cyl((0, 0, 0), X, 0.09, HX_R + 0.14, "hx"),
                     pg.cyl((HX_L - 0.09, 0, 0), X, 0.09, HX_R + 0.1, "hx"),
                     pg.rev(pg.head_profile(HX_R, 0.25, 6), (HX_L, 0, 0), X, Z, "hx")]
            self.elem(GRADE, "IfcHeatExchanger", f"Heat exchanger {tag}", tag, "Shell and tube heat exchanger", None, None, None,
                      anchor=(x0, cy, HX_ZC), z=(0.0, 0.0, 1.0), x=X, predef="SHELLANDTUBE",
                      pset="Pset_HeatExchangerCommon", props=[("Duty kW", 1200.0), ("Reference", tag)],
                      truth="PIP/HTX/42", tags=(tag,), kind="equip", items=shell)
            chan = [pg.cyl((0, 0, 0), X, 0.6, HX_CH_R, "hx"), pg.cyl((0.5, 0, 0), X, 0.1, HX_CH_R + 0.11, "hx"),
                    pg.rev(pg.head_profile(HX_CH_R, 0.28, 6), (0, 0, 0), (-1.0, 0.0, 0.0), Z, "hx")]
            self.elem(GRADE, "IfcBuildingElementProxy", f"Exchanger channel {tag}", f"CH-{tag}", "Channel (front head)",
                      None, None, None, anchor=(x0 - 0.6, cy, HX_ZC), z=(0.0, 0.0, 1.0), x=X,
                      pset="Pset_BuildingElementProxyCommon", props=[("Reference", f"CH-{tag}")],
                      truth="PIP/HTX/42", tags=(tag,), kind="equip", items=chan)
            for k, xs in enumerate(x0 + dx for dx in e["saddles"]):
                sad = [pg.box((0, 0, 0.015), (0.5, 1.0, 0.03), "steel"), pg.box((0, 0, (ZB - ZF) / 2), (0.3, 0.8, ZB - ZF), "steel"),
                       pg.box((0, 0, (ZB - ZF) - 0.015), (0.34, 0.5, 0.03), "steel")]
                self.elem(GRADE, "IfcBuildingElementProxy", f"Exchanger saddle {tag}-{k + 1}", f"SD-{tag}-{k + 1}",
                          "Saddle support", None, None, None, anchor=(xs, cy, ZF), pset="Pset_BuildingElementProxyCommon",
                          props=[("Reference", f"SD-{tag}")],
                          truth="PIP/HTX/42", alt={"subDiscipline": ["SUP"], "division": ["05", "40"]},
                          tags=(tag,), kind="equip", items=sad)
        for n, (tag, (x, y)) in enumerate((("V-301", V301), ("V-302", V302))):
            self.footing(x, y, 3.2, 3.2, tag, equipment=True)
            skirt = [pg.cyl((0, 0, 0), Z, SKIRT_TOP - ZF, DRUM_R, "vessel", ri=DRUM_R - 0.012),
                     pg.cyl((0, 0, 0), Z, 0.05, DRUM_R + 0.22, "vessel", ri=DRUM_R - 0.1)]
            skirt += [dict(pg.box((math.cos(a) * (DRUM_R + 0.1), math.sin(a) * (DRUM_R + 0.1), 0.2), (0.1, 0.1, 0.4), "vessel",
                                  ax=[(math.cos(a), math.sin(a), 0), (-math.sin(a), math.cos(a), 0), Z]), chk=False)
                      for a in [math.pi / 4 + k * math.pi / 2 for k in range(4)]]
            skirt.append(dict(pg.cyl((0, 0, 0), Z, SKIRT_TOP - ZF, DRUM_R, "vessel"), chk=True, st="vessel", hidden=True))
            skirt = [sp for sp in skirt if not sp.get("hidden")]
            self.elem(GRADE, "IfcBuildingElementProxy", f"Vessel skirt {tag}", f"SK-{tag}", "Vessel skirt",
                      None, None, None, anchor=(x, y, ZF), pset="Pset_BuildingElementProxyCommon",
                      props=[("Reference", f"SK-{tag}")], truth="PIP/VES/43",
                      alt={"subDiscipline": [], "division": ["05"]}, tags=(tag,), kind="equip", items=skirt)
            hd = DRUM_R / 2
            vessel = [pg.cyl((0, 0, SKIRT_TOP), Z, SHELL_TOP - SKIRT_TOP, DRUM_R, "vessel"),
                      pg.rev(pg.head_profile(DRUM_R, hd, 8), (0, 0, SHELL_TOP), Z, X, "vessel"),
                      pg.rev(pg.head_profile(DRUM_R, hd, 8, below=True), (0, 0, SKIRT_TOP), Z, X, "vessel"),
                      pg.cyl((0, -DRUM_R + 0.05, 3.2), (0, -1, 0), 0.25, 0.25, "vessel"),
                      pg.cyl((0, -DRUM_R - 0.2, 3.2), (0, -1, 0), 0.05, 0.32, "vessel")]
            self.elem(GRADE, "IfcTank", f"Vessel {tag}", tag, "Vertical drum", None, None, None,
                      anchor=(x, y, 0.0), z=(0.0, 0.0, 1.0), x=X, predef="VESSEL", pset="Pset_TankCommon",
                      props=[("Volume m3", 22.6), ("Reference", tag), ("Heads", "2:1 elliptical")], truth="PIP/VES/43",
                      tags=(tag,), kind="equip", items=vessel)
            # level transmitter on the shell (north side)
            self.instrument(GRADE, "LT", f"LT-{3001 + n}", f"Level transmitter LT-{3001 + n} on {tag}", (x, y - DRUM_R, 4.0),
                            (0.0, -1.0, 0.0), "LEVELSENSOR", "Level transmitter", [("Range", "0-5 m")], tags=(tag,))

    # ------------------------------------------------------------ the column area: T-401 with platforms, E-401, A-401, V-401, P-401A/B
    def ladder_items(self, h, st="rail", w=0.5, cage_from=2.3):
        """Items of a vertical ladder with a safety cage in a local frame: origin at the foot, z up, x pointing away from the wall."""
        its = [pg.box((0, s * w / 2, h / 2), (0.05, 0.05, h), st) for s in (-1, 1)]
        for k in range(int(h / 0.3)):
            its.append(pg.box((0, 0, 0.3 + 0.3 * k), (0.03, w, 0.03), st))
        z = cage_from
        while z < h - 0.1:
            its.append(pg.cyl((0.38, 0, z), (0, 0, 1), 0.02, 0.4, st, ri=0.385))
            z += 0.9
        for a in (-65, -25, 25, 65):
            ar = math.radians(a)
            its.append(pg.box((0.38 + 0.4 * math.cos(ar), 0.4 * math.sin(ar), cage_from + (h - cage_from - 0.1) / 2), (0.025, 0.025, h - cage_from - 0.1), st))
        return its

    def column_area(self):
        N = self.nz
        X, Y, Z = (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)
        cx, cy = CAREA["x"], CAREA["y"]
        R, SKT, TLT, HD = CAREA["R"], CAREA["skirt"], CAREA["tl"], CAREA["head"]
        tag = "T-401"
        self.footing(cx, cy, 4.4, 4.4, tag, equipment=True)
        skirt = [pg.cyl((0, 0, 0), Z, SKT - ZF, R, "vessel", ri=R - 0.014), pg.cyl((0, 0, 0), Z, 0.06, R + 0.25, "vessel", ri=R - 0.12)]
        for k in range(8):
            a = k * math.pi / 4
            skirt.append(dict(pg.box(((R + 0.12) * math.cos(a), (R + 0.12) * math.sin(a), 0.25), (0.12, 0.12, 0.5), "vessel",
                                     ax=[(math.cos(a), math.sin(a), 0), (-math.sin(a), math.cos(a), 0), Z]), chk=False))
        self.elem(GRADE, "IfcBuildingElementProxy", f"Column skirt {tag}", f"SK-{tag}", "Column skirt", None, None, None,
                  anchor=(cx, cy, ZF), pset="Pset_BuildingElementProxyCommon", props=[("Reference", f"SK-{tag}")],
                  truth="PIP/VES/43", alt={"subDiscipline": [], "division": ["05"]}, tags=(tag,), kind="equip", items=skirt)
        body = [pg.cyl((0, 0, SKT), Z, TLT - SKT, R, "vessel"),
                pg.rev(pg.head_profile(R, HD, 8), (0, 0, TLT), Z, X, "vessel"),
                pg.rev(pg.head_profile(R, HD, 8, below=True), (0, 0, SKT), Z, X, "vessel")]
        for z, ang in ((7.0, 270), (13.0, 90)):          # manways above the platforms
            ar = math.radians(ang)
            d = (math.cos(ar), math.sin(ar), 0)
            body += [pg.cyl((d[0] * (R - 0.05), d[1] * (R - 0.05), z), d, 0.35, 0.28, "vessel"),
                     pg.cyl((d[0] * (R + 0.3), d[1] * (R + 0.3), z), d, 0.06, 0.36, "vessel")]
        for k in range(2):                                # lifting lugs on the top head
            body.append(pg.box((0.55 * (1 if k else -1), 0, TLT + 0.38), (0.06, 0.4, 0.12), "vessel"))
        self.elem(GRADE, "IfcTank", f"Column {tag}", tag, "Distillation column", None, None, None, anchor=(cx, cy, 0.0), z=Z, x=X,
                  predef="VESSEL", pset="Pset_TankCommon",
                  props=[("Volume m3", 60.0), ("Reference", tag), ("Heads", "2:1 elliptical"), ("Trays", 24.0)],
                  truth="PIP/VES/43", alt={"subDiscipline": ["EQP"], "division": []}, tags=(tag,), kind="equip", items=body)
        # platforms every 6 m, each with a gap where the ladder from below comes through, and a ladder from each to the next
        LAD_ANG = (200.0, 20.0, 200.0)
        PL_Z = (6.0, 12.0, TLT)
        for i, z in enumerate(PL_Z):
            storey = T1 if z < 8.0 else T2
            gap = LAD_ANG[i]
            a0, a1 = gap + 22.0, gap - 22.0 + 360.0
            n = 18
            ro, ri_ = R + 1.0, R + 0.05
            outer = [(ro * math.cos(math.radians(a0 + (a1 - a0) * j / n)), ro * math.sin(math.radians(a0 + (a1 - a0) * j / n))) for j in range(n + 1)]
            inner = [(ri_ * math.cos(math.radians(a1 - (a1 - a0) * j / n)), ri_ * math.sin(math.radians(a1 - (a1 - a0) * j / n))) for j in range(n + 1)]
            plate = pg.prism(outer + inner, (0, 0, -0.06), Z, X, 0.06, "grating")
            plate["chk"] = False
            brk = []
            for k in range(6):
                a = math.radians(a0 + (a1 - a0) * (k + 0.5) / 6)
                brk.append(dict(pg.box(((R + 0.35) * math.cos(a), (R + 0.35) * math.sin(a), -0.2), (0.7, 0.08, 0.28), "steel",
                                       ax=[(math.cos(a), math.sin(a), 0), (-math.sin(a), math.cos(a), 0), Z]), chk=False))
            rec = self.elem(storey, "IfcSlab", f"Column platform {tag} PL{i + 1}", f"PL-401-{i + 1}", f"Grating platform +{z:.1f}", None, None, None,
                            anchor=(cx, cy, z), predef="FLOOR", pset="Pset_SlabCommon",
                            props=[("Reference", "GRT-25"), ("LoadBearing", True), ("IsExternal", True), ("Elevation", z)],
                            truth="STR/SLB/05", cat="skip", items=[plate] + brk)
            rec["cat"] = "struct"
            rec["shape"] = pg.shape_union(pg.ring_sector_boxes(cx, cy, z - 0.06, ri_, ro, a0, a1, 0.06))
            rec["aabb"] = shape_aabb(rec["shape"])
            # handrail: posts every 12 degrees, top and mid rail, kick plate
            ra = ro - 0.04
            its = []
            nn = int(round((a1 - a0) / 12.0))
            ang = [math.radians(a0 + (a1 - a0) * j / nn) for j in range(nn + 1)]
            for a in ang:
                its.append(pg.box((ra * math.cos(a), ra * math.sin(a), 0.55), (0.05, 0.05, 1.1), "rail"))
            for j in range(nn):
                a, b = ang[j], ang[j + 1]
                am = (a + b) / 2
                chord = 2 * ra * math.sin((b - a) / 2)
                ax = [(-math.sin(am), math.cos(am), 0), (math.cos(am), math.sin(am), 0), Z]
                for zz, hh in ((1.08, 0.04), (0.55, 0.03), (0.08, 0.15)):
                    its.append(pg.box((ra * math.cos(am), ra * math.sin(am), zz), (chord, 0.04 if zz > 0.1 else 0.03, hh), "rail", ax=ax))
            self.elem(storey, "IfcRailing", f"Column platform railing {tag} PL{i + 1}", f"RL-401-{i + 1}", "Handrail 1.1 m with kick plate",
                      None, None, None, anchor=(cx, cy, z), predef="HANDRAIL", pset="Pset_RailingCommon",
                      props=[("Height", 1.1), ("Reference", "RL-1")], truth="ARC/STA/05", cat="skip", items=its)
        for i in range(3):
            z0 = 0.0 if i == 0 else PL_Z[i - 1]
            h = PL_Z[i] + 1.1 - z0
            # ladder i climbs from platform i-1 (or grade) up through the gap of platform i, at the angle of that gap
            ang = math.radians(LAD_ANG[i])
            d = (math.cos(ang), math.sin(ang), 0.0)
            foot = (cx + (R + 0.28) * d[0], cy + (R + 0.28) * d[1], z0)
            # ladder frame: x outward (d), y tangent, z up
            storey = GRADE if z0 < 0.1 else (T1 if z0 < 8.0 else T2)
            its = self.ladder_items(h)
            its += [dict(pg.box((-0.2, s * 0.25, k), (0.4, 0.05, 0.05), "rail"), chk=False) for k in (0.6, h - 0.8) for s in (-1, 1)]
            rec = self.elem(storey, "IfcStair", f"Column ladder {tag} LD{i + 1}", f"LD-401-{i + 1}", "Vertical ladder with safety cage",
                            None, None, None, anchor=foot, z=Z, x=d, predef="USERDEFINED", pset="Pset_StairCommon",
                            props=[("Reference", "LD-1"), ("Height", h), ("Cage", True)], truth="ARC/STA/05", cat="skip", items=its)
        # pipe-support and instrument brackets on the shell are part of the vessel; the nozzles follow
        N[tag, "N1"] = self.nozzle(tag, (cx - R, cy, 8.5), (-1, 0, 0), 150, "Process - Crude feed", "150-PR-1501-A1A", "N1")
        N[tag, "N2"] = self.nozzle(tag, (cx, cy, TLT + HD), (0, 0, 1), 250, "Process - Exchanger outlet", "250-PR-1502-A1A", "N2")
        N[tag, "N3"] = self.nozzle(tag, (cx, cy + R, 14.0), (0, 1, 0), 100, "Process - Pump discharge", "100-PR-1507-A1A", "N3")
        N[tag, "N4"] = self.nozzle(tag, (cx + R, cy, 3.4), (1, 0, 0), 150, "Process - Product", "150-PR-1511-A1A", "N4")
        N[tag, "N5"] = self.nozzle(tag, (cx + R, cy, 5.4), (1, 0, 0), 150, "Process - Product", "150-PR-1512-A1A", "N5")
        self.instrument(GRADE, "LT", "LT-4001", f"Level transmitter LT-4001 on {tag}", (cx, cy - R, 4.2), (0.0, -1.0, 0.0), "LEVELSENSOR",
                        "Level transmitter", [("Range", "0-3 m")], tags=(tag,))
        self.instrument(GRADE, "TT", "TT-4001", f"Temperature transmitter TT-4001 on {tag}", (cx, cy - R, 10.5), (0.0, -1.0, 0.0),
                        "TEMPERATURESENSOR", "Temperature transmitter", [("Range", "0-250 C")], tags=(tag,))
        self.instrument(GRADE, "PT", "PT-4001", f"Pressure transmitter PT-4001 on {tag}", (cx + R, cy, 14.5), (1.0, 0.0, 0.0),
                        "PRESSURESENSOR", "Pressure transmitter", [("Range", "0-6 bar")], tags=(tag,))
        # ---- reboiler E-401 east of the column: horizontal, channel on the west end, nozzles on the shell
        e = E401
        etag, x0, ecy = e["tag"], e["x0"], e["cy"]
        L4 = e["L"]
        self.footing(x0 + L4 / 2 - 0.3, ecy, L4 + 0.9, 1.8, etag, equipment=True)
        ZB = HX_ZC - HX_R
        shell = [pg.cyl((0, 0, 0), X, L4, HX_R, "hx"), pg.cyl((0, 0, 0), X, 0.09, HX_R + 0.14, "hx"),
                 pg.cyl((L4 - 0.09, 0, 0), X, 0.09, HX_R + 0.1, "hx"), pg.rev(pg.head_profile(HX_R, 0.25, 6), (L4, 0, 0), X, Z, "hx")]
        self.elem(GRADE, "IfcHeatExchanger", f"Heat exchanger {etag}", etag, "Thermosiphon reboiler", None, None, None,
                  anchor=(x0, ecy, HX_ZC), z=Z, x=X, predef="SHELLANDTUBE", pset="Pset_HeatExchangerCommon",
                  props=[("Duty kW", 2400.0), ("Reference", etag)], truth="PIP/HTX/42", tags=(etag,), kind="equip", items=shell)
        chan = [pg.cyl((0, 0, 0), X, 0.6, HX_CH_R, "hx"), pg.cyl((0.5, 0, 0), X, 0.1, HX_CH_R + 0.11, "hx"),
                pg.rev(pg.head_profile(HX_CH_R, 0.28, 6), (0, 0, 0), (-1.0, 0.0, 0.0), Z, "hx")]
        self.elem(GRADE, "IfcBuildingElementProxy", f"Exchanger channel {etag}", f"CH-{etag}", "Channel (front head)", None, None, None,
                  anchor=(x0 - 0.6, ecy, HX_ZC), z=Z, x=X, pset="Pset_BuildingElementProxyCommon", props=[("Reference", f"CH-{etag}")],
                  truth="PIP/HTX/42", tags=(etag,), kind="equip", items=chan)
        for k, dx in enumerate(e["saddles"]):
            sad = [pg.box((0, 0, 0.015), (0.5, 1.0, 0.03), "steel"), pg.box((0, 0, (ZB - ZF) / 2), (0.3, 0.8, ZB - ZF), "steel"),
                   pg.box((0, 0, (ZB - ZF) - 0.015), (0.34, 0.5, 0.03), "steel")]
            self.elem(GRADE, "IfcBuildingElementProxy", f"Exchanger saddle {etag}-{k + 1}", f"SD-{etag}-{k + 1}", "Saddle support", None, None, None,
                      anchor=(x0 + dx, ecy, ZF), pset="Pset_BuildingElementProxyCommon", props=[("Reference", f"SD-{etag}")],
                      truth="PIP/HTX/42", alt={"subDiscipline": ["SUP"], "division": ["05", "40"]}, tags=(etag,), kind="equip", items=sad)
        N[etag, "S1"] = self.nozzle(etag, (x0 + e["nin"], ecy, HX_ZC + HX_R), (0, 0, 1), 150, "Process - Product", "150-PR-1511-A1A", "S1")
        N[etag, "S2"] = self.nozzle(etag, (x0 + e["nout"], ecy, HX_ZC + HX_R), (0, 0, 1), 150, "Process - Product", "150-PR-1512-A1A", "S2")
        for k, dy in enumerate((-CH_DY, CH_DY)):          # heating-medium nozzles on the channel, blanked
            self.blind_nozzle(etag, (x0 - 0.3, ecy + dy, CH_TOP), (0, 0, 1), 100, f"C{k + 1}")
        # ---- air cooler A-401 on the top of the rack: frame on the rack columns, plenum, bundle, headers, two fans
        self.air_cooler()
        # ---- reflux drum V-401 and pumps P-401A/B west of the column
        self.reflux_system()

    def blind_nozzle(self, equip, p, n, dn, label):
        """A nozzle with a blind flange (a connection that is not piped in this model)."""
        rn, rf = max(RADIUS[dn] * 1.12, 0.05), max(RADIUS[dn] * 1.75, 0.09)
        nn = vunit(n)
        NS = ("Fitting - blanked nozzle", (0.45, 0.45, 0.50))
        items = [pg.cyl((0, 0, 0), (0, 0, 1), NOZ_LEN, rn, NS), pg.cyl((0, 0, NOZ_LEN - 0.045), (0, 0, 1), 0.045, rf, NS)]
        rec = self.elem(GRADE, "IfcPipeFitting", f"Blanked nozzle {label} on {equip}", f"{equip}/{label}", f"Blind flange DN{dn}", None, None, None,
                        anchor=vsub(p, vscale(nn, NOZ_IN)), z=nn, predef="USERDEFINED", pset="Pset_PipeFittingTypeCommon",
                        props=[("NominalDiameter", float(dn)), ("Material", "Carbon steel"), ("Rating", "ASME 150 RF")],
                        truth="PIP/PRC/40", alt={"subDiscipline": ["HTX", "VLV"], "division": ["42"]}, tags=(equip,), kind="nozzle", items=items)
        self.nozzles.append((rec, equip, p))

    def air_cooler(self):
        X, Y, Z = (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)
        a = AIRC
        tag = a["tag"]
        # posts on the rack columns and beams on the posts (frame at +8 .. +11)
        for x in a["frames"]:
            for y in ROW_Y:
                ptag = f"AC-P{int(x):02d}{'A' if y == ROW_Y[0] else 'B'}"
                self.elem(T2, "IfcColumn", f"Air cooler post {ptag}", ptag, "UC 254x254x73", self.rect(0.25, 0.25), 3.0, "steel",
                          anchor=(x, y, 8.0), predef="COLUMN", pset="Pset_ColumnCommon",
                          props=[("Reference", "UC 254x254x73"), ("LoadBearing", True)], truth="STR/COL/05", cat="struct", tags=(tag,))
        for y in ROW_Y:
            for b in range(len(a["frames"]) - 1):
                x0, x1 = a["frames"][b], a["frames"][b + 1]
                btag = f"AC-B{'A' if y == ROW_Y[0] else 'B'}{b + 1}"
                self.elem(T2, "IfcBeam", f"Air cooler beam {btag}", btag, "UB 305x165x40", self.rect(0.165, 0.30), x1 - x0, "steel",
                          anchor=(x0, y, 10.85), z=X, predef="BEAM", pset="Pset_BeamCommon",
                          props=[("Reference", "UB 305x165x40"), ("Span", x1 - x0), ("LoadBearing", True)], truth="STR/BEM/05", cat="struct",
                          tags=(tag,))
        for k, x in enumerate(a["frames"]):
            ctag = f"AC-X{k + 1}"
            self.elem(T2, "IfcBeam", f"Air cooler cross beam {ctag}", ctag, "UB 305x165x40", self.rect(0.165, 0.30), ROW_Y[1] - ROW_Y[0], "steel",
                      anchor=(x, ROW_Y[0], 10.85), z=Y, predef="BEAM", pset="Pset_BeamCommon",
                      props=[("Reference", "UB 305x165x40"), ("Span", ROW_Y[1] - ROW_Y[0]), ("LoadBearing", True)], truth="STR/BEM/05",
                      cat="struct", tags=(tag,))
        x0, x1, ya, yb = a["x0"], a["x1"], a["y0"], a["y1"]
        xm, ym = (x0 + x1) / 2, (ya + yb) / 2
        w, d = x1 - x0, yb - ya
        items = [pg.box((xm, ym, 11.3), (w, d, 0.6), "hx"),                                 # finned-tube bundle
                 pg.box((xm, ym, 11.9), (w, d, 0.6), "paint"),                              # plenum chamber under the fans
                 pg.box((xm, yb + 0.3, 11.4), (w, 0.6, 0.8), "hx"),                         # north header (inlet, outlet)
                 pg.box((xm, ya - 0.3, 11.4), (w, 0.6, 0.8), "hx")]                         # south header
        for k in range(1, 6):                                                                 # tube bundle fins, read as ribs
            items.append(dict(pg.box((x0 + w * k / 6, ym, 11.3), (0.05, d, 0.66), "paint"), chk=False))
        self.elem(T2, "IfcHeatExchanger", f"Air cooler {tag}", tag, "Forced-draft air-cooled condenser", None, None, None,
                  anchor=(0.0, 0.0, 0.0), z=Z, x=X, predef="USERDEFINED", pset="Pset_HeatExchangerCommon",
                  props=[("Duty kW", 1800.0), ("Reference", tag), ("Fans", 2.0), ("Bays", 1.0)], truth="PIP/HTX/42", tags=(tag,), kind="equip",
                  items=items)
        for k, fx in enumerate(a["fans"]):
            fy = ym
            ring = [pg.cyl((fx, fy, 12.2), Z, 1.0, 1.3, "paint", ri=1.27)]
            hub = [pg.cyl((fx, fy, 12.45), Z, 0.3, 0.25, "motor")]
            for b in range(4):
                ar = b * math.pi / 2 + 0.3
                hub.append(dict(pg.box((fx + 0.8 * math.cos(ar), fy + 0.8 * math.sin(ar), 12.6), (1.1, 0.22, 0.03), "paint",
                                       ax=[(math.cos(ar), math.sin(ar), 0), (-math.sin(ar), math.cos(ar), 0), Z]), chk=False))
            hub.append(pg.cyl((fx, fy, 12.75), Z, 0.4, 0.2, "motor"))
            spider = [dict(pg.box((fx, fy, 12.4), (2.6, 0.1, 0.1), "steel"), chk=False), dict(pg.box((fx, fy, 12.4), (0.1, 2.6, 0.1), "steel"), chk=False)]
            self.elem(T2, "IfcFan", f"Fan A-401-{k + 1}", f"A-401/F{k + 1}", "Axial fan 2.6 m", None, None, None, anchor=(0.0, 0.0, 0.0), z=Z, x=X,
                      predef="PROPELLORAXIAL", pset="Pset_FanTypeCommon",
                      props=[("Diameter", 2.6), ("Reference", f"A-401/F{k + 1}")], truth="PIP/HTX/42",
                      alt={"subDiscipline": ["EQP"], "division": ["23"]}, tags=(tag,), kind="equip", items=ring + hub + spider)
        N = self.nz
        N[tag, "IN"] = self.nozzle(tag, (a["in_x"], yb + 0.6, 11.55), (0, 1, 0), 250, "Process - Exchanger outlet", "250-PR-1502-A1A", "IN")
        N[tag, "OUT"] = self.nozzle(tag, (a["out_x"], yb + 0.6, 11.25), (0, 1, 0), 150, "Process - Product", "150-PR-1503-A1A", "OUT")
        self.instrument(T2, "TT", "TT-4002", f"Temperature transmitter TT-4002 on {tag}", (a["out_x"] + 1.0, yb + 0.3, 11.8), (0.0, 0.0, 1.0),
                        "TEMPERATURESENSOR", "Temperature transmitter", [("Range", "0-150 C")], tags=(tag,))

    def reflux_system(self):
        X, Y, Z = (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)
        N = self.nz
        v = V401
        tag = v["tag"]
        x, y, zc, Rd, Ld, hd = v["x"], v["y"], v["zc"], v["R"], v["L"], v["R"] / 2
        for k, dx in enumerate((-Ld / 2 + 0.9, Ld / 2 - 0.9)):
            self.footing(x + dx, y, 0.8, 2.2, f"{tag}-{k + 1}", equipment=True)
        body = [pg.cyl((-Ld / 2, 0, 0), X, Ld, Rd, "vessel"),
                pg.rev(pg.head_profile(Rd, hd, 8), (Ld / 2, 0, 0), X, Z, "vessel"),
                pg.rev(pg.head_profile(Rd, hd, 8), (-Ld / 2, 0, 0), (-1.0, 0.0, 0.0), Z, "vessel"),
                pg.cyl((0.8, Rd - 0.05, 0.1), (0, 1, 0), 0.3, 0.25, "vessel"), pg.cyl((0.8, Rd + 0.25, 0.1), (0, 1, 0), 0.06, 0.32, "vessel")]
        self.elem(GRADE, "IfcTank", f"Reflux drum {tag}", tag, "Horizontal drum", None, None, None, anchor=(x, y, zc), z=Z, x=X, predef="VESSEL",
                  pset="Pset_TankCommon", props=[("Volume m3", 9.5), ("Reference", tag), ("Heads", "2:1 elliptical")], truth="PIP/VES/43",
                  tags=(tag,), kind="equip", items=body)
        for k, dx in enumerate((-Ld / 2 + 0.9, Ld / 2 - 0.9)):
            h = zc - Rd + 0.06 - ZF
            sad = [pg.box((0, 0, 0.015), (0.5, 1.7, 0.03), "steel"), pg.box((0, 0, h / 2), (0.25, 1.5, h), "steel"),
                   pg.box((0, 0, h - 0.02), (0.3, 1.3, 0.04), "steel")]
            self.elem(GRADE, "IfcBuildingElementProxy", f"Drum saddle {tag}-{k + 1}", f"SD-{tag}-{k + 1}", "Saddle support", None, None, None,
                      anchor=(x + dx, y, ZF), pset="Pset_BuildingElementProxyCommon", props=[("Reference", f"SD-{tag}")],
                      truth="PIP/VES/43", alt={"subDiscipline": ["SUP"], "division": ["05"]}, tags=(tag,), kind="equip", items=sad)
        N[tag, "IN"] = self.nozzle(tag, (x - 1.0, y + Rd, zc), (0, 1, 0), 150, "Process - Product", "150-PR-1503-A1A", "IN")
        N[tag, "OUT"] = self.nozzle(tag, (x + 1.2, y, zc - Rd), (0, 0, -1), 100, "Process - Pump discharge", "100-PR-1504-A1A", "OUT")
        self.instrument(GRADE, "LT", "LT-4002", f"Level transmitter LT-4002 on {tag}", (x, y - Rd, zc), (0.0, -1.0, 0.0), "LEVELSENSOR",
                        "Level transmitter", [("Range", "0-1.4 m")], tags=(tag,))
        for suffix, py in (("A", P401["ya"]), ("B", P401["yb"])):
            ptag = f"P-401{suffix}"
            xw = P401["xw"]
            self.footing(xw + 1.5, py, 4.0, 1.6, ptag, equipment=True)
            self.pump_set(ptag, xw, py, 15.0 if suffix == "A" else 11.0)
            N[ptag, "S"] = self.nozzle(ptag, (xw, py, PUMP_ZS), (-1, 0, 0), 100, "Process - Pump discharge", f"100-PR-{'1506' if suffix == 'A' else '1505'}-A1A", "S")
            N[ptag, "D"] = self.nozzle(ptag, (xw + 0.4, py, PUMP_ZS + PUMP_R), (0, 0, 1), 100, "Process - Pump discharge",
                                       f"100-PR-{'1508' if suffix == 'A' else '1509'}-A1A", "D")

    def pump_set(self, tag, xw, y, kw, ax=(1.0, 0.0, 0.0), medium="Reflux", driver="motor", obj="End-suction centrifugal pump", truth="PIP/PMP/43"):
        """Baseplate, pump, coupling guard and motor (or diesel engine) of an end-suction pump set: shaft along ax (horizontal unit
        vector, default +x), casing face at (xw, y) with the suction on the face looking against ax."""
        X = (1.0, 0.0, 0.0)      # local shaft axis; the placements turn it onto ax

        def at(t):
            return (xw + ax[0] * t, y + ax[1] * t)

        fpr = truth.startswith("FPR")
        alt_eq = {"subDiscipline": [], "division": ["05"]} if fpr else {"subDiscipline": ["EQP", "SUP"], "division": ["05"]}
        alt_cg = {"subDiscipline": [], "division": []} if fpr else {"subDiscipline": ["EQP", "SUP"], "division": []}
        pmp = "FPR/EQP/21" if fpr else "PIP/PMP/43"
        bp = [pg.box((0, s * 0.43, 0.15), (3.3, 0.14, 0.3), "steel") for s in (-1, 1)]
        bp += [pg.box((-1.4 + 0.7 * k, 0, 0.12), (0.1, 0.72, 0.24), "steel") for k in range(5)]
        bp.append(pg.box((0, 0, 0.28), (3.3, 1.0, 0.04), "steel"))
        q = at(1.5)
        self.elem(GRADE, "IfcBuildingElementProxy", f"Pump baseplate {tag}", f"BP-{tag}", "Pump baseplate 3.3 x 1.0 m", None, None, None,
                  anchor=(q[0], q[1], ZF), x=ax, pset="Pset_BuildingElementProxyCommon", props=[("Reference", f"BP-{tag}")], truth=pmp,
                  alt=alt_eq, tags=(tag,), kind="equip", items=bp)
        pump = [pg.cyl((0, 0, 0), X, 0.8, PUMP_R, "pump"), pg.cyl((0.72, 0, 0), X, 0.1, PUMP_R + 0.05, "pump"),
                pg.cyl((0.8, 0, 0), X, 0.1, 0.33, "pump"), pg.cyl((0.9, 0, 0), X, 0.4, 0.17, "pump"), pg.cyl((1.3, 0, 0), X, 0.1, 0.12, "pump"),
                pg.box((0.4, 0, -0.35), (0.4, 0.3, 0.1), "pump"), pg.box((1.1, 0, -0.28), (0.3, 0.22, 0.24), "pump")]
        self.elem(GRADE, "IfcPump", f"Pump {tag}", tag, obj, None, None, None, anchor=(xw, y, PUMP_ZS), z=(0.0, 0.0, 1.0),
                  x=ax, predef="ENDSUCTION", pset="Pset_PumpCommon", props=[("Duty kW", kw), ("Medium", medium), ("Reference", tag)],
                  truth=truth, tags=(tag,), kind="equip", items=pump)
        guard = [pg.box((0.2, 0, 0.0), (0.5, 0.36, 0.34), "guard")]
        guard += [pg.box((0.1 + 0.2 * i, s * 0.14, -0.285), (0.03, 0.03, 0.23), "guard") for i in range(2) for s in (-1, 1)]
        q = at(1.35)
        self.elem(GRADE, "IfcBuildingElementProxy", f"Coupling guard CG-{tag[2:]}", f"CG-{tag[2:]}", "Coupling guard", None, None, None,
                  anchor=(q[0], q[1], PUMP_ZS), x=ax, pset="Pset_BuildingElementProxyCommon", props=[("Reference", f"CG-{tag[2:]}")],
                  truth=pmp, alt=alt_cg, tags=(tag,), kind="equip", items=guard)
        q = at(PUMP_MX)
        if driver == "motor":
            motor = [pg.cyl((0, 0, 0), X, 1.1, PUMP_R, "motor"), pg.cyl((1.1, 0, 0), X, 0.2, 0.36, "motor"),
                     pg.box((0.5, -0.5, 0.05), (0.3, 0.22, 0.26), "motor"),
                     pg.box((0.25, 0, -0.35), (0.3, 0.7, 0.1), "motor"), pg.box((0.85, 0, -0.35), (0.3, 0.7, 0.1), "motor")]
            self.elem(GRADE, "IfcElectricMotor", f"Motor M-{tag[2:]}", f"M-{tag[2:]}", "Motor 3-phase 415 V", None, None, None,
                      anchor=(q[0], q[1], PUMP_ZS), z=(0.0, 0.0, 1.0), x=ax, predef="INDUCTION", pset="Pset_ElectricMotorCommon",
                      props=[("Voltage", 415.0), ("Driver", tag)], truth=pmp, alt={"subDiscipline": [], "division": ["26"]}, tags=(tag,),
                      kind="equip", items=motor)
        else:      # diesel engine: block, radiator at the free end, air filter, exhaust silencer on top
            eng = [pg.cyl((0, 0, 0), X, 1.5, 0.38, "motor"), pg.box((0.75, 0, -0.05), (1.4, 0.8, 0.8), "motor"),
                   pg.box((1.55, 0, 0.0), (0.12, 0.8, 0.9), "actuator"), pg.cyl((0.4, 0.0, 0.35), (0, 0, 1), 0.3, 0.1, "actuator"),
                   pg.cyl((1.0, 0.0, 0.35), (0, 0, 1), 0.45, 0.13, "guard"),
                   pg.box((0.3, 0, -0.5), (0.3, 0.7, 0.1), "motor"), pg.box((1.2, 0, -0.5), (0.3, 0.7, 0.1), "motor")]
            self.elem(GRADE, "IfcBuildingElementProxy", f"Diesel engine DE-{tag[2:]}", f"DE-{tag[2:]}", "Diesel engine driver 180 kW", None, None, None,
                      anchor=(q[0], q[1], PUMP_ZS), z=(0.0, 0.0, 1.0), x=ax, pset="Pset_BuildingElementProxyCommon",
                      props=[("Reference", f"DE-{tag[2:]}"), ("Driver", tag), ("Fuel", "Diesel")], truth=pmp,
                      alt=alt_cg, tags=(tag,), kind="equip", items=eng)

    # ------------------------------------------------------------ pipe runs
    def run(self, name, service, dn, mat, pts, valves=(), instr=(), bl=None, storey=GRADE, buried=False, truth=None, trench=False,
            end_cap=None):
        """A pipe run along the polyline pts: spools with flange joints, long-radius bends at the corners, valves and instruments
        at spool middles. valves: (leg, s along the leg in m (negative from the end), IfcValveTypeEnum, tag);
        instr: (ISA kind, leg, s, tag[, direction]). bl='start'/'end': that end is a battery-limit tie-in (the pipe
        ends on a spectacle blind; the run must hold an isolation valve). A leg's s is measured on the polyline (corner to corner).
        truth overrides the PIP label of the run's pipes, fittings and valves (fire water); trench=True marks a line laid below grade
        (modelled, but not carried on supports); end_cap='vent' or 'drain' closes the last end with a vent head or a drain funnel."""
        r = RADIUS[dn]
        Rb = BEND_K * dn / 1000.0
        SR = (f"Pipe - {service}", SERVICE_RGB[service])
        FR = (f"Fitting - {service}", tuple(c * 0.8 for c in SERVICE_RGB[service]))
        VR = (f"Valve - {service}", tuple(c * 0.65 for c in SERVICE_RGB[service]))
        sub = "UTL" if service in UTILITY else "PRC"
        alt_p = {"subDiscipline": ["UTL"], "division": []} if service == "Flare" else None
        truth_p = truth or f"PIP/{sub}/40"
        ins = INSULATION[service]
        hot = ins != "None"
        obj = f"Pipe {mat} DN{dn}"
        pts = [tuple(float(c) for c in p) for p in pts]
        nleg = len(pts) - 1
        dirs, L0 = [], []
        for si in range(nleg):
            a, b = pts[si], pts[si + 1]
            L0.append(vlen(vsub(b, a)))
            if L0[-1] < 0.2:
                raise SystemExit(f"run {name}: leg {si} is only {L0[-1]:.2f} m long")
            dirs.append(vunit(vsub(b, a)))
        ta, tb, corners = [0.0] * nleg, [0.0] * nleg, []
        for ci in range(1, nleg):
            d1, d2 = dirs[ci - 1], dirs[ci]
            ang = math.acos(max(-1.0, min(1.0, sum(x * y for x, y in zip(d1, d2)))))
            t = Rb * math.tan(ang / 2)
            tb[ci - 1], ta[ci] = t, t
            corners.append((ci, ang, t))
        run = dict(name=name, service=service, dn=dn, r=r, pts=pts, bl=bl, spools=[], legs=[], valves=[], storey=storey,
                   leg_off=[], bk=[], ta=ta, L0=L0, trench=trench, marks=[], end_cap=end_cap)
        legs = []
        arc = 0.0
        for si in range(nleg):
            d = dirs[si]
            a2 = vadd(pts[si], vscale(d, ta[si]))
            b2 = vsub(pts[si + 1], vscale(d, tb[si]))
            L = L0[si] - ta[si] - tb[si]
            if L < 0.3:
                raise SystemExit(f"run {name}: leg {si} is {L0[si]:.2f} m, shorter than its bends need ({ta[si] + tb[si] + 0.3:.2f} m)")
            n = max(1, math.ceil(L / SPOOL - 1e-9))
            step = L / n
            bk = [step * k for k in range(1, n)]
            bk = self.avoid_frames(a2, d, L, bk, r, storey)
            legs.append((a2, b2, L, d, n, step))
            run["leg_off"].append(arc)
            run["bk"].append([0.0] + bk + [L])
            arc += L
            if si < nleg - 1:
                arc += Rb * corners[si][1]
        run["legs"] = legs
        run["total"] = arc
        common = dict(service=service, tags=(name,), run=name)
        lineno = LINE_FMT(name, dn, "H" if hot else "N")
        pp = [("NominalDiameter", float(dn)), ("Material", mat), ("LineNumber", name), ("LineTag", lineno),
              ("PipingClass", name.rsplit("-", 1)[-1]), ("Service", service)]
        # spools
        for si, (a, b, L, d, n, step) in enumerate(legs):
            pos = run["bk"][si]
            for k in range(len(pos) - 1):
                start = vadd(a, vscale(d, pos[k]))
                seg = pos[k + 1] - pos[k]
                rec = self.elem(storey, "IfcPipeSegment", f"Pipe {name} spool {len(run['spools']) + 1:02d}",
                                f"{name}/S{len(run['spools']) + 1:02d}", obj, self.circ(r), seg, SR, anchor=start, z=d,
                                predef="RIGIDSEGMENT", pset="Pset_PipeSegmentTypeCommon",
                                props=pp + [("Insulation", ins)],
                                truth=truth_p, alt=alt_p, kind="pipe", cat="skip" if buried else "mepi", **common)
                run["spools"].append((rec, si, k, start, vadd(start, vscale(d, seg))))
        # flange joints between spools, bends at the corners
        jn = 0
        for si, (a, b, L, d, n, step) in enumerate(legs):
            for p in run["bk"][si][1:-1]:
                jn += 1
                q = vadd(a, vscale(d, p))
                self.flange_joint(storey, name, jn, q, d, r, dn, FR, pp, truth_p, alt_p, common, cat="skip" if buried else "mepi")
            if si < nleg - 1:
                jn += 1
                ci, ang, t = corners[si]
                v = pts[ci]
                d1, d2 = dirs[si], dirs[si + 1]
                t1 = vsub(v, vscale(d1, t))
                nrm = vunit(vsub(d2, vscale(d1, sum(x * y for x, y in zip(d1, d2)))))
                loc_d2 = (math.sin(ang), 0.0, math.cos(ang))
                spec = pg.bend((0, 0, 0), (0, 0, 1), loc_d2, Rb, r, FR)
                self.elem(storey, "IfcPipeFitting", f"Elbow {name} E{jn:02d}", f"{name}/E{jn:02d}", obj, None, None, None,
                          anchor=t1, z=d1, x=nrm, predef="BEND", pset="Pset_PipeFittingTypeCommon",
                          props=pp, truth=truth_p, alt=alt_p, kind="elbow", items=[spec],
                          cat="skip" if buried else "mepi", **common)
                if hot:
                    self.jacket_bend(storey, name, jn, t1, d1, nrm, loc_d2, Rb, r, ins, service, truth_p)

        def snap(leg, s):
            a, b, L, d, n, step = legs[leg]
            s0 = s if s >= 0 else L0[leg] + s
            st = min(max(s0 - ta[leg], 0.0), L - 1e-6)
            pos = run["bk"][leg]
            k = max(i for i in range(len(pos) - 1) if pos[i] <= st + 1e-9)
            if pos[k + 1] - pos[k] < 0.85 or (leg, k) in used:      # the wanted spool is too short or taken: the nearest good one
                cand = [i for i in range(len(pos) - 1) if pos[i + 1] - pos[i] >= 0.85 and (leg, i) not in used]
                if cand:
                    k = min(cand, key=lambda i: abs((pos[i] + pos[i + 1]) / 2 - st))
            return vadd(a, vscale(d, (pos[k] + pos[k + 1]) / 2)), d, (leg, k), pos[k + 1] - pos[k]

        used = set()
        for leg, s, vtype, tag in valves:
            p, d, key, seglen = snap(leg, s)
            if key in used:
                raise SystemExit(f"run {name}: two items on spool {key}")
            used.add(key)
            if seglen < 0.85:
                raise SystemExit(f"run {name}: no room for valve {tag} on leg {leg} (spool {seglen:.2f} m)")
            control = vtype == "REGULATING"
            items, anchor, stem = self.valve_items(d, r, vtype, VR, p)
            self.elem(storey, "IfcValve", f"Valve {tag} ({vtype.lower().replace('pressurerelief', 'relief')})", tag,
                      f"{vtype.title()} valve DN{dn}", None, None, None, anchor=anchor, z=d, x=stem,
                      predef=vtype, pset="Pset_ValveTypeCommon",
                      props=[("NominalDiameter", float(dn)), ("Material", mat), ("LineNumber", name), ("LineTag", lineno),
                             ("Service", service)],
                      truth=(truth if truth else "INS/CTL/40" if control else "PIP/VLV/40"), kind="valve", items=items,
                      cat="skip" if buried else "mepi", **common)
            run["valves"].append((tag, vtype, leg))
            run["marks"].append(p)
        for item in instr:
            kind, leg, s, tag = item[:4]
            p, d, key, seglen = snap(leg, s)
            if key in used:
                raise SystemExit(f"run {name}: two items on spool {key}")
            used.add(key)
            run["marks"].append(p)
            nrm = item[4] if len(item) > 4 else ((0.0, 0.0, 1.0) if abs(d[2]) < 0.5 else (0.0, -1.0, 0.0))
            cls_pred, measurand = SENSOR[kind]
            self.instrument(storey, kind, tag, f"{measurand} {tag} on {name}", vadd(p, vscale(nrm, r)), nrm, cls_pred, measurand,
                            [("LineNumber", name), ("Service", service)], tags=(name,), run=name)
        if bl:
            i_end, i_in = (0, 1) if bl == "start" else (-1, -2)
            p_end = pts[i_end]
            out = vunit(vsub(p_end, pts[i_in]))
            rf = r * 1.6
            off = (0.0, 0.0, 1.0) if abs(out[2]) < 0.5 else (1.0, 0.0, 0.0)
            ax2 = vcross(out, off)
            items = [pg.cyl((0, 0, 0), (0, 0, 1), 0.04, rf, "blind"),
                     pg.cyl((rf * 2 + 0.02, 0, 0), (0, 0, 1), 0.04, rf, "blind", ri=rf * 0.75),
                     pg.box((rf + 0.01, 0, 0.02), (0.04, 0.05, 0.04), "blind")]
            self.elem(storey, "IfcPipeFitting", f"Spectacle blind BL {name}", f"{name}/BL", f"Spectacle blind DN{dn}",
                      None, None, None, anchor=p_end, z=out, x=off, predef="USERDEFINED", pset="Pset_PipeFittingTypeCommon",
                      props=[("NominalDiameter", float(dn)), ("Material", mat), ("LineNumber", name), ("LineTag", lineno),
                             ("BatteryLimit", "BL-W")],
                      service=service, truth=truth_p, alt=alt_p, tags=(), run=None, kind="blind", items=items)
            if not any(v[1] == "ISOLATING" for v in run["valves"]):
                raise SystemExit(f"run {name}: battery-limit tie-in without an isolation valve")
        if end_cap:
            p_end, out = pts[-1], vunit(vsub(pts[-1], pts[-2]))
            rc = r * 1.5
            if end_cap == "vent":      # flame arrester and vent head: a can on the pipe end with a hood
                items = [pg.cyl((0, 0, 0), (0, 0, 1), 0.2, rc, FR), pg.cyl((0, 0, 0.2), (0, 0, 1), 0.05, rc * 1.25, FR)]
                label, otype = "Vent head", f"Vent head with flame arrester DN{dn}"
            else:                      # drain funnel (hub drain): a cone over the end of the pipe
                items = [pg.rev([(rc * 2.4, 0.0), (rc * 0.7, 0.2), (0.0, 0.2), (0.0, 0.0)], (0, 0, 0.0), (0, 0, 1), (1, 0, 0), FR)]
                label, otype = "Drain funnel", f"Drain funnel DN{dn}"
            self.elem(storey, "IfcPipeFitting", f"{label} {name}", f"{name}/{end_cap.upper()}", otype, None, None, None,
                      anchor=vsub(p_end, vscale(out, 0.0)), z=out, predef="USERDEFINED", pset="Pset_PipeFittingTypeCommon",
                      props=[("NominalDiameter", float(dn)), ("Material", mat), ("LineNumber", name), ("LineTag", lineno)],
                      service=service, truth=truth_p, alt=alt_p, tags=(name,), run=None, kind="vent", items=items)
        if hot and not buried:
            self.jackets(run, storey, ins, service, truth_p, obj)
        self.runs.append(run)
        return run

    # ---- fittings built from items
    def flange_joint(self, storey, name, jn, q, d, r, dn, FR, pp, truth_p, alt_p, common, cat="mepi"):
        rf = max(r * 1.6, 0.08)
        items = [pg.cyl((0, 0, 0), (0, 0, 1), 0.08, rf, FR)]
        self.elem(storey, "IfcPipeFitting", f"Flange joint {name} J{jn:02d}", f"{name}/J{jn:02d}", f"Flange pair DN{dn}",
                  None, None, None, anchor=vsub(q, vscale(d, 0.06)), z=d, predef="CONNECTOR", pset="Pset_PipeFittingTypeCommon",
                  props=pp, truth=truth_p, alt=alt_p, kind="joint", items=items, cat=cat, **common)
        self.nbolt = getattr(self, "nbolt", 0) + 1
        rb = max(r * 1.3, 0.065)
        bolts = [pg.box((rb * math.cos(t), rb * math.sin(t), 0.06), (0.025, 0.025, 0.15), "bolt") for t in (math.pi / 4 + k * math.pi / 2 for k in range(4))]
        self.elem(storey, "IfcMechanicalFastener", f"Flange bolting {name} J{jn:02d}", f"{name}/B{jn:02d}", f"Stud bolts 4 x DN{dn}",
                  None, None, None, anchor=vsub(q, vscale(d, 0.06)), z=d, predef="BOLT", pset="Pset_MechanicalFastenerCommon",
                  props=[("Reference", "STUD-B7"), ("Quantity", 4.0), ("Line", name)], truth=truth_p,
                  alt={"subDiscipline": ["SUP", "VLV"], "division": ["05"]} if truth_p == "PIP/PRC/40" else alt_p,
                  tags=(name,), run=name, kind="bolt", items=bolts, cat="skip")

    def valve_items(self, d, r, vtype, VR, p):
        """Items of a valve of length 0.5 centred on p on a pipe along d: body between two flanges, bonnet, stem and handwheel
        (or the diaphragm actuator of a control valve, the cap of a check valve, the cover of a steam trap)."""
        stem = (0.0, 0.0, 1.0) if abs(d[2]) < 0.5 else (0.0, -1.0, 0.0)
        rb, rf = r * 1.5, max(r * 1.8, 0.09)
        anchor = vsub(p, vscale(d, 0.25))
        X = (1.0, 0.0, 0.0)        # the stem direction is local x
        its = [pg.cyl((0, 0, 0.05), (0, 0, 1), 0.40, rb, VR),
               pg.cyl((0, 0, 0), (0, 0, 1), 0.05, rf, VR), pg.cyl((0, 0, 0.45), (0, 0, 1), 0.05, rf, VR)]
        if vtype == "CHECK":
            its.append(pg.cyl((0, 0, 0.25), X, rb * 1.25, rb * 0.8, VR))
        elif vtype == "STEAMTRAP":
            its.append(pg.cyl((0, 0, 0.25), X, rb * 1.4, rb * 0.6, VR))
        elif vtype == "REGULATING":
            its += [pg.cyl((0, 0, 0.25), X, rb * 0.6, r * 0.75, VR), pg.cyl((rb * 0.6, 0, 0.25), X, 0.05, r * 1.0, VR),
                    pg.cyl((rb * 0.6 + 0.05, 0, 0.25 - 0.03), X, 0.2, 0.025, VR),
                    pg.cyl((rb * 0.6 + 0.05, 0, 0.25 + 0.03), X, 0.2, 0.025, VR),
                    pg.cyl((rb * 0.6 + 0.25, 0, 0.25), X, 0.14, max(r * 1.4, 0.15), "actuator"),
                    pg.rev(pg.head_profile(max(r * 1.4, 0.15), 0.07, 5), (rb * 0.6 + 0.39, 0, 0.25), X, (0, 0, 1), "actuator"),
                    pg.box((rb * 0.6 + 0.3, max(r * 1.4, 0.15) + 0.05, 0.25), (0.1, 0.08, 0.1), "sensor")]
        else:
            h = rb * 0.5 + 0.28
            wr = 0.1 + 0.07 * (r / 0.09)
            its += [pg.cyl((rb * 0.5, 0, 0.25), X, 0.28, r * 0.62, VR), pg.cyl((rb * 0.5 + 0.2, 0, 0.25), X, 0.04, r * 0.9, VR),
                    pg.cyl((h - 0.02, 0, 0.25), X, 0.03, wr, "wheel")]
        return its, anchor, stem

    def instrument(self, storey, kind, tag, name, p, nrm, predef, measurand, extra, tags=(), run=None):
        items = [pg.cyl((0, 0, 0), (0, 0, 1), 0.14, 0.02, "sensor"), pg.cyl((0, 0, 0.12), (0, 0, 1), 0.16, 0.07, "sensor"),
                 pg.cyl((0, 0, 0.28), (0, 0, 1), 0.05, 0.05, "sensor")]
        if kind in ("PG", "TG"):
            items = [items[0], pg.cyl((0, 0, 0.12), (0, 0, 1), 0.05, 0.1, "sensor"), pg.cyl((0, 0, 0.17), (0, 0, 1), 0.012, 0.095, "gasket")]
        self.elem(storey, "IfcSensor", name, tag, measurand, None, None, None, anchor=p, z=nrm, predef=predef,
                  pset="Pset_SensorTypeCommon", props=[("Measurand", measurand)] + list(extra), truth="INS/SNS/40",
                  kind="sensor", tags=tags, run=run, items=items)

    def avoid_frames(self, a, d, L, bk, r, storey):
        """Move spool breaks that would fall on a rack cross beam, so that a pipe shoe fits there."""
        if storey not in (T1, T2) or abs(d[0]) < 0.9 or not bk:
            return bk
        out = list(bk)
        for i, s in enumerate(out):
            x = a[0] + d[0] * s
            xf = min(COL_X, key=lambda c: abs(c - x))
            if abs(x - xf) < 0.45:
                for sh in (0.55, -0.55):
                    sn = s + (xf + sh - x) * d[0]
                    lo = out[i - 1] if i else 0.0
                    hi = out[i + 1] if i + 1 < len(out) else L
                    if lo + 0.9 < sn < hi - 0.9:
                        out[i] = sn
                        break
        return out

    def jackets(self, run, storey, ins, service, truth_p, obj):
        """Insulation: a translucent IfcCovering around every straight spool of a hot line (valves and instruments stay bare)."""
        mm = int(re.search(r"(\d+) mm", ins).group(1))
        rj = run["r"] + mm / 1000.0
        valve_spools = set()
        for tag, vtype, leg in run["valves"]:
            pass
        for rec, si, k, p0, p1 in run["spools"]:
            d = vunit(vsub(p1, p0))
            ln = vlen(vsub(p1, p0))
            if ln < 0.45:
                continue
            self.elem(storey, "IfcCovering", f"Insulation {run['name']} {rec['name'].split()[-1]}", f"INS-{run['name']}/{rec['name'].split()[-1]}",
                      f"Insulation {ins}", self.circ(rj), ln - 0.0, (f"Insulation {mm} mm", (0.78, 0.80, 0.78)), anchor=p0, z=d,
                      predef="INSULATION", pset="Pset_CoveringCommon", props=[("Reference", ins), ("Thickness", mm / 1000.0)],
                      service=None, truth=truth_p, alt={"subDiscipline": [], "division": ["07"]}, tags=(run["name"],), cat="skip",
                      run=None, kind="insul", transparency=0.7)

    def jacket_bend(self, storey, name, jn, t1, d1, nrm, loc_d2, Rb, r, ins, service, truth_p):
        mm = int(re.search(r"(\d+) mm", ins).group(1))
        rj = r + mm / 1000.0
        spec = pg.bend((0, 0, 0), (0, 0, 1), loc_d2, Rb, rj, (f"Insulation {mm} mm", (0.78, 0.80, 0.78)), tr=0.7)
        self.elem(storey, "IfcCovering", f"Insulation {name} E{jn:02d}", f"INS-{name}/E{jn:02d}", f"Insulation {ins}", None, None, None,
                  anchor=t1, z=d1, x=nrm, predef="INSULATION", pset="Pset_CoveringCommon",
                  props=[("Reference", ins), ("Thickness", mm / 1000.0)], truth=truth_p, alt={"subDiscipline": [], "division": ["07"]},
                  tags=(name,), cat="skip", run=None, kind="insul", items=[spec])

    def tee(self, p, axis, dn, service, line, runs, label, truth=None):
        r = RADIUS[dn]
        sub = "UTL" if service in UTILITY else "PRC"
        ax = vunit(axis)
        for i, a in enumerate(runs):
            for b in runs[i + 1:]:
                self.tee_pairs.add(frozenset((a, b)))
        self.elem(GRADE, "IfcPipeFitting", f"Tee {label}", f"{line}/T{label}", f"Tee DN{dn}", self.circ(r * 1.3), 0.3,
                  (f"Fitting - {service}", tuple(c * 0.8 for c in SERVICE_RGB[service])),
                  anchor=vsub(p, vscale(ax, 0.15)), z=ax, predef="JUNCTION", pset="Pset_PipeFittingTypeCommon",
                  props=[("NominalDiameter", float(dn)), ("Material", "Carbon steel"), ("LineNumber", line)],
                  service=service, truth=truth or f"PIP/{sub}/40", tags=tuple(runs), run=None, kind="tee")

    def free_point(self, run, leg, s_target, joint_gap=0.45, mark_gap=0.6):
        """A point on a straight leg of a run, near s_target (m from the leg start), clear of its spool joints, elbows, valves and
        instruments: where a branch tee can go. Returns (point, direction)."""
        a, b, L, d, n, step = run["legs"][leg]
        bk = run["bk"][leg]
        for off in OFFSETS:
            s = s_target + off
            if s < 0.45 or s > L - 0.45:
                continue
            if any(abs(s - q) < joint_gap for q in bk[1:-1]):
                continue
            q = vadd(a, vscale(d, s))
            if any(vlen(vsub(q, m)) < mark_gap for m in run["marks"]):
                continue
            return q, d
        raise SystemExit(f"run {run['name']}: no free spot for a branch tee on leg {leg} near s={s_target:.1f}")

    @staticmethod
    def s_at(run, leg, axis, value):
        """Distance along a straight leg of a run (from the leg start) to the coordinate `value` on `axis` (0 x, 1 y, 2 z)."""
        return abs(run["legs"][leg][0][axis] - value)

    def branch_tee(self, main, leg, s_target, branch, label, **kw):
        """A tee on the middle of a spool of an existing run, with the first end of the run `branch` on it. Returns the point."""
        q, d = self.free_point(main, leg, s_target, **kw)
        self.tee(q, d, main["dn"], main["service"], main["name"], [main["name"], branch], label)
        main["marks"].append(q)
        return q

    def piping(self):
        N = self.nz
        # ---- nozzle positions on the equipment (free end of each flange)
        # V-301: feed on the north face at rack tier 1 height, liquid outlet east, low
        N["V-301", "N1"] = self.nozzle("V-301", (V301[0], V301[1] + DRUM_R, zt(1, 150)), (0, 1, 0), 150,
                                       "Process - Crude feed", "150-PR-1101-A1A", "N1")
        N["V-301", "N2"] = self.nozzle("V-301", (V301[0] + DRUM_R, V301[1], 2.6), (1, 0, 0), 150,
                                       "Process - Crude feed", "150-PR-1121-A1A", "N2")
        N["V-302", "N1"] = self.nozzle("V-302", (V302[0], V302[1] + DRUM_R, 4.0), (0, 1, 0), 150,
                                       "Process - Exchanger outlet", "150-PR-1131-A1A", "N1")
        N["V-302", "N2"] = self.nozzle("V-302", (V302[0] + DRUM_R, V302[1], 2.6), (1, 0, 0), 150,
                                       "Process - Exchanger outlet", "150-PR-1132-A1A", "N2")
        N["V-302", "N3"] = self.nozzle("V-302", (V302[0], V302[1], SHELL_TOP + DRUM_R / 2), (0, 0, 1), 150, "Flare",
                                       "150-FL-1301-A1A", "N3")
        # exchangers
        e1, e2 = E201, E202
        xc1, xc2 = e1["x0"] - 0.3, e2["x0"] - 0.3        # channel nozzle x
        N["E-201", "C1"] = self.nozzle("E-201", (xc1, e1["cy"] - CH_DY, CH_TOP), (0, 0, 1), 100, "Process - Pump discharge",
                                       "100-PR-1112-A1A", "C1")
        N["E-201", "C2"] = self.nozzle("E-201", (xc1, e1["cy"] + CH_DY, CH_TOP), (0, 0, 1), 150, "Process - Exchanger outlet",
                                       "150-PR-1131-A1A", "C2")
        N["E-201", "S1"] = self.nozzle("E-201", (e1["x0"] + 2.7, e1["cy"], HX_ZC + HX_R), (0, 0, 1), 150, "Steam",
                                       "150-ST-1201-A1A", "S1")
        N["E-201", "S2"] = self.nozzle("E-201", (e1["x0"] + 3.0, e1["cy"], HX_ZC - HX_R), (0, 0, -1), 80, "Condensate",
                                       "080-CD-1202-A1A", "S2")
        N["E-202", "C1"] = self.nozzle("E-202", (xc2, e2["cy"] - CH_DY, CH_TOP), (0, 0, 1), 150, "Cooling water supply",
                                       "150-CW-1203-A1A", "C1")
        N["E-202", "C2"] = self.nozzle("E-202", (xc2, e2["cy"] + CH_DY, CH_TOP), (0, 0, 1), 150, "Cooling water return",
                                       "150-CW-1204-A1A", "C2")
        N["E-202", "S1"] = self.nozzle("E-202", (e2["x0"] + 3.4, e2["cy"], HX_ZC + HX_R), (0, 0, 1), 100,
                                       "Process - Pump discharge", "100-PR-1142-A1A", "S1")
        N["E-202", "S2"] = self.nozzle("E-202", (e2["x0"] + 1.0, e2["cy"], HX_ZC - HX_R), (0, 0, -1), 100,
                                       "Process - Product", "100-PR-1205-A1A", "S2")
        # pumps: suction on the west end face at shaft height, discharge on top of the casing
        for grp, g in PUMP_GROUPS.items():
            for suf, y in (("A", g["ya"]), ("B", g["yb"])):
                tag = f"P-{grp}{suf}"
                N[tag, "S"] = self.nozzle(tag, (g["xw"], y, PUMP_ZS), (-1, 0, 0), 150,
                                          "Process - Crude feed" if grp == "101" else "Process - Exchanger outlet",
                                          f"150-PR-{grp}{'1' if suf == 'A' else '2'}-A1A", "S")
                N[tag, "D"] = self.nozzle(tag, (g["xw"] + 0.4, y, PUMP_ZS + PUMP_R), (0, 0, 1), 100,
                                          "Process - Pump discharge", f"100-PR-{grp}{'3' if suf == 'A' else '4'}-A1A", "D")

        zb = lambda dn: zt(1, dn)          # noqa: E731  tier 1 pipe centre height
        RY = 16.5                           # riser line, outboard of the south column row

        # ---- crude feed: battery limit -> rack tier 1 (y 18.0) -> V-301 inlet on its north face
        x1 = V301[0]
        self.run("150-PR-1101-A1A", "Process - Crude feed", 150, "Carbon steel",
                 [(BL_END, 18.0, zb(150)), (x1, 18.0, zb(150)), N["V-301", "N1"]],
                 valves=[(0, 2.9, "ISOLATING", "XV-1101"), (1, -3.2, "ISOLATING", "XV-1102")],
                 instr=[("PT", 0, 9.0, "PT-1101"), ("FT", 0, 14.0, "FT-1101")], bl="start", storey=T1)
        # ---- V-301 -> P-101A/B suction
        for grp, g in PUMP_GROUPS.items():
            drum = g["drum"]
            xh, ya, yb = g["xh"], g["ya"], g["yb"]
            svc = "Process - Crude feed" if grp == "101" else "Process - Exchanger outlet"
            pre = "150-PR-1121-A1A" if grp == "101" else "150-PR-1132-A1A"
            drum_tag = "V-301" if grp == "101" else "V-302"
            n_out = N[drum_tag, "N2"]
            self.run(pre, svc, 150, "Carbon steel", [n_out, (xh, drum[1], n_out[2]), (xh, drum[1], PUMP_ZS), (xh, ya, PUMP_ZS)],
                     valves=[(1, 0.6, "ISOLATING", f"XV-{grp}1")], instr=[("PT", 2, 1.2, f"PT-{grp}1")])
            self.tee((xh, ya, PUMP_ZS), (0, 1, 0), 150, svc, pre, [pre, f"150-PR-{grp}1-A1A", f"150-PR-{grp}2-A1A"], f"S{grp}")
            self.run(f"150-PR-{grp}2-A1A", svc, 150, "Carbon steel",
                     [(xh, ya, PUMP_ZS), (xh, yb, PUMP_ZS), N[f"P-{grp}B", "S"]],
                     valves=[(1, -0.9, "ISOLATING", f"XV-{grp}3")])
            self.run(f"150-PR-{grp}1-A1A", svc, 150, "Carbon steel",
                     [(xh, ya, PUMP_ZS), N[f"P-{grp}A", "S"]], valves=[(0, 0.9, "ISOLATING", f"XV-{grp}2")])
            # discharge: A and B risers, header to the tee above A, main to the exchanger
            xn, zd = g["xw"] + 0.4, g["zd"]
            dsvc = "Process - Pump discharge"
            tgt = ("E-201", "C1") if grp == "101" else ("E-202", "S1")
            ex = N[tgt]
            yo = ex[1]
            dA, dB, dM = f"100-PR-{grp}3-A1A", f"100-PR-{grp}4-A1A", f"100-PR-{'1112' if grp == '101' else '1142'}-A1A"
            self.run(dA, dsvc, 100, "Stainless steel", [N[f"P-{grp}A", "D"], (xn, ya, zd)],
                     valves=[(0, 0.8, "CHECK", f"CV-{grp}1")])
            self.run(dB, dsvc, 100, "Stainless steel", [N[f"P-{grp}B", "D"], (xn, yb, zd), (xn, ya, zd)],
                     valves=[(0, 0.8, "CHECK", f"CV-{grp}2")], instr=[("PG", 1, 1.0, f"PG-{grp}1")])
            self.tee((xn, ya, zd), (0, 1, 0), 100, dsvc, dM, [dA, dB, dM], f"D{grp}")
            pts = [(xn, ya, zd), (xn, yo, zd), (ex[0], yo, zd), ex]
            self.run(dM, dsvc, 100, "Stainless steel", pts,
                     valves=[(1, -1.2, "ISOLATING", f"XV-{grp}4"), (1, 1.0 if grp == "101" else 3.0, "REGULATING" if grp == "102" else "ISOLATING",
                                                                   f"FV-{grp}5" if grp == "102" else f"XV-{grp}5")],
                     instr=[("PT", 0 if grp == "101" else 1, 1.0 if grp == "101" else 6.5, f"PT-{grp}2")])
        # ---- E-201 process outlet -> V-302 inlet
        o = N["E-201", "C2"]
        i2 = N["V-302", "N1"]
        self.run("150-PR-1131-A1A", "Process - Exchanger outlet", 150, "Carbon steel",
                 [o, (o[0], o[1], 4.0), (o[0], 13.5, 4.0), (i2[0], 13.5, 4.0), i2],
                 valves=[(2, 3.0, "ISOLATING", "XV-1131")], instr=[("TT", 2, 6.5, "TT-2001"), ("FT", 2, 11.0, "FT-1131")])
        # ---- steam: BL -> rack tier 2 (y 18.0) -> riser at x 24 -> E-201 shell
        s1 = N["E-201", "S1"]
        zs2 = zt(2, 150)
        self.run("150-ST-1201-A1A", "Steam", 150, "Carbon steel",
                 [(BL_END, 18.0, zs2), (s1[0], 18.0, zs2), (s1[0], RY, zs2), (s1[0], RY, 3.6), (s1[0], s1[1], 3.6), s1],
                 valves=[(0, 2.9, "ISOLATING", "XV-1201"), (3, 2.0, "REGULATING", "FV-1201")],
                 instr=[("PT", 0, 9.0, "PT-1201"), ("FT", 0, 14.0, "FT-1201")], bl="start", storey=T2)
        # ---- condensate: E-201 shell bottom -> riser -> rack tier 1 (y 18.6) -> BL
        c = N["E-201", "S2"]
        zc80 = zt(1, 80)
        self.run("080-CD-1202-A1A", "Condensate", 80, "Stainless steel",
                 [c, (c[0], c[1], 0.5), (c[0], RY, 0.5), (c[0], RY, zc80), (c[0], 18.6, zc80), (BL_END, 18.6, zc80)],
                 valves=[(1, 1.0, "STEAMTRAP", "ST-1202"), (1, 4.3, "ISOLATING", "XV-1203"), (4, -2.9, "ISOLATING", "XV-1204")],
                 instr=[("TT", 4, 12.0, "TT-1202")], bl="end", storey=T1)
        # ---- cooling water supply: BL -> rack tier 1 (y 19.2) -> x 42 -> E-202 channel
        cs, cr = N["E-202", "C1"], N["E-202", "C2"]
        self.run("150-CW-1203-A1A", "Cooling water supply", 150, "Carbon steel",
                 [(BL_END, 19.2, zb(150)), (42.7, 19.2, zb(150)), (42.7, RY, zb(150)), (42.7, RY, 3.8),
                  (42.7, cs[1], 3.8), (cs[0], cs[1], 3.8), cs],
                 valves=[(0, 2.9, "ISOLATING", "XV-1301"), (4, 3.0, "ISOLATING", "XV-1302")],
                 instr=[("PT", 0, 12.0, "PT-1301"), ("FT", 0, 27.0, "FT-1301")], bl="start", storey=T1)
        # ---- cooling water return: E-202 channel -> riser at x 48 -> rack tier 1 (y 19.8) -> BL
        self.run("150-CW-1204-A1A", "Cooling water return", 150, "Carbon steel",
                 [cr, (cr[0], cr[1], 3.2), (cr[0], RY, 3.2), (cr[0], RY, zb(150)), (cr[0], 19.8, zb(150)), (BL_END, 19.8, zb(150))],
                 valves=[(1, 2.2, "REGULATING", "FV-1302"), (4, -3.0, "ISOLATING", "XV-1303")],
                 instr=[("TT", 1, 4.0, "TT-1302"), ("PG", 4, 12.0, "PG-1302")], bl="end", storey=T1)
        # ---- product: E-202 shell bottom -> riser at x 51.2 -> rack tier 1 (y 20.4) -> BL
        p = N["E-202", "S2"]
        zp = zt(1, 100)
        self.run("100-PR-1205-A1A", "Process - Product", 100, "Stainless steel",
                 [p, (p[0], p[1], 0.5), (p[0], RY, 0.5), (p[0], RY, zp), (p[0], 20.4, zp), (BL_END, 20.4, zp)],
                 valves=[(1, 1.2, "ISOLATING", "XV-1205"), (4, -2.9, "ISOLATING", "XV-1206")],
                 instr=[("FT", 4, 17.0, "FT-1205"), ("PT", 4, 28.0, "PT-1205"), ("TT", 2, 3.0, "TT-2002", (-1.0, 0.0, 0.0))],
                 bl="end", storey=T1)
        # ---- flare: V-302 vapour outlet -> rack tier 2 (y 19.2) -> BL (off-site flare)
        v = N["V-302", "N3"]
        self.run("150-FL-1301-A1A", "Flare", 150, "Carbon steel",
                 [v, (v[0], v[1], zs2), (v[0], 19.2, zs2), (BL_END, 19.2, zs2)],
                 valves=[(2, -2.9, "ISOLATING", "XV-1401"), (1, 3.0, "ISOLATING", "XV-1402")],
                 instr=[("PT", 2, 12.0, "PT-1401"), ("FT", 2, 28.0, "FT-1401")], bl="end", storey=T2)

    def column_piping(self):
        N = self.nz
        cx, cy, R = CAREA["x"], CAREA["y"], CAREA["R"]
        zb = lambda dn: zt(1, dn)          # noqa: E731
        svc_f, svc_o, svc_p, svc_d = "Process - Crude feed", "Process - Exchanger outlet", "Process - Product", "Process - Pump discharge"
        # feed: battery limit -> rack tier 1 (y 21.0) -> north through the rack -> up to the column feed nozzle
        n1 = N["T-401", "N1"]
        xf = 15.0
        self.run("150-PR-1501-A1A", svc_f, 150, "Carbon steel",
                 [(BL_END, 21.0, zb(150)), (xf, 21.0, zb(150)), (xf, 21.0, 6.3), (xf, cy, 6.3), (xf, cy, n1[2]), n1],
                 valves=[(0, 2.9, "ISOLATING", "XV-1501"), (3, -1.0, "ISOLATING", "XV-1502")],
                 instr=[("PT", 0, 9.0, "PT-1501"), ("FT", 0, 14.0, "FT-1501")], bl="start", storey=T1)
        # overhead vapour: column top -> over the rack top -> down to the air cooler inlet header
        n2, ai = N["T-401", "N2"], N["A-401", "IN"]
        zo = CAREA["tl"] + CAREA["head"] + 2.6
        self.run("250-PR-1502-A1A", svc_o, 250, "Carbon steel",
                 [n2, (n2[0], n2[1], zo), (ai[0], 30.0, zo), (ai[0], 30.0, ai[2]), ai],
                 valves=[(2, 4.0, "ISOLATING", "XV-1503")], instr=[("PT", 1, 1.0, "PT-1502"), ("TT", 2, 7.0, "TT-1503")], storey=GRADE)
        # condensate: cooler outlet header -> reflux drum
        ao, vi = N["A-401", "OUT"], N["V-401", "IN"]
        self.run("150-PR-1503-A1A", svc_p, 150, "Carbon steel",
                 [ao, (ao[0], V401["y"] + 3.0, ao[2]), (ao[0], V401["y"] + 3.0, vi[2]), vi], valves=[(1, -1.5, "ISOLATING", "XV-1504")],
                 instr=[("TT", 0, 1.0, "TT-1504")], storey=GRADE)
        # reflux drum -> pump suction manifold -> P-401A/B
        vo = N["V-401", "OUT"]
        xm = vo[0]
        pa, pb = N["P-401A", "S"], N["P-401B", "S"]
        self.run("100-PR-1504-A1A", svc_d, 100, "Stainless steel",
                 [vo, (xm, vo[1], PUMP_ZS), (xm, pa[1], PUMP_ZS)], valves=[(1, 1.5, "ISOLATING", "XV-1505")])
        self.tee((xm, pa[1], PUMP_ZS), (0, 1, 0), 100, svc_d, "100-PR-1504-A1A", ["100-PR-1504-A1A", "100-PR-1506-A1A", "100-PR-1505-A1A"], "S401")
        self.run("100-PR-1506-A1A", svc_d, 100, "Stainless steel", [(xm, pa[1], PUMP_ZS), pa], valves=[(0, 1.2, "ISOLATING", "XV-1506")])
        self.run("100-PR-1505-A1A", svc_d, 100, "Stainless steel", [(xm, pa[1], PUMP_ZS), (xm, pb[1], PUMP_ZS), pb],
                 valves=[(1, -1.2, "ISOLATING", "XV-1507")])
        # discharge: risers, header, reflux line to the column
        xn, zd = P401["xw"] + 0.4, 3.2
        da, db = N["P-401A", "D"], N["P-401B", "D"]
        yo = 38.0
        n3 = N["T-401", "N3"]
        zr = 14.0
        self.run("100-PR-1508-A1A", svc_d, 100, "Stainless steel", [da, (xn, pa[1], zd)], valves=[(0, 0.8, "CHECK", "CV-4011")])
        self.run("100-PR-1509-A1A", svc_d, 100, "Stainless steel", [db, (xn, pb[1], zd), (xn, pa[1], zd)],
                 valves=[(0, 0.8, "CHECK", "CV-4012")], instr=[("PG", 1, 1.0, "PG-4011")])
        self.tee((xn, pa[1], zd), (0, 1, 0), 100, svc_d, "100-PR-1507-A1A", ["100-PR-1508-A1A", "100-PR-1509-A1A", "100-PR-1507-A1A"], "D401")
        self.run("100-PR-1507-A1A", svc_d, 100, "Stainless steel",
                 [(xn, pa[1], zd), (xn, yo, zd), (xn, yo, zr), (n3[0], yo, zr), n3],
                 valves=[(1, 1.0, "ISOLATING", "XV-1508"), (2, 3.0, "REGULATING", "FV-4001")],
                 instr=[("PT", 1, 5.0, "PT-4002"), ("FT", 2, 9.0, "FT-4001")])
        # reboiler loop: column draw-off -> reboiler bottom shell nozzle; reboiler top -> column return
        n4, n5 = N["T-401", "N4"], N["T-401", "N5"]
        s1, s2 = N["E-401", "S1"], N["E-401", "S2"]
        self.run("150-PR-1511-A1A", svc_p, 150, "Carbon steel", [n4, (s1[0], n4[1], n4[2]), (s1[0], s1[1], n4[2]), s1],
                 valves=[(0, 1.2, "ISOLATING", "XV-1511")])
        self.run("150-PR-1512-A1A", svc_p, 150, "Carbon steel", [s2, (s2[0], s2[1], n5[2]), (s2[0], n5[1], n5[2]), n5],
                 valves=[(2, -1.2, "ISOLATING", "XV-1512")])

    # ------------------------------------------------------------ transfer pumps, fire pump house, product / compressor / tank lines
    def transfer_pumps(self):
        """Tank transfer pumps P-501A/B outside the bund (south of its wall, north of the rack): shafts along -y, motors to the south."""
        N = self.nz
        ax = (0.0, -1.0, 0.0)
        for suf, x, kw, ls, ld in (("A", XT, 30.0, "1613", "1615"), ("B", XT + 4.5, 22.0, "1614", "1616")):
            tag = f"P-501{suf}"
            self.footing(x, YW - 1.5, 1.6, 4.0, tag, equipment=True)
            self.pump_set(tag, x, YW, kw, ax=ax, medium="Product")
            N[tag, "S"] = self.nozzle(tag, (x, YW, PUMP_ZS), (0, 1, 0), 150, "Process - Tank transfer", f"150-PR-{ls}-A1A", "S")
            N[tag, "D"] = self.nozzle(tag, (x, YW - 0.4, PUMP_ZS + PUMP_R), (0, 0, 1), 100, "Process - Tank transfer", f"100-PR-{ld}-A1A", "D")

    def ph_opening(self, wall, n, ox, w, sill, h, kind, tag=None):
        """An opening (void) in a pump house wall with its door, or none (a penetration for a pipe or the cable tray)."""
        el, wpl = wall["el"], wall["el"].ObjectPlacement
        zc = sill + h / 2
        opl = self.place_rel(wpl, (ox, -0.6, zc), (0.0, 1.0, 0.0), (1.0, 0.0, 0.0))
        op = self.f.create_entity("IfcOpeningElement", GlobalId=self.guid(), OwnerHistory=self.owner, Name=f"Opening PH-OP-{n:02d}", ObjectType="Opening",
                                  ObjectPlacement=opl, Representation=self.solid(self.rect(w, h), 1.2, "wall"), PredefinedType="OPENING")
        self.f.createIfcRelVoidsElement(self.guid(), self.owner, None, None, el, op)
        self.contained[GRADE].append(op)
        self.counts["IfcOpeningElement"] += 1
        self.recs.append(dict(el=op, gid=op.GlobalId, name=op.Name, cls="IfcOpeningElement", shape=None, cat="skip", tags=set(), run=None,
                              kind=None, truth=None, alt=None, aabb=None))
        if kind == "door":
            body = self.place_rel(wpl, (ox, -0.05, zc), (0.0, 1.0, 0.0), (1.0, 0.0, 0.0))
            door = self.elem(GRADE, "IfcDoor", f"Door {tag}", tag, "Single leaf 1.0 m", self.rect(w, h), 0.1, "door", pl=body, predef="DOOR",
                             pset="Pset_DoorCommon", props=[("FireRating", "FD60"), ("IsExternal", True), ("Reference", "D-90")], truth="ARC/DOR/08", cat="skip")
            self.f.createIfcRelFillsElement(self.guid(), self.owner, None, None, op, door["el"])

    def fire_pump_house(self):
        """Fire water pump house PH-701 with an electric pump P-701A, a diesel pump P-701B and a jockey pump P-701C, the water tank
        T-701 outside, the suction header from the tank and the discharge collector that runs below grade to the ring main."""
        N = self.nz
        X, Y, Z = (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)

        def fwrun(*a, **k):      # pump house pipework: short spools between tees, carried by the pump nozzles and wall brackets, no stand-alone supports
            k.setdefault("truth", FW_TRUTH)
            k["trench"] = True
            return self.run(*a, **k)

        x0, x1, y0, y1, H, T = PH["x0"], PH["x1"], PH["y0"], PH["y1"], PH["H"], PH["T"]
        S1, C3 = "250-FW-9101-D1A", "250-FW-9113-D1A"
        walls = {}
        spec = {"S": ((x0, y0), (x1, y0), ("PH-WS", S1, C3)), "N": ((x0, y1), (x1, y1), ("PH-WN",)), "W": ((x0, y0), (x0, y1), ("PH-WW",)),
                "E": ((x1, y0), (x1, y1), ("PH-WE",))}
        for key, (q0, q1, tg) in spec.items():
            L = math.hypot(q1[0] - q0[0], q1[1] - q0[1]) + (T if key in "SN" else -T)
            walls[key] = self.elem(GRADE, "IfcWall", f"Pump house wall {key}", f"PHW-{key}", "Block wall 200 mm", self.rect(L, T), H, "wall",
                                   anchor=((q0[0] + q1[0]) / 2, (q0[1] + q1[1]) / 2, 0.0), z=Z, x=(q1[0] - q0[0], q1[1] - q0[1], 0.0), predef="STANDARD",
                                   pset="Pset_WallCommon", props=[("IsExternal", True), ("LoadBearing", True), ("FireRating", "EI120")],
                                   truth="STR/WLS/04", cat="bldg", tags=tg)
        xm = (x0 + x1) / 2
        self.ph_opening(walls["S"], 1, -2.0 - xm, 1.0, 0.0, 2.1, "door", "D-PH1")
        self.ph_opening(walls["S"], 2, 1.0 - xm, 0.7, 0.75, 0.7, "pipe")       # suction header from the tank
        self.ph_opening(walls["S"], 3, 3.7 - xm, 0.7, 2.0, 1.2, "pipe")        # discharge collector to the ring main
        self.ph_opening(walls["N"], 4, 5.6 - xm, 0.9, 3.95, 0.8, "pipe")       # cable tray
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        self.elem(GRADE, "IfcSlab", "Pump house floor", "FL-PH", "Floor slab 200 mm", self.rect(x1 - x0, y1 - y0), 0.2, "civil", anchor=(cx, cy, -0.2),
                  predef="FLOOR", pset="Pset_SlabCommon", props=[("IsExternal", False), ("LoadBearing", True)], truth="STR/SLB/03",
                  alt={"subDiscipline": ["FND"], "division": []}, cat="bldg", tags=("PH-WS", S1, C3))
        self.elem(GRADE, "IfcSlab", "Pump house roof", "RF-PH", "Roof slab 250 mm", self.rect(x1 - x0 + 0.4, y1 - y0 + 0.4), 0.25, "roof", anchor=(cx, cy, H),
                  predef="ROOF", pset="Pset_SlabCommon", props=[("IsExternal", True), ("LoadBearing", True)], truth="STR/SLB/03",
                  alt={"subDiscipline": [], "division": ["07"]}, cat="bldg", tags=("PH-WN",))
        # pumps: shafts along +x, suction on the west face at x 3.3
        FWV = "FPR/EQP/21"
        ys = {"A": 7.4, "B": 9.4, "C": 11.1}
        for suf, kw, drv, dn_s, dn_d, ls, ld in (("A", 150.0, "motor", 200, 200, "9104", "9114"), ("B", 150.0, "diesel", 200, 200, "9105", "9115"),
                                                 ("C", 7.5, "motor", 100, 100, "9103", "9116")):
            tag = f"P-701{suf}"
            y = ys[suf]
            self.footing(4.8, y, 4.0, 1.6, tag, equipment=True)
            self.pump_set(tag, 3.3, y, kw, medium="Fire water", driver=drv, truth=FWV,
                          obj={"A": "Electric-driven fire pump", "B": "Diesel-driven fire pump", "C": "Jockey pump"}[suf])
            N[tag, "S"] = self.nozzle(tag, (3.3, y, PUMP_ZS), (-1, 0, 0), dn_s, "Fire water", f"{dn_s}-FW-{ls}-D1A", "S", truth=FW_TRUTH)
            N[tag, "D"] = self.nozzle(tag, (3.7, y, PUMP_ZS + PUMP_R), (0, 0, 1), dn_d, "Fire water", f"{dn_d}-FW-{ld}-D1A", "D", truth=FW_TRUTH)
        # controller, day tank
        self.elem(GRADE, "IfcElectricDistributionBoard", "Fire pump controller FPC-701", "FPC-701", "Fire pump controller 415 V", self.rect(0.5, 1.6), 2.0,
                  "board", anchor=(-3.5, 8.0, 0.2), predef="MOTORCONTROLCENTRE", pset="Pset_ElectricDistributionBoardTypeCommon",
                  props=[("Voltage", 415.0), ("RatedCurrent", 250.0), ("System", "Fire pump controller")], truth="ELE/PWR/26", tags=("FPC-701",))
        self.footing(-2.5, 11.2, 1.4, 1.4, "T-702", equipment=True)
        body = [pg.cyl((0, 0, 0), Z, 1.2, 0.5, "vessel"), pg.rev(pg.head_profile(0.5, 0.15, 5), (0, 0, 1.2), Z, X, "vessel")]
        self.elem(GRADE, "IfcTank", "Diesel day tank T-702", "T-702", "Diesel day tank 1 m3", None, None, None, anchor=(-2.5, 11.2, ZF), z=Z, x=X,
                  predef="VESSEL", pset="Pset_TankCommon", props=[("Volume m3", 1.0), ("Reference", "T-702")], truth=FWV,
                  alt={"subDiscipline": ["EQP"], "division": ["43"]}, tags=("T-702",), kind="equip", items=body)
        # water tank T-701 south of the house, outlet on its north side at x 1.0
        R_, H_, tx, ty = FWT["R"], FWT["H"], FWT["x"], FWT["y"]
        self.elem(GRADE, "IfcFooting", "Tank ring wall T-701", "F-T-701", "Tank ring wall foundation", self.circ(R_ + 0.3), 0.7, "civil", anchor=(tx, ty, -0.3),
                  predef="PAD_FOOTING", pset="Pset_FootingCommon", props=[("ConcreteGrade", "C32/40"), ("Reference", "T-701")], truth="CIV/FND/03", cat="ground",
                  tags=("T-701",))
        body = [pg.cyl((0, 0, 0), Z, H_, R_, "paint"), pg.cyl((0, 0, H_ - 0.7), Z, 0.12, R_ + 0.15, "paint", ri=R_ - 0.01),
                pg.rev([(R_, 0.0), (R_ * 0.5, 0.4), (0.0, 0.8), (0.0, 0.0)], (0, 0, H_), Z, X, "paint"), pg.cyl((0, 0, H_ + 0.8), Z, 0.2, 0.3, "paint")]
        body.append(dict(pg.cyl((0, 0, 1.7), Z, 0.07, R_ + 0.06, "paint", ri=R_ - 0.01), chk=False))
        self.elem(GRADE, "IfcTank", "Fire water storage tank T-701", "T-701", "Fixed-roof atmospheric tank", None, None, None, anchor=(tx, ty, ZF), z=Z, x=X,
                  predef="STORAGE", pset="Pset_TankCommon", props=[("Volume m3", 160.0), ("Reference", "T-701"), ("Roof", "Cone")], truth=FWV,
                  alt={"subDiscipline": [], "division": ["43"]}, tags=("T-701",), kind="equip", items=body)
        a = math.radians(-120)
        d = (math.cos(a), math.sin(a), 0.0)
        self.elem(GRADE, "IfcStair", "Tank ladder T-701", "LD-T-701", "Vertical ladder with safety cage", None, None, None,
                  anchor=(tx + (R_ + 0.28) * d[0], ty + (R_ + 0.28) * d[1], ZF), z=Z, x=d, predef="USERDEFINED", pset="Pset_StairCommon",
                  props=[("Reference", "LD-1"), ("Height", H_ + 1.0), ("Cage", True)], truth="ARC/STA/05", cat="skip", items=self.ladder_items(H_ + 1.0))
        N["T-701", "OUT"] = self.nozzle("T-701", (1.0, ty + math.sqrt(R_ * R_ - (1.0 - tx) ** 2), PUMP_ZS), (0, 1, 0), 250, "Fire water", S1, "OUT", truth=FW_TRUTH)
        self.instrument(GRADE, "LT", "LT-7001", "Level transmitter LT-7001 on T-701", (tx - R_, ty, 2.0), (-1.0, 0.0, 0.0), "LEVELSENSOR", "Level transmitter",
                        [("Range", "0-5 m")], tags=("T-701",))
        # suction header: tank -> tee A -> tee B -> jockey; branches to the three pumps
        sv = "Fire water"
        zs = PUMP_ZS
        n_out = N["T-701", "OUT"]
        fwrun(S1, sv, 250, "Ductile iron", [n_out, (1.0, ys["A"], zs)], valves=[(0, 1.5, "ISOLATING", "XV-7001")], truth=FW_TRUTH)
        fwrun("250-FW-9102-D1A", sv, 250, "Ductile iron", [(1.0, ys["A"], zs), (1.0, ys["B"], zs)], valves=[(0, 1.0, "ISOLATING", "XV-7002")], truth=FW_TRUTH)
        fwrun("100-FW-9103-D1A", sv, 100, "Ductile iron", [(1.0, ys["B"], zs), (1.0, ys["C"], zs), N["P-701C", "S"]],
                 valves=[(1, 0.9, "ISOLATING", "XV-7005")], truth=FW_TRUTH)
        self.tee((1.0, ys["A"], zs), Y, 250, sv, S1, [S1, "250-FW-9102-D1A", "200-FW-9104-D1A"], "FW-SA", truth=FW_TRUTH)
        self.tee((1.0, ys["B"], zs), Y, 250, sv, S1, ["250-FW-9102-D1A", "100-FW-9103-D1A", "200-FW-9105-D1A"], "FW-SB", truth=FW_TRUTH)
        fwrun("200-FW-9104-D1A", sv, 200, "Ductile iron", [(1.0, ys["A"], zs), N["P-701A", "S"]], valves=[(0, 1.0, "ISOLATING", "XV-7003")], truth=FW_TRUTH)
        fwrun("200-FW-9105-D1A", sv, 200, "Ductile iron", [(1.0, ys["B"], zs), N["P-701B", "S"]], valves=[(0, 1.0, "ISOLATING", "XV-7004")], truth=FW_TRUTH)
        # discharge: pump risers to the collector at z 2.6, check valve in each; collector C1 (north) .. C3 (to the ring main)
        zc = 2.6
        for suf, dn, nm in (("A", 200, "9114"), ("B", 200, "9115"), ("C", 100, "9116")):
            y = ys[suf]
            fwrun(f"{dn}-FW-{nm}-D1A", sv, dn, "Ductile iron", [N[f"P-701{suf}", "D"], (3.7, y, zc)],
                     valves=[(0, 0.9, "CHECK", f"CV-70{'6' if suf == 'A' else '7' if suf == 'B' else '8'}")], truth=FW_TRUTH)
        self.tee((3.7, ys["C"], zc), Y, 250, sv, "250-FW-9111-D1A", ["100-FW-9116-D1A", "250-FW-9111-D1A"], "FW-DC", truth=FW_TRUTH)
        fwrun("250-FW-9111-D1A", sv, 250, "Ductile iron", [(3.7, ys["C"], zc), (3.7, ys["B"], zc)], valves=[(0, 0.9, "ISOLATING", "XV-7010")], truth=FW_TRUTH)
        self.tee((3.7, ys["B"], zc), Y, 250, sv, "250-FW-9111-D1A", ["250-FW-9111-D1A", "250-FW-9112-D1A", "200-FW-9115-D1A"], "FW-DB", truth=FW_TRUTH)
        fwrun("250-FW-9112-D1A", sv, 250, "Ductile iron", [(3.7, ys["B"], zc), (3.7, ys["A"], zc)], valves=[(0, 0.9, "ISOLATING", "XV-7011")], truth=FW_TRUTH)
        self.tee((3.7, ys["A"], zc), Y, 250, sv, "250-FW-9112-D1A", ["250-FW-9112-D1A", C3, "200-FW-9114-D1A"], "FW-DA", truth=FW_TRUTH)
        ring_y = RING[2]
        fwrun(C3, sv, 250, "Ductile iron", [(3.7, ys["A"], zc), (3.7, 3.0, zc), (3.7, 3.0, -1.1), (3.7, ring_y, -1.1)],
                 valves=[(0, 3.3, "ISOLATING", "XV-7012")], instr=[("PT", 0, 1.0, "PT-7001")], trench=True, truth=FW_TRUTH)
        self.tee((3.7, ring_y, -1.1), X, 300, sv, "300-FW-9001-D1A", [C3], "FW-R1", truth=FW_TRUTH)

    def run_named(self, name):
        return next(r for r in self.runs if r["name"] == name)

    def process_lines(self):
        """The piping the first version left out: column product line to the tank farm, tank inlets / outlets / vents / drains, the
        transfer pumps and their line to the battery limit, the compressor suction, discharge, relief and KO-drum drain."""
        N = self.nz
        pr, tt = "Process - Product to storage", "Process - Tank transfer"
        zd = 3.2
        # ---- column product: tee on the reflux pump discharge (100-PR-1507) north of the pumps, east at z 3.2, over the bund wall,
        #      down to the T-501 inlet; a branch tee north to T-502
        r1507 = self.run_named("100-PR-1507-A1A")
        tp = self.branch_tee(r1507, 0, 2.3, "100-PR-1601-A1A", "P601")
        yp = tp[1]
        if abs(yp - (36.0 + TK_IN)) > 1e-6 or abs(N["T-502", "IN"][1] - (yp + 10.0)) > 1e-6:
            raise SystemExit(f"product tee at y={yp:.3f} does not line up with the tank inlets")
        xd = 51.6
        self.run("100-PR-1601-A1A", pr, 100, "Carbon steel", [tp, (xd, yp, zd), (xd, yp, 1.5), N["T-501", "IN"]],
                 valves=[(0, 1.0, "ISOLATING", "XV-6011"), (0, 3.1, "REGULATING", "FV-6001"), (1, 0.7, "ISOLATING", "XV-6012")],
                 instr=[("FT", 2, 0.8, "FT-6001")])
        r1601 = self.run_named("100-PR-1601-A1A")
        tb = self.branch_tee(r1601, 0, 5.0, "100-PR-1602-A1A", "P602")
        self.run("100-PR-1602-A1A", pr, 100, "Carbon steel", [tb, (tb[0], yp + 10.0, zd), (tb[0], yp + 10.0, 1.5), N["T-502", "IN"]],
                 valves=[(1, 0.7, "ISOLATING", "XV-6013")], instr=[("PT", 0, 5.0, "PT-6002")])
        # ---- tank outlets: T-502 outlet -> header south at x 52.2 (tee for T-501) -> over the bund wall -> pump suction manifold
        xh = XT
        yman = 26.4
        self.run("150-PR-1611-A1A", tt, 150, "Carbon steel",
                 [N["T-502", "OUT"], (xh, N["T-502", "OUT"][1], 0.8), (xh, 31.0, 0.8), (xh, 31.0, 2.0), (xh, 27.4, 2.0), (xh, 27.4, PUMP_ZS), (xh, yman, PUMP_ZS)],
                 valves=[(1, 1.5, "ISOLATING", "XV-6015")], instr=[("PT", 3, 1.5, "PT-6011")])
        y1 = N["T-501", "OUT"][1]
        self.run("150-PR-1612-A1A", tt, 150, "Carbon steel", [N["T-501", "OUT"], (xh, y1, 0.8)], valves=[(0, 0.5, "ISOLATING", "XV-6014")])
        self.tee((xh, y1, 0.8), (0, 1, 0), 150, tt, "150-PR-1611-A1A", ["150-PR-1611-A1A", "150-PR-1612-A1A"], "T501")
        self.tee((xh, yman, PUMP_ZS), (0, 1, 0), 150, tt, "150-PR-1611-A1A", ["150-PR-1611-A1A", "150-PR-1613-A1A", "150-PR-1614-A1A"], "S501")
        self.run("150-PR-1613-A1A", tt, 150, "Carbon steel", [(xh, yman, PUMP_ZS), N["P-501A", "S"]], valves=[(0, 0.6, "ISOLATING", "XV-6021")])
        self.run("150-PR-1614-A1A", tt, 150, "Carbon steel", [(xh, yman, PUMP_ZS), (xh + 4.5, yman, PUMP_ZS), N["P-501B", "S"]],
                 valves=[(1, 0.6, "ISOLATING", "XV-6022")])
        # ---- transfer pump discharge: risers to the rack level, tee, then south over the rack to lane y 21.6 and west to the battery limit
        zr = zt(1, 100)
        self.run("100-PR-1615-A1A", tt, 100, "Carbon steel", [N["P-501A", "D"], (xh, (YW - 0.4), zr)],
                 valves=[(0, 0.8, "CHECK", "CV-6031"), (0, 2.4, "ISOLATING", "XV-6033")])
        self.run("100-PR-1616-A1A", tt, 100, "Carbon steel", [N["P-501B", "D"], (xh + 4.5, (YW - 0.4), zr), (xh, (YW - 0.4), zr)],
                 valves=[(0, 0.8, "CHECK", "CV-6032"), (0, 2.4, "ISOLATING", "XV-6034")], instr=[("PG", 1, 2.2, "PG-6031")])
        self.tee((xh, (YW - 0.4), zr), (1, 0, 0), 100, tt, "100-PR-1617-A1A", ["100-PR-1615-A1A", "100-PR-1616-A1A", "100-PR-1617-A1A"], "D501")
        self.run("100-PR-1617-A1A", tt, 100, "Carbon steel", [(xh, (YW - 0.4), zr), (xh, 21.6, zr), (BL_END, 21.6, zr)],
                 valves=[(0, 1.4, "ISOLATING", "XV-6035"), (1, -2.9, "ISOLATING", "XV-6036")],
                 instr=[("FT", 1, 6.0, "FT-6101"), ("PT", 1, 20.0, "PT-6101")], bl="end", storey=T1)
        # ---- tank drains (east side, to a funnel on the bund floor) and vents (roof, with a pressure/vacuum breather valve)
        for k, tag in enumerate(("T-501", "T-502")):
            dr = N[tag, "DR"]
            self.run(f"050-DR-165{k + 1}-A1A", "Tank drain", 50, "Carbon steel", [dr, (63.0, dr[1], dr[2]), (63.0, dr[1], 0.25)],
                     valves=[(0, 0.9, "ISOLATING", f"XV-60{4 + k}1")], end_cap="drain")
            vt = N[tag, "VT"]
            self.run(f"100-VT-166{k + 1}-A1A", "Tank vent", 100, "Carbon steel", [vt, (vt[0], vt[1], vt[2] + 1.2)],
                     valves=[(0, 0.6, "PRESSURERELIEF", f"PV-50{k + 1}1")], end_cap="vent")
        # ---- compressor K-601: flare gas supply from the flare header to the KO drum V-601, suction, discharge, relief, drain
        fl = self.run_named("150-FL-1301-A1A")
        zs2 = zt(2, 150)
        v_in = N["V-601", "IN"]
        ts = self.branch_tee(fl, 2, self.s_at(fl, 2, 0, v_in[0]), "100-FL-1620-A1A", "F620")
        if abs(ts[0] - v_in[0]) > 0.02:
            raise SystemExit(f"flare tee at x={ts[0]:.2f}, the KO drum inlet is at x={v_in[0]:.2f}")
        zf = 9.4
        self.run("100-FL-1620-A1A", "Flare", 100, "Carbon steel", [(v_in[0], 19.2, zs2), (v_in[0], 19.2, zf), (v_in[0], 26.0, zf), (v_in[0], 26.0, v_in[2]), v_in],
                 valves=[(1, 1.7, "ISOLATING", "XV-6001"), (3, 2.0, "ISOLATING", "XV-6002")], instr=[("PT", 1, 5.0, "PT-6004")])
        vo, ks = N["V-601", "OUT"], N["K-601", "S"]
        self.run("150-FL-1621-A1A", "Flare", 150, "Carbon steel", [vo, (vo[0], vo[1], 4.3), (ks[0], vo[1], 4.3), (ks[0], ks[1], 4.3), ks],
                 valves=[(1, 1.0, "ISOLATING", "XV-6003"), (3, 0.7, "ISOLATING", "XV-6004")], instr=[("PT", 2, 1.0, "PT-6003")])
        kd = N["K-601", "D"]
        zk = zt(1, 100)
        yk = 22.2
        xs = 2.5
        self.run("100-FG-1622-A1A", "Fuel gas", 100, "Carbon steel",
                 [kd, (kd[0], kd[1], 3.6), (kd[0], 30.2, 3.6), (xs, 30.2, 3.6), (xs, 24.5, 3.6), (xs, 24.5, zk), (xs, yk, zk), (BL_END, yk, zk)],
                 valves=[(0, 0.6, "CHECK", "CV-6001"), (3, 1.5, "ISOLATING", "XV-6005"), (6, -1.2, "ISOLATING", "XV-6006")],
                 instr=[("PT", 3, 4.0, "PT-6005"), ("FT", 6, 4.0, "FT-6201")], bl="end", storey=T1)
        r1622 = self.run_named("100-FG-1622-A1A")
        xr = 1.0
        tr = self.branch_tee(r1622, 6, self.s_at(r1622, 6, 0, xr), "100-FL-1623-A1A", "F623")
        th = self.branch_tee(fl, 2, self.s_at(fl, 2, 0, xr), "100-FL-1623-A1A", "F623H")
        self.run("100-FL-1623-A1A", "Flare", 100, "Carbon steel", [tr, (tr[0], yk, 7.2), (tr[0], 19.2, 7.2), th],
                 valves=[(0, 1.0, "PRESSURERELIEF", "PSV-6001")])
        dr = N["V-601", "DR"]
        self.run("050-DR-1624-A1A", "Tank drain", 50, "Carbon steel", [dr, (dr[0] + 1.4, dr[1], dr[2]), (dr[0] + 1.4, dr[1], 0.4)],
                 valves=[(0, 0.9, "ISOLATING", "XV-6007")], end_cap="drain")

    # ------------------------------------------------------------ pipe shoes and guides on the rack
    def rack_shoes(self):
        """A pipe shoe with two guide angles on every cross beam a rack line crosses (skipped where a valve, joint or instrument of the
        line is in the way)."""
        n = skipped = 0
        for run in self.runs:
            r = run["r"]
            for li, (a, b, L, d, nsp, step) in enumerate(run["legs"]):
                if abs(d[0]) < 0.9:
                    continue
                zc = a[2]
                tier_top = 5.0 if abs(zc - (5.0 + SHOE + r + 0.005)) < 0.02 else 8.0 if abs(zc - (8.0 + SHOE + r + 0.005)) < 0.02 else None
                if tier_top is None or not (16.9 <= a[1] <= 23.1):
                    continue
                lo, hi = sorted((a[0], b[0]))
                for xf in COL_X:
                    if not (lo + 0.25 <= xf <= hi - 0.25):
                        continue
                    y = a[1]
                    shapes = [pg.shape_box((xf, y, tier_top + 0.05), np.eye(3), (0.15, 0.07, 0.05)),
                              pg.shape_box((xf, y - 0.11, tier_top + 0.04), np.eye(3), (0.15, 0.02, 0.04)),
                              pg.shape_box((xf, y + 0.11, tier_top + 0.04), np.eye(3), (0.15, 0.02, 0.04))]
                    if self.hits(shapes, ignore_run=run["name"], ignore_tags=("tier-steel",)):
                        skipped += 1
                        continue
                    n += 1
                    items = [pg.box((0, 0, 0.01), (0.30, 0.14, 0.02), "shoe"), pg.box((0, 0, 0.0625), (0.14, 0.07, 0.085), "shoe"),
                             pg.box((0, -0.11, 0.04), (0.30, 0.04, 0.08), "shoe"), pg.box((0, 0.11, 0.04), (0.30, 0.04, 0.08), "shoe")]
                    self.elem(GRADE, "IfcMember", f"Pipe shoe PS-{n:03d} on {run['name']}", f"PS-{n:03d}", "Pipe shoe with guides",
                              None, None, None, anchor=(xf, y, tier_top), predef="MEMBER", pset="Pset_MemberCommon",
                              props=[("Reference", "SHOE-1"), ("Line", run["name"])], truth="PIP/SUP/40",
                              alt={"subDiscipline": [], "division": ["05"]}, tags=(run["name"],), run=run["name"], kind="support",
                              items=items)
        self.nsup["Shoe"] += n
        self.shoe_skipped = skipped

    # ------------------------------------------------------------ plot details: tank farm, compressor, fire water, safety, lighting, site
    def free(self, shapes):
        return not self.hits(shapes)

    def find_free(self, x, y, make, search=(0.0, 0.6, -0.6, 1.2, -1.2, 1.8, -1.8, 2.4, -2.4)):
        """First (x + dx, y + dy) near the wanted spot where make(x, y) -> list of check shapes hits nothing."""
        for dx in search:
            for dy in search:
                if self.free(make(x + dx, y + dy)):
                    return x + dx, y + dy
        raise SystemExit(f"no free spot near {x:.1f},{y:.1f}")

    def tank_farm(self):
        X, Z = (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)
        bx0, bx1, by0, by1 = TANKS["bund"]
        H, T = 1.2, 0.3
        walls = {"S": ((bx0, by0), (bx1, by0)), "N": ((bx0, by1), (bx1, by1)), "W": ((bx0, by0), (bx0, by1)), "E": ((bx1, by0), (bx1, by1))}
        for key, (q0, q1) in walls.items():
            L = math.hypot(q1[0] - q0[0], q1[1] - q0[1]) + (T if key in "SN" else 0.0)
            c = ((q0[0] + q1[0]) / 2, (q0[1] + q1[1]) / 2, 0.0)
            x = (q1[0] - q0[0], q1[1] - q0[1], 0.0)
            self.elem(GRADE, "IfcWall", f"Bund wall {key}", f"BW-{key}", "Concrete bund wall 300 mm", self.rect(L, T), H, "civil", anchor=c, x=x,
                      predef="STANDARD", pset="Pset_WallCommon", props=[("IsExternal", True), ("LoadBearing", False), ("Reference", "BUND-1")],
                      truth="CIV/FND/03", alt={"subDiscipline": ["DRN"], "division": ["32"]}, cat="ground", tags=("bund",))
        self.elem(GRADE, "IfcSlab", "Bund floor", "BUND-FL", "Bund floor (concrete, sloped to sump)", self.rect(bx1 - bx0, by1 - by0), 0.2, "civil",
                  anchor=((bx0 + bx1) / 2, (by0 + by1) / 2, -0.2), predef="BASESLAB", pset="Pset_SlabCommon",
                  props=[("Reference", "BUND-2"), ("IsExternal", True), ("LoadBearing", False)], truth="CIV/PAV/32", cat="ground", tags=("bund",))
        sump = [pg.box((0, 0, -0.1), (0.9, 0.9, 0.2), "trench")]
        self.elem(GRADE, "IfcBuildingElementProxy", "Bund sump", "BUND-SP", "Bund sump with drain valve", None, None, None, anchor=(bx1 - 1.5, by0 + 1.5, 0.0),
                  pset="Pset_DrainTrenchCommon", props=[("Reference", "SUMP-1")], truth="CIV/DRN/33", cat="ground", tags=("bund",), items=sump)
        for k, (tag, (tx, ty)) in enumerate(TANKS["tanks"].items()):
            R, H_ = TANKS["R"], TANKS["H"]
            self.elem(GRADE, "IfcFooting", f"Tank ring wall {tag}", f"F-{tag}", "Tank ring wall foundation", self.circ(R + 0.3), 0.7, "civil",
                      anchor=(tx, ty, -0.3), predef="PAD_FOOTING", pset="Pset_FootingCommon",
                      props=[("ConcreteGrade", "C32/40"), ("Reference", tag)], truth="CIV/FND/03", cat="ground", tags=(tag,))
            roof = [[(R, 0.0), (R * 0.5, 0.45), (0.0, 0.9), (0.0, 0.0)]]
            body = [pg.cyl((0, 0, 0), Z, H_, R, "paint"), pg.cyl((0, 0, H_ - 0.7), Z, 0.12, R + 0.15, "paint", ri=R - 0.01),
                    pg.rev(roof[0], (0, 0, H_), Z, X, "paint"), pg.cyl((1.4, 0.0, H_ + 0.45), Z, 0.5, 0.16, "paint")]
            for z in (2.7, 5.4):                      # stiffening rings
                body.append(dict(pg.cyl((0, 0, z), Z, 0.07, R + 0.06, "paint", ri=R - 0.01), chk=False))
            self.elem(GRADE, "IfcTank", f"Storage tank {tag}", tag, "Fixed-roof atmospheric tank", None, None, None, anchor=(tx, ty, ZF), z=Z, x=X,
                      predef="STORAGE", pset="Pset_TankCommon", props=[("Volume m3", 400.0), ("Reference", tag), ("Roof", "Cone")],
                      truth="PIP/VES/43", tags=(tag,), kind="equip", items=body)
            # real connections: product inlet and transfer outlet on the west side (inlet 1.5 m north, outlet 1.5 m south of the tank
            # axis), a drain on the east side, a vent on the roof
            self.nz[tag, "IN"] = self.nozzle(tag, (tx - math.sqrt(R * R - TK_IN * TK_IN), ty + TK_IN, 1.5), (-1, 0, 0), 100,
                                             "Process - Product to storage", f"100-PR-160{k + 1}-A1A", "IN")
            oo = TK_OUT[tag]
            self.nz[tag, "OUT"] = self.nozzle(tag, (tx - math.sqrt(R * R - oo * oo), ty + oo, 0.8), (-1, 0, 0), 150,
                                              "Process - Tank transfer", f"150-PR-161{2 - k}-A1A", "OUT")
            self.nz[tag, "DR"] = self.nozzle(tag, (tx + R, ty, 0.7), (1, 0, 0), 50, "Tank drain", f"050-DR-165{k + 1}-A1A", "DR")
            self.nz[tag, "VT"] = self.nozzle(tag, (tx, ty, ZF + H_ + 0.9), (0, 0, 1), 100, "Tank vent",
                                             f"100-VT-166{k + 1}-A1A", "VT")
            # stair ladder with cage from the ring to the roof edge, handrail around the roof edge
            a = math.radians(250)
            d = (math.cos(a), math.sin(a), 0.0)
            self.elem(GRADE, "IfcStair", f"Tank ladder {tag}", f"LD-{tag}", "Vertical ladder with safety cage", None, None, None,
                      anchor=(tx + (R + 0.28) * d[0], ty + (R + 0.28) * d[1], ZF), z=Z, x=d, predef="USERDEFINED", pset="Pset_StairCommon",
                      props=[("Reference", "LD-1"), ("Height", H_ + 1.0), ("Cage", True)], truth="ARC/STA/05", cat="skip",
                      items=self.ladder_items(H_ + 1.0))
            its = []
            nn = 24
            ra = R - 0.1
            for j in range(nn):
                a0 = 2 * math.pi * j / nn
                a1 = 2 * math.pi * (j + 1) / nn
                am = (a0 + a1) / 2
                its.append(pg.box((ra * math.cos(a0), ra * math.sin(a0), 0.55), (0.05, 0.05, 1.1), "rail"))
                chord = 2 * ra * math.sin(math.pi / nn)
                ax = [(-math.sin(am), math.cos(am), 0), (math.cos(am), math.sin(am), 0), Z]
                its.append(pg.box((ra * math.cos(am), ra * math.sin(am), 1.08), (chord, 0.04, 0.04), "rail", ax=ax))
            self.elem(GRADE, "IfcRailing", f"Tank roof railing {tag}", f"RL-{tag}", "Handrail 1.1 m", None, None, None,
                      anchor=(tx, ty, ZF + H_), predef="HANDRAIL", pset="Pset_RailingCommon", props=[("Height", 1.1), ("Reference", "RL-1")],
                      truth="ARC/STA/05", cat="skip", items=its)
        self.instrument(GRADE, "LT", "LT-5001", "Level transmitter LT-5001 on T-501", (TANKS["tanks"]["T-501"][0], TANKS["tanks"]["T-501"][1] - TANKS["R"], 1.8),
                        (0.0, -1.0, 0.0), "LEVELSENSOR", "Level transmitter", [("Range", "0-8 m")], tags=("T-501",))
        self.instrument(GRADE, "LT", "LT-5002", "Level transmitter LT-5002 on T-502", (TANKS["tanks"]["T-502"][0], TANKS["tanks"]["T-502"][1] - TANKS["R"], 1.8),
                        (0.0, -1.0, 0.0), "LEVELSENSOR", "Level transmitter", [("Range", "0-8 m")], tags=("T-502",))

    def compressor_shelter(self):
        X, Y, Z = (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)
        c = KPK
        cx, cy = c["x"], c["y"]
        tag = "K-601"
        self.footing(cx, cy, 8.0, 3.6, tag, equipment=True)
        skid = [pg.box((0, 0, 0.1), (7.2, 2.6, 0.2), "steel"), pg.box((0, 0, 0.23), (7.0, 2.4, 0.06), "grating")]
        skid += [pg.box((-3.0 + 1.0 * k, 0, 0.1), (0.1, 2.6, 0.2), "steel") for k in range(7)]
        self.elem(GRADE, "IfcBuildingElementProxy", f"Compressor skid {tag}", f"SK-{tag}", "Package skid 7.2 x 2.6 m", None, None, None, anchor=(cx, cy, ZF),
                  pset="Pset_BuildingElementProxyCommon", props=[("Reference", f"SK-{tag}")], truth="PIP/PMP/43",
                  alt={"subDiscipline": ["EQP", "SUP"], "division": ["05"]}, tags=(tag,), kind="equip", items=skid)
        zc = ZF + 0.26 + 0.68
        comp = [pg.cyl((0, 0, 0), X, 2.4, 0.55, "pump"), pg.cyl((0.3, 0, 0.2), Z, 0.7, 0.3, "pump"), pg.cyl((1.5, 0, 0.2), Z, 0.7, 0.3, "pump"),
                pg.cyl((2.4, 0, 0), X, 0.15, 0.7, "pump"), pg.box((1.2, 0, -0.62), (2.0, 0.9, 0.12), "pump")]
        self.elem(GRADE, "IfcCompressor", f"Compressor {tag}", tag, "Reciprocating compressor", None, None, None, anchor=(cx - 1.6, cy, zc), z=Z, x=X,
                  predef="RECIPROCATING", pset="Pset_CompressorTypeCommon", props=[("Duty kW", 250.0), ("Reference", tag), ("Medium", "Fuel gas")],
                  truth="PIP/PMP/43", tags=(tag,), kind="equip", items=comp)
        guard = [pg.box((0.0, 0, 0.0), (0.9, 0.9, 0.9), "guard")]
        self.elem(GRADE, "IfcBuildingElementProxy", f"Coupling guard CG-{tag[2:]}", f"CG-{tag[2:]}", "Coupling guard", None, None, None,
                  anchor=(cx + 1.15, cy, zc), pset="Pset_BuildingElementProxyCommon", props=[("Reference", f"CG-{tag[2:]}")], truth="PIP/PMP/43",
                  alt={"subDiscipline": ["EQP", "SUP"], "division": []}, tags=(tag,), kind="equip", items=guard)
        motor = [pg.cyl((0, 0, 0), X, 2.2, 0.62, "motor"), pg.cyl((2.2, 0, 0), X, 0.25, 0.4, "motor"), pg.box((1.1, 0, 0.75), (0.5, 0.4, 0.3), "motor"),
                 pg.box((0.3, 0, -0.62), (0.4, 1.0, 0.1), "motor"), pg.box((1.9, 0, -0.62), (0.4, 1.0, 0.1), "motor")]
        self.elem(GRADE, "IfcElectricMotor", f"Motor M-{tag[2:]}", f"M-{tag[2:]}", "Motor 3-phase 6.6 kV", None, None, None,
                  anchor=(cx + 1.6, cy, zc), z=Z, x=X, predef="INDUCTION", pset="Pset_ElectricMotorCommon", props=[("Voltage", 6600.0), ("Driver", tag)],
                  truth="PIP/PMP/43", alt={"subDiscipline": [], "division": ["26"]}, tags=(tag,), kind="equip", items=motor)
        # suction scrubber V-601: small vertical vessel on the skid's east side
        vx, vy = cx + 2.5, cy + 2.4
        self.footing(vx, vy, 1.6, 1.6, "V-601", equipment=True)
        r_, h_ = 0.55, 2.2
        body = [pg.cyl((0, 0, 0), Z, h_, r_, "vessel"), pg.rev(pg.head_profile(r_, r_ / 2, 6), (0, 0, h_), Z, X, "vessel"),
                pg.rev(pg.head_profile(r_, r_ / 2, 6, below=True), (0, 0, 0), Z, X, "vessel")]
        for k in range(3):
            a = math.radians(90 + 120 * k)
            body.append(pg.box(((r_ - 0.08) * math.cos(a), (r_ - 0.08) * math.sin(a), -0.3), (0.1, 0.1, 0.6), "steel"))
        self.elem(GRADE, "IfcTank", "Suction scrubber V-601", "V-601", "Vertical separator", None, None, None, anchor=(vx, vy, ZF + 0.6), z=Z, x=X,
                  predef="VESSEL", pset="Pset_TankCommon", props=[("Volume m3", 1.8), ("Reference", "V-601"), ("Heads", "2:1 elliptical")],
                  truth="PIP/VES/43", tags=("V-601",), kind="equip", items=body)
        N = self.nz
        N["V-601", "OUT"] = self.nozzle("V-601", (vx, vy, ZF + 0.6 + h_ + r_ / 2), (0, 0, 1), 150, "Flare", "150-FL-1621-A1A", "OUT")
        N["V-601", "IN"] = self.nozzle("V-601", (vx - 0.4, vy - math.sqrt(r_ * r_ - 0.16), 2.9), (0, -1, 0), 100, "Flare", "100-FL-1620-A1A", "IN")
        N["V-601", "DR"] = self.nozzle("V-601", (vx + r_, vy, 1.35), (1, 0, 0), 50, "Tank drain", "050-DR-1624-A1A", "DR")
        N["K-601", "S"] = self.nozzle("K-601", (cx - 1.6 + 0.3, cy + 0.0, zc + 0.9), (0, 0, 1), 150, "Flare", "150-FL-1621-A1A", "S")
        N["K-601", "D"] = self.nozzle("K-601", (cx - 1.6 + 1.5, cy + 0.0, zc + 0.9), (0, 0, 1), 100, "Fuel gas", "100-FG-1622-A1A", "D")
        self.instrument(GRADE, "PT", "PT-6001", "Pressure transmitter PT-6001 on V-601", (vx + r_, vy, ZF + 1.8), (1.0, 0.0, 0.0), "PRESSURESENSOR",
                        "Pressure transmitter", [("Range", "0-10 bar")], tags=("V-601",))
        # shelter: four posts, roof beams, roof sheeting, a monorail under the roof
        x0, x1, y0, y1 = cx - 5.0, cx + 5.0, cy - 4.0, cy + 4.0
        H = 5.5
        for i, (px, py) in enumerate(((x0, y0), (x1, y0), (x0, y1), (x1, y1), (cx, y0), (cx, y1))):
            tg = f"KS-C{i + 1}"
            self.elem(GRADE, "IfcColumn", f"Shelter column {tg}", tg, "SHS 250x250", self.rect(0.25, 0.25), H, "steel", anchor=(px, py, 0.0), predef="COLUMN",
                      pset="Pset_ColumnCommon", props=[("Reference", "SHS 250x250"), ("LoadBearing", True)], truth="STR/COL/05", cat="struct")
            self.footing(px, py, 0.8, 0.8, tg)
        for k, (ya, nm) in enumerate(((y0, "S"), (y1, "N"))):
            self.elem(GRADE, "IfcBeam", f"Shelter eaves beam KS-B{nm}", f"KS-B{nm}", "UB 305x165x40", self.rect(0.165, 0.30), x1 - x0, "steel",
                      anchor=(x0, ya, H - 0.15), z=X, predef="BEAM", pset="Pset_BeamCommon", props=[("Reference", "UB 305x165x40"), ("Span", x1 - x0), ("LoadBearing", True)],
                      truth="STR/BEM/05", cat="struct")
        for k, xx in enumerate((x0, cx, x1)):
            self.elem(GRADE, "IfcBeam", f"Shelter rafter KS-R{k + 1}", f"KS-R{k + 1}", "UB 305x165x40", self.rect(0.165, 0.30), y1 - y0, "steel",
                      anchor=(xx, y0, H - 0.15), z=Y, predef="BEAM", pset="Pset_BeamCommon", props=[("Reference", "UB 305x165x40"), ("Span", y1 - y0), ("LoadBearing", True)],
                      truth="STR/BEM/05", cat="struct")
        self.elem(GRADE, "IfcSlab", "Shelter roof sheeting", "KS-ROOF", "Profiled steel roof sheeting", self.rect(x1 - x0 + 0.8, y1 - y0 + 0.8), 0.06, "roof",
                  anchor=((x0 + x1) / 2, (y0 + y1) / 2, H), predef="ROOF", pset="Pset_SlabCommon",
                  props=[("Reference", "ROOF-1"), ("IsExternal", True), ("LoadBearing", False)], truth="ARC/ROF/07", cat="struct")
        self.elem(GRADE, "IfcBeam", "Shelter monorail KS-M", "KS-M", "Monorail beam IPE 300", self.rect(0.15, 0.30), x1 - x0 - 1.0, "steel",
                  anchor=(x0 + 0.5, cy, H - 0.45), z=X, predef="BEAM", pset="Pset_BeamCommon", props=[("Reference", "IPE 300"), ("Span", x1 - x0 - 1.0), ("LoadBearing", True)],
                  truth="STR/BEM/05", cat="struct")

    def fire_water(self):
        """Ring main (buried, ductile iron DN300) round the plot with hydrants and monitors; eye-wash stations."""
        Z = (0.0, 0.0, 1.0)
        xw, xe, ys, yn = RING
        corners = [(xw, ys), (xe, ys), (xe, yn), (xw, yn), (xw, ys)]
        n = 0
        ring = []
        pts = []
        for i in range(4):
            a, b = corners[i], corners[i + 1]
            L = math.hypot(b[0] - a[0], b[1] - a[1])
            m = math.ceil(L / 6.0)
            d = ((b[0] - a[0]) / L, (b[1] - a[1]) / L, 0.0)
            for k in range(m):
                s0 = L * k / m
                p = (a[0] + d[0] * s0, a[1] + d[1] * s0, -1.1)
                n += 1
                ring.append(self.elem(GRADE, "IfcPipeSegment", f"Fire water ring main FW-{n:02d}", f"FW-{n:02d}", "Ductile iron DN300 (buried)", self.circ(0.17), L / m, ("Pipe - Fire water", (0.80, 0.12, 0.10)),
                          anchor=p, z=d, predef="RIGIDSEGMENT", pset="Pset_PipeSegmentTypeCommon", props=[("NominalDiameter", 300.0), ("Material", "Ductile iron"), ("LineNumber", "300-FW-9001-D1A")],
                          truth="FPR/STP/21", alt={"subDiscipline": [], "division": ["33"]}, cat="skip", tags=("fire water",)))
        hyd, mons = [], []
        spots = [(-24.0, ys), (6.0, ys), (36.0, ys), (60.0, ys), (xe, 6.0), (xe, 28.0), (xe, 48.0), (60.0, yn), (36.0, yn), (12.0, yn), (-12.0, yn), (xw, 40.0), (xw, 18.0), (xw, 0.0)]
        for i, (hx, hy) in enumerate(spots):
            tag = f"FH-{i + 1:02d}"
            def mk(x, y):
                return [shape_cyl((x, y, 0.0), (0, 0, 1), 1.0, 0.16)]
            x, y = self.find_free(hx + (0.9 if hx == xw else -0.9 if hx == xe else 0.0), hy + (0.9 if hy == ys else -0.9 if hy == yn else 0.0), mk)
            its = [pg.cyl((0, 0, 0.0), Z, 0.08, 0.14, "fire"), pg.cyl((0, 0, 0.0), Z, 0.9, 0.075, "fire"), pg.cyl((0, 0, 0.9), Z, 0.1, 0.1, "fire"),
                   pg.cyl((0, 0, 0.55), (1, 0, 0), 0.16, 0.045, "fire"), pg.cyl((0, 0, 0.55), (-1, 0, 0), 0.16, 0.045, "fire")]
            hyd.append(self.elem(GRADE, "IfcFireSuppressionTerminal", f"Hydrant {tag}", tag, "Pillar hydrant 2 outlet", None, None, None, anchor=(x, y, 0.0), z=Z, x=(1.0, 0.0, 0.0),
                                 predef="FIREHYDRANT", pset="Pset_FireSuppressionTerminalTypeCommon", props=[("Reference", "FH-1"), ("Outlets", 2.0)], truth="FPR/STP/21",
                                 tags=(tag, "fire water"), kind="equip", items=its))
        mspots = [(CAREA["x"] - 6.0, CAREA["y"] + 3.0), (CAREA["x"] + 8.0, CAREA["y"] + 6.0), (30.0, -2.0), (46.0, 14.0), (KPK["x"] + 6.5, KPK["y"] - 3.0), (TANKS["bund"][0] - 1.5, 32.0)]
        for i, (mx, my) in enumerate(mspots):
            tag = f"FM-{i + 1:02d}"
            def mk2(x, y):
                return [shape_cyl((x, y, 0.0), (0, 0, 1), 1.5, 0.3)]
            x, y = self.find_free(mx, my, mk2)
            its = [pg.cyl((0, 0, 0.0), Z, 0.06, 0.22, "fire"), pg.cyl((0, 0, 0.0), Z, 1.2, 0.09, "fire"), pg.cyl((0, 0, 1.2), Z, 0.12, 0.13, "fire"),
                   pg.cyl((0, 0, 1.3), (0.8, 0.0, 0.6), 0.7, 0.05, "fire"), pg.cyl((0.45, 0, 1.72), (0.8, 0.0, 0.6), 0.25, 0.07, "fire"),
                   pg.cyl((-0.1, 0, 1.28), (-1, 0, 0), 0.35, 0.03, "fire")]
            mons.append(self.elem(GRADE, "IfcFireSuppressionTerminal", f"Fire monitor {tag}", tag, "Water/foam monitor 2000 l/min", None, None, None, anchor=(x, y, 0.0), z=Z,
                                  x=(1.0, 0.0, 0.0), predef="USERDEFINED", pset="Pset_FireSuppressionTerminalTypeCommon", props=[("Reference", "FM-1"), ("Flow l/min", 2000.0)],
                                  truth="FPR/EXT/21", tags=(tag, "fire water"), kind="equip", items=its))
        ew = []
        espots = [PUMP_GROUPS["101"]["xw"] - 1.5, 10.0], [PUMP_GROUPS["102"]["xw"] - 1.5, 10.0], [CAREA["x"] - 4.0, CAREA["y"] - 3.5], [E401["x0"] + 6.0, E401["cy"] + 2.5], \
                 [TANKS["bund"][0] - 1.8, 38.0], [KPK["x"] - 6.5, KPK["y"] + 1.0]
        for i, (ex, ey) in enumerate(espots):
            tag = f"EW-{i + 1:02d}"
            def mk3(x, y):
                return [shape_cyl((x, y, 0.0), (0, 0, 1), 2.4, 0.4)]
            x, y = self.find_free(ex, ey, mk3)
            its = [pg.cyl((0, 0, 0.0), Z, 0.05, 0.2, "safety"), pg.cyl((0, 0, 0.0), Z, 2.3, 0.04, "safety"), pg.cyl((0, 0, 0.95), Z, 0.1, 0.23, "safety"),
                   pg.cyl((0, 0, 2.3), Z, 0.07, 0.17, "safety"), pg.box((0.0, -0.15, 1.5), (0.04, 0.3, 0.04), "safety"), pg.cyl((0, -0.3, 1.0), Z, 0.5, 0.012, "safety")]
            ew.append(self.elem(GRADE, "IfcSanitaryTerminal", f"Eye-wash and shower {tag}", tag, "Emergency eye-wash and shower", None, None, None, anchor=(x, y, 0.0), z=Z,
                                x=(1.0, 0.0, 0.0), predef="SANITARYFOUNTAIN", pset="Pset_SanitaryTerminalTypeCommon", props=[("Reference", "EW-1")], truth="PLB/FIX/22",
                                tags=(tag,), kind="equip"  , items=its))
        self.systems.setdefault("Fire water", ("FIREPROTECTION", []))[1].extend(r["el"] for r in ring + hyd + mons)

    def site_details(self):
        Z = (0.0, 0.0, 1.0)
        # north road, east road extension with kerbs; fences all round with panels; lighting poles
        self.elem(GRADE, "IfcSlab", "Perimeter road north", "ROAD-N", "Road (concrete)", self.rect(96.0, 4.0), 0.4, "road", anchor=(18.0, 58.0, -0.4), predef="BASESLAB",
                  pset="Pset_SlabCommon", props=[("Reference", "RD-3"), ("IsExternal", True), ("LoadBearing", True)], truth="CIV/PAV/32", cat="ground")
        self.elem(GRADE, "IfcSlab", "Perimeter road east north", "ROAD-E2", "Road (concrete)", self.rect(4.0, 24.0), 0.4, "road", anchor=(70.0, 48.0, -0.4), predef="BASESLAB",
                  pset="Pset_SlabCommon", props=[("Reference", "RD-2"), ("IsExternal", True), ("LoadBearing", True)], truth="CIV/PAV/32", cat="ground")
        for i in range(32):
            self.elem(GRADE, "IfcBuildingElementProxy", f"Kerb KB-N-{i + 1:02d}", f"KB-N-{i + 1:02d}", "Kerb (concrete, 3 m)", self.rect(3.0, 0.3), 0.15, "civil",
                      anchor=(-28.5 + 3.0 * i, 56.0, 0.0), pset="Pset_KerbCommon", props=[("Reference", "KB-1"), ("Length", 3.0)], truth="CIV/PAV/32", cat="ground")
        for i in range(8):
            self.elem(GRADE, "IfcBuildingElementProxy", f"Kerb KB-E-{i + 19:02d}", f"KB-E-{i + 19:02d}", "Kerb (concrete, 3 m)", self.rect(0.3, 3.0), 0.15, "civil",
                      anchor=(68.0, 39.5 + 3.0 * i, 0.0), pset="Pset_KerbCommon", props=[("Reference", "KB-2"), ("Length", 3.0)], truth="CIV/PAV/32", cat="ground")
        posts = []
        for i in range(17):
            posts.append(("N", (-24.0 + 6.0 * i, 62.0)))
        for i in range(14):
            posts.append(("W", (-40.0, -18.0 + 6.0 * i)))
        for i in range(4):
            posts.append(("E", (74.0, 42.0 + 6.0 * i)))
        for i, (side, (x, y)) in enumerate(posts):
            self.elem(GRADE, "IfcBuildingElementProxy", f"Fence post FP-{side}-{i + 1:02d}", f"FP-{side}2-{i + 1:02d}", "Fence post 2.4 m", self.rect(0.1, 0.1), 2.4, "civil",
                      anchor=(x, y, 0.0), pset="Pset_FenceCommon", props=[("Height", 2.4), ("Reference", "FN-1")], truth="CIV/LND/32", cat="ground")
        panels = []
        for i in range(15):
            panels.append(((-24.0 + 6.0 * i + 3.0, -18.5), 6.0, 0))
        for i in range(9):
            panels.append(((74.0, -18.0 + 6.0 * i + 3.0), 6.0, 1))
        for i in range(16):
            panels.append(((-24.0 + 6.0 * i + 3.0, 62.0), 6.0, 0))
        for i in range(13):
            panels.append(((-40.0, -18.0 + 6.0 * i + 3.0), 6.0, 1))
        for i in range(4):
            panels.append(((74.0, 39.0 + 6.0 * i), 6.0, 1))
        for i, ((x, y), L, vert) in enumerate(panels):
            sz = (0.04, L - 0.2) if vert else (L - 0.2, 0.04)
            self.elem(GRADE, "IfcBuildingElementProxy", f"Fence panel FN-{i + 1:03d}", f"FN-{i + 1:03d}", "Chain-link fence panel 1.8 m", self.rect(*sz), 1.8, "rail",
                      anchor=(x, y, 0.3), pset="Pset_FenceCommon", props=[("Height", 1.8), ("Reference", "FN-2")], truth="CIV/LND/32", cat="ground")
        # gate: two leaves on the east road at the south of the fence
        # lighting poles along the roads and fence line
        lights = []
        lspots = [(x, -13.0) for x in (-18.0, -2.0, 14.0, 30.0, 46.0, 62.0)] + [(x, 55.0) for x in (-24.0, -8.0, 8.0, 24.0, 40.0, 56.0)] + [(67.0, y) for y in (-8.0, 14.0, 36.0)]
        for i, (lx, ly) in enumerate(lspots):
            tag = f"LP-{i + 1:02d}"
            def mk(x, y):
                return [shape_cyl((x, y, 0.0), (0, 0, 1), 8.0, 0.2)]
            x, y = self.find_free(lx, ly, mk)
            toward = (0.0, 1.0, 0.0) if y < 20 else (0.0, -1.0, 0.0)
            if abs(x - 67.0) < 1.5:
                toward = (-1.0, 0.0, 0.0)
            its = [pg.cyl((0, 0, 0.0), Z, 0.02 + 0.0, 0.2, "pole"), pg.cyl((0, 0, 0.02), Z, 7.8, 0.075, "pole"),
                   pg.box((toward[0] * 0.7, toward[1] * 0.7, 7.85), (0.3 if toward[1] else 1.5, 1.5 if toward[1] else 0.3, 0.07), "pole"),
                   pg.box((toward[0] * 1.2, toward[1] * 1.2, 7.75), (0.5 if toward[1] else 0.7, 0.7 if toward[1] else 0.5, 0.12), "light")]
            lights.append(self.elem(GRADE, "IfcLightFixture", f"Lighting pole {tag}", tag, "8 m pole with LED floodlight", None, None, None, anchor=(x, y, 0.0), z=Z, x=(1.0, 0.0, 0.0),
                                    pset="Pset_LightFixtureTypeCommon", props=[("Power W", 150.0), ("Lumens", 19000.0), ("Height", 8.0)], truth="ELE/LTG/26",
                                    alt={"subDiscipline": [], "division": ["33"]}, tags=(tag,), kind="equip", items=its))
        self.assign(lights, "Lighting", "LIGHTING")

    def instrument_stands(self):
        """Field-mounted indicating controllers on stands beside the column and the reflux drum (LIC)."""
        Z = (0.0, 0.0, 1.0)
        for tag, near, host in (("LIC-4001", (CAREA["x"], CAREA["y"] - 4.6), "T-401"), ("LIC-4002", (V401["x"] + 0.0, V401["y"] - 2.6), "V-401")):
            def mk(x, y):
                return [shape_box((x, y, 0.8), [(1, 0, 0), (0, 1, 0), (0, 0, 1)], (0.25, 0.2, 0.8))]
            x, y = self.find_free(near[0], near[1], mk)
            its = [pg.cyl((0, 0, 0), Z, 1.25, 0.04, "steel"), pg.cyl((0, 0, 0), Z, 0.02, 0.15, "steel"), pg.box((0, 0, 1.45), (0.32, 0.18, 0.4), "board"),
                   pg.box((0, -0.1, 1.5), (0.22, 0.02, 0.2), "sensor")]
            self.elem(GRADE, "IfcController", f"Level indicating controller {tag}", tag, "Level indicating controller on stand", None, None, None, anchor=(x, y, 0.0), z=Z,
                      x=(1.0, 0.0, 0.0), predef="PROPORTIONAL", pset="Pset_ControllerTypeCommon", props=[("Measurand", "Level"), ("Loop", tag.replace("LIC", "LT"))],
                      truth="INS/CTL/40", tags=(tag, host), kind="sensor", items=its)

    def site_fill(self):
        """Road markings, junction boxes at the field instruments, anchor bolt sets at the rack bases, covers on the cable trays."""
        Z = (0.0, 0.0, 1.0)
        n = 0
        dashes = [((x + 1.5, -16.0), 3.0, 0) for x in range(-22, 66, 6)] + [((x + 1.5, 58.0), 3.0, 0) for x in range(-28, 66, 6)] \
            + [((70.0, y + 1.5), 3.0, 1) for y in range(-14, 58, 6)]
        for (x, y), L, vert in dashes:
            n += 1
            sz = (0.12, L) if vert else (L, 0.12)
            self.elem(GRADE, "IfcBuildingElementProxy", f"Road marking RM-{n:03d}", f"RM-{n:03d}", "Road centre-line marking", self.rect(*sz), 0.01, "marker2",
                      anchor=(x, y, 0.0), pset="Pset_BuildingElementProxyCommon", props=[("Reference", "RM-1")], truth="CIV/PAV/32", cat="ground")
        nb = nskip = 0
        for rec in [r for r in self.recs if r["cls"] in ("IfcSensor", "IfcController") and r["aabb"] is not None]:
            lo, hi = rec["aabb"]
            c = (lo + hi) / 2
            done = False
            for off in ((0.32, 0, 0), (-0.32, 0, 0), (0, 0.32, 0), (0, -0.32, 0), (0.32, 0, 0.25), (-0.32, 0, 0.25), (0, 0.32, 0.25), (0, -0.32, 0.25)):
                q = (c[0] + off[0], c[1] + off[1], c[2] + off[2])
                sh = [shape_box(q, [(1, 0, 0), (0, 1, 0), (0, 0, 1)], (0.1, 0.07, 0.1))]
                if self.free(sh):
                    nb += 1
                    tg = f"JB-{nb:03d}"
                    self.elem(GRADE, "IfcJunctionBox", f"Junction box {tg} for {rec['el'].Tag}", tg, "Instrument junction box IP66", self.rect(0.2, 0.14), 0.2, "board",
                              anchor=(q[0], q[1], q[2] - 0.1), predef="DATA", pset="Pset_JunctionBoxTypeCommon", props=[("Reference", "JB-1"), ("Loop", str(rec["el"].Tag))],
                              truth="INS/NET/40", tags=(tg,) + tuple(rec["tags"]), kind="sensor")
                    done = True
                    break
            nskip += not done
        for i, x in enumerate(COL_X):
            for y in ROW_Y:
                tg = f"AB-{i + 1:02d}{'A' if y == ROW_Y[0] else 'B'}"
                its = [pg.box((sx * 0.19, sy * 0.19, 0.06), (0.04, 0.04, 0.12), "bolt") for sx in (-1, 1) for sy in (-1, 1)]
                self.elem(GRADE, "IfcMechanicalFastener", f"Anchor bolt set {tg}", tg, "Anchor bolts 4 x M24", None, None, None, anchor=(x, y, 0.42), z=Z, x=(1.0, 0.0, 0.0),
                          predef="ANCHORBOLT", pset="Pset_MechanicalFastenerCommon", props=[("Reference", "AB-M24"), ("Quantity", 4.0)], truth="STR/BRC/05", cat="skip", items=its)
        nc = 0
        for t in self.trays:
            for rec in t["recs"]:
                pass
        self.nbox, self.nbox_skipped = nb, nskip

    # ------------------------------------------------------------ line supports
    def hits(self, shapes, ignore_run=None, ignore_tags=()):
        """True if any of the candidate shapes overlaps an existing body (beyond the contact tolerance)."""
        cand = [r for r in self.recs if r["aabb"] is not None]
        lo = np.array([r["aabb"][0] for r in cand])
        hi = np.array([r["aabb"][1] for r in cand])
        for s in shapes:
            slo, shi = shape_aabb(s)
            m = np.all(lo <= shi, axis=1) & np.all(hi >= slo, axis=1)
            for i in np.nonzero(m)[0]:
                r = cand[i]
                if ignore_run and r["run"] == ignore_run and r["kind"] == "pipe":
                    continue
                if r["tags"] & set(ignore_tags):
                    continue
                if self.clash(s, r["shape"], both=r["cat"] not in ("ground", "bldg")):
                    self.last_hit = r["name"]
                    return True
        return False

    def clash(self, a, b, cache=None, both=True):
        pa = cache(a) if cache else sample_points(a)
        if np.any(inside(pa, b, TOL_CLASH)):
            return True
        if not both:
            return False
        pb = cache(b) if cache else sample_points(b)
        return bool(np.any(inside(pb, a, TOL_CLASH)))

    def support_t(self, run, p, across, zbot, style="support", tag_prefix="Pipe", sub="SUP", width=0.6, cat="mepi",
                  truth="PIP/SUP/40", alt=None, tags=None, cls="IfcMember", kind="support"):
        """Try to build a T-support (or a sleeper when low) under pipe point p; returns False when it would clash."""
        tags = tags if tags is not None else (run["name"],)
        low = zbot <= 0.9 and tag_prefix == "Pipe"
        ax = vunit(across)
        along = vcross((0, 0, 1), ax)
        if low:
            w_x, w_y = (0.9, 0.3) if abs(ax[0]) > 0.5 else (0.3, 0.9)
            shapes = [shape_box((p[0], p[1], zbot / 2), [(1, 0, 0), (0, 1, 0), (0, 0, 1)], (w_x / 2, w_y / 2, zbot / 2))]
            if self.hits(shapes, ignore_run=run["name"]):
                return False
            self.nsup["sleeper"] += 1
            n = self.nsup["sleeper"]
            self.elem(GRADE, "IfcBuildingElementProxy", f"Pipe sleeper PSL-{n:02d}", f"PSL-{n:02d}", "Concrete pipe sleeper",
                      self.rect(w_x, w_y), zbot, "civil", anchor=(p[0], p[1], 0.0), pset="Pset_BuildingElementProxyCommon",
                      props=[("Reference", "PSL-1")], truth="PIP/SUP/40", alt={"subDiscipline": [], "division": ["03"]},
                      tags=tags, run=run["name"], kind="support")
            return True
        for vr in self.recs:           # keep clear of the valves of the line it carries
            if vr["kind"] == "valve" and vr["run"] == run["name"] and vr["aabb"] is not None and run["name"].split("-")[2].startswith("15"):
                lo_, hi_ = vr["aabb"]
                if lo_[0] - 0.12 <= p[0] <= hi_[0] + 0.12 and lo_[1] - 0.12 <= p[1] <= hi_[1] + 0.12:
                    return False
        post_w = 0.2 if zbot > 3.0 else 0.15 if zbot < 10.0 else 0.3
        bar_t = 0.1
        bases = [0.0]           # a post stands on the ground, or (second choice) on the equipment foundation it would otherwise hit
        for fr in self.recs:
            if fr["cls"] == "IfcFooting" and fr["aabb"] is not None and fr["cat"] == "ground":
                flo, fhi = fr["aabb"]
                if flo[0] + post_w / 2 <= p[0] <= fhi[0] - post_w / 2 and flo[1] + post_w / 2 <= p[1] <= fhi[1] - post_w / 2 and fhi[2] > 0.05:
                    bases.append(float(fhi[2]))
        for base in bases:
            post_h = zbot - bar_t - base
            shapes = [shape_box((p[0], p[1], base + post_h / 2), [(1, 0, 0), (0, 1, 0), (0, 0, 1)], (post_w / 2, post_w / 2, post_h / 2)),
                      shape_box((p[0], p[1], zbot - bar_t / 2), [along, ax, (0, 0, 1)], (0.075, width / 2, bar_t / 2))]
            if not self.hits(shapes, ignore_run=run["name"], ignore_tags=tags if tag_prefix == "Tray" else ()):
                break
        else:
            return False
        self.nsup[tag_prefix] += 1
        n = self.nsup[tag_prefix]
        key = "TS" if tag_prefix == "Pipe" else "CS"
        self.elem(GRADE, cls, f"{tag_prefix} T-support post {key}-{n:02d}", f"{key}-{n:02d}A", f"{tag_prefix} support post",
                  self.rect(post_w, post_w), post_h, style, anchor=(p[0], p[1], base), predef="POST",
                  pset="Pset_MemberCommon", props=[("Reference", f"{key}-POST"), ("LoadBearing", True)],
                  truth=truth, alt=alt or {"subDiscipline": [], "division": ["05"]}, tags=tags, run=run["name"], kind="support")
        a0 = vsub((p[0], p[1], zbot - bar_t), vscale(ax, width / 2))
        self.elem(GRADE, cls, f"{tag_prefix} T-support crossbar {key}-{n:02d}", f"{key}-{n:02d}B", f"{tag_prefix} support crossbar",
                  self.rect(0.15, bar_t), width, style, anchor=vadd(a0, (0, 0, bar_t / 2)), z=ax, predef="MEMBER",
                  pset="Pset_MemberCommon", props=[("Reference", f"{key}-BAR"), ("LoadBearing", True)],
                  truth=truth, alt=alt or {"subDiscipline": [], "division": ["05"]}, tags=tags, run=run["name"], kind="support")
        return True

    @staticmethod
    def on_rack(p, r):
        return (BL_X - 0.2 <= p[0] <= 60.2 and 16.9 <= p[1] <= 23.1
                and (abs(p[2] - (5.0 + SHOE + r + 0.005)) < 0.02 or abs(p[2] - (8.0 + SHOE + r + 0.005)) < 0.02))

    def supports(self):
        """T-supports and sleepers under every horizontal leg off the rack, guides beside every long riser."""
        for run in self.runs:
            r = run["r"]
            if run["trench"]:
                continue
            for li, (a, b, L, d, n, step) in enumerate(run["legs"]):
                if abs(d[2]) > 0.5:
                    self.riser_supports(run, a, b, L, d)
                    continue
                # intervals of the leg that are not resting on the rack
                ss = np.arange(0.0, L + 1e-9, 0.05)
                off = [not self.on_rack(vadd(a, vscale(d, float(s))), r) for s in ss]
                i = 0
                while i < len(ss):
                    if not off[i]:
                        i += 1
                        continue
                    j = i
                    while j + 1 < len(ss) and off[j + 1]:
                        j += 1
                    s0, s1 = float(ss[i]), float(ss[j])
                    i = j + 1
                    # the interval is bounded by the rack (a support) or by the leg ends (elbow or nozzle)
                    Lc = s1 - s0
                    if Lc < 1.3:
                        continue
                    m = max(1, math.ceil(Lc / 4.0))
                    across = (0.0, 1.0, 0.0) if abs(d[0]) > 0.5 else (1.0, 0.0, 0.0)
                    for k in range(m):
                        s_want = s0 + (k + 0.5) * Lc / m
                        placed = False
                        for off_s in OFFSETS:
                            s = s_want + off_s
                            if s < s0 + 0.3 or s > s1 - 0.3:
                                continue
                            q = vadd(a, vscale(d, s))
                            if self.support_t(run, q, across, q[2] - r - 0.0):
                                placed = True
                                break
                        if not placed:
                            raise SystemExit(f"run {run['name']}: no free place for a support on leg {li} near s={s_want:.2f} (last hit {getattr(self, 'last_hit', '?')})")

    def riser_supports(self, run, a, b, L, d):
        """A vertical leg of 2 m or more gets a post beside it (east or west side, clear of the legs that leave the riser) with guide arms at 1 to 2 levels."""
        if L < 2.0 or (L < 3.5 and (max(a[2], b[2]) > 17.0 or run["name"] in HUNG)):   # a short stub hangs from its nozzle
            return
        r = run["r"]
        zlo = min(a[2], b[2])
        nar = 1 if L < 3.4 else 2
        zs0 = [zlo + L * (k + 1) / (nar + 1) for k in range(nar)]
        pw = 0.2 if max(zs0) + 0.25 > 4.0 else 0.15
        for dz, dx, sx in ((dz, dx, sx) for dz in (0.0, 0.3, -0.3, 0.6, -0.6) for dx in (0.33, 0.45, 0.95) for sx in (1, -1)):
            zs = [z + dz for z in zs0]
            post_h = max(zs) + 0.25
            px, py = a[0] + sx * dx, a[1]
            arm_len = dx - r - pw / 2
            shapes = [shape_box((px, py, post_h / 2), [(1, 0, 0), (0, 1, 0), (0, 0, 1)], (pw / 2, pw / 2, post_h / 2))]
            for z in zs:
                shapes.append(shape_box((px - sx * (pw / 2 + arm_len / 2), py, z), [(1, 0, 0), (0, 1, 0), (0, 0, 1)],
                                        (arm_len / 2, 0.05, 0.05)))
            if self.hits(shapes, ignore_run=run["name"]):
                continue
            self.nsup["Riser"] += 1
            n = self.nsup["Riser"]
            self.elem(GRADE, "IfcMember", f"Riser guide post RG-{n:02d}", f"RG-{n:02d}A", "Riser guide post", self.rect(pw, pw),
                      post_h, "support", anchor=(px, py, 0.0), predef="POST", pset="Pset_MemberCommon",
                      props=[("Reference", "RG-POST"), ("LoadBearing", True)], truth="PIP/SUP/40",
                      alt={"subDiscipline": [], "division": ["05"]}, tags=(run["name"],), run=run["name"], kind="support")
            for k, z in enumerate(zs):
                self.elem(GRADE, "IfcMember", f"Riser guide arm RG-{n:02d}{'bc'[k]}", f"RG-{n:02d}{'BC'[k]}", "Riser guide arm",
                          self.rect(0.1, 0.1), arm_len, "support", anchor=(px - sx * pw / 2, py, z), z=(-float(sx), 0.0, 0.0),
                          predef="MEMBER", pset="Pset_MemberCommon", props=[("Reference", "RG-ARM"), ("LoadBearing", True)],
                          truth="PIP/SUP/40", alt={"subDiscipline": [], "division": ["05"]},
                          tags=(run["name"],), run=run["name"], kind="support")
            return
        raise SystemExit(f"run {run['name']}: no free place for riser guides at {a[0]:.1f},{a[1]:.1f} (hit {getattr(self, 'last_hit', '?')})")

    # ------------------------------------------------------------ electrical: cable tray, luminaires
    def tray_run(self, name, pts, tags=(), tier=GRADE, support=True, seg=2.0):
        """A cable tray run along pts (500 x 100 tray). Corner pieces overlap; the run is one system."""
        recs = []
        total = 0
        for si in range(len(pts) - 1):
            a, b = pts[si], pts[si + 1]
            L = vlen(vsub(b, a))
            d = vunit(vsub(b, a))
            n = max(1, math.ceil(L / seg - 1e-9))
            step = L / n
            for k in range(n):
                total += 1
                st = vadd(a, vscale(d, k * step))
                # profile 0.5 wide x 0.1 high; for a vertical segment the 0.5 is along x
                rec = self.elem(tier, "IfcCableCarrierSegment", f"Cable tray {name} {total:02d}", f"{name}-{total:02d}",
                                "Cable tray 500 x 100", self.rect(0.5, 0.1), step, "tray", anchor=st, z=d,
                                predef="CABLETRAYSEGMENT", pset="Pset_CableCarrierSegmentTypeCommon",
                                props=[("Width", 500.0), ("Height", 100.0), ("Material", "Galvanised steel")],
                                truth="ELE/CND/26", tags=("tray", name) + tuple(tags), run=None, kind="tray")
                recs.append(rec)
                if abs(d[2]) < 0.5:          # outdoor trays carry a cover plate
                    self.elem(tier, "IfcCableCarrierSegment", f"Cable tray cover {name} {total:02d}", f"{name}-C{total:02d}", "Cable tray cover 500",
                              None, None, None, anchor=st, z=d, predef="CABLETRAYSEGMENT", pset="Pset_CableCarrierSegmentTypeCommon",
                              props=[("Width", 520.0), ("Material", "Galvanised steel"), ("Cover", True)], truth="ELE/CND/26",
                              tags=("tray", name) + tuple(tags), kind="tray", cat="skip", items=[pg.box((0, 0.056, step / 2), (0.52, 0.012, step), "tray")])
        self.trays.append(dict(name=name, pts=pts, recs=recs))
        return recs

    def cable_tray_runs(self):
        tray_all = []
        TZ = 4.4
        # spine: MCC room -> through the east wall -> x -7 -> north to y 22 -> up to the rack tier 2 tray
        tray_all += self.tray_run("CT-A", [(-10.6, 12.0, TZ), (-7.0, 12.0, TZ), (-7.0, 22.0, TZ)], tags=("W-E", "MCC-101"))
        tray_all += self.tray_run("CT-B", [(-10.6, 12.0, 2.4), (-10.6, 12.0, TZ + 0.05)], tags=("W-E", "MCC-101"))
        tray_all += self.tray_run("CT-C", [(-7.0, 22.0, TZ - 0.05), (-7.0, 22.0, 8.0)], seg=3.7)
        # rack tray at tier 2, y 22: continuous from the riser to the east end
        tray_all += self.tray_run("CT-R", [(-7.0, 22.0, 8.05), (60.0, 22.0, 8.05)], tier=T2)
        # south trunk and the branches to the motors
        tray_all += self.tray_run("CT-S", [(-7.0, 15.6, TZ), (PUMP_GROUPS["102"]["xw"] + PUMP_MX + 0.55, 15.6, TZ)])
        for grp, g in PUMP_GROUPS.items():
            xm = g["xw"] + PUMP_MX + 0.55
            tray_all += self.tray_run(f"CT-M{grp}", [(xm, 15.6, TZ), (xm, g["yb"], TZ)], tags=(f"P-{grp}A", f"P-{grp}B"))
            for suf, y in (("A", g["ya"]), ("B", g["yb"])):
                tray_all += self.tray_run(f"CT-D{grp}{suf}", [(xm, y, PUMP_ZS + PUMP_R), (xm, y, TZ + 0.05)],
                                          tags=(f"P-{grp}{suf}",), seg=3.0)
        # compressor shelter: spine extension north from the MCC riser, east under the shelter roof, down onto the motor
        xk = KPK["x"] + 1.6 + 1.1
        tray_all += self.tray_run("CT-MK", [(-7.0, 22.0, TZ), (-7.0, KPK["y"] - 2.0, TZ), (xk, KPK["y"] - 2.0, TZ)], tags=("M-601",))
        tray_all += self.tray_run("CT-KE", [(xk, KPK["y"] - 2.0, TZ), (xk, KPK["y"], TZ)], tags=("M-601",))
        tray_all += self.tray_run("CT-DK", [(xk, KPK["y"], ZF + 0.26 + 0.68 + 0.9), (xk, KPK["y"], TZ + 0.05)], tags=("M-601",), seg=3.0)
        # north branch: off the rack tray over the north column row, down a stanchion, to the reflux pump motors
        xn_ = P401["xw"] + PUMP_MX + 0.55
        tray_all += self.tray_run("CT-N0", [(xn_, 22.0, 8.05), (xn_, 25.0, 8.05)], tier=T2, tags=("P-401A", "P-401B"))
        tray_all += self.tray_run("CT-N1", [(xn_, 25.0, TZ - 0.05), (xn_, 25.0, 8.0)], seg=3.7, tags=("P-401A", "P-401B"))
        tray_all += self.tray_run("CT-M401", [(xn_, 25.0, TZ), (xn_, P401["ya"], TZ)], tags=("P-401A", "P-401B"))
        for suf, y in (("A", P401["ya"]), ("B", P401["yb"])):
            tray_all += self.tray_run(f"CT-D401{suf}", [(xn_, y, PUMP_ZS + PUMP_R), (xn_, y, TZ + 0.05)], tags=(f"P-401{suf}",), seg=3.0)
        # transfer pumps P-501A/B: branch off the reflux-pump tray at its start, east over the motors, a drop onto each
        tray_all += self.tray_run("CT-M50", [(xn_, 25.0, TZ), (xn_, 23.45, TZ), (XT + 4.5, 23.45, TZ)], tags=("P-501A", "P-501B"))
        for suf, xx in (("A", XT), ("B", XT + 4.5)):
            tray_all += self.tray_run(f"CT-X50{suf}", [(xx, 23.45, TZ), (xx, YW - 2.3, TZ)], tags=(f"P-501{suf}",))
            tray_all += self.tray_run(f"CT-D50{suf}", [(xx, YW - 2.3, PUMP_ZS + PUMP_R), (xx, YW - 2.3, TZ + 0.05)], tags=(f"P-501{suf}",), seg=3.0)
        # fire pump house: off the south trunk at x 5.6, through the north wall, over the pumps, a drop onto the electric and jockey motors
        xp = 3.3 + PUMP_MX + 0.55
        tray_all += self.tray_run("CT-M70", [(xp, 15.6, TZ), (xp, PH["y1"] + 0.1, TZ)], tags=("PH-WN",))
        tray_all += self.tray_run("CT-X70", [(xp, PH["y1"] + 0.1, TZ), (xp, 7.4, TZ)], tags=("PH-WN", "P-701A", "P-701C"))
        for suf, yy in (("A", 7.4), ("C", 11.1)):
            tray_all += self.tray_run(f"CT-D70{suf}", [(xp, yy, PUMP_ZS + PUMP_R), (xp, yy, TZ + 0.05)], tags=(f"P-701{suf}",), seg=3.0)
        self.assign(tray_all, "Electrical - cable tray", "ELECTRICAL")

    def tray_supports_and_lights(self):
        TZ = 4.4
        # tray supports: T-supports along the free runs, a stanchion beside the vertical riser
        dummy = lambda nm: dict(name=nm)                                    # noqa: E731
        for t in self.trays:
            if t["name"] in ("CT-A", "CT-S") or t["name"].startswith("CT-M"):
                for si in range(len(t["pts"]) - 1):
                    a, b = t["pts"][si], t["pts"][si + 1]
                    L = vlen(vsub(b, a))
                    d = vunit(vsub(b, a))
                    if t["name"] == "CT-A" and si == 0:
                        a = (-9.6, 12.0, TZ)     # first metres are inside the building and the wall
                        L = vlen(vsub(b, a))
                    m = max(1, math.ceil(L / 4.0))
                    across = (0.0, 1.0, 0.0) if abs(d[0]) > 0.5 else (1.0, 0.0, 0.0)
                    for k in range(m):
                        s_want = (k + 0.5) * L / m
                        for off_s in OFFSETS:
                            s = s_want + off_s
                            if s < 0.3 or s > L - 0.3:
                                continue
                            q = vadd(a, vscale(d, s))
                            if self.support_t(dummy(t["name"]), q, across, TZ - 0.05, tag_prefix="Tray", width=0.8,
                                              style="steel", truth="ELE/CND/26",
                                              alt={"subDiscipline": [], "division": ["05"]}, tags=("tray",)):
                                break
                        else:
                            raise SystemExit(f"tray {t['name']}: no free place for a support near s={s_want:.1f}")
        # stanchion for the vertical riser at x -7, y 22 (north side), arms at two levels
        px, py = -7.0, 22.4
        self.elem(GRADE, "IfcMember", "Tray riser stanchion TR-01", "TR-01A", "Tray riser stanchion", self.rect(0.15, 0.15), 7.6,
                  "steel", anchor=(px, py, 0.0), predef="POST", pset="Pset_MemberCommon",
                  props=[("Reference", "TR-POST"), ("LoadBearing", True)], truth="ELE/CND/26",
                  alt={"subDiscipline": [], "division": ["05"]}, tags=("tray",))
        for k, z in enumerate((5.6, 7.4)):
            self.elem(GRADE, "IfcMember", f"Tray riser arm TR-01{'bc'[k]}", f"TR-01{'BC'[k]}", "Tray riser arm", self.rect(0.1, 0.1),
                      0.275 - 0.0, "steel", anchor=(px, py - 0.075, z), z=(0.0, -1.0, 0.0), predef="MEMBER",
                      pset="Pset_MemberCommon", props=[("Reference", "TR-ARM"), ("LoadBearing", True)],
                      truth="ELE/CND/26", alt={"subDiscipline": [], "division": ["05"]}, tags=("tray",))
        px2 = P401["xw"] + PUMP_MX + 0.55
        self.elem(GRADE, "IfcMember", "Tray riser stanchion TR-02", "TR-02A", "Tray riser stanchion", self.rect(0.15, 0.15), 7.6,
                  "steel", anchor=(px2, 25.4, 0.0), predef="POST", pset="Pset_MemberCommon",
                  props=[("Reference", "TR-POST"), ("LoadBearing", True)], truth="ELE/CND/26",
                  alt={"subDiscipline": [], "division": ["05"]}, tags=("tray",))
        for k, z in enumerate((5.6, 7.4)):
            self.elem(GRADE, "IfcMember", f"Tray riser arm TR-02{'bc'[k]}", f"TR-02{'BC'[k]}", "Tray riser arm", self.rect(0.1, 0.1),
                      0.275, "steel", anchor=(px2, 25.4 - 0.075, z), z=(0.0, -1.0, 0.0), predef="MEMBER",
                      pset="Pset_MemberCommon", props=[("Reference", "TR-ARM"), ("LoadBearing", True)],
                      truth="ELE/CND/26", alt={"subDiscipline": [], "division": ["05"]}, tags=("tray",))
        # luminaires on the rack columns, both faces, under tier 1
        lights = []
        for i, x in enumerate(COL_X):
            for k, (y, sgn) in enumerate(((ROW_Y[0], -1), (ROW_Y[1], 1))):
                tag = f"LU-{i + 1:02d}{'A' if k == 0 else 'B'}"
                yc = y + sgn * (0.1525 + 0.1)
                lights.append(self.elem(GRADE, "IfcLightFixture", f"Luminaire {tag}", tag, "LED luminaire 60 W",
                                        self.rect(0.5, 0.2), 0.2, "light", anchor=(x, yc, 3.9),
                                        pset="Pset_LightFixtureTypeCommon",
                                        props=[("Power W", 60.0), ("Lumens", 6500.0)], truth="ELE/LTG/26"))
        self.assign(lights, "Lighting", "LIGHTING")

    def battery_limit_marker(self):
        """The marked battery-limit line: a board between the two BL columns, just below the lines' spectacle blinds."""
        self.elem(GRADE, "IfcBuildingElementProxy", "Battery limit marker board BL-W", "BL-W", "Battery limit marker board",
                  self.rect(0.04, ROW_Y[1] - ROW_Y[0] - 0.4), 1.0, "marker", anchor=(BL_X, 20.0, 3.0),
                  pset="Pset_BuildingElementProxyCommon",
                  props=[("Reference", "BL-W"), ("Text", "BATTERY LIMIT - UNIT 100 / OFF-SITE")],
                  truth="GEN/UNC/10")

    def extras(self):
        """Kerbs and fence posts along the roads, base plates."""
        for i in range(30):
            x = -24.0 + 3.0 * i
            self.elem(GRADE, "IfcBuildingElementProxy", f"Kerb KB-S-{i + 1:02d}", f"KB-S-{i + 1:02d}",
                      "Kerb (concrete, 3 m)", self.rect(3.0, 0.3), 0.15, "civil", anchor=(x + 1.5, -14.0, 0.0),
                      pset="Pset_KerbCommon", props=[("Reference", "KB-1"), ("Length", 3.0)],
                      truth="CIV/PAV/32", cat="ground")
        for i in range(18):
            y = -16.0 + 3.0 * i
            self.elem(GRADE, "IfcBuildingElementProxy", f"Kerb KB-E-{i + 1:02d}", f"KB-E-{i + 1:02d}",
                      "Kerb (concrete, 3 m)", self.rect(0.3, 3.0), 0.15, "civil", anchor=(68.0, y + 1.5, 0.0),
                      pset="Pset_KerbCommon", props=[("Reference", "KB-2"), ("Length", 3.0)],
                      truth="CIV/PAV/32", cat="ground")
        for i in range(16):
            x = -24.0 + 6.0 * i
            self.elem(GRADE, "IfcBuildingElementProxy", f"Fence post FP-S-{i + 1:02d}", f"FP-S-{i + 1:02d}",
                      "Fence post 2.4 m", self.rect(0.1, 0.1), 2.4, "civil", anchor=(x, -18.5, 0.0),
                      pset="Pset_FenceCommon", props=[("Height", 2.4), ("Reference", "FN-1")],
                      truth="CIV/LND/32", cat="ground")
        for i in range(10):
            y = -18.0 + 6.0 * i
            self.elem(GRADE, "IfcBuildingElementProxy", f"Fence post FP-E-{i + 1:02d}", f"FP-E-{i + 1:02d}",
                      "Fence post 2.4 m", self.rect(0.1, 0.1), 2.4, "civil", anchor=(74.0, y, 0.0),
                      pset="Pset_FenceCommon", props=[("Height", 2.4), ("Reference", "FN-2")],
                      truth="CIV/LND/32", cat="ground")
        for i, x in enumerate(COL_X):
            for y in ROW_Y:
                tag = f"BP-{i + 1:02d}{'A' if y == ROW_Y[0] else 'B'}"
                self.elem(GRADE, "IfcPlate", f"Column base plate {tag}", tag, "Base plate 450 x 450 x 20",
                          self.rect(0.45, 0.45), 0.02, "steel", anchor=(x, y, 0.4), pset="Pset_PlateCommon",
                          props=[("Reference", "BP-450"), ("Thickness", 0.02)], truth="STR/BRC/05", cat="struct")

    # ------------------------------------------------------------ checks
    def checks(self):
        problems = []
        out = []
        recs = [r for r in self.recs if r["shape"] is not None]
        by_run = {}
        for r in recs:
            if r["run"]:
                by_run.setdefault(r["run"], []).append(r)
        pipeish = [r for r in recs if r["kind"] in ("pipe", "joint", "elbow", "valve", "blind", "tee", "nozzle", "vent")]
        arr_lo = np.array([r["aabb"][0] for r in pipeish])
        arr_hi = np.array([r["aabb"][1] for r in pipeish])

        def near(p, exclude):
            p = np.asarray(p, float)
            m = np.all(arr_lo - 0.05 <= p, axis=1) & np.all(arr_hi + 0.05 >= p, axis=1)
            for i in np.nonzero(m)[0]:
                r = pipeish[i]
                if r is exclude:
                    continue
                if dist_point(p, r["shape"]) <= TOL_END:
                    yield r

        # 1. every spool endpoint coincides with another pipe element, a fitting or valve, a nozzle, a tee or a blind
        n_end = 0
        for run in self.runs:
            for rec, si, k, p0, p1 in run["spools"]:
                for p in (p0, p1):
                    n_end += 1
                    if not any(True for _ in near(p, rec)):
                        problems.append(f"dangling end: {rec['name']} at ({p[0]:.2f},{p[1]:.2f},{p[2]:.2f})")
        # 2. the free ends of each run: a nozzle on a body, a tee on another line, or a spectacle blind (not a bare pipe)
        n_free, n_noz, n_tee, n_bl, n_vent = 0, 0, 0, 0, 0
        for run in self.runs:
            for end, p in (("start", run["pts"][0]), ("end", run["pts"][-1])):
                n_free += 1
                kinds = set()
                for r in pipeish:
                    if r["kind"] in ("nozzle", "tee", "blind", "vent") and dist_point(p, r["shape"]) <= TOL_END:
                        kinds.add(r["kind"])
                if not kinds:
                    problems.append(f"run {run['name']} ends in the air at {end} ({p[0]:.2f},{p[1]:.2f},{p[2]:.2f})")
                n_noz += "nozzle" in kinds
                n_tee += "tee" in kinds
                n_bl += "blind" in kinds
                n_vent += "vent" in kinds
                if run["bl"] == end and "blind" not in kinds:
                    problems.append(f"run {run['name']}: battery-limit end without a spectacle blind")
                if "blind" in kinds and run["bl"] != end:
                    problems.append(f"run {run['name']}: spectacle blind on the wrong end")
        # 3. every nozzle touches its equipment body
        bodies = {}
        for r in recs:
            if r["kind"] == "equip":
                for t in r["tags"]:
                    bodies.setdefault(t, []).append(r)
        for rec, equip, p in self.nozzles:
            if min(dist_point(p, b["shape"]) for b in bodies[equip]) > TOL_END:
                problems.append(f"nozzle {rec['name']} does not touch {equip}")
        out.append(f"connectivity: {len(self.runs)} runs, {n_end} spool ends all on another pipe element; {n_free} run ends = "
                   f"{n_noz} on nozzles, {n_tee} on tees, {n_bl} on spectacle blinds, {n_vent} on vent heads and drain funnels; "
                   f"{len(self.nozzles)} nozzles touch their equipment")
        # 4. battery limit: valve + blind on a marked line
        bls = [r for r in self.runs if r["bl"]]
        xs = {round((r["pts"][0] if r["bl"] == "start" else r["pts"][-1])[0], 2) for r in bls}
        out.append(f"battery limit: {len(bls)} tie-ins (isolation valve + spectacle blind) at x = {sorted(xs)}, marker board BL-W "
                   f"at x = {BL_X}")
        if len(xs) != 1:
            problems.append("battery-limit tie-ins are not on one line")
        # 5. bodies must not overlap (beyond the contact tolerance), except intended contacts
        cache = {}

        def pts_of(s):
            k = id(s)
            if k not in cache:
                cache[k] = sample_points(s)
            return cache[k]

        lo = np.array([r["aabb"][0] for r in recs])
        hi = np.array([r["aabb"][1] for r in recs])
        n_pairs = 0
        clashes = []
        for i, a in enumerate(recs):
            if a["cat"] != "mepi":
                continue
            m = np.all(lo <= a["aabb"][1], axis=1) & np.all(hi >= a["aabb"][0], axis=1)
            for j in np.nonzero(m)[0]:
                b = recs[j]
                if b is a or b["cat"] == "skip":
                    continue
                if b["cat"] == "mepi" and j < i:
                    continue
                if a["tags"] & b["tags"] or (a["run"] and a["run"] == b["run"]):
                    kinds = {a["kind"], b["kind"]}
                    # a support touches its own pipe, but must stay clear of the run's valves, elbows and joints
                    if not ("support" in kinds and kinds & {"valve", "elbow", "joint", "sensor"}):
                        continue
                if a["run"] and b["run"] and frozenset((a["run"], b["run"])) in self.tee_pairs:
                    continue
                n_pairs += 1
                if self.clash(a["shape"], b["shape"], cache=pts_of, both=b["cat"] not in ("ground", "bldg")):
                    clashes.append((a["name"], b["name"]))
        for a, b in clashes[:40]:
            problems.append(f"clash: {a}  x  {b}")
        out.append(f"clashes: {n_pairs} candidate pairs of bodies tested, {len(clashes)} overlaps beyond {TOL_CLASH * 1000:.0f} mm")
        # 6. support: along every run the free span between supports/beams/equipment is 6 m or less
        worst = 0.0
        sup = [r for r in recs if r["kind"] == "support" or r["cat"] == "struct"]
        s_lo = np.array([r["aabb"][0] for r in sup])
        s_hi = np.array([r["aabb"][1] for r in sup])
        for run in self.runs:
            if run["trench"]:
                continue          # laid in a trench on bedding, not carried
            total = run["total"]
            contacts = [0.0, total]
            reach = run["r"] + SHOE + 0.05          # a pipe rides its shoe: the beam is a shoe height below its bottom
            for i, (a, b, L, d, n, step) in enumerate(run["legs"]):
                arc = run["leg_off"][i]
                for s in np.arange(0.0, L + 1e-9, 0.05):
                    q = np.array(vadd(a, vscale(d, float(s))))
                    m = np.all(s_lo - reach <= q, axis=1) & np.all(s_hi + reach >= q, axis=1)
                    for j in np.nonzero(m)[0]:
                        r = sup[j]
                        if dist_point(q, r["shape"]) <= reach:
                            contacts.append(arc + float(s))
                            break
            contacts = sorted(set(round(c, 2) for c in contacts))
            # merge contact samples that belong to one support (within 0.4 m)
            gaps = [contacts[i + 1] - contacts[i] for i in range(len(contacts) - 1)]
            g = max(gaps)
            worst = max(worst, g)
            if g > SPAN_MAX + 0.1:
                k = gaps.index(g)
                problems.append(f"unsupported span: {run['name']} {g:.1f} m between s={contacts[k]:.1f} and {contacts[k + 1]:.1f}")
        out.append(f"supports: {sum(self.nsup.values())} support sets ({', '.join(f'{k} {v}' for k, v in sorted(self.nsup.items()))}); "
                   f"largest free span on any run {worst:.1f} m (limit {SPAN_MAX:.0f} m)")
        # 7. the cable tray is one connected run from the MCC panel to every pump motor; lights sit on columns;
        #    equipment rests on its base
        def gap(x, y, step=4):
            return min(dist_point(q, y) for q in sample_points(x)[::step])

        tray = [r for r in recs if r["kind"] == "tray"]
        comp = list(range(len(tray)))

        def find(i):
            while comp[i] != i:
                comp[i] = comp[comp[i]]
                i = comp[i]
            return i

        tlo = np.array([r["aabb"][0] for r in tray]) - 0.05
        thi = np.array([r["aabb"][1] for r in tray]) + 0.05
        for i, a in enumerate(tray):
            m = np.all(tlo <= a["aabb"][1], axis=1) & np.all(thi >= a["aabb"][0], axis=1)
            for j in np.nonzero(m)[0]:
                if j > i and gap(a["shape"], tray[j]["shape"], 1) <= 0.05:
                    comp[find(i)] = find(j)
        n_comp = len({find(i) for i in range(len(tray))})
        by_name = {r["name"]: r for r in recs}
        touch = {"MCC-101": by_name["MCC panel MCC-101 (415 V)"]}
        for r in recs:
            if r["cls"] == "IfcElectricMotor":
                touch[r["name"]] = r
        for nm, r in touch.items():
            if min(gap(t["shape"], r["shape"]) for t in tray if np.all(t["aabb"][0] <= r["aabb"][1] + 0.05) and np.all(t["aabb"][1] >= r["aabb"][0] - 0.05)
                   ) > 0.03 if any(np.all(t["aabb"][0] <= r["aabb"][1] + 0.05) and np.all(t["aabb"][1] >= r["aabb"][0] - 0.05) for t in tray) else True:
                problems.append(f"cable tray does not reach {nm}")
        if n_comp != 1:
            problems.append(f"cable tray is in {n_comp} pieces, not one run")
        wall = by_name["Control building wall E"]
        if not any(np.all(t["aabb"][0] <= wall["aabb"][1]) and np.all(t["aabb"][1] >= wall["aabb"][0]) for t in tray):
            problems.append("cable tray does not pass through the MCC room wall")
        cols = [r for r in recs if r["cls"] == "IfcColumn"]
        n_light = 0
        for r in recs:
            if r["cls"] == "IfcLightFixture" and r["name"].startswith("Luminaire"):
                n_light += 1
                if min(gap(r["shape"], c["shape"], 2) for c in cols if np.all(c["aabb"][0] <= r["aabb"][1] + 0.05) and np.all(c["aabb"][1] >= r["aabb"][0] - 0.05)
                       ) > 0.02:
                    problems.append(f"{r['name']} is not on a column")
        n_eq = 0
        bases = [r for r in recs if r["cat"] == "ground" and r["cls"] == "IfcFooting"] + [r for r in recs if r["cat"] == "struct" and r["kind"] != "equip"]
        parts = [r for r in recs if r["kind"] == "equip"]
        for r in parts:
            if r["cls"] in ("IfcPump", "IfcElectricMotor", "IfcTank", "IfcHeatExchanger", "IfcBuildingElementProxy"):
                others = bases + [q for q in parts if q is not r]
                n_eq += 1
                if min((gap(r["shape"], q["shape"], 2) for q in others if np.all(q["aabb"][0] <= r["aabb"][1] + 0.05)
                        and np.all(q["aabb"][1] >= r["aabb"][0] - 0.05)), default=1.0) > 0.03:
                    problems.append(f"{r['name']} floats")
        out.append(f"cable tray: {len(tray)} segments in {n_comp} connected run, reaches MCC-101, the east wall opening and "
                   f"{sum(1 for r in recs if r['cls'] == 'IfcElectricMotor')} motors; {n_light} luminaires on columns; "
                   f"{n_eq} equipment bodies rest on a base")
        return problems, out

    # ------------------------------------------------------------ truth
    def truth_doc(self, seed):
        subs, divs = self.schema_codes
        elements = {}
        bad = []
        for r in self.recs:
            if r["cls"] in SKIP_TRUTH:
                continue
            d, s, v = r["truth"].split("/")
            if d not in subs or s not in subs[d] or v not in divs:
                bad.append(f"{r['name']}: {r['truth']}")
            alt = r["alt"]
            e = {"name": r["name"], "ifcClass": r["cls"], "discipline": d, "subDiscipline": s, "division": v}
            if alt:
                a = {}
                if alt.get("subDiscipline"):
                    a["subDiscipline"] = list(alt["subDiscipline"])
                if alt.get("division"):
                    a["division"] = list(alt["division"])
                for sc in a.get("subDiscipline", []):
                    if sc not in subs[d]:
                        bad.append(f"{r['name']}: alt sub {sc} not in {d}")
                for dv in a.get("division", []):
                    if dv not in divs:
                        bad.append(f"{r['name']}: alt division {dv}")
                if a:
                    e["alt"] = a
            elements[r["gid"]] = e
        if bad:
            raise SystemExit("truth labels not in the schema:\n  " + "\n  ".join(bad[:20]))
        return {
            "format": "xray-truth/1", "model": "process-plant",
            "generator": f"tools/make_process_plant_ifc.py --seed {seed}",
            "schema": "local:xray-throughline-aligned-default@1.0.0",
            "convention": CONVENTION, "elements": elements,
        }

    def write(self, out: str):
        self.spatial_containment()
        self.f.write(out)
        with open(out, "r", encoding="utf-8") as fh:
            text = fh.read()
        text = re.sub(r"(FILE_NAME\('[^']*',')[^']*(')", r"\g<1>1970-01-01T00:00:00\2", text, count=1)
        with open(out, "w", encoding="utf-8") as fh:
            fh.write(text)

    def spatial_containment(self):
        f = self.f
        for name, st in self.storey.items():
            if self.aggregated[name]:
                f.createIfcRelAggregates(self.guid(), self.owner, None, None, st, self.aggregated[name])
            els = self.contained[name]
            if els:
                f.createIfcRelContainedInSpatialStructure(self.guid(), self.owner, None, None, els, st)
        for service, (system, els) in self.systems.items():
            if els:
                self.group(service, system, els)


CONVENTION = (
    "Labels are the design intent set when each element was created, from the schema descriptions; no classifier output "
    "was used. Piping: process services and the flare line are PIP/PRC, cooling water, steam and condensate are PIP/UTL "
    "(flare alt UTL), all with division 40; fittings, spool joints, nozzle flanges, tees and spectacle blinds follow "
    "their line (a nozzle flange alt: the equipment's sub-discipline). Valves are PIP/VLV; a regulating valve with an "
    "F-tag is a control valve, INS/CTL; transmitters and gauges are INS/SNS. Pumps, their motors and baseplates are "
    "PIP/PMP division 43 (motor alt division 26, baseplate alt EQP, SUP); exchangers with channel and saddles are PIP/HTX "
    "division 42; drums and skirts are PIP/VES division 43. Pipe sleepers, T-supports and riser guides are PIP/SUP division "
    "40 (alt 05 steel or 03 concrete); cable tray supports and the tray riser stanchion follow the tray, ELE/CND (alt division 05). Foundations under equipment are "
    "CIV/FND, under rack and platform steel STR/FND, both division 03. Rack steel is STR (COL, BEM, BRC; base plates BRC), "
    "platform grating STR/SLB, stair and railings ARC/STA division 05. Masonry exterior walls are load bearing, STR/WLS 04; the "
    "block partition is ARC/WAL 04; floor and roof slabs are STR/SLB 03 (roof alt division 07). Doors ARC/DOR and windows "
    "ARC/WIN, division 08. Paving, roads and kerbs CIV/PAV 32, fence posts CIV/LND 32, drain trench CIV/DRN 33. Switchboards "
    "ELE/PWR, cable tray ELE/CND, luminaires ELE/LTG, division 26. The battery-limit marker board is a sign that fits no "
    "discipline: GEN/UNC with division 10. IfcSpace and IfcOpeningElement are not kept by the converter and have no entry."
)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--no-checks", action="store_true", help="skip the self-checks (for debugging only)")
    args = ap.parse_args()
    p = Plant(args.seed)
    p.spatial()
    p.civil()
    p.structural()
    p.control_building()
    p.electrical_rooms()
    p.equipment()
    p.column_area()
    p.piping()
    p.column_piping()
    p.tank_farm()
    p.compressor_shelter()
    p.transfer_pumps()
    p.fire_pump_house()
    p.process_lines()
    p.rack_shoes()
    p.cable_tray_runs()
    p.supports()
    p.tray_supports_and_lights()
    p.fire_water()
    p.site_details()
    p.instrument_stands()
    p.site_fill()
    p.battery_limit_marker()
    p.extras()
    if not args.no_checks:
        problems, summary = p.checks()
        for line in summary:
            print(line, file=sys.stderr)
        if problems:
            print(f"{len(problems)} problems:", file=sys.stderr)
            for pr in problems[:60]:
                print("  " + pr, file=sys.stderr)
            return 1
    doc = p.truth_doc(args.seed)
    p.write(args.out)
    truth_path = re.sub(r"\.ifc$", "", args.out) + ".truth.json"
    with open(truth_path, "w", encoding="utf-8") as fh:
        head = {k: v for k, v in doc.items() if k != "elements"}
        fh.write(json.dumps(head, separators=(",", ":"), ensure_ascii=True)[:-1] + ',"elements":{\n')
        items = [json.dumps(k) + ":" + json.dumps(v, separators=(",", ":"), ensure_ascii=True) for k, v in doc["elements"].items()]
        fh.write(",\n".join(items) + "\n}}\n")
    total = sum(p.counts.values())
    print(f"{args.out}: {total} elements; {truth_path}: {len(doc['elements'])} labels", file=sys.stderr)
    for cls, n in sorted(p.counts.items(), key=lambda kv: -kv[1]):
        print(f"  {cls}: {n}", file=sys.stderr)
    dist = Counter(e["discipline"] for e in doc["elements"].values())
    print("truth by discipline: " + ", ".join(f"{k} {v}" for k, v in sorted(dist.items())), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
