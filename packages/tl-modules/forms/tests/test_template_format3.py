"""Format 3 templates: numbering code, channels, publish checks (P2-SITEFORMS S1)."""

from __future__ import annotations

import ast
import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError
from tl_mod_forms.commands import DraftFormTemplate, EditFormTemplate
from tl_mod_forms.errors import (
    MSG_FORMAT_3_KEYS,
    MSG_NUMBERING_CODE_FIXED,
    MSG_NUMBERING_CODE_TAKEN,
    FormRuleError,
    FormTemplateError,
)
from tl_testkit.forms.forms_world import World, field, two_fields


def draft(world: World, **more: Any) -> Any:
    more.setdefault("fields", two_fields())
    return world.call("ada", "DraftFormTemplate", title="Daily prestart", **more)


def refused(world: World, error: type[BaseException], name: str, **fields: Any) -> str:
    with pytest.raises(error) as caught:
        world.call("ada", name, **fields)
    return str(caught.value)


def test_draft_format_3_with_channels_and_a_numbering_code(world: World) -> None:
    fields = [
        field("started", "time"),
        field("where", "record", lookup={"record_type": "scaffold.Scaffold"}),
    ]
    made = draft(world, fields=fields, numbering_code="PSC", channels=["web", "message"])
    row = world.template_row(made.stream_id)
    assert row["format_version"] == 3 and row["numbering_code"] == "PSC"
    assert json.loads(row["channels_json"]) == ["web", "message"]
    assert row["package_id"] is None and row["package_version"] is None
    created = world.events(made.stream_id, "Template.Created")[0]["payload"]
    assert created["numbering_code"] == "PSC" and created["channels"] == ["web", "message"]


def test_channels_default_to_web(world: World) -> None:
    made = draft(world)
    row = world.template_row(made.stream_id)
    assert json.loads(row["channels_json"]) == ["web"] and row["numbering_code"] is None


@pytest.mark.parametrize(
    "bad",
    [
        {"channels": []},
        {"channels": ["web", "web"]},
        {"channels": ["sms"]},
        {"channels": ["web", "message", "web"]},
        {"numbering_code": "P"},
        {"numbering_code": "ABCDE"},
        {"numbering_code": "ab"},
    ],
)
def test_bad_channels_and_codes_are_refused_by_the_command(bad: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        DraftFormTemplate(actor="user:a", source="t", scope="company", title="x", fields=[], **bad)


def test_edit_cannot_clear_channels() -> None:
    with pytest.raises(ValidationError):
        EditFormTemplate(
            actor="user:a", source="t", scope="company", template_id="x", channels=None
        )
    ok = EditFormTemplate(
        actor="user:a", source="t", scope="company", template_id="x", numbering_code=None
    )
    assert ok.numbering_code is None


def test_format_1_and_2_drafts_still_work(world: World) -> None:
    one = world.call(
        "ada",
        "DraftFormTemplate",
        title="One",
        format_version=1,
        fields=[
            {
                "id": "q1",
                "text": "Guard fitted?",
                "kind": "yes_no_na",
                "required": True,
                "unit": None,
                "min": None,
                "max": None,
                "choices": None,
                "fails_when": None,
            }
        ],
    )
    two = draft(world, format_version=2)
    assert world.template_row(one.stream_id)["format_version"] == 1
    assert world.template_row(two.stream_id)["format_version"] == 2
    assert json.loads(world.template_row(two.stream_id)["channels_json"]) == ["web"]


def test_a_format_2_template_takes_no_numbering_code(world: World) -> None:
    before = world.count()
    text = refused(world, FormTemplateError, "DraftFormTemplate", title="x", format_version=2,
                   fields=two_fields(), numbering_code="PSC")  # fmt: skip
    assert MSG_FORMAT_3_KEYS in text and world.count() == before


def test_a_wrong_lookup_is_refused_with_the_field_id(world: World) -> None:
    before = world.count()
    text = refused(
        world,
        FormTemplateError,
        "DraftFormTemplate",
        title="x",
        fields=[field("where", "record", lookup={"record_type": "documents.Document"})],
    )
    assert "where: lookup record_type is not one of" in text and world.count() == before


def test_publish_refuses_a_code_that_clashes_with_a_record_type(world: World) -> None:
    made = draft(world, numbering_code="PTW")
    before = world.count()
    text = refused(world, FormTemplateError, "PublishFormTemplate", template_id=made.stream_id)
    assert "numbering code PTW: is the key code of another record type" in text
    assert world.count() == before and world.state(made.stream_id) == "Draft"
    assert world.template_row(made.stream_id)["content_hash"] is None


def test_publish_refuses_a_message_template_that_cannot_be_answered(world: World) -> None:
    fields = [
        field("action", "choice", choices=["Stop work", "Carry on"]),
        field("photo", "photo"),
    ]
    made = draft(world, fields=fields, channels=["web", "message"], numbering_code="PTW")
    before = world.count()
    text = refused(world, FormTemplateError, "PublishFormTemplate", template_id=made.stream_id)
    assert "action: a choice begins with a word" in text
    assert "photo: a required photo cannot be answered by message" in text
    assert "numbering code PTW" in text  # every problem is listed
    assert world.count() == before and world.state(made.stream_id) == "Draft"


def test_the_same_template_publishes_for_the_web(world: World) -> None:
    fields = [field("action", "choice", choices=["Stop work", "Carry on"])]
    made = draft(world, fields=fields, channels=["web"], numbering_code="PSC")
    world.call("ada", "PublishFormTemplate", template_id=made.stream_id)
    assert world.state(made.stream_id) == "Published"


def test_a_restricted_template_cannot_list_message(world: World) -> None:
    made = draft(world, channels=["web", "message"], answer_class="restricted")
    text = refused(world, FormTemplateError, "PublishFormTemplate", template_id=made.stream_id)
    assert "form: a message form has no answer class, not restricted" in text


def test_a_clean_message_template_publishes(world: World) -> None:
    made = draft(world, channels=["web", "message"], numbering_code="PSC")
    world.call("ada", "PublishFormTemplate", template_id=made.stream_id)
    row = world.template_row(made.stream_id)
    assert world.state(made.stream_id) == "Published" and row["content_hash"]


def test_a_revision_keeps_the_code_and_cannot_change_it(world: World) -> None:
    made = draft(world, numbering_code="PSC", form_code="prestart")
    world.call("ada", "PublishFormTemplate", template_id=made.stream_id)
    rev = world.call("ada", "ReviseFormTemplate", template_id=made.stream_id)
    row = world.template_row(rev.stream_id)
    assert row["numbering_code"] == "PSC" and row["form_code"] == "prestart"
    before = world.count()
    for change in ("PSD", None):
        text = refused(
            world, FormRuleError, "EditFormTemplate", template_id=rev.stream_id,
            numbering_code=change,
        )  # fmt: skip
        assert text == MSG_NUMBERING_CODE_FIXED
    assert world.count() == before
    assert world.template_row(rev.stream_id)["numbering_code"] == "PSC"


def test_a_second_lineage_cannot_take_a_held_code(world: World) -> None:
    draft(world, numbering_code="PSC", form_code="prestart")
    before = world.count()
    text = refused(world, FormRuleError, "DraftFormTemplate", title="Other",
                   fields=two_fields(), numbering_code="PSC")  # fmt: skip
    assert text == MSG_NUMBERING_CODE_TAKEN
    other = draft(world, form_code="other")
    text = refused(world, FormRuleError, "EditFormTemplate", template_id=other.stream_id,
                   numbering_code="PSC")  # fmt: skip
    assert text == MSG_NUMBERING_CODE_TAKEN
    assert world.count() == before + 3  # only the second draft was written (record and two events)


def test_a_draft_can_take_a_code_before_it_has_versions(world: World) -> None:
    made = draft(world)
    world.call("ada", "EditFormTemplate", template_id=made.stream_id, numbering_code="ABC",
               channels=["web", "message"])  # fmt: skip
    row = world.template_row(made.stream_id)
    assert row["numbering_code"] == "ABC" and json.loads(row["channels_json"]) == ["web", "message"]
    world.call("ada", "EditFormTemplate", template_id=made.stream_id, numbering_code="ABD")
    assert world.template_row(made.stream_id)["numbering_code"] == "ABD"


DEMOS = Path(__file__).resolve().parents[4] / "dev" / "demos"


@pytest.mark.parametrize(
    ("module", "clause"),
    [("p2_siteforms_c01_define", "define"), ("p2_siteforms_c09_webonly", "webonly")],
)
def test_the_driver_modules_hold_their_clause_and_import_only_the_world(
    module: str, clause: str
) -> None:
    """Text test only (the world module of the demo is T0's; nothing is run here)."""
    tree = ast.parse((DEMOS / f"{module}.py").read_text(encoding="utf-8"))
    imported = {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module is not None
    } | {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    base = {"__future__", "collections.abc", "typing", "p2_siteforms_world"}
    # S9: the signature leg of clause 9 wires a store for the upload route (the demo app has none)
    extra = {"json", "pathlib", "tempfile", "tl_adapters.objectstore.fs", "tl_core.files.service"}
    # S6: the fill-by-message leg wires the fill handlers and the forms catalog into the receive env
    extra |= {
        "dataclasses",
        "datetime",
        "p2_field_world",
        "tl_core.channels.formfill",
        "tl_mod_forms",
    }
    assert imported <= base | (extra if module == "p2_siteforms_c09_webonly" else set())
    assigned = [
        node
        for node in tree.body
        if isinstance(node, ast.AnnAssign) and getattr(node.target, "id", "") == "CLAUSES"
    ]
    assert len(assigned) == 1 and isinstance(assigned[0].value, ast.Dict)
    assert [getattr(k, "value", None) for k in assigned[0].value.keys] == [clause]
    legs = [
        n.name for n in tree.body if isinstance(n, ast.FunctionDef) and n.name.startswith("leg_")
    ]
    assert "leg_publish" in legs
