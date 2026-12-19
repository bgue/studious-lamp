#!/usr/bin/env python3
"""Write the sample field-issue lists of the viewer (also fzk-haus-punch.json, 28 issues anchored by GlobalId): web/public/samples/process-plant-punch.csv (and the same list as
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
    # a second pass that spreads the list over every level and area: column platforms, platform grating, pipe rack decks, the air cooler
    # walkway, the compressor shelter and the control building (all four types, all statuses, four priorities)
    T3 = "Column T-401"
    tagged("Punch", "Column platform PL1 toe plate gap", "Gap under the toe plate on the lowest column platform.", "Open", "Medium", "2027-02-09", "Safety", T3, "PL-401-1", "Steel contractor")
    tagged("Inspection", "Column platform PL2 grating clips", "Four grating clips missing on the middle platform.", "In progress", "High", "2027-01-17", "Structural", T3, "PL-401-2", "Steel inspector")
    tagged("RFI", "Column platform PL3 manway swing", "Does the top manway cover swing clear of the handrail? Drawing shows 80 mm.", "Open", "Medium", "2027-01-29", "Mechanical", T3, "PL-401-3", "Process engineer")
    tagged("Punch", "Railing RL-401-2 gate latch", "Self-closing gate does not latch.", "Resolved", "Low", "2026-12-19", "Safety", T3, "RL-401-2", "Steel contractor")
    tagged("Inspection", "Column ladder LD-401-2 cage", "Ladder cage hoops 100 mm too low at the upper rung.", "Open", "Critical", "2027-01-05", "Safety", T3, "LD-401-2", "Safety inspector")
    tagged("Punch", "Grating panel GP-22 loose", "Panel rocks on its seat.", "Closed", "Low", "2026-12-17", "Structural", U, "GP-22", "Steel contractor")
    tagged("Work order", "Re-bolt grating panel GP-41", "Replace the corroded fixing clips.", "In progress", "Medium", "2027-01-26", "Structural", U, "GP-41", "Steel contractor")
    tagged("Inspection", "Platform railing RL-09 mid rail", "Mid rail missing at the corner.", "Open", "High", "2027-01-21", "Safety", U, "RL-09", "Safety inspector")
    tagged("Punch", "Tier 2 beam B-T2-A05 touch-up paint", "Primer scratched where the cable tray was lifted.", "Open", "Low", "2027-03-07", "Structural", PR, "B-T2-A05", "Painting crew")
    tagged("Inspection", "Tier 2 beam B-T2-A07 camber", "Visible sag at the pipe rack deck; measure the deflection.", "In progress", "Medium", "2027-02-03", "Structural", PR, "B-T2-A07", "Steel inspector")
    tagged("Work order", "Lubricate compressor K-601 coupling", "First fill of the coupling before the run test.", "Open", "Medium", "2027-01-22", "Mechanical", "Compressor shelter", "K-601", "Millwright crew")
    tagged("Punch", "Shelter column KS-C5 base plate", "Anchor nuts not tightened.", "Open", "High", "2027-01-13", "Structural", "Compressor shelter", "KS-C5", "Steel contractor")
    tagged("Inspection", "Shelter rafter KS-R2 bolts", "Torque marks missing on the rafter splice.", "In progress", "Medium", "2027-02-04", "Structural", "Compressor shelter", "KS-R2", "Steel inspector")
    tagged("RFI", "Monorail KS-M rating plate", "Which safe working load is stamped on the monorail beam?", "Resolved", "Low", "2026-12-21", "Mechanical", "Compressor shelter", "KS-M", "Mechanical engineer")
    tagged("Punch", "Door D-02 threshold", "Threshold trips a trolley; fit a ramp.", "Closed", "Medium", "2026-12-16", "Architecture", CB, "D-02", "Building contractor")
    tagged("Punch", "Window WIN-06 handle", "Handle loose.", "Open", "Low", "2027-03-09", "Architecture", CB, "WIN-06", "Building contractor")
    # no tag: a point only (IFC project coordinates, metres)
    xyz("Punch", "Platform stair tread nosing", "Tread nosing sticks out 12 mm on the platform stair.", "Open", "Medium", "2027-02-13", "Structural", U, "Platform +3.5", "Platform stair ST-01", 0.0, 0.0, 0.0, "Steel contractor")
    xyz("Punch", "Oil stain on the grade slab", "Oil stain near the pump area; clean before the walkdown.", "Open", "Low", "2027-02-17", "Civil", U, "Grade +0.0", "Pump P-101A", 1.5, -1.0, 0.0, "Site crew")
    xyz("Inspection", "Scaffold left on rack tier 1", "Scaffold boards left under the pipe; remove.", "Open", "Medium", "2027-01-26", "Safety", PR, "Rack tier 1 +5.0", "B-T1-A02", 0.0, 0.0, 0.4, "Safety inspector")
    xyz("Work order", "Install a warning sign", "Fit a pipe-rack clearance sign.", "Open", "Low", "2027-03-03", "Safety", PR, "Rack tier 1 +5.0", "B-T1-A04", 0.0, 0.5, 0.4, "Site crew")
    xyz("RFI", "Where does the drain from the platform go?", "No floor drain on the platform near the stair.", "Open", "Medium", "2027-01-29", "Civil", U, "Platform +3.5", "ST-01", 2.0, 0.0, 0.0, "Civil engineer")
    xyz("Punch", "Loose handrail end at the platform", "Rail end not capped.", "Open", "Medium", "2027-02-19", "Safety", U, "Platform +3.5", "RL-01", 0.0, 0.0, 0.0, "Steel contractor")
    xyz("Inspection", "Trip hazard on the walkway", "Cable lying across the walkway.", "Closed", "Low", "2026-12-15", "Safety", CB, "Grade +0.0", "CT-A-01", 0.0, 1.0, -0.3, "Safety inspector")
    xyz("Inspection", "Air cooler walkway handrail gap", "Gap of 300 mm in the handrail beside fan 2.", "Open", "High", "2027-01-11", "Safety", "Air cooler A-401", "Rack tier 2 +8.0", "A-401", -3.0, 2.5, 1.1, "Safety inspector")
    xyz("Punch", "Air cooler walkway toe board", "Toe board missing along the walkway.", "Open", "Medium", "2027-02-02", "Safety", "Air cooler A-401", "Rack tier 2 +8.0", "A-401", 5.0, -2.5, 1.1, "Steel contractor")
    xyz("Work order", "Pipe rack deck: fit the sign", "Fit the overhead clearance sign over the tier 2 deck.", "Open", "Low", "2027-03-04", "Safety", PR, "Rack tier 2 +8.0", "B-T2-A04", 0.0, 1.0, 0.4, "Site crew")
    xyz("RFI", "Compressor shelter: crane access", "Is the monorail reachable with the mobile crane? Door width unclear.", "Open", "Medium", "2027-02-06", "Mechanical", "Compressor shelter", "Grade +0.0", "K-601", -2.5, 3.0, 0.0, "Mechanical engineer")
    xyz("Punch", "Control building: cable entry seal", "Cable entry in the north wall is not sealed.", "In progress", "High", "2027-01-09", "Electrical", CB, "Grade +0.0", "W-N", 2.0, -0.5, -1.2, "E&I contractor")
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


def write_json_plant(path: Path, header: list[str], rows: list[list], name: str = "process-plant-punch") -> None:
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
        "$schema": "urn:xray:schema:issue-import:1",
        "format": "xray-issue-import/1",
        "source": {"name": name, "system": "tools/make_sample_issue_lists.py"},
        "frame": "ifc",
        "units": "m",
        "issues": issues,
    }
    path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{path.relative_to(ROOT)}: {len(issues)} issues")


def haus(model: dict) -> list[dict]:
    """FZK-Haus: issues on named elements (anchored by GlobalId), a few by point only; levels Erdgeschoss (ground floor) and Dachgeschoss (upper floor, attic and roof)."""
    by = {e["name"]: e for e in model["elements"] if e["name"]}
    out: list[dict] = []

    def on(typ, title, desc, status, prio, due, disc, level, element, who):
        e = by[element]
        out.append({"type": typ, "title": title, "description": desc, "status": status, "priority": prio, "due": due, "level": level,
                    "globalId": e["globalId"], "assignee": who, "props": {"Field": {"Discipline": disc, "Element": element}}})

    def at(typ, title, desc, status, prio, due, disc, level, ref, dx, dy, dz, who):
        x, y, z = ifc_point(model, ref, dx, dy, dz)
        out.append({"type": typ, "title": title, "description": desc, "status": status, "priority": prio, "due": due, "level": level,
                    "x": x, "y": y, "z": z, "assignee": who, "props": {"Field": {"Discipline": disc}}})

    EG, DG = "Erdgeschoss", "Dachgeschoss"
    on("Punch", "Haustuer closer does not latch", "The door closer leaves the front door ajar.", "Open", "High", "2027-01-12", "Architecture", EG, "Haustuer", "Joiner")
    on("Punch", "Terrassentuer threshold seal", "Draught under the terrace door.", "Open", "Medium", "2027-01-26", "Architecture", EG, "Terrassentuer", "Joiner")
    on("Inspection", "Innentuer-1 clearance", "Door leaf rubs on the floor covering.", "In progress", "Medium", "2027-02-03", "Architecture", EG, "Innentuer-1", "Building inspector")
    on("Work order", "Fit door stop Innentuer-2", "Door stop missing; wall behind is marked.", "Open", "Low", "2027-02-20", "Architecture", EG, "Innentuer-2", "Joiner")
    on("RFI", "Innentuer-3 width", "Is 0.80 m enough for the bathroom door? Plan shows 0.875 m.", "Resolved", "Low", "2026-12-22", "Design", EG, "Innentuer-3", "Architect")
    on("Punch", "EG-Fenster-1 sill sealant", "Sealant missing at the outer sill.", "Open", "Medium", "2027-01-30", "Architecture", EG, "EG-Fenster-1", "Glazier")
    on("Inspection", "EG-Fenster-3 casement hinge", "The hinge is stiff; the casement does not close flush.", "Open", "High", "2027-01-15", "Architecture", EG, "EG-Fenster-3", "Building inspector")
    on("Punch", "EG-Fenster-6 scratched glazing", "Scratch on the outer pane, visible in raking light.", "Closed", "Low", "2026-12-18", "Architecture", EG, "EG-Fenster-6", "Glazier")
    on("Work order", "Clean EG-Fenster-8", "Remove the protective film and clean.", "Open", "Low", "2027-03-02", "Architecture", EG, "EG-Fenster-8", "Cleaning crew")
    on("Inspection", "Wand-Ext-ERDG-2 crack", "Hairline crack above the window EG-Fenster-2.", "In progress", "High", "2027-01-10", "Structure", EG, "Wand-Ext-ERDG-2", "Structural engineer")
    on("RFI", "Wand-Int-ERDG-3 fire rating", "Does the wall to the technical room need a fire rating?", "Open", "Critical", "2027-01-06", "Design", EG, "Wand-Int-ERDG-3", "Fire engineer")
    on("Punch", "Wand-Int-ERDG-5 paint", "Second coat missing on the corridor wall.", "Open", "Low", "2027-02-27", "Finishes", EG, "Wand-Int-ERDG-5", "Painting crew")
    on("Inspection", "Wendeltreppe tread play", "Two treads of the spiral stair move under load.", "Open", "Critical", "2027-01-04", "Safety", EG, "Wendeltreppe", "Safety inspector")
    on("Work order", "Oil the Wendeltreppe handrail", "Apply the first oil coat to the handrail.", "Open", "Low", "2027-03-06", "Finishes", EG, "Wendeltreppe", "Joiner")
    on("Inspection", "Bodenplatte level", "Screed level 6 mm out of tolerance in the living room.", "Resolved", "Medium", "2026-12-20", "Structure", EG, "Bodenplatte", "Survey crew")
    on("Punch", "Unterzug-1 plaster edge", "Plaster edge chipped on the soffit of the beam.", "Open", "Medium", "2027-02-11", "Finishes", EG, "Unterzug-1", "Plasterer")
    on("Inspection", "OG-Fenster-1 airtightness", "Smoke test shows a leak at the reveal.", "In progress", "Medium", "2027-01-24", "Architecture", DG, "OG-Fenster-1", "Building inspector")
    on("Punch", "OG-Fenster-2 handle", "Handle loose.", "Open", "Low", "2027-03-03", "Architecture", DG, "OG-Fenster-2", "Glazier")
    on("Punch", "Knee wall height at Wand-Ext-OG-2", "The guard height at the stair opening is 0.9 m; the code needs 1.0 m.", "Open", "High", "2027-01-08", "Safety", DG, "Wand-Ext-OG-2", "Joiner")
    on("RFI", "Slab-033 opening", "Where does the chimney pass the upper floor slab? No opening shown.", "Open", "Medium", "2027-01-28", "Design", DG, "Slab-033", "Architect")
    on("Inspection", "Pfette-1-1 moisture", "Timber moisture reading 22 percent at the eaves purlin.", "Open", "High", "2027-01-14", "Timber", DG, "Pfette-1-1", "Carpenter")
    on("Work order", "Insulate under First", "Fit the missing insulation strip under the ridge beam.", "Open", "Medium", "2027-02-13", "Roofing", DG, "First", "Roofing crew")
    on("Punch", "Dach-1 tile gap", "Missing roof tiles at the north eaves.", "Closed", "Medium", "2026-12-19", "Roofing", DG, "Dach-1", "Roofing crew")
    on("Inspection", "Dach-2 flashing", "Flashing at the south verge is not sealed.", "In progress", "High", "2027-01-18", "Roofing", DG, "Dach-2", "Roofing crew")
    at("Punch", "Loose floor board in the attic", "Board lifts at the head of the stair.", "Open", "Low", "2027-02-24", "Finishes", DG, "Slab-033", 1.5, -1.0, 0.3, "Joiner")
    at("Work order", "Install a smoke detector", "Fit the detector at the ceiling of the corridor.", "Open", "High", "2027-01-09", "Electrical", EG, "Wand-Int-ERDG-4", 0.0, 0.0, 1.4, "Electrician")
    at("RFI", "Where does the meter cabinet go?", "No place for the meter cabinet is shown near the entrance.", "Open", "Medium", "2027-01-31", "Electrical", EG, "Haustuer", 1.2, -0.5, 0.0, "Electrician")
    at("Inspection", "Damp stain at the ridge", "Brown stain on the ridge board; check the underlay.", "Open", "Medium", "2027-02-08", "Roofing", DG, "First", 2.0, 0.0, -0.8, "Building inspector")
    return out


def write_json_haus(path: Path, issues: list[dict]) -> None:
    for i, o in enumerate(issues, 1):
        o["externalId"] = f"FZ-{i:03d}"
    doc = {"$schema": "urn:xray:schema:issue-import:1", "format": "xray-issue-import/1",
           "source": {"name": "fzk-haus-punch", "system": "tools/make_sample_issue_lists.py"}, "frame": "ifc", "units": "m", "issues": issues}
    path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{path.relative_to(ROOT)}: {len(issues)} issues")


def v2_samples(model: dict) -> None:
    """Three lists of three separate systems on the FZK-Haus in format 2 (typed and private properties, record and document links, links between the lists):
    fzk-rfi.json and fzk-punch.json (JSON) and fzk-workorders.csv (CSV headers of format 2). fzk-punch.json is `complete`, and lacks FZ-P-004 on purpose."""
    by = {e["name"]: e for e in model["elements"] if e["name"]}
    G = lambda n: by[n]["globalId"]
    DOCS = "https://docs.example.com/fzk/"
    MX, MY, MZ = ifc_point(model, "Haustuer", 1.2, -0.5, 0.0)
    rfi = [
        {"externalId": "RFI-001", "title": "Innentuer-3 width", "type": "RFI", "status": "Resolved", "priority": "Low", "due": "2026-12-22", "level": "Erdgeschoss",
         "globalId": G("Innentuer-3"), "description": "Is 0.80 m enough for the bathroom door? Plan shows 0.875 m.",
         "properties": [{"name": "Question to", "value": "Architect"}, {"name": "Cost impact", "value": 0, "unit": "EUR"},
                        {"name": "Answered", "value": "2026-12-15", "type": "date"}, {"name": "Needs drawing change", "value": False, "type": "boolean"}],
         "links": [{"url": DOCS + "A-201.pdf", "label": "Plan A-201", "kind": "document"}]},
        {"externalId": "RFI-002", "title": "Wand-Int-ERDG-3 fire rating", "type": "RFI", "status": "Open", "priority": "Critical", "due": "2027-01-06", "level": "Erdgeschoss",
         "globalId": G("Wand-Int-ERDG-3"), "description": "Does the wall to the technical room need a fire rating?",
         "properties": [{"name": "Question to", "value": "Fire engineer"}, {"name": "Cost impact", "value": 1200, "unit": "EUR"},
                        {"name": "Asked", "value": "2026-12-10", "type": "date"}, {"name": "Internal note", "value": "Ask the client before the answer goes out", "private": True},
                        {"name": "Spec section", "value": "09 21 16"}],
         "links": [{"url": DOCS + "fire-concept.pdf", "label": "Fire concept", "kind": "document"},
                   {"issue": {"source": "fzk-punch", "externalId": "FZ-P-003"}, "label": "Raised punch item"}]},
        {"externalId": "RFI-003", "title": "Slab-033 opening", "type": "RFI", "status": "Open", "priority": "Medium", "due": "2027-01-28", "level": "Dachgeschoss",
         "globalId": G("Slab-033"), "description": "Where does the chimney pass the upper floor slab? No opening shown.",
         "properties": [{"name": "Question to", "value": "Architect"}, {"name": "Cost impact", "value": 800, "unit": "EUR"}, {"name": "Asked", "value": "2026-12-12", "type": "date"}],
         "links": [{"url": DOCS + "S-310.pdf", "label": "Slab plan S-310", "kind": "document"}]},
        {"externalId": "RFI-004", "title": "Meter cabinet position", "type": "RFI", "status": "Open", "priority": "Medium", "due": "2027-01-31", "x": MX, "y": MY, "z": MZ,
         "properties": [{"name": "Question to", "value": "Electrician"}, {"name": "Cost impact", "value": 300, "unit": "EUR"}],
         "links": [{"url": "mailto:rfi@example.com", "label": "Mail the RFI desk", "kind": "other"}]},
    ]
    punch = [
        {"externalId": "FZ-P-001", "title": "Haustuer closer does not latch", "type": "Punch", "status": "Open", "priority": "High", "due": "2027-01-12", "level": "Erdgeschoss",
         "globalId": G("Haustuer"), "properties": [{"name": "Trade", "value": "Joiner"}, {"name": "Cost", "value": 180, "unit": "EUR"}, {"name": "Inspected", "value": "2026-12-14", "type": "date"}]},
        {"externalId": "FZ-P-002", "title": "EG-Fenster-1 sill sealant", "type": "Punch", "status": "Open", "priority": "Medium", "due": "2027-01-30", "level": "Erdgeschoss",
         "globalId": G("EG-Fenster-1"), "properties": [{"name": "Trade", "value": "Glazier"}, {"name": "Cost", "value": 60, "unit": "EUR"}, {"name": "Warranty claim", "value": True, "type": "boolean"}]},
        {"externalId": "FZ-P-003", "title": "Fire rating missing on Wand-Int-ERDG-3", "type": "Punch", "status": "Open", "priority": "High", "due": "2027-01-20", "level": "Erdgeschoss",
         "globalId": G("Wand-Int-ERDG-3"), "properties": [{"name": "Trade", "value": "Drywall"}, {"name": "Cost", "value": 950, "unit": "EUR"},
                                                       {"name": "Internal note", "value": "Contractor disputes the scope", "private": True}],
         "links": [{"issue": {"source": "fzk-rfi", "externalId": "RFI-002"}, "label": "Raised by RFI-002"},
                   {"issue": {"source": "fzk-workorders", "externalId": "WO-101"}, "label": "Closed by work order"}]},
        {"externalId": "FZ-P-004", "title": "Wand-Int-ERDG-5 paint", "type": "Punch", "status": "Open", "priority": "Low", "due": "2027-02-27", "level": "Erdgeschoss",
         "globalId": G("Wand-Int-ERDG-5"), "properties": [{"name": "Trade", "value": "Painting"}, {"name": "Cost", "value": 120, "unit": "EUR"}]},
        {"externalId": "FZ-P-005", "title": "Dach-1 tile gap", "type": "Punch", "status": "Closed", "priority": "Medium", "due": "2026-12-19", "level": "Dachgeschoss",
         "globalId": G("Dach-1"), "properties": [{"name": "Trade", "value": "Roofing"}, {"name": "Cost", "value": 400, "unit": "EUR"}]},
    ]

    def doc(name, system, template, issues, complete=False):
        src = {"name": name, "system": system, "exported": "2026-12-19T08:00:00Z", "recordUrl": template}
        if complete:
            src["complete"] = True
        return {"$schema": "urn:xray:schema:issue-import:2", "format": "xray-issue-import/2", "source": src, "frame": "ifc", "units": "m", "issues": issues}

    for fname, d in (("fzk-rfi.json", doc("fzk-rfi", "Sample RFI log", "https://rfi.example.com/items/{externalId}", rfi)),
                     ("fzk-punch.json", doc("fzk-punch", "Sample quality system", "https://quality.example.com/punch/{externalId}", punch, True))):
        (OUT / fname).write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"web/public/samples/{fname}: {len(d['issues'])} issues")
    header = ["ID", "Title", "Type", "Status", "Priority", "Due", "GlobalId", "Level", "wo.Hours [number h]", "wo.Cost [number EUR]", "wo.Crew", "wo.Internal rate [private]",
              "link.Work order [document]", "issue.Closes"]
    rows = [
        ["WO-101", "Fit fire-rated lining on Wand-Int-ERDG-3", "Work order", "Open", "High", "2027-01-22", G("Wand-Int-ERDG-3"), "Erdgeschoss", 14, 950, "Drywall crew", "68", DOCS + "wo-101.pdf", "fzk-punch:FZ-P-003"],
        ["WO-102", "Oil the Wendeltreppe handrail", "Work order", "Open", "Low", "2027-03-06", G("Wendeltreppe"), "Erdgeschoss", 3, 90, "Joiner", "55", DOCS + "wo-102.pdf", ""],
        ["WO-103", "Insulate under First", "Work order", "In progress", "Medium", "2027-02-13", G("First"), "Dachgeschoss", 6, 240, "Roofing crew", "62", DOCS + "wo-103.pdf", ""],
        ["WO-104", "Clean EG-Fenster-8", "Work order", "Open", "Low", "2027-03-02", G("EG-Fenster-8"), "Erdgeschoss", 1, 25, "Cleaning crew", "40", "", ""],
    ]
    write(OUT / "fzk-workorders.csv", header, rows)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    plant_header = ["ID", "Type", "Title", "Description", "Status", "Priority", "Due", "Discipline", "Area", "Level", "Tag", "X", "Y", "Z", "Assigned to"]
    plant_rows = plant(load("process-plant"))
    write(OUT / "process-plant-punch.csv", plant_header, plant_rows)
    write_json_plant(OUT / "process-plant-punch.json", plant_header, plant_rows)
    write_json_haus(OUT / "fzk-haus-punch.json", haus(load("fzk-haus")))
    v2_samples(load("fzk-haus"))
    write(OUT / "bridge-inspection.csv",
          ["ID", "Type", "Title", "Description", "Status", "Priority", "Due", "Chainage", "Part", "Element", "Discipline", "Assigned to"],
          bridge(load("linear-bridge")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
