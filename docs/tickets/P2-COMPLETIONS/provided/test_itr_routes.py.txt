"""The ITR routes and check sheets of slice 1: one installation sheet set per tag class."""

from __future__ import annotations

import yaml
from completions_world import CompletionsWorld
from tl_mod_completions.testing import PACKAGE_FILE, REPO
from tl_mod_schemareg.analysis import lint_errors, parse_content

STANDARDS = REPO / "dev" / "seed" / "demo_project" / "data" / "standards.yaml"
_VALVE = [("a-install", "itr-valve-a01")]
ROUTES = {
    "Pump": ("itr-pump", [("a-install", "itr-pump-a01"), ("a-align", "itr-pump-a02")]),
    "Motor": ("itr-motor", [("a-install", "itr-motor-a01")]),
    "ManualValve": ("itr-valve-manual", _VALVE),
    "ControlValve": ("itr-valve-control", _VALVE),
    "SafetyValve": ("itr-valve-safety", _VALVE),
}
SHEETS = {
    "itr-pump-a01": ["nameplate_matches", "grouting_complete", "piping_connected"],
    "itr-pump-a02": ["alignment_in_tolerance", "guard_fitted"],
    "itr-motor-a01": ["nameplate_matches", "earthing_connected", "terminations_complete"],
    "itr-valve-a01": ["tag_matches", "flow_direction_correct", "accessible"],
}


def test_each_itr_route_names_a_tag_class_of_the_standards_and_its_sheets() -> None:
    doc = parse_content(PACKAGE_FILE.read_text(encoding="utf-8"))
    assert lint_errors(doc) == []
    routes = [r for r in doc.routes if r.applies_to.record_type == "engineering.Tag"]
    found = {
        str(r.applies_to.subtype): (
            r.id,
            [(s.key, s.evidence.form if s.evidence else "") for s in r.steps],
        )
        for r in routes
    }
    assert found == ROUTES
    assert len(routes) == len(ROUTES)
    assert all(s.sign is None and s.inspection is None for r in routes for s in r.steps)
    standards = yaml.safe_load(STANDARDS.read_text(encoding="utf-8"))
    assert set(found) <= {c["code"] for c in standards["tag_classes"]}
    sheets = {f.form_code: f.fields for f in doc.forms if f.form_code != "mc-walkdown"}
    assert {code: [q["id"] for q in fields] for code, fields in sheets.items()} == SHEETS
    assert all(q["required"] and q["fails_when"] == "no" for f in sheets.values() for q in f)


def test_the_package_with_the_itr_routes_publishes(bare: CompletionsWorld) -> None:
    bare.publish()
    codes = {r["form_code"] for r in bare.rows("SELECT form_code FROM cur_forms_template")}
    assert codes == {*SHEETS, "mc-walkdown"}
