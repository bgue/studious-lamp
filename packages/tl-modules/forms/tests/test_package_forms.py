"""Package templates are read-only (P2-SITEFORMS S1, ADR-0080 decision 4)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from tl_adapters.db import open_uow
from tl_core.services.commands import Command
from tl_mod_forms.errors import MSG_PACKAGE_FORM, FormRuleError, FormStateError
from tl_mod_forms.handlers.template import load_package_forms
from tl_schema.registry import parse_package
from tl_testkit.forms.forms_world import World

PACKAGE = (
    Path(__file__).resolve().parents[4]
    / "schema/fixtures/packages/co.throughline.site-forms@1.0.0.yaml"
)


@pytest.fixture
def loaded(world: World) -> dict[str, str]:
    """The four package templates, written by the loader; their ids by form code."""
    doc = parse_package(PACKAGE.read_text(encoding="utf-8"), source="fixture")
    with open_uow(world.db) as uow:
        load_package_forms(uow, Command(actor="user:ada", source="test", scope="company"), doc)
    rows = world.rows("SELECT id, form_code FROM cur_forms_template")
    return {str(r["form_code"]): str(r["id"]) for r in rows}


def test_the_fixture_package_writes_four_published_templates(
    world: World, loaded: dict[str, str]
) -> None:
    assert sorted(loaded) == [
        "concrete-pour-record",
        "job-hazard-assessment",
        "pre-use-check",
        "toolbox-talk",
    ]
    for template_id in loaded.values():
        row = world.template_row(template_id)
        assert world.state(template_id) == "Published"
        assert (
            row["package_id"] == "co.throughline.site-forms" and row["package_version"] == "1.0.0"
        )
        assert row["content_hash"] and json.loads(row["channels_json"])
    assert world.template_row(loaded["toolbox-talk"])["numbering_code"] == "TBT"


@pytest.mark.parametrize(
    "command", ["EditFormTemplate", "ReviseFormTemplate", "RetireFormTemplate"]
)
def test_a_package_template_is_refused_with_one_fixed_text(
    world: World, loaded: dict[str, str], command: str
) -> None:
    extra = {"title": "Changed"} if command == "EditFormTemplate" else {}
    before = world.count()
    for code in ("pre-use-check", "concrete-pour-record"):
        with pytest.raises(FormRuleError) as caught:
            world.call("ada", command, template_id=loaded[code], **extra)
        assert str(caught.value) == MSG_PACKAGE_FORM
        assert world.state(loaded[code]) == "Published"
    assert world.count() == before


def test_publishing_a_package_template_is_refused_by_state(
    world: World, loaded: dict[str, str]
) -> None:
    before = world.count()
    with pytest.raises(FormStateError):
        world.call("ada", "PublishFormTemplate", template_id=loaded["toolbox-talk"])
    assert world.count() == before


def test_the_refusal_text_is_the_designed_one() -> None:
    assert MSG_PACKAGE_FORM == "package form: copy it to a new form code to change it"


def test_a_company_copy_with_a_new_code_is_a_new_lineage(
    world: World, loaded: dict[str, str]
) -> None:
    row = world.template_row(loaded["toolbox-talk"])
    copy = world.call(
        "ada",
        "DraftFormTemplate",
        title="Our toolbox talk",
        fields=json.loads(row["form_fields_json"]),
        form_code="our-toolbox-talk",
        numbering_code="OTT",
    )
    assert world.template_row(copy.stream_id)["package_id"] is None
    world.call("ada", "PublishFormTemplate", template_id=copy.stream_id)
    # the package's own form code stays unique per company: the copy cannot reuse it
    with pytest.raises(FormRuleError):
        world.call(
            "ada",
            "DraftFormTemplate",
            title="Again",
            fields=json.loads(row["form_fields_json"]),
            form_code="toolbox-talk",
        )
