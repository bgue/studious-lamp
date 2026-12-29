"""The product's quality routes publish, and their order holds (P2-QUAL t2; ADR-0050 decision 2)."""

from __future__ import annotations

from pathlib import Path
from typing import get_args

import pytest
from tl_core.auth.access_words import table_word
from tl_core.routes import RouteDef
from tl_mod_quality._kit import RaiseIssue
from tl_mod_route.names import CONFIRMED, READY
from tl_mod_route.readiness import StepRow, effective_states
from tl_mod_route.route_source import specs_for
from tl_mod_schemareg.analysis import lint_errors, parse_content
from tl_mod_schemareg.handlers.packages import (
    AnalyseSchemaPackage,
    ApproveSchemaPackage,
    DraftSchemaPackage,
    PublishSchemaPackage,
    SubmitSchemaPackage,
)
from tl_mod_schemareg.testing import ADMIN, RegistryWorld

REPO = Path(__file__).resolve().parents[4]
PACKAGE = REPO / "schema" / "fixtures" / "packages" / "co.acme.quality-routes@1.0.0.yaml"
SECOND = PACKAGE.with_name("co.acme.quality-routes@1.1.0.yaml")
THIRD = PACKAGE.with_name("co.acme.quality-routes@1.2.0.yaml")
FORMS = [
    "car-actions",
    "car-effectiveness",
    "car-root-cause",
    "ncr-concurrence",
    "ncr-correction",
    "ncr-disposition",
    "ncr-verify",
]


def _route(route_id: str) -> RouteDef:
    doc = parse_content(PACKAGE.read_text(encoding="utf-8"))
    return next(r for r in doc.routes if r.id == route_id)


def _ready(route_id: str, confirmed: set[str], major: bool = True) -> set[str]:
    route = _route(route_id)
    included = {s.key for s in route.steps if major or s.when is None}
    rows = {key: StepRow(1, CONFIRMED) for key in confirmed}
    views = effective_states(specs_for(route, included), rows, {}, False)
    return {v.key for v in views if v.state == READY}


def test_the_package_lints_clean_and_publishes_with_its_forms(world: RegistryWorld) -> None:
    content = PACKAGE.read_text(encoding="utf-8")
    assert lint_errors(parse_content(content)) == []
    package_id = world.do(DraftSchemaPackage, content=content).stream_id
    world.do(AnalyseSchemaPackage, package_id=package_id)
    world.do(SubmitSchemaPackage, package_id=package_id)
    world.do(ApproveSchemaPackage, ADMIN, package_id=package_id)
    world.do(PublishSchemaPackage, ADMIN, package_id=package_id)
    assert world.package(package_id).state == "Published"
    found = world.rows("SELECT form_code FROM cur_forms_template ORDER BY form_code")
    assert [r["form_code"] for r in found] == FORMS


def test_the_calibration_edition_publishes_and_adds_only_its_route(
    world: RegistryWorld,
) -> None:
    first, second = (p.read_text(encoding="utf-8") for p in (PACKAGE, SECOND))
    old, new = parse_content(first), parse_content(second)
    assert lint_errors(new) == []
    package_id = world.do(DraftSchemaPackage, content=second).stream_id
    world.do(AnalyseSchemaPackage, package_id=package_id)
    world.do(SubmitSchemaPackage, package_id=package_id)
    world.do(ApproveSchemaPackage, ADMIN, package_id=package_id)
    world.do(PublishSchemaPackage, ADMIN, package_id=package_id)
    assert world.package(package_id).state == "Published"
    assert [r for r in new.routes if r.id != "issue-calibration"] == list(old.routes)
    assert [f for f in new.forms if not f.form_code.startswith("cal-")] == list(old.forms)
    (route,) = [r for r in new.routes if r.id == "issue-calibration"]
    assert {s.key: s.sign for s in route.steps} == {
        "impact": None,
        "disposition": "quality.issue.close",
        "close": "quality.issue.close",
    }
    named = {s.evidence.form for s in route.steps if s.evidence is not None}
    assert named == {f.form_code for f in new.forms if f.form_code.startswith("cal-")}


def test_the_third_edition_publishes_and_adds_only_its_two_routes(world: RegistryWorld) -> None:
    second, third = (p.read_text(encoding="utf-8") for p in (SECOND, THIRD))
    old, new = parse_content(second), parse_content(third)
    assert lint_errors(new) == []
    package_id = world.do(DraftSchemaPackage, content=third).stream_id
    world.do(AnalyseSchemaPackage, package_id=package_id)
    world.do(SubmitSchemaPackage, package_id=package_id)
    world.do(ApproveSchemaPackage, ADMIN, package_id=package_id)
    world.do(PublishSchemaPackage, ADMIN, package_id=package_id)
    assert world.package(package_id).state == "Published"
    assert new.routes[: len(old.routes)] == old.routes and new.forms[: len(old.forms)] == old.forms
    added = {r.id: r for r in new.routes[len(old.routes) :]}
    assert {i: [(s.key, s.after, s.sign) for s in r.steps] for i, r in added.items()} == {
        "issue-qsr": [
            ("issue", [], None),
            ("response", ["issue"], None),
            ("accept", ["response"], "quality.issue.close"),
            ("close", ["accept"], "quality.issue.close"),
        ],
        "issue-deficiency": [("fix", [], None), ("verify", ["fix"], None)],
    }
    named = {s.evidence.form for r in added.values() for s in r.steps if s.evidence is not None}
    assert named == {f.form_code for f in new.forms[len(old.forms) :]}
    # every kind of issue a person can raise has a route
    kinds = set(get_args(RaiseIssue.model_fields["issue_type"].annotation))
    assert {r.applies_to.subtype for r in new.routes} == kinds


def test_every_form_a_step_names_is_in_the_package() -> None:
    doc = parse_content(PACKAGE.read_text(encoding="utf-8"))
    named = {s.evidence.form for r in doc.routes for s in r.steps if s.evidence is not None}
    assert sorted(named) == FORMS == sorted(f.form_code for f in doc.forms)


@pytest.mark.parametrize(
    ("route_id", "signed"),
    [
        (
            "issue-ncr",
            {
                "disposition": "quality.ncr.disposition",
                "client-concurrence": "quality.ncr.disposition",
                "verify": "quality.issue.close",
                "close": "quality.issue.close",
            },
        ),
        ("issue-car", {"effectiveness": "quality.issue.close", "close": "quality.issue.close"}),
    ],
)
def test_the_signed_steps(route_id: str, signed: dict[str, str]) -> None:
    steps = _route(route_id).steps
    assert {s.key: s.sign for s in steps if s.sign is not None} == signed
    assert all(table_word(word) == "controller" for word in signed.values())
    assert all(s.inspection is None for s in steps)


def test_nothing_of_an_ncr_starts_before_its_disposition() -> None:
    assert _ready("issue-ncr", set()) == {"disposition"}
    assert _ready("issue-ncr", set(), major=False) == {"disposition"}


def test_a_major_ncr_is_not_corrected_before_the_client_concurs() -> None:
    assert _ready("issue-ncr", {"disposition"}) == {"client-concurrence"}
    assert _ready("issue-ncr", {"disposition", "client-concurrence"}) == {"correct"}
    assert _ready("issue-ncr", {"disposition"}, major=False) == {"correct"}


def test_an_ncr_is_verified_after_the_correction_and_closed_after_both() -> None:
    gates = {"disposition", "client-concurrence"}
    assert _ready("issue-ncr", gates | {"correct"}) == {"verify"}
    assert _ready("issue-ncr", gates | {"verify"}) == {"correct"}
    assert _ready("issue-ncr", gates | {"correct", "verify"}) == {"close"}


def test_a_car_runs_in_order() -> None:
    done: set[str] = set()
    for key in ("root-cause", "actions", "actions-done", "effectiveness", "close"):
        assert _ready("issue-car", done) == {key}
        done.add(key)
