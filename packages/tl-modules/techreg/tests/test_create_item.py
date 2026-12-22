"""CreateItem (P2-REGISTER S1): the parent, the key texts, the scope item, the values."""

from __future__ import annotations

import json
from typing import Any

import pytest
from pydantic import ValidationError
from sqlalchemy import text
from tl_core import confidentiality as cf
from tl_core.auth.errors import ForbiddenError
from tl_core.services.errors import (
    DuplicateKeyError,
    KeyRequiredError,
    NumberingValueError,
    PsetValidationError,
    RecordNotFoundError,
    ReservedKeyError,
    UnsupportedRecordTypeError,
)
from tl_mod_techreg import errors as e
from tl_mod_techreg.commands import CreateItem
from tl_mod_techreg.names import ITEM_TABLE
from tl_mod_techreg.rules import ItemTypeRule, NumberingRule
from tl_mod_techreg.testing import PACK, ItemWorld, use_rules
from tl_testkit.quality.punch_world import SCOPE


def _line(world: ItemWorld, key: str = "6-P-200") -> str:
    return world.item(key, "piping.line")


def _iso(world: ItemWorld, line: str, key: str = "200-1045-01") -> str:
    return world.item(key, "piping.iso", line)


def test_a_line_is_created_with_its_key_and_columns(world: ItemWorld) -> None:
    made = world.create("uma", item_type="piping.line", pack=PACK, key="6-P-200", revision="C")
    row = world.item_row(made.stream_id)
    assert made.key == "6-P-200"
    assert row["item_key"] == "6-P-200" and row["item_type"] == "piping.line"
    assert row["pack"] == PACK and row["revision"] == "C" and row["origin"] == "created"
    assert row["parent_id"] is None and row["class"] is None
    assert (row["credit_qty"], row["credit_unit"]) == ("1", "count")
    assert row["key_status"] == "ok" and row["reconfig_due"] in (0, False)
    assert world.state(made.stream_id) == "Active"
    assert (
        world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=made.stream_id) == "6-P-200"
    )
    assert world.scalar("SELECT type FROM cur_core_record WHERE id = :i", i=made.stream_id) == (
        "techreg.Item"
    )


def test_the_events_share_one_correlation_and_name_the_item(world: ItemWorld) -> None:
    made = world.create("uma", item_type="piping.line", pack=PACK, key="6-P-200")
    rows = world.rows(
        "SELECT event_type, correlation_id, payload FROM events WHERE stream_id = :i "
        "ORDER BY stream_version",
        i=made.stream_id,
    )
    assert [r["event_type"] for r in rows] == ["Record.Created", "Item.Created"]
    assert len({r["correlation_id"] for r in rows}) == 1
    payload = rows[1]["payload"]
    payload = json.loads(payload) if isinstance(payload, str) else payload
    assert payload["record_id"] == made.stream_id and payload["feed_policy"] == "none"
    assert payload["origin"] == "created" and payload["class"] is None


def test_the_command_takes_no_class_no_actor_stamp_and_no_unknown_field() -> None:
    base: dict[str, Any] = {
        "actor": "user:uma",
        "source": "t",
        "scope": SCOPE,
        "item_type": "a.b",
        "pack": "p@1",
    }
    CreateItem.model_validate(base)
    for extra in ("class_", "class", "created_by", "origin", "key_status"):
        with pytest.raises(ValidationError):
            CreateItem.model_validate({**base, extra: "restricted"})


# --- the word -----------------------------------------------------------------------------------


def test_a_reader_without_the_create_word_is_refused_and_a_user_is_not(world: ItemWorld) -> None:
    with pytest.raises(ForbiddenError):
        world.create("vera", item_type="piping.line", pack=PACK, key="6-P-200")
    assert world.count(ITEM_TABLE) == 0
    world.create("uma", item_type="piping.line", pack=PACK, key="6-P-200")
    assert world.count(ITEM_TABLE) == 1


# --- the parent ---------------------------------------------------------------------------------


def test_the_parent_type_is_checked_against_the_rule(world: ItemWorld) -> None:
    line = _line(world)
    iso = _iso(world, line)
    with pytest.raises(UnsupportedRecordTypeError) as caught:  # an iso needs a line, not an iso
        world.item("X-2", "piping.iso", iso)
    assert str(caught.value) == e.MSG_PARENT_TYPE == "parent type not allowed"
    with pytest.raises(UnsupportedRecordTypeError):  # a line takes no parent
        world.item("6-P-201", "piping.line", line)
    with pytest.raises(RecordNotFoundError) as needed:  # an iso needs one
        world.item("200-1045-09", "piping.iso")
    assert str(needed.value) == e.MSG_PARENT_NEEDED
    assert world.count(ITEM_TABLE) == 2  # the line and the iso only


def test_an_unknown_item_type_has_its_own_text(world: ItemWorld) -> None:
    with pytest.raises(RecordNotFoundError) as caught:
        world.item("K-1", "piping.nothing")
    assert str(caught.value) == e.MSG_ITEM_TYPE == "item type not found"


def test_a_hidden_a_missing_and_an_inactive_parent_answer_alike(world: ItemWorld) -> None:
    line = _line(world)
    hidden = _iso(world, line)
    world.set_class(hidden, "restricted")
    gone = _iso(world, line, "200-1045-02")
    world.run_sql("UPDATE cur_core_record SET voided = :v WHERE id = :i", v=True, i=gone)
    inactive = _iso(world, line, "200-1045-03")
    world.run_sql("UPDATE cur_core_record SET status = 'Superseded' WHERE id = :i", i=inactive)
    texts = set()
    for parent in (hidden, gone, inactive, "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"):
        with pytest.raises(RecordNotFoundError) as caught:
            world.create("uma", item_type="piping.weld", pack=PACK, parent_id=parent)
        texts.add(str(caught.value))
    assert texts == {"parent not found"} == {e.MSG_PARENT}
    assert world.count(ITEM_TABLE) == 4


def test_a_cleared_reader_may_use_a_restricted_parent(world: ItemWorld) -> None:
    line = _line(world)
    iso = _iso(world, line)
    world.set_class(iso, "restricted")
    made = world.create("dora", item_type="piping.weld", pack=PACK, parent_id=iso)
    assert world.item_row(made.stream_id)["class"] == "restricted"
    with pytest.raises(RecordNotFoundError):  # an ordinary user cannot read the parent at all
        world.create("uma", item_type="piping.weld", pack=PACK, parent_id=iso)


# --- the key: one text --------------------------------------------------------------------------


def test_every_unavailable_key_answers_with_the_same_text(world: ItemWorld) -> None:
    line = _line(world)
    held = _iso(world, line, "HELD")
    voided = _iso(world, line, "VOIDED")
    world.run_sql("UPDATE cur_core_record SET voided = :v WHERE id = :i", v=True, i=voided)
    superseded = _iso(world, line, "SUPERSEDED")
    world.run_sql("UPDATE cur_core_record SET status = 'Superseded' WHERE id = :i", i=superseded)
    world.record("awp.IWP", "OTHER-TYPE")
    secret = _iso(world, line, "SECRET")
    world.set_class(secret, "restricted")
    texts = []
    for key in ("HELD", "VOIDED", "SUPERSEDED", "OTHER-TYPE", "SECRET"):
        for who in ("uma", "dora"):  # the reader of a restricted item is told the same
            with pytest.raises(DuplicateKeyError) as caught:
                world.item(key, "piping.iso", line, who=who)
            texts.append(str(caught.value))
    assert set(texts) == {"key not available"} == {e.MSG_KEY}
    assert held and world.count(ITEM_TABLE) == 5  # the line and four isos; nothing was made


def test_a_key_is_needed_unless_the_type_numbers_its_own(world: ItemWorld) -> None:
    line = _line(world)
    with pytest.raises(KeyRequiredError):
        world.create("uma", item_type="piping.iso", pack=PACK, parent_id=line)
    iso = _iso(world, line)
    with pytest.raises(NumberingValueError) as caught:  # a weld is allocated in the field
        world.create("uma", item_type="piping.weld", pack=PACK, parent_id=iso, key="W-1")
    assert str(caught.value) == e.MSG_KEY_ALLOCATED


def test_a_composed_key_must_match_its_parent_and_local_number(world: ItemWorld) -> None:
    rule = ItemTypeRule("piping.spool", ("piping.iso",), NumberingRule("composed"))
    line = _line(world)
    iso = _iso(world, line)
    with use_rules([*world_rules(), rule]):
        made = world.create(
            "uma", item_type="piping.spool", pack=PACK, parent_id=iso,
            key="200-1045-01-S1", local_no="S1",
        )  # fmt: skip
        assert world.item_row(made.stream_id)["local_no"] == "S1"
        with pytest.raises(NumberingValueError) as caught:
            world.create(
                "uma", item_type="piping.spool", pack=PACK, parent_id=iso,
                key="other-S2", local_no="S2",
            )  # fmt: skip
        assert str(caught.value) == e.MSG_KEY_COMPOSED
        with pytest.raises(RecordNotFoundError):  # composed needs a parent
            world.create("uma", item_type="piping.spool", pack=PACK, key="S3")


def world_rules() -> list[ItemTypeRule]:
    from tl_mod_techreg.testing import RULES

    return list(RULES)


def test_a_key_may_not_hold_the_reserved_character(world: ItemWorld) -> None:
    with pytest.raises(ReservedKeyError):
        world.item("A@B", "piping.line")


# --- the scope item -----------------------------------------------------------------------------


def test_the_scope_item_is_linked_by_the_register(world: ItemWorld) -> None:
    budget = world.record("awp.ScopeItem", "P123-SCI-000001")
    line = _line(world)
    iso = _iso(world, line)
    made = world.create(
        "uma", item_type="piping.weld", pack=PACK, parent_id=iso, scope_item="P123-SCI-000001"
    )
    links = world.links_from(made.stream_id)
    assert [(r["relation"], r["to_id"], r["source"]) for r in links] == [
        ("belongs_to", budget, "rule")
    ]
    payload = world.created_payload(made.stream_id)
    assert payload["scope_item_id"] == budget


def test_a_missing_hidden_or_other_type_scope_item_answers_alike(
    world: ItemWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    secret_scope = world.record("awp.ScopeItem", "P123-SCI-000002")
    world.record("awp.IWP", "P123-IWP-PIP-0001")
    voided = world.record("awp.ScopeItem", "P123-SCI-000003")
    world.run_sql("UPDATE cur_core_record SET voided = :v WHERE id = :i", v=True, i=voided)
    line = _line(world)
    real = cf.is_hidden
    monkeypatch.setattr(
        cf,
        "is_hidden",
        lambda conn, rid, viewer=None: rid == secret_scope or real(conn, rid, viewer),
    )
    texts = set()
    for key in ("NOPE", "P123-SCI-000002", "P123-IWP-PIP-0001", "P123-SCI-000003", line):
        with pytest.raises(RecordNotFoundError) as caught:
            world.item("I-1", "piping.iso", line, scope_item=key)
        texts.add(str(caught.value))
    assert texts == {"scope item not found"} == {e.MSG_SCOPE_ITEM}
    assert world.count(ITEM_TABLE) == 1  # the failed creates left nothing behind


# --- values and credit --------------------------------------------------------------------------


def test_values_are_written_and_the_credit_is_read_from_them(world: ItemWorld) -> None:
    line = _line(world)
    iso = _iso(world, line)
    made = world.create(
        "uma", item_type="piping.weld", pack=PACK, parent_id=iso, values={"weld": {"size_in": 6}}
    )
    row = world.item_row(made.stream_id)
    assert (row["credit_qty"], row["credit_unit"]) == ("6", "inch-dia")
    stored = world.scalar("SELECT psets_json FROM cur_core_record WHERE id = :i", i=made.stream_id)
    assert json.loads(stored) == {"weld": {"size_in": 6}}
    assert world.created_payload(made.stream_id)["values"] == {"weld": {"size_in": 6}}


def test_a_required_property_set_is_a_guard_of_create(world: ItemWorld) -> None:
    rule = ItemTypeRule(
        "piping.weld", ("piping.iso",), NumberingRule("composed", field="allocated"),
        required_psets=("weld",),
    )  # fmt: skip
    line = _line(world)
    iso = _iso(world, line)
    with use_rules([*world_rules()[:2], rule]):
        with pytest.raises(PsetValidationError) as caught:
            world.create("uma", item_type="piping.weld", pack=PACK, parent_id=iso)
        assert str(caught.value) == e.MSG_PSETS
        made = world.create(
            "uma", item_type="piping.weld", pack=PACK, parent_id=iso,
            values={"weld": {"size_in": 4, "welder": "J1"}},
        )  # fmt: skip
        assert made.key == "200-1045-01-FW01"


def test_a_credit_that_does_not_fit_the_type_is_refused(world: ItemWorld) -> None:
    line = _line(world)
    with pytest.raises(PsetValidationError) as caught:
        world.create("uma", item_type="piping.iso", pack=PACK, key="X", parent_id=line,
                     credit_unit="m")  # fmt: skip
    assert str(caught.value) == e.MSG_CREDIT


def test_a_company_scope_is_refused(world: ItemWorld) -> None:
    from tl_adapters.db import open_uow
    from tl_core.services.errors import InvalidScopeError
    from tl_mod_techreg.handlers.create import handle_create_item

    cmd = CreateItem(actor="user:uma", source="t", scope="company", item_type="piping.line",
                     pack=PACK, key="L")  # fmt: skip
    with open_uow(world.db) as uow, pytest.raises(InvalidScopeError):
        handle_create_item(uow, cmd)


def test_a_failed_create_leaves_no_row_and_no_event(world: ItemWorld) -> None:
    line = _line(world)
    before = world.count("events")
    with pytest.raises(RecordNotFoundError):
        world.item("I-1", "piping.iso", line, scope_item="NOPE")
    assert world.count("events") == before
    assert world.scalar("SELECT count(*) FROM cur_core_record WHERE key = :k", k="I-1") == 0
    _ = text
