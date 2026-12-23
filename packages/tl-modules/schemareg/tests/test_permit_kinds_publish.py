"""Publishing a package that carries permit kinds (P2-SITEFORMS S2): the shipped pack writes its
fourteen templates and no kind record; a bad one, or a clash of kind codes, writes nothing; a later
edition of the pack does not move the rule a permit already pinned."""

from __future__ import annotations

import copy
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from tl_adapters.db import open_uow
from tl_mod_permits.commands import RequestPermit
from tl_mod_permits.errors import PermitRuleError
from tl_mod_permits.handlers.permit import handle_request_permit
from tl_mod_permits.kinds import MSG_UNKNOWN_KIND, adopted_kinds, kind_rule
from tl_mod_permits.kinds_loader import MSG_CODE_TAKEN
from tl_mod_schemareg import analysis
from tl_mod_schemareg.analysis import lint_errors, parse_content
from tl_mod_schemareg.errors import InvalidSchemaPackageError
from tl_mod_schemareg.handlers.adoption import AdoptSchemaPackage
from tl_mod_schemareg.handlers.packages import (
    AnalyseSchemaPackage,
    ApproveSchemaPackage,
    DraftSchemaPackage,
    PublishSchemaPackage,
    SubmitSchemaPackage,
)
from tl_mod_schemareg.testing import ADMIN, RegistryWorld

REPO = Path(__file__).resolve().parents[4]
PACKS = REPO / "schema" / "fixtures" / "packages"
SHIPPED = PACKS / "co.throughline.permits@1.0.0.yaml"
ACME = PACKS / "co.acme.permits@1.1.0.yaml"
EVENTS = "SELECT COUNT(*) FROM events"
TEMPLATES = "SELECT COUNT(*) FROM cur_forms_template"
SCOPE = "project:P123"
PACKAGE = "co.throughline.permits"


class _Plain(yaml.SafeDumper):
    def ignore_aliases(self, data: Any) -> bool:
        return True


def _data(path: Path) -> dict[str, Any]:
    return copy.deepcopy(yaml.safe_load(path.read_text(encoding="utf-8")))


def _text(data: dict[str, Any]) -> str:
    return yaml.dump(data, Dumper=_Plain, sort_keys=False)


def _form(data: dict[str, Any], code: str) -> dict[str, Any]:
    return next(f for f in data["forms"] if f["form_code"] == code)


def _field(data: dict[str, Any], code: str, fid: str) -> dict[str, Any]:
    return next(f for f in _form(data, code)["fields"] if f["id"] == fid)


def _approved(world: RegistryWorld, content: str) -> str:
    package_id = world.do(DraftSchemaPackage, content=content).stream_id
    world.do(AnalyseSchemaPackage, package_id=package_id)
    world.do(SubmitSchemaPackage, package_id=package_id)
    world.do(ApproveSchemaPackage, ADMIN, package_id=package_id)
    return str(package_id)


def _publish(world: RegistryWorld, content: str) -> str:
    package_id = _approved(world, content)
    world.do(PublishSchemaPackage, ADMIN, package_id=package_id)
    return package_id


def _refused(world: RegistryWorld, content: str) -> tuple[str, int, int]:
    """Draft, analyse and submit; the refusal text, and the event count before and after it."""
    package_id = world.do(DraftSchemaPackage, content=content).stream_id
    world.do(AnalyseSchemaPackage, package_id=package_id)
    before = int(world.scalar(EVENTS))
    with pytest.raises(InvalidSchemaPackageError) as caught:
        world.do(SubmitSchemaPackage, package_id=package_id)
    return str(caught.value), before, int(world.scalar(EVENTS))


def _templates(world: RegistryWorld) -> list[dict[str, Any]]:
    return world.rows(
        "SELECT t.form_code, t.package_id, t.package_version, r.status FROM cur_forms_template t "
        "JOIN cur_core_record r ON r.id = t.id ORDER BY t.form_code"
    )


def test_the_shipped_packs_lint_clean_here_too() -> None:
    for path in (SHIPPED, ACME):
        assert lint_errors(parse_content(path.read_text(encoding="utf-8"))) == []


def test_the_shipped_pack_publishes_fourteen_templates_and_no_kind_record(
    world: RegistryWorld,
) -> None:
    records = int(world.scalar("SELECT COUNT(*) FROM cur_core_record"))
    _publish(world, SHIPPED.read_text(encoding="utf-8"))
    rows = _templates(world)
    assert len(rows) == 14 and {r["status"] for r in rows} == {"Published"}
    assert {(r["package_id"], r["package_version"]) for r in rows} == {(PACKAGE, "1.0.0")}
    assert {"ptw-hot-work-request", "ptw-loto-checks", "ptw-sign-on", "ptw-hand-back"} <= {
        r["form_code"] for r in rows
    }
    # a kind is read from the package at run time: the loader wrote templates and nothing else
    types = {
        r["type"] for r in world.rows("SELECT DISTINCT type FROM cur_core_record") if r["type"]
    }
    assert not any("kind" in t.lower() for t in types)
    assert types - {"schemareg.SchemaPackage"} == {"forms.Template"}
    assert int(world.scalar("SELECT COUNT(*) FROM cur_core_record")) == records + 1 + 14


def test_the_acme_pack_publishes_after_the_shipped_pack(world: RegistryWorld) -> None:
    _publish(world, SHIPPED.read_text(encoding="utf-8"))
    _publish(world, ACME.read_text(encoding="utf-8"))
    codes = [r["form_code"] for r in _templates(world)]
    assert "ptw-roof-access-request" in codes and "ptw-roof-access-checks" in codes
    assert len(codes) == 16


def _unknown_flag(data: dict[str, Any]) -> None:
    data["permits.kinds"][0]["gas_test"] = "sometimes"


def _absent_form(data: dict[str, Any]) -> None:
    data["permits.kinds"][0]["forms"]["issue"] = "ptw-roof-access-nothing"


def _missing_id(data: dict[str, Any]) -> None:
    form = _form(data, "ptw-roof-access-request")
    form["fields"] = [f for f in form["fields"] if f["id"] != "window"]


def _wrong_kind(data: dict[str, Any]) -> None:
    _field(data, "ptw-roof-access-request", "area")["kind"] = "yes_no_na"


def _third_window(data: dict[str, Any]) -> None:
    _field(data, "ptw-roof-access-request", "window")["choices"].append("tomorrow")


def _other_lookup(data: dict[str, Any]) -> None:
    _field(data, "ptw-roof-access-request", "for_record")["lookup"] = {
        "record_type": "scaffold.Scaffold"
    }


def _number_question(data: dict[str, Any]) -> None:
    field = _field(data, "ptw-roof-access-checks", "anchor_points")
    field.update(kind="number", unit="m", min=0, max=5, fails_when=None)


def _answerable_no(data: dict[str, Any]) -> None:
    _field(data, "ptw-roof-access-checks", "edge_protection")["fails_when"] = None


def _restricted_request(data: dict[str, Any]) -> None:
    _form(data, "ptw-roof-access-request")["answer_class"] = "restricted"


def _restricted_issue(data: dict[str, Any]) -> None:
    _form(data, "ptw-roof-access-checks")["answer_class"] = "privileged"


def _too_many_precautions(data: dict[str, Any]) -> None:
    form = _form(data, "ptw-roof-access-checks")
    first = form["fields"][0]
    form["fields"] = [{**first, "id": f"check_{n:02d}"} for n in range(21)]


REFUSED: list[tuple[str, Callable[[dict[str, Any]], None], str]] = [
    ("unknown flag", _unknown_flag, "K002 permits.kinds.roof_access.gas_test"),
    ("absent form", _absent_form, "K003 permits.kinds.roof_access.forms.issue"),
    ("no window", _missing_id, "K004 permits.kinds.roof_access.forms.request"),
    ("wrong kind", _wrong_kind, "K004 permits.kinds.roof_access.forms.request"),
    ("third window value", _third_window, "K004 permits.kinds.roof_access.forms.request"),
    ("other lookup", _other_lookup, "K004 permits.kinds.roof_access.forms.request"),
    ("number question", _number_question, "K005 permits.kinds.roof_access.forms.issue"),
    ("answerable no", _answerable_no, "K005 permits.kinds.roof_access.forms.issue"),
    ("too many", _too_many_precautions, "K005 permits.kinds.roof_access.forms.issue"),
    ("restricted request", _restricted_request, "K006 permits.kinds.roof_access.forms.request"),
    ("privileged issue", _restricted_issue, "K006 permits.kinds.roof_access.forms.issue"),
]


@pytest.mark.parametrize(("name", "edit", "rule"), REFUSED, ids=[r[0] for r in REFUSED])
def test_a_bad_kind_is_refused_and_writes_nothing(
    world: RegistryWorld, name: str, edit: Callable[[dict[str, Any]], None], rule: str
) -> None:
    data = _data(ACME)
    edit(data)
    text, before, after = _refused(world, _text(data))
    assert rule in text and "permit kind roof_access:" in text, text
    assert before == after and int(world.scalar(TEMPLATES)) == 0


def test_an_unknown_flag_names_the_kind_and_the_flag(world: RegistryWorld) -> None:
    data = _data(ACME)
    _unknown_flag(data)
    text, _, _ = _refused(world, _text(data))
    assert "permit kind roof_access: gas_test 'sometimes' is not one of none, before_issue" in text


def test_an_empty_issue_form_cannot_be_drafted(world: RegistryWorld) -> None:
    data = _data(ACME)
    _form(data, "ptw-roof-access-checks")["fields"] = []
    before = int(world.scalar(EVENTS))
    with pytest.raises(InvalidSchemaPackageError, match="fields"):
        world.do(DraftSchemaPackage, content=_text(data))
    assert int(world.scalar(EVENTS)) == before


def test_a_kind_code_another_package_carries_is_refused_at_publish_naming_it(
    world: RegistryWorld,
) -> None:
    _publish(world, SHIPPED.read_text(encoding="utf-8"))
    data = _data(ACME)
    data["permits.kinds"][0]["code"] = "hot_work"  # the shipped pack's kind
    package_id = _approved(world, _text(data))
    events, templates = int(world.scalar(EVENTS)), int(world.scalar(TEMPLATES))
    with pytest.raises(PermitRuleError) as caught:
        world.do(PublishSchemaPackage, ADMIN, package_id=package_id)
    assert str(caught.value) == MSG_CODE_TAKEN.format(code="hot_work")
    assert int(world.scalar(EVENTS)) == events and int(world.scalar(TEMPLATES)) == templates
    assert world.package(package_id).state == "Approved"


def test_a_later_version_of_the_same_package_may_carry_its_own_kinds_again(
    world: RegistryWorld,
) -> None:
    _publish(world, SHIPPED.read_text(encoding="utf-8"))
    data = _data(SHIPPED)
    data["version"] = "1.1.0"
    for form in data["forms"]:
        form["version"] = 2  # a package form moves to a new version, so its template is superseded
    later = _publish(world, _text(data))
    assert world.package(later).state == "Published"
    old = [r["status"] for r in _templates(world) if r["package_version"] == "1.0.0"]
    assert old and set(old) == {"Retired"}  # superseded by the templates of 1.1.0


def _request(world: RegistryWorld, kind: str) -> str:
    cmd = RequestPermit(
        actor="user:rob",
        source="test",
        scope=SCOPE,
        permit_kind=kind,
        area="A1",
        location_text="Pump room",
        work_description="Weld repair",
        holder="Rob",
        needed_from="2026-12-01",
        needed_until="2026-12-03",
    )
    with open_uow(world.db) as uow:
        return str(handle_request_permit(uow, cmd).stream_id)


def _pinned(world: RegistryWorld, permit: str) -> tuple[str, str, str]:
    row = world.rows(
        "SELECT permit_kind, kind_package, kind_version FROM cur_permits_permit WHERE id = :i",
        i=permit,
    )[0]
    return row["permit_kind"], row["kind_package"], row["kind_version"]


def test_a_published_pack_is_in_force_only_where_it_is_pinned(world: RegistryWorld) -> None:
    _publish(world, SHIPPED.read_text(encoding="utf-8"))
    assert adopted_kinds(SCOPE) == []  # a ledger package is in force for a project only when pinned
    with pytest.raises(PermitRuleError) as caught:
        _request(world, "hot_work")
    assert str(caught.value) == MSG_UNKNOWN_KIND
    world.do(AdoptSchemaPackage, ADMIN, project="P123", package=PACKAGE, version="1.0.0")
    assert [k.code for k in adopted_kinds(SCOPE)][:2] == ["confined_space", "excavation"]
    assert _pinned(world, _request(world, "hot_work")) == ("hot_work", PACKAGE, "1.0.0")


def test_a_second_version_with_a_changed_flag_does_not_move_a_permits_pinned_rule(
    world: RegistryWorld,
) -> None:
    _publish(world, SHIPPED.read_text(encoding="utf-8"))
    world.do(AdoptSchemaPackage, ADMIN, project="P123", package=PACKAGE, version="1.0.0")
    old = _request(world, "hot_work")
    data = _data(SHIPPED)
    data["version"] = "1.1.0"
    data["permits.kinds"][0]["gas_test"] = "none"  # hot_work no longer needs a gas test
    for form in data["forms"]:
        form["version"] = 2
    _publish(world, _text(data))
    with open_uow(world.db, readonly=True) as uow:  # a changed flag is not adopted unseen
        report, _before, _after = analysis.project_impact(uow.conn(), "P123", PACKAGE, "1.1.0")
    world.do(
        AdoptSchemaPackage,
        ADMIN,
        project="P123",
        package=PACKAGE,
        version="1.1.0",
        impact_sha256=report.digest,
    )
    new = _request(world, "hot_work")
    assert _pinned(world, old) == ("hot_work", PACKAGE, "1.0.0")
    assert _pinned(world, new) == ("hot_work", PACKAGE, "1.1.0")
    assert kind_rule(PACKAGE, "1.0.0", "hot_work").needs_gas_test is True
    assert kind_rule(PACKAGE, "1.1.0", "hot_work").needs_gas_test is False
    row = world.rows("SELECT kind_version FROM cur_permits_permit WHERE id = :i", i=old)[0]
    assert row["kind_version"] == "1.0.0"


# --- no lookup and no file on a stage whose command checks neither (S11, finding F6) ---


def _with_question(data: dict[str, Any], code: str, fid: str, kind: str) -> None:
    extra: dict[str, Any] = dict.fromkeys(
        ("unit", "min", "max", "choices", "fails_when", "section", "help", "visible_when")
    )
    extra |= {"id": fid, "text": "Extra", "kind": kind, "required": False}
    if kind == "record":
        extra["lookup"] = {"record_type": "awp.IWP"}
    _form(data, code)["fields"].append(extra)


def _staged(data: dict[str, Any]) -> None:
    """Give the acme kind the shipped pack's sign-on and hand-back forms, as its own."""
    shipped = _data(SHIPPED)
    for stage, code in (("sign_on", "ptw-roof-on"), ("hand_back", "ptw-roof-back")):
        source = "ptw-sign-on" if stage == "sign_on" else "ptw-hand-back"
        data["forms"].append({**_form(shipped, source), "form_code": code})
        data["permits.kinds"][0]["forms"][stage] = code


@pytest.mark.parametrize("kind", ["signature", "photo", "record"])
@pytest.mark.parametrize(
    ("stage", "code"),
    [
        ("request", "ptw-roof-access-request"),
        ("sign_on", "ptw-roof-on"),
        ("hand_back", "ptw-roof-back"),
    ],
)
def test_a_stage_form_holds_no_lookup_and_no_file(
    world: RegistryWorld, stage: str, code: str, kind: str
) -> None:
    data = _data(ACME)
    _staged(data)
    _with_question(data, code, "extra", kind)
    text, before, after = _refused(world, _text(data))
    assert f"K007 permits.kinds.roof_access.forms.{stage}" in text, text
    assert f"extra: the {stage} form cannot hold a {kind} question" in text, text
    assert before == after and int(world.scalar(TEMPLATES)) == 0


@pytest.mark.parametrize("code", ["ptw-roof-on", "ptw-roof-back"])
def test_for_record_is_allowed_on_the_request_form_only(world: RegistryWorld, code: str) -> None:
    data = _data(ACME)
    _staged(data)
    assert lint_errors(parse_content(_text(data))) == []  # the request's own for_record is there
    _with_question(data, code, "for_record", "record")
    assert [i.rule for i in lint_errors(parse_content(_text(data)))] == ["K007"]
