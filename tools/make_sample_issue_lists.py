#!/usr/bin/env python3
"""Write the sample field-issue lists of the viewer: web/public/samples/process-plant-punch.csv (and the same list as
process-plant-punch.json in format xray-issue-import/1) and bridge-inspection.csv.

    python3 tools/make_sample_issue_lists.py            # reads web/public/models/{process-plant,linear-bridge}.json

Deterministic (no clock, no random). Every tag in the plant list is a real Attr.Tag of the sample sidecar except the rows marked
"unmatched" (two on purpose); rows without a tag carry x, y, z in IFC project coordinates (metres) instead. Assignees are roles,
never people. The lists are meant for Import issues (web/src/issues/importUi.ts, "Sample lists").
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / "web" / "public" / "models"
OUT = ROOT / "web" / "public" / "samples"


def load(name: str) -> dict:
    return json.loads((MODELS / f"{name}.json").read_text(encoding="utf-8"))


def ifc_point(model: dict, name_or_tag: str, dx=0.0, dy=0.0, dz=0.0) -> tuple[float, float, float]:
    """Centre of an element (by name or tag) in IFC project coordinates: viewer (x, y up, z) -> IFC (x, -z, y) plus the origin shift."""
    sx, sy, sz = model["originShift"]
    for e in model["elements"]:
        if e["name"] == name_or_tag or e.get("props", {}).get("Attr.Tag") == name_or_tag:
            b = e["bounds"]
            vx, vy, vz = (b[0] + b[3]) / 2, (b[1] + b[4]) / 2, (b[2] + b[5]) / 2
            return (round(vx + sx + dx, 2), round(-vz + sy + dy, 2), round(vy + sz + dz, 2))
    raise SystemExit(f"no element {name_or_tag!r}")


def write(path: Path, header: list[str], rows: list[list]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)
    print(f"{path.relative_to(ROOT)}: {len(rows)} rows")


def plant(model: dict) -> list[list]:
    tags = {e.get("props", {}).get("Attr.Tag") for e in model["elements"]}
    storey = {e.get("props", {}).get("Attr.Tag"): model["storeys"][e["storey"]]["name"] for e in model["elements"] if e["storey"] is not None}
    # (type, title, description, status, priority, due, discipline, area, tag, xyz-from-element-or-None, assignee)
    R = []

    def tagged(typ, title, desc, status, prio, due, disc, area, tag, who):
        assert tag in tags, tag
        R.append([typ, title, desc, status, prio, due, disc, area, storey[tag], tag, "", "", "", who])

    def xyz(typ, title, desc, status, prio, due, disc, area, level, ref, dx, dy, dz, who):
        x, y, z = ifc_point(model, ref, dx, dy, dz)
        R.append([typ, title, desc, status, prio, due, disc, area, level, "", x, y, z, who])

    def free(typ, title, desc, status, prio, due, disc, area, level, tag, who):
        assert tag not in tags, tag
        R.append([typ, title, desc, status, prio, due, disc, area, level, tag, "", "", "", who])

    U, PR, CB, BL = "Unit 100", "Pipe rack", "Control building", "Battery limit"
    tagged("Punch", "Pump P-101A coupling guard missing", "Coupling guard not fitted between pump and motor; fit before the first run.", "Open", "High", "2027-01-15", "Mechanical", U, "P-101A", "Mechanical contractor")
    tagged("Punch", "Pump P-101B nameplate unreadable", "Nameplate is painted over; clean and re-stamp.", "Open", "Low", "2027-02-05", "Mechanical", U, "P-101B", "Mechanical contractor")
    tagged("Inspection", "Pump P-102A baseplate grout voids", "Tap test found hollow sound at the drive end of the baseplate.", "In progress", "High", "2027-01-20", "Civil", U, "P-102A", "Civil inspector")
    tagged("Work order", "Align motor M-101A to pump", "Laser alignment after grouting; record readings on the form.", "Open", "Medium", "2027-01-25", "Mechanical", U, "M-101A", "Millwright crew")
    tagged("Punch", "Motor M-102B terminal box cover", "Cover gasket is missing; ingress risk.", "Open", "Medium", "2027-02-10", "Electrical", U, "M-102B", "E&I contractor")
    tagged("RFI", "Exchanger E-201 tube bundle pulling space", "Is 1.5 m clear at the channel end enough to pull the bundle? Drawing shows 1.2 m.", "Open", "High", "2027-01-12", "Mechanical", U, "E-201", "Process engineer")
    tagged("Inspection", "Exchanger E-202 saddle bolts", "Slotted holes on the sliding saddle not centred; check thermal growth allowance.", "Open", "Medium", "2027-02-01", "Mechanical", U, "E-202", "Mechanical inspector")
    tagged("Punch", "Vessel V-301 earth boss", "No earthing lug on the skirt.", "Open", "Medium", "2027-02-12", "Electrical", U, "V-301", "E&I contractor")
    tagged("RFI", "Vessel V-302 nozzle N3 orientation", "Nozzle N3 faces the rack; the vapour line needs it rotated 90 degrees. Confirm the vendor drawing.", "Open", "High", "2027-01-10", "Piping", U, "V-302", "Piping lead")
    tagged("Inspection", "Level transmitter LT-3001 impulse line slope", "Impulse line to LT-3001 is level; needs a fall to the vessel.", "Open", "Medium", "2027-02-03", "Instrumentation", U, "LT-3001", "Instrument inspector")
    tagged("Work order", "Calibrate LT-3002", "Calibrate and record 5-point check.", "Open", "Low", "2027-02-20", "Instrumentation", U, "LT-3002", "Instrument technician")
    tagged("Punch", "Valve XV-1011 handwheel direction", "Handwheel arrow shows open, but the valve closes clockwise as supplied.", "Closed", "Low", "2026-12-18", "Piping", U, "XV-1011", "Piping contractor")
    tagged("Punch", "Check valve CV-1011 flow arrow", "Body arrow points against the process flow on the drawing.", "Open", "High", "2027-01-08", "Piping", U, "CV-1011", "Piping contractor")
    tagged("RFI", "Valve XV-1013 access", "The handwheel is 0.2 m from the baseplate edge. Can it be turned? Request a stem extension.", "Open", "Medium", "2027-01-30", "Piping", U, "XV-1013", "Piping lead")
    tagged("Punch", "Valve CV-1021 missing tag plate", "Tag plate missing.", "Open", "Low", "2027-02-15", "Piping", U, "CV-1021", "Piping contractor")
    tagged("Inspection", "Regulating valve FV-1025 actuator mounting", "Actuator bracket bolts torque not recorded.", "In progress", "Medium", "2027-01-18", "Instrumentation", U, "FV-1025", "Instrument inspector")
    tagged("Work order", "Test isolating valve XV-1101 stroke", "Stroke test, record the travel time.", "Open", "Medium", "2027-01-28", "Instrumentation", BL, "XV-1101", "Instrument technician")
    tagged("Punch", "Isolating valve XV-1102 flange gasket", "Gasket type differs from the line class (spiral wound required).", "Open", "High", "2027-01-09", "Piping", BL, "XV-1102", "Piping contractor")
    tagged("RFI", "Spectacle blind position at the battery limit", "Which position (open or closed) should the blind be left in on hand-over?", "Open", "Medium", "2027-02-08", "Process", BL, "XV-1101", "Process engineer")
    tagged("Punch", "Pressure transmitter PT-1101 tapping", "Tapping connection is 1/2 in; the data sheet says 3/4 in.", "Open", "Medium", "2027-02-02", "Instrumentation", PR, "PT-1101", "Instrument contractor")
    tagged("Inspection", "Flow transmitter FT-1101 straight run", "Only 3 diameters of straight pipe upstream; 10 needed.", "Open", "High", "2027-01-14", "Instrumentation", PR, "FT-1101", "Instrument inspector")
    tagged("Work order", "Install gauge PG-1011", "Gauge supplied but not fitted.", "Open", "Low", "2027-02-18", "Instrumentation", U, "PG-1011", "Instrument technician")
    tagged("Punch", "Temperature transmitter TT-2001 thermowell", "Thermowell length shorter than the data sheet.", "Open", "Medium", "2027-02-06", "Instrumentation", U, "TT-2001", "Instrument contractor")
    tagged("Inspection", "Steam line 150-ST-1201-A1A spool 05 support", "Pipe shoe not centred on the beam; check the expansion.", "Open", "High", "2027-01-16", "Piping", PR, "150-ST-1201-A1A/S05", "Piping inspector")
    tagged("Punch", "Condensate line spool 08 insulation", "Insulation gap at the support.", "Open", "Low", "2027-02-22", "Piping", PR, "080-CD-1202-A1A/S08", "Insulation contractor")
    tagged("Work order", "Fit steam trap ST-1202 strainer", "Strainer to be fitted upstream of the trap.", "Open", "Medium", "2027-01-27", "Piping", PR, "ST-1202", "Piping contractor")
    tagged("RFI", "Cooling water line 150-CW-1203-A1A drain", "Where should the low-point drain go? None is shown at spool 12.", "Open", "Medium", "2027-01-22", "Piping", PR, "150-CW-1203-A1A/S12", "Piping lead")
    tagged("Inspection", "Cooling water return 150-CW-1204-A1A weld 33", "Radiography film not yet reviewed.", "In progress", "High", "2027-01-11", "Piping", PR, "150-CW-1204-A1A/S20", "Welding inspector")
    tagged("Punch", "Flare line 150-FL-1301-A1A sag", "Visible sag between supports at spool 10.", "Open", "High", "2027-01-13", "Piping", PR, "150-FL-1301-A1A/S10", "Piping contractor")
    tagged("Punch", "Rack column RC-03A base plate grout", "Grout not finished under the base plate.", "Open", "Medium", "2027-02-04", "Structural", PR, "RC-03A", "Steel contractor")
    tagged("Inspection", "Tier 1 beam B-T1-A02 bolts", "Two bolts without washers.", "Closed", "Low", "2026-12-20", "Structural", PR, "B-T1-A02", "Steel inspector")
    tagged("Punch", "Beam B-T1-A03 paint damage", "Touch up the primer.", "Open", "Low", "2027-03-01", "Structural", PR, "B-T1-A03", "Painting crew")
    tagged("RFI", "Footing F-RC-01A anchor bolt projection", "Projection is 40 mm over the drawing; accept?", "Open", "Medium", "2027-01-19", "Civil", PR, "F-RC-01A", "Civil engineer")
    tagged("Inspection", "Pipe sleeper PSL-03 level", "Top level 15 mm out of tolerance.", "Open", "Medium", "2027-02-09", "Civil", U, "PSL-03", "Civil inspector")
    tagged("Punch", "Drain trench DT-02 cover", "Grating cover is missing a section.", "Open", "Medium", "2027-01-31", "Civil", U, "DT-02", "Civil contractor")
    tagged("Work order", "Clean drain trench DT-05", "Remove construction debris.", "Open", "Low", "2027-02-25", "Civil", U, "DT-05", "Site crew")
    tagged("Punch", "Kerb KB-S-10 chipped", "Corner broken, repair before the road is opened.", "Open", "Low", "2027-03-05", "Civil", U, "KB-S-10", "Civil contractor")
    tagged("Punch", "Door D-01 closer", "Door closer does not latch the door.", "Open", "Medium", "2027-01-24", "Architecture", CB, "D-01", "Building contractor")
    tagged("RFI", "Door D-08 MCC room fire rating", "Is a rated door required between the control room and the MCC room?", "Open", "High", "2027-01-07", "Architecture", CB, "D-08", "Safety engineer")
    tagged("Inspection", "Window WIN-04 seal", "Sealant bead is discontinuous.", "Open", "Low", "2027-03-02", "Architecture", CB, "WIN-04", "Building inspector")
    tagged("Punch", "Wall W-N crack", "Hairline crack above the cable opening.", "In progress", "Medium", "2027-02-11", "Architecture", CB, "W-N", "Building contractor")
    tagged("Work order", "Label MCC panel MCC-101", "Circuit labels to match the single-line diagram.", "Open", "Medium", "2027-01-21", "Electrical", CB, "MCC-101", "E&I contractor")
    tagged("Inspection", "Lighting panel LP-101 torque marks", "Terminal torque marks missing on the incomer.", "Open", "Medium", "2027-02-07", "Electrical", CB, "LP-101", "Electrical inspector")
    tagged("Punch", "Luminaire LU-01A not working", "No light at the first column.", "Open", "Low", "2027-02-14", "Electrical", PR, "LU-01A", "Electrical contractor")
    tagged("Work order", "Re-aim luminaire LU-02B", "Beam hits the pipe, not the walkway.", "Open", "Low", "2027-02-28", "Electrical", PR, "LU-02B", "Electrical contractor")
    tagged("Inspection", "Cable tray CT-A-02 bonding", "Bonding jumper missing at the joint.", "Open", "High", "2027-01-17", "Electrical", CB, "CT-A-02", "Electrical inspector")
    tagged("Punch", "Cable tray CT-A-04 cover", "Cover plate not fitted.", "Open", "Low", "2027-02-16", "Electrical", CB, "CT-A-04", "Electrical contractor")
    tagged("Inspection", "Railing RL-05 height", "Top rail measures 1.0 m; the code says 1.1 m.", "Open", "High", "2027-01-23", "Safety", U, "RL-05", "Safety inspector")
    tagged("Punch", "Valve XV-1301 hand lever", "Lever fouls the pipe support when opened fully.", "Open", "Medium", "2027-02-23", "Piping", PR, "XV-1301", "Piping contractor")
    tagged("Inspection", "Valve FV-1201 positioner air supply", "Tubing to the positioner is not clipped.", "Open", "Low", "2027-03-06", "Instrumentation", PR, "FV-1201", "Instrument inspector")
    tagged("Work order", "Paint the rack column RC-00A", "Final coat after the base plate grout.", "Open", "Low", "2027-03-12", "Structural", PR, "RC-00A", "Painting crew")
    # no tag: a point only (IFC project coordinates, metres)
    xyz("Punch", "Platform stair tread nosing", "Tread nosing sticks out 12 mm on the platform stair.", "Open", "Medium", "2027-02-13", "Structural", U, "Platform +3.5", "Platform stair ST-01", 0.0, 0.0, 0.0, "Steel contractor")
    xyz("Punch", "Oil stain on the grade slab", "Oil stain near the pump area; clean before the walkdown.", "Open", "Low", "2027-02-17", "Civil", U, "Grade +0.0", "Pump P-101A", 1.5, -1.0, 0.0, "Site crew")
    xyz("Inspection", "Scaffold left on rack tier 1", "Scaffold boards left under the pipe; remove.", "Open", "Medium", "2027-01-26", "Safety", PR, "Rack tier 1 +5.0", "B-T1-A02", 0.0, 0.0, 0.4, "Safety inspector")
    xyz("Work order", "Install a warning sign", "Fit a pipe-rack clearance sign.", "Open", "Low", "2027-03-03", "Safety", PR, "Rack tier 1 +5.0", "B-T1-A04", 0.0, 0.5, 0.4, "Site crew")
    xyz("RFI", "Where does the drain from the platform go?", "No floor drain on the platform near the stair.", "Open", "Medium", "2027-01-29", "Civil", U, "Platform +3.5", "ST-01", 2.0, 0.0, 0.0, "Civil engineer")
    xyz("Punch", "Loose handrail end at the platform", "Rail end not capped.", "Open", "Medium", "2027-02-19", "Safety", U, "Platform +3.5", "RL-01", 0.0, 0.0, 0.0, "Steel contractor")
    xyz("Inspection", "Trip hazard on the walkway", "Cable lying across the walkway.", "Closed", "Low", "2026-12-15", "Safety", CB, "Grade +0.0", "CT-A-01", 0.0, 1.0, -0.3, "Safety inspector")
    # unmatched on purpose: tags that are not in the model
    free("Punch", "Relief valve PSV-9001 not in the model", "Relief valve on the drum is on the P&ID but there is no element for it.", "Open", "High", "2027-01-06", "Piping", U, "Grade +0.0", "PSV-9001", "Piping lead")
    free("Work order", "Replace gasket on E-299", "Tag from the old unit list; the exchanger was removed from the design.", "Open", "Low", "2027-02-27", "Mechanical", U, "Grade +0.0", "E-299", "Mechanical contractor")
    out = []
    for i, r in enumerate(R, 1):
        out.append([f"PP-{i:03d}"] + r)
    return out


def bridge(model: dict) -> list[list]:
    names = {e["name"] for e in model["elements"]}
    # station of IFC x: the alignment starts at x = -20 with station 1000 m
    def chain(x_ifc: float) -> str:
        s = 1000.0 + (x_ifc + 20.0)
        return f"{int(s // 1000)}+{s % 1000:06.2f}".replace("+0", "+") if False else f"{int(s // 1000)}+{int(round(s % 1000)):03d}"

    rows = []

    def add(typ, title, desc, status, prio, due, part, element, x_ifc, disc, who):
        assert element is None or element in names, element
        rows.append([typ, title, desc, status, prio, due, chain(x_ifc), part, element or "", disc, who])

    add("Inspection", "Hairline cracks on the soffit", "Longitudinal cracks, up to 0.2 mm, over girder 1.2 near mid-span.", "Open", "Medium", "2027-02-01", "Deck span 1", "Girder 1.2", 20, "Structure", "Bridge inspector")
    add("Inspection", "Spalling at the girder end", "Concrete spalled over 150 mm at the support, reinforcement visible.", "Open", "High", "2027-01-15", "Deck span 1", "Girder 1.4", 2, "Structure", "Bridge inspector")
    add("Work order", "Seal deck joint at pier P1", "Joint sealant is torn; replace over the full width.", "Open", "High", "2027-01-20", "Deck span 2", "Deck slab 2", 40, "Maintenance", "Maintenance crew")
    add("Inspection", "Efflorescence on girder 2.3", "White deposits show water coming through the deck.", "Open", "Medium", "2027-02-10", "Deck span 2", "Girder 2.3", 60, "Structure", "Bridge inspector")
    add("Inspection", "Bearing displaced at pier P2", "Bearing has moved 12 mm from its mark; measure again after a cold night.", "In progress", "High", "2027-01-12", "Pier P2", "Bearing beam", 79, "Bearings", "Bearing specialist")
    add("RFI", "Allowed clearance under span 3", "What clearance is the permit for? Marked 4.5 m on site, 5.0 m on the drawing.", "Open", "Medium", "2027-01-25", "Deck span 3", "Deck slab 3", 100, "Design", "Design engineer")
    add("Punch", "Drain outlet blocked on span 3", "Outlet at the low point is full of silt.", "Open", "Medium", "2027-02-05", "Deck span 3", "Deck slab 3", 110, "Drainage", "Maintenance crew")
    add("Inspection", "Pier column P3.1 scour", "Soil around the footing is eroded on the river side.", "Open", "High", "2027-01-10", "Pier P3", "Pier column P3.1", 120, "Foundations", "Bridge inspector")
    add("Inspection", "Pier column P3.2 vertical crack", "Crack 1.2 m long, 0.3 mm wide, at mid height.", "Open", "High", "2027-01-14", "Pier P3", "Pier column P3.2", 120, "Structure", "Bridge inspector")
    add("Work order", "Repair the girder 4.1 coating", "Rust bloom on the bottom flange; blast and recoat.", "Open", "Medium", "2027-03-01", "Deck span 4", "Girder 4.1", 140, "Maintenance", "Maintenance crew")
    add("Inspection", "Deck slab 4 wearing course", "Surface is polished and has lost its texture in the right lane.", "Open", "Low", "2027-03-10", "Deck span 4", "Deck slab 4", 150, "Pavement", "Road inspector")
    add("RFI", "Load rating for span 5", "Please confirm the rating after the extra overlay.", "Open", "High", "2027-01-18", "Deck span 5", "Deck slab 5", 180, "Design", "Design engineer")
    add("Inspection", "Girder 5.2 bottom flange damage", "Vehicle impact mark, 80 mm long.", "Open", "Medium", "2027-02-08", "Deck span 5", "Girder 5.2", 190, "Structure", "Bridge inspector")
    add("Punch", "Missing bolt on the pier P5 cap", "One bolt missing on the bearing plate.", "Open", "Medium", "2027-02-12", "Pier P5", "Pier column P5.1", 200, "Bearings", "Bearing specialist")
    add("Inspection", "Pier column P5.2 honeycombing", "Honeycombing at the construction joint.", "Closed", "Low", "2026-12-22", "Pier P5", "Pier column P5.2", 200, "Structure", "Bridge inspector")
    add("Work order", "Clean the expansion joint at the east abutment", "Remove gravel from the joint gap.", "Open", "Low", "2027-02-20", "Deck span 6", "Deck slab 6", 235, "Maintenance", "Maintenance crew")
    add("Inspection", "Girder 6.3 deflection check", "Level survey shows 18 mm of sag at mid span; compare with last year.", "In progress", "Medium", "2027-01-30", "Deck span 6", "Girder 6.3", 220, "Structure", "Survey crew")
    add("RFI", "Pier P6 inspection access", "No ladder or platform to reach the cap of P6; how is it inspected?", "Open", "Medium", "2027-02-15", "Pier P6", "Pier column P6.1", 240, "Safety", "Design engineer")
    add("Inspection", "Pier column P1.1 spall", "Small spall at 1.5 m height, reinforcement is covered.", "Open", "Low", "2027-03-04", "Pier P1", "Pier column P1.1", 40, "Structure", "Bridge inspector")
    add("Punch", "Girder 2.1 identification plate", "Plate missing; stencil the girder number.", "Open", "Low", "2027-03-08", "Deck span 2", "Girder 2.1", 50, "Maintenance", "Maintenance crew")
    return [[f"BR-{i:03d}"] + r for i, r in enumerate(rows, 1)]


def write_json_plant(path: Path, header: list[str], rows: list[list]) -> None:
    """The plant list in format xray-issue-import/1 (docs-features/issue-import.md): canonical keys, Discipline and Area as props.Field."""
    keys = {"ID": "externalId", "Type": "type", "Title": "title", "Description": "description", "Status": "status", "Priority": "priority", "Due": "due",
            "Level": "level", "Tag": "tag", "X": "x", "Y": "y", "Z": "z", "Assigned to": "assignee"}
    issues = []
    for r in rows:
        o: dict = {}
        props: dict = {}
        for h, v in zip(header, r):
            if v == "":
                continue
            if h in keys:
                o[keys[h]] = float(v) if h in ("X", "Y", "Z") else v
            else:
                props[h] = v
        if props:
            o["props"] = {"Field": props}
        issues.append(o)
    doc = {
        "$schema": "https://xray-viewer.example/schemas/xray-issue-import-1.schema.json",
        "format": "xray-issue-import/1",
        "source": {"name": "process-plant-punch", "system": "tools/make_sample_issue_lists.py"},
        "frame": "ifc",
        "units": "m",
        "issues": issues,
    }
    path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{path.relative_to(ROOT)}: {len(issues)} issues")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    plant_header = ["ID", "Type", "Title", "Description", "Status", "Priority", "Due", "Discipline", "Area", "Level", "Tag", "X", "Y", "Z", "Assigned to"]
    plant_rows = plant(load("process-plant"))
    write(OUT / "process-plant-punch.csv", plant_header, plant_rows)
    write_json_plant(OUT / "process-plant-punch.json", plant_header, plant_rows)
    write(OUT / "bridge-inspection.csv",
          ["ID", "Type", "Title", "Description", "Status", "Priority", "Due", "Chainage", "Part", "Element", "Discipline", "Assigned to"],
          bridge(load("linear-bridge")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
