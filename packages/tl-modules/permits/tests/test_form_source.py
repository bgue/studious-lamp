"""The form source of a permit: the issue form of its pinned kind, the ticks as ids."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.forms import rules
from tl_core.forms.registry import load_form_sources
from tl_core.forms.types import FormBinding, FormSource
from tl_core.schema_provider import use_provider
from tl_mod_permits import form_source
from tl_mod_permits.form_source import PermitFormSource, questions_of, source
from tl_schema.registry import parse_package
from tl_testkit.permits.permit_world import (
    ACME,
    ALL_TICKS,
    FixedRegistry,
    World,
    kinds_provider,
    pack_text,
)

PACKAGE, VERSION = "co.throughline.permits", "1.0.0"
SHIPPED_TEXT = pack_text()
NOW = datetime(2026, 12, 1, 7, tzinfo=UTC)
CLEARED = cf.Viewer(actor="user:dora", level=1, account="user:dora")


def binding_for(world: World, record: str, viewer: cf.Viewer = cf.LOWEST) -> FormBinding | None:
    with open_uow(world.db, readonly=True) as uow:
        return PermitFormSource().binding(uow.conn(), record, viewer, NOW)


def test_the_entry_point_names_a_form_source_for_permits() -> None:
    assert isinstance(source(), FormSource)
    assert "permits.Permit" in load_form_sources()


@pytest.mark.parametrize("permit_kind", sorted(set(ALL_TICKS) - {"roof_access"}))
def test_an_approved_permit_offers_the_issue_form_of_its_kind(
    world: World, permit_kind: str
) -> None:
    permit = world.approved(permit_kind)
    got = binding_for(world, permit)
    assert got is not None and got.available
    assert got.command == "IssuePermit" and got.answers_arg == "precautions"
    assert got.fixed_args == {"permit": permit}
    ref = got.template
    assert ref is not None and ref.source_type == "permits.Kind"
    fields = questions_of(PACKAGE, VERSION, permit_kind)
    assert [f["id"] for f in fields] == ALL_TICKS[permit_kind]
    # the template pins the issue form of the package: its code, version, format and field hash
    assert (ref.source_id, ref.version, ref.fmt) == (permit_kind, 1, 3)
    assert ref.content_hash == rules.content_hash(fields, fmt=3)
    assert rules.validate_questions(fields, fmt=3) == []
    assert all(f["fails_when"] == "no" and f["required"] is True for f in fields)


def test_the_binding_pins_the_issue_form_of_the_permits_own_package(world: World) -> None:
    """A project that later pins a package version with other precautions does not move the
    permit's form: the hash is the one of the version the permit was requested against."""
    permit = world.approved("general")
    before = binding_for(world, permit)
    assert before is not None and before.template is not None
    text = SHIPPED_TEXT.replace("Job hazard assessment attached", "Hazard assessment signed")
    other = parse_package(text.replace("version: 1.0.0", "version: 1.1.0", 1), source="v2")
    state = FixedRegistry([other], {"project:P123": {PACKAGE: "1.1.0"}})
    provider = kinds_provider()
    provider.attach_registry(state)
    with use_provider(provider):
        later = binding_for(world, permit)
        assert [f["text"] for f in questions_of(PACKAGE, "1.1.0", "general")] == [
            "Hazard assessment signed"
        ]
    assert later is not None and later.template == before.template


def test_a_permit_whose_package_is_gone_offers_no_form(world: World) -> None:
    permit = world.approved("general")
    with use_provider(kinds_provider()):  # the shipped pack is registered ...
        assert binding_for(world, permit) is not None
    with use_provider(kinds_provider(ACME)):  # ... and here it is not
        got = binding_for(world, permit)
        assert got is not None and got.available is False and got.template is None


def test_the_old_source_type_is_gone() -> None:
    assert form_source.SOURCE_TYPE == "permits.Kind"
    assert "PermitType" not in open(form_source.__file__, encoding="utf-8").read()


def test_a_permit_that_is_not_approved_takes_no_form(world: World) -> None:
    requested = world.request()
    active = world.active()
    for permit in (requested, active):
        got = binding_for(world, permit)
        assert got is not None and got.available is False and got.reason == "not_approved"
        assert got.command == "IssuePermit" and got.template is None


def test_a_hidden_permit_missing_id_and_other_type_answer_none(world: World) -> None:
    secret = world.hidden_record()
    permit = world.request(who="dora", for_record_id=secret)
    world.person("eve", ("user", "document_controller"), grant="superuser")
    world.call("eve", "ApprovePermit", permit=permit)
    assert binding_for(world, permit) is None
    assert binding_for(world, permit, CLEARED) is not None
    assert binding_for(world, "01J000000000000000000000") is None
    assert binding_for(world, secret, CLEARED) is None


def test_the_ids_answered_yes_are_the_ticks_and_the_rules_are_the_generic_ones(
    world: World,
) -> None:
    permit = world.approved("hot_work")
    got = binding_for(world, permit)
    assert got is not None
    mine = PermitFormSource()
    given = [
        {"q": "fire_watch", "value": "yes", "note": None},
        {"q": "extinguisher", "value": "no", "note": None},
        {"q": "combustibles_cleared", "value": "yes", "note": None},
        {"q": "spark_containment", "value": "na", "note": None},
    ]
    args = mine.arguments(got, given)
    assert args["precautions"] == ["fire_watch", "combustibles_cleared"]
    assert args["permit"] == permit and args["expected_version"] == got.expected_version
    fields = questions_of(PACKAGE, VERSION, "hot_work")
    assert mine.problems(fields, given) == []
    assert mine.problems(fields, given[:2]) == [
        "combustibles_cleared: answer required",
        "spark_containment: answer required",
    ]
    assert len(fields) == 4
