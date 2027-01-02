"""ReviseRegisterItem, SupersedeItem, VoidItem and the state guard (P2-REGISTER S6a)."""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest import mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection
from tl_adapters.backend import open_backend
from tl_adapters.db import is_postgres, open_uow, rebuild_projections
from tl_api.app import create_app
from tl_api.settings import ApiSettings
from tl_api.tokens import TokenStore
from tl_cli import session
from tl_cli.main import app as cli_app
from tl_core import confidentiality as cf
from tl_core.auth import sessions
from tl_core.auth.module_roles import require_command_access
from tl_core.intent import check_intent, intent_scope
from tl_core.kit.errors import MSG_STALE, KitRuleError, KitStaleError, KitStateError
from tl_core.ledger import iso_utc
from tl_core.services.errors import (
    DuplicateKeyError,
    NoChangesError,
    NumberingValueError,
    RecordNotFoundError,
    ServiceError,
    UnsupportedRecordTypeError,
)
from tl_core.services.psets import SetPsetValues
from tl_core.util import new_ulid
from tl_mod_techreg import reconfig, testing
from tl_mod_techreg.errors import MSG_KEY_COMPOSED
from tl_mod_techreg.handlers import changes
from tl_mod_techreg.names import ITEM_TABLE
from tl_mod_techreg.rules import ItemTypeRule, NumberingRule
from tl_mod_techreg.testing import PACK, ItemWorld
from tl_testkit.quality.punch_world import PASSWORD, SCOPE
from tl_tui.embedded import EmbeddedClient
from typer.testing import CliRunner

from . import upgrade

LINE, ISO, WELD = "piping.line", "piping.iso", "piping.weld"
NOT_ACTIVE = "only an Active item can be changed"
FROZEN = "the item is superseded or void; its property values cannot change"


def events_in(world: ItemWorld) -> int:
    return int(world.scalar("SELECT count(*) FROM events"))


def version(world: ItemWorld, item: str) -> int:
    return int(world.scalar("SELECT version FROM cur_core_record WHERE id = :i", i=item))


def psets(world: ItemWorld, item: str) -> dict[str, Any]:
    raw = world.scalar("SELECT psets_json FROM cur_core_record WHERE id = :i", i=item)
    return json.loads(raw) if isinstance(raw, str) else dict(raw or {})


def key_of(world: ItemWorld, item: str) -> str:
    return str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=item))


def klass(world: ItemWorld, item: str) -> str:
    return world.item_row(item)["class"] or "internal"


def payloads(done: Any, event_type: str) -> list[dict[str, Any]]:
    return [e.payload for e in done.events if e.event_type == event_type]


def weld(world: ItemWorld, parent: str, who: str = "uma", **more: Any) -> str:
    made = world.create(who, item_type=WELD, pack=PACK, parent_id=parent, **more)
    return str(made.stream_id)


def revise(world: ItemWorld, item: str, who: str = "ada", **fields: Any) -> Any:
    return world.run(who, "ReviseRegisterItem", item=item, **fields)


def supersede(world: ItemWorld, item: str, who: str = "ada", **fields: Any) -> Any:
    return world.run(who, "SupersedeItem", item=item, **{"reason": "key change", **fields})


def void(world: ItemWorld, item: str, who: str = "ada", **fields: Any) -> Any:
    return world.run(who, "VoidItem", item=item, **{"reason": "entered twice", **fields})


def successor(done: Any) -> str:
    return str(payloads(done, "Item.Superseded")[0]["by_item_id"])


def set_class(world: ItemWorld, item: str, to: str) -> None:
    world.run("ada", "SetItemClass", item=item, item_class=to, reason="why")


class Base:
    def __init__(self, world: ItemWorld) -> None:
        self.line = world.item("L-1", LINE)
        self.iso = world.item("I-1", ISO, self.line)
        self.weld = weld(world, self.iso, values={"weld": {"size_in": 6, "welder": "J1"}})


ACTS: dict[str, Callable[[ItemWorld, str], Any]] = {
    "revise": lambda w, i: revise(w, i, revision="Z"),
    "supersede": lambda w, i: supersede(w, i, key=f"I-{new_ulid()[-12:]}"),
    "void": void,
}


@pytest.mark.parametrize("state", ["Superseded", "Void"])
@pytest.mark.parametrize("act", ACTS)
def test_only_an_active_item_takes_a_command(world: ItemWorld, act: str, state: str) -> None:
    b = Base(world)
    item = world.item("I-9", ISO, b.line)
    ACTS["supersede" if state == "Superseded" else "void"](world, item)
    assert world.state(item) == state
    before = events_in(world)
    with pytest.raises((KitStateError, UnsupportedRecordTypeError)) as caught:
        ACTS[act](world, item)
    if act == "void":  # declared: the kit's words (D36)
        assert str(caught.value) == f"an item that is {state} does not take VoidItem; " + (
            "it needs Active"
        )
    else:
        assert str(caught.value) == NOT_ACTIVE
    assert events_in(world) == before


@pytest.mark.parametrize("act", ACTS)
def test_an_active_item_takes_each_command_and_a_stale_version_is_refused(
    world: ItemWorld, act: str
) -> None:
    b = Base(world)
    item = world.item("I-9", ISO, b.line)
    name = {"revise": "ReviseRegisterItem", "supersede": "SupersedeItem", "void": "VoidItem"}[act]
    fields: dict[str, Any] = {
        "revise": {"revision": "Z"},
        "supersede": {"key": "I-10", "reason": "r"},
        "void": {"reason": "r"},
    }[act]
    before = events_in(world)
    with pytest.raises(KitStaleError) as caught:
        world.run("ada", name, item=item, expected_version=version(world, item) + 1, **fields)
    assert str(caught.value) == MSG_STALE and events_in(world) == before
    world.run("ada", name, item=item, expected_version=version(world, item), **fields)
    assert world.state(item) == {"revise": "Active", "supersede": "Superseded", "void": "Void"}[act]


def test_revise_records_before_and_after_and_derives_the_credit(
    world: ItemWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    b = Base(world)
    seen: list[tuple[str, tuple[str, ...]]] = []

    def spy(uow: object, item: str, names: tuple[str, ...]) -> list[object]:
        seen.append((item, names))
        return []  # the events it appended

    monkeypatch.setattr(reconfig, "flag_reconfig", spy)
    done = revise(
        world, b.weld, revision="C", source_ref="rev C", local_no="FW01",
        values={"weld": {"size_in": 8, "welder": "J1"}},
    )  # fmt: skip
    (payload,) = payloads(done, "Item.Revised")
    assert payload["revision"] == "C" and payload["source_ref"] == "rev C"
    assert payload["changes"] == {
        "revision": [None, "C"],
        "credit_qty": ["6", "8"],
        "psets.weld.size_in": [6, 8],
    }
    assert [p["values"] for p in payloads(done, "Pset.ValuesSet")] == [{"size_in": 8}]
    row = world.item_row(b.weld)
    assert (row["revision"], row["local_no"], row["credit_qty"]) == ("C", "FW01", "8")
    assert psets(world, b.weld)["weld"] == {"size_in": 8, "welder": "J1"}
    assert seen == [(b.weld, ("credit_qty", "psets.weld.size_in", "revision"))]
    assert done.stream_id == b.weld and done.version == version(world, b.weld)

    before = events_in(world)
    for same in (
        {},
        {"source_ref": "rev C", "local_no": "FW01", "values": {"weld": {"size_in": 8}}},
    ):
        with pytest.raises(NoChangesError, match="^nothing differs from the item$"):
            revise(world, b.weld, revision="C", **same)
    assert events_in(world) == before and len(seen) == 1
    # a new source reference alone is a change; a quantity given wins over the value's
    (payload,) = payloads(revise(world, b.weld, revision="C", source_ref="rev D"), "Item.Revised")
    assert (payload["source_ref"], payload["changes"]) == ("rev D", {})
    done = revise(world, b.weld, revision="C", credit_qty="4.5", values={"weld": {"size_in": 9}})
    assert payloads(done, "Item.Revised")[0]["changes"]["credit_qty"] == ["8", "4.5"]
    assert world.item_row(b.weld)["source_ref"] == "rev D"
    # a value that is not the source leaves the given quantity
    done = revise(world, b.weld, revision="C", values={"weld": {"welder": None}})
    assert set(payloads(done, "Item.Revised")[0]["changes"]) == {"psets.weld.welder"}
    assert world.item_row(b.weld)["credit_qty"] == "4.5"
    assert "welder" not in psets(world, b.weld)["weld"]


@pytest.mark.parametrize(
    ("given", "want"),
    [("", None), (None, None), ("ok", None), ("violation", ["ok", "violation"])],
)
def test_the_key_status_of_a_revise_is_ok_or_violation_or_left_alone(
    world: ItemWorld, given: str | None, want: list[str] | None
) -> None:
    b = Base(world)
    with cf.system_view(), open_uow(world.db) as uow:
        done = changes.revise_item(uow, _command("user:ada"), b.iso, revision="B", key_status=given)
    changed = payloads(done, "Item.Revised")[0]["changes"]
    assert changed.get("key_status") == want
    assert world.item_row(b.iso)["key_status"] == ("violation" if want else "ok")


def _command(actor: str, scope: str = SCOPE) -> Any:
    from tl_core.services.commands import Command

    return Command(actor=actor, source="test", scope=scope)


def test_the_envelope_of_every_item_written_has_the_events_time(world: ItemWorld) -> None:
    """D21."""
    b = Base(world)
    other = world.item("I-2", ISO, b.line)
    set_class(world, b.weld, "restricted")
    done = [
        revise(world, b.iso, revision="B"),
        supersede(world, b.weld),
        void(world, other),
    ]
    written = {e.stream_id for d in done for e in d.events if e.stream_type == "techreg.Item"}
    assert len(written) == 4
    for item in written:
        last = max((e for d in done for e in d.events if e.stream_id == item), key=lambda e: e.seq)
        stamp = world.scalar("SELECT updated_at FROM cur_core_record WHERE id = :i", i=item)
        assert stamp == iso_utc(last.recorded_at), item


def test_supersede_copies_the_item_and_links_the_new_one_to_the_old(world: ItemWorld) -> None:
    b = Base(world)
    scope_item = world.record("awp.ScopeItem", "P123-SCI-000001")
    old = weld(
        world, b.iso, values={"weld": {"size_in": 6, "welder": "J1"}},
        scope_item="P123-SCI-000001", revision="A",
    )  # fmt: skip
    done = supersede(world, old, values={"weld": {"welder": "J2"}})
    new = successor(done)
    assert done.stream_id == old and done.key == key_of(world, old)
    assert done.version == version(world, old)
    row, was = world.item_row(new), world.item_row(old)
    for column in ("item_type", "pack", "parent_id", "credit_qty", "credit_unit"):
        assert row[column] == was[column], column
    assert (row["origin"], row["revision"], row["class"]) == ("supersede", None, None)
    assert row["item_key"] == "I-1-FW03"
    assert psets(world, new)["weld"] == {"size_in": 6, "welder": "J2"}
    assert was["superseded_by"] == new and world.state(old) == "Superseded"
    links = {
        (r["from_id"], r["to_id"], r["relation"])
        for r in world.rows("SELECT * FROM cur_links WHERE from_id = :i", i=new)
    }
    assert links == {(new, old, "supersedes"), (new, scope_item, "belongs_to")}
    assert payloads(done, "Item.Superseded")[0]["reason"] == "key change"
    assert not payloads(done, "Item.ClassSet")
    # a value of the source that changes gives a new quantity
    third = successor(supersede(world, new, values={"weld": {"size_in": 10}}))
    assert world.item_row(third)["credit_qty"] == "10"


def test_supersede_takes_another_parent_and_keeps_the_type_rules(world: ItemWorld) -> None:
    b = Base(world)
    line2 = world.item("L-2", LINE)
    before = events_in(world)
    with pytest.raises(ServiceError, match="^that item type needs a key$"):
        supersede(world, b.iso)
    with pytest.raises(ServiceError, match="numbers its own items; give no key"):
        supersede(world, b.weld, key="W-1")
    with pytest.raises(ServiceError, match="^parent type not allowed$"):
        supersede(world, b.iso, key="I-2", parent_id=b.iso)
    assert events_in(world) == before
    new = successor(supersede(world, b.iso, key="I-2", parent_id=line2))
    assert world.item_row(new)["parent_id"] == line2
    assert world.item_row(b.weld)["parent_id"] == b.iso  # children stay (Q12)
    # the old parent is now Superseded: it is no default for a successor of its child
    with pytest.raises(RecordNotFoundError, match="^parent not found$"):
        supersede(world, b.weld)


def test_a_key_held_by_any_record_answers_one_text(world: ItemWorld) -> None:
    b = Base(world)
    secret = world.item("SECRET", ISO, b.line)
    set_class(world, secret, "restricted")
    voided = world.item("VOIDED", ISO, b.line)
    void(world, voided)
    over = world.item("OVER", ISO, b.line)
    supersede(world, over, key="OVER-2")
    world.record("awp.IWP", "OTHER-TYPE")
    said = set()
    before = events_in(world)
    for key in ("SECRET", "VOIDED", "OVER", "OTHER-TYPE", "I-1"):
        with pytest.raises(DuplicateKeyError) as caught:
            supersede(world, b.iso, who="con", key=key)
        said.add(str(caught.value))
    assert said == {"key not available"} and events_in(world) == before


def test_a_successor_under_a_restricted_parent_is_restricted(world: ItemWorld) -> None:
    b = Base(world)
    line2 = world.item("L-2", LINE)
    set_class(world, line2, "restricted")
    before = events_in(world)
    with pytest.raises(RecordNotFoundError, match="^parent not found$"):
        supersede(world, b.iso, who="con", key="I-2", parent_id=line2)
    assert events_in(world) == before
    done = supersede(world, b.iso, key="I-2", parent_id=line2)
    new = successor(done)
    assert klass(world, new) == "restricted" and klass(world, b.iso) == "internal"
    assert not payloads(done, "Item.ClassSet")  # it inherits
    set_class(world, line2, "internal")
    assert klass(world, new) == "internal"


def _raised_and_lowered(world: ItemWorld, parent: str) -> None:
    set_class(world, parent, "restricted")
    set_class(world, parent, "internal")


def test_the_successor_of_a_restricted_item_is_restricted(world: ItemWorld) -> None:
    b = Base(world)
    set_class(world, b.iso, "restricted")
    done = supersede(world, b.iso, key="I-2")
    new = successor(done)
    assert klass(world, new) == "restricted"
    # restricted from its first event, not only by the act that follows
    assert world.created_payload(new)["class"] == "restricted"
    (carried,) = payloads(done, "Item.ClassSet")
    assert carried["reason"] == "superseded item"
    assert carried["act_id"] == world.item_row(b.iso)["class_act"]
    _raised_and_lowered(world, b.line)
    assert klass(world, new) == "restricted"


def test_an_own_act_is_carried_and_kept_when_the_parent_is_lowered(world: ItemWorld) -> None:
    b = Base(world)
    set_class(world, b.iso, "restricted")
    line2 = world.item("L-2", LINE)
    set_class(world, line2, "restricted")
    new = successor(supersede(world, b.iso, key="I-2", parent_id=line2))
    assert world.item_row(new)["class_act"] == world.item_row(b.iso)["class_act"]
    set_class(world, line2, "internal")
    assert klass(world, new) == "restricted"


def test_a_copy_with_no_act_under_an_internal_parent_gets_its_own(world: ItemWorld) -> None:
    b = Base(world)
    line2 = world.item("L-2", LINE)
    set_class(world, b.line, "restricted")
    copied = world.item("I-9", ISO, b.line, who="dora")
    assert world.item_row(copied)["class_act"] is None
    new = successor(supersede(world, copied, key="I-10", parent_id=line2))
    assert world.item_row(new)["class_act"] is not None
    _raised_and_lowered(world, line2)
    assert klass(world, new) == "restricted"


def test_a_copy_with_no_act_under_a_restricted_parent_inherits(world: ItemWorld) -> None:
    b = Base(world)
    set_class(world, b.line, "restricted")
    copied = world.item("I-9", ISO, b.line, who="dora")
    done = supersede(world, copied, key="I-10")
    assert klass(world, successor(done)) == "restricted"
    assert not payloads(done, "Item.ClassSet")
    assert world.item_row(successor(done))["class_act"] is None


def test_a_scope_item_the_actor_may_not_read_is_dropped_without_a_word(
    world: ItemWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    b = Base(world)
    scope_item = world.record("awp.ScopeItem", "P123-SCI-000007")
    old = world.item("I-9", ISO, b.line, scope_item="P123-SCI-000007")
    real = cf.hidden_among

    def hiding(conn: Any, ids: Any, viewer: Any = None) -> set[str]:
        return real(conn, ids, viewer) | ({scope_item} & set(ids))

    monkeypatch.setattr(cf, "hidden_among", hiding)
    done = supersede(world, old, key="I-10")
    new = successor(done)
    said = json.dumps([[e.stream_id, e.payload] for e in done.events], default=str)
    said += json.dumps([done.stream_id, done.key])
    assert scope_item not in said and "SCI-000007" not in said
    assert len(payloads(done, "Link.Added")) == 1  # the supersedes link only
    found = world.rows(
        "SELECT 1 FROM cur_links WHERE from_id = :i AND relation = 'belongs_to'", i=new
    )
    assert found == []
    assert world.created_payload(new)["scope_item_id"] is None


def _in_scope(world: ItemWorld, scope: str, name: str, **fields: Any) -> Any:
    spec = testing.SPEC[name]
    cmd = spec.model(actor="user:ada", source="test", scope=scope, **fields)
    with open_uow(world.db) as uow:
        conn = uow.conn()
        require_command_access(conn, cmd)
        viewer = cf.viewer_for_actor(conn, cmd.actor)
        cmd = check_intent(cmd, conn, viewer)
        with cf.use_viewer(viewer), intent_scope(cmd.intent):
            return spec.handler(uow, cmd)


@pytest.mark.parametrize(
    ("name", "fields", "text"),
    [
        ("ReviseRegisterItem", {"revision": "B"}, "item not found"),
        ("SupersedeItem", {"reason": "r", "key": "K"}, "item not found"),
        ("VoidItem", {"reason": "r"}, "no record with that id"),
    ],
)
def test_a_hidden_an_absent_and_a_foreign_item_answer_one_text(
    world: ItemWorld, name: str, fields: dict[str, Any], text: str
) -> None:
    b = Base(world)
    secret = world.item("SECRET", ISO, b.line)
    set_class(world, secret, "restricted")
    other = world.record("awp.IWP", "OTHER-TYPE")
    said = set()
    before = events_in(world)
    for item in (secret, new_ulid(), other):
        with pytest.raises(RecordNotFoundError) as caught:
            world.run("con", name, item=item, **fields)
        said.add(str(caught.value))
    with pytest.raises(RecordNotFoundError) as caught:
        _in_scope(world, "project:OTHER", name, item=b.iso, **fields)
    said.add(str(caught.value))
    assert said == {text} and events_in(world) == before


@pytest.mark.parametrize("state", ["Superseded", "Void"])
def test_the_property_values_of_a_superseded_or_void_item_are_frozen_at_every_door(
    world: ItemWorld, tmp_path: Path, state: str
) -> None:
    b = Base(world)
    item = b.weld
    if state == "Void":
        void(world, item)
    else:
        supersede(world, item)
    key = key_of(world, item)
    before = events_in(world)

    env = {"TL_ENV": "dev", "TL_DB": str(world.db), "TL_SESSION_FILE": str(tmp_path / "s.json")}
    if is_postgres(world.db):  # a server takes --actor only from that person's own session
        with mock.patch.dict(os.environ, env):
            principal, token = sessions.sign_in(
                session.open_backend(world.db), username="uma", password=PASSWORD
            )
            session.save(
                session.StoredSession(
                    target=session.db_target(world.db),
                    username="uma",
                    actor=principal.actor,
                    expires_at=session.expires_at_from(sessions.SESSION_TTL),
                    token=token,
                )
            )
    argv = ["pset", "set", "--project", "P123", key, "weld", "size_in=3", "--actor", "user:uma"]
    ran = CliRunner().invoke(cli_app, argv, env=env)
    assert ran.exit_code != 0 and FROZEN in ran.output, ran.output

    cmd = SetPsetValues(
        actor="user:uma", source="test", scope=SCOPE, stream_id=item,
        expected_version=version(world, item), pset="weld", layer="standard",
        values={"size_in": 3},
    )  # fmt: skip
    factory = open_backend(world.db)
    try:
        with pytest.raises(UnsupportedRecordTypeError, match=FROZEN):
            EmbeddedClient(factory, actor="user:uma").set_pset_values(cmd)
        tokens = tmp_path / "tokens.json"
        settings = ApiSettings(db_path=world.db, tokens_path=tokens)  # type: ignore[arg-type]
        client = TestClient(create_app(factory, settings=settings, tokens=TokenStore(tokens)))
        bearer = client.post("/auth/sign-in", json={"username": "uma", "password": PASSWORD}).json()
        answer = client.post(
            "/commands/SetPsetValues",
            headers={"Authorization": f"Bearer {bearer['token']}"},
            json=cmd.model_dump(mode="json", exclude={"actor", "source"}, exclude_none=True),
        )
        assert answer.status_code >= 400 and FROZEN in answer.text, answer.text
    finally:
        factory.close()
    assert events_in(world) == before


def test_a_rebuild_gives_the_same_rows(world: ItemWorld) -> None:
    b = Base(world)
    other = world.item("I-2", ISO, b.line)
    set_class(world, b.weld, "restricted")
    revise(world, b.iso, revision="B", values={})
    supersede(world, b.weld, values={"weld": {"size_in": 9}})
    void(world, other)

    def dump() -> list[list[str]]:
        return [
            sorted(repr(sorted(r.items())) for r in world.rows(f"SELECT * FROM {table}"))
            for table in (ITEM_TABLE, "cur_core_record", "cur_links")
        ]

    live = dump()
    rebuild_projections(world.db)
    assert dump() == live


SPOOL = ItemTypeRule("piping.spool", (ISO,), NumberingRule("composed"))


@pytest.mark.parametrize("kind", ["allocated", "composed"])
def test_a_local_number_of_a_composed_or_allocated_key_is_refused(
    world: ItemWorld, kind: str
) -> None:
    b = Base(world)
    with testing.use_rules((*testing.RULES, SPOOL)):
        item, old = b.weld, "FW01"
        if kind == "composed":
            item = world.item("I-1-S1", SPOOL.key, b.iso, local_no="S1")
            old = "S1"
        before = events_in(world)
        with pytest.raises(NumberingValueError) as caught:
            revise(world, item, revision="C", local_no="X9")
        assert str(caught.value) == "the key does not match its parent and local number"
        assert events_in(world) == before and world.item_row(item)["local_no"] == old


def test_a_local_number_may_change_where_the_key_still_reads_right(world: ItemWorld) -> None:
    b = Base(world)
    revise(world, b.iso, revision="C", local_no="7")  # an external key is not made from it
    assert world.item_row(b.iso)["local_no"] == "7"
    with testing.use_rules((*testing.RULES, SPOOL)):
        spool = world.item("I-1-S2", SPOOL.key, b.iso)  # composed, no local number yet
        revise(world, spool, revision="C", local_no="S2")
    assert world.item_row(spool)["local_no"] == "S2"


# --- an item keeps its rules after its pack is upgraded (S6d) -----------------------------------

PACK_GONE = "the project no longer has the pack of this item"


def _credit(world: ItemWorld, item: str) -> tuple[str, str]:
    row = world.item_row(item)
    return (row["credit_qty"], row["credit_unit"])


def _sized(size: int) -> dict[str, Any]:
    return {"pack_weld": {"size_in": size}}


def test_revise_and_supersede_of_an_earlier_version_derive_the_credit(world: ItemWorld) -> None:
    with upgrade.adopted(world) as registry:
        item = upgrade.weld(world, upgrade.line(world))
        upgrade.upgrade(registry)
        revise(world, item, revision="B", values={"pack_weld": {"welder": "J1"}})
        assert _credit(world, item) == ("6", "inch-dia")  # the source did not change
        revise(world, item, revision="C", values=_sized(8))
        assert _credit(world, item) == ("8", "inch-dia")
        assert world.item_row(item)["pack"] == upgrade.OLD  # the field is not changed
        new = successor(supersede(world, item, values=_sized(10)))
        assert _credit(world, new) == ("10", "inch-dia")
        assert world.item_row(new)["pack"] == upgrade.NEW  # a new item names the one in force


def test_a_create_still_names_a_version_in_force(world: ItemWorld) -> None:
    with upgrade.adopted(world) as registry:
        parent = upgrade.line(world)
        upgrade.upgrade(registry)
        before = events_in(world)
        with pytest.raises(RecordNotFoundError, match="^item type not found$"):
            upgrade.weld(world, parent, upgrade.OLD)
        assert events_in(world) == before


@pytest.mark.parametrize("why", ["type dropped", "pack gone"])
def test_an_item_with_no_rule_takes_no_value_and_no_credit(world: ItemWorld, why: str) -> None:
    with upgrade.adopted(world) as registry:
        parent = upgrade.line(world)
        if why == "pack gone":
            item = upgrade.weld_of_a_gone_pack(world, parent)
        else:
            item = upgrade.weld(world, parent)
            upgrade.upgrade(registry, drop="piping.weld")
        before = events_in(world)
        for call in (
            lambda: revise(world, item, revision="C", values=_sized(8)),
            lambda: revise(world, item, revision="C", values={"pack_weld": {"welder": "J1"}}),
            lambda: revise(world, item, revision="C", credit_qty="9"),
            lambda: supersede(world, item),
        ):
            with pytest.raises(KitRuleError) as caught:
                call()
            assert str(caught.value) == PACK_GONE
        assert events_in(world) == before and _credit(world, item) == ("6", "inch-dia")
        # the revision label, the source, and what is already held pass
        revise(world, item, revision="C", credit_qty="6.0", values=_sized(6))
        revise(world, item, revision="C", source_ref="rev C")
        row = world.item_row(item)
        assert (row["revision"], row["source_ref"]) == ("C", "rev C")


def test_a_revise_after_an_upgrade_reads_no_more_statements(world: ItemWorld) -> None:
    def statements(item: str, size: int) -> int:
        seen: list[object] = []
        real = Connection.execute

        def counted(conn: Connection, *args: Any, **kwargs: Any) -> Any:
            seen.append(args[0])
            return real(conn, *args, **kwargs)

        with mock.patch.object(Connection, "execute", counted):
            revise(world, item, revision="C", values=_sized(size))
        return len(seen)

    with upgrade.adopted(world) as registry:
        parent = upgrade.line(world)
        first, second = upgrade.weld(world, parent), upgrade.weld(world, parent)
        before = statements(first, 8)
        upgrade.upgrade(registry)
        upgrade.weld(world, parent, upgrade.NEW)  # the registry reads the new adoption here
        assert statements(second, 8) == before


#: What ``@1.1.0`` changes of the weld's credit, and the unit it then has.
CHANGES = {
    "unit": ({"unit": "m"}, "m"),
    "source": ({"source": "len_m"}, "inch-dia"),
    "both": ({"unit": "m", "source": "len_m"}, "m"),
}


def _len(length: int) -> dict[str, Any]:
    return {"pack_weld": {"len_m": length}}


@pytest.mark.parametrize("what", list(CHANGES))
def test_a_revise_under_a_changed_credit_rule(world: ItemWorld, what: str) -> None:
    change, unit = CHANGES[what]
    moved = what != "unit"  # the source
    with upgrade.adopted(world) as registry:
        parent = upgrade.line(world)
        label, old, new, given = (upgrade.weld(world, parent) for _ in range(4))
        upgrade.upgrade(registry, **change)
        revise(world, label, revision="B")
        revise(world, label, revision="C", values={"pack_weld": {"welder": "J1"}})
        assert _credit(world, label) == ("6", "inch-dia")  # what it was measured in
        revise(world, old, revision="B", values=_sized(8))
        assert _credit(world, old) == ((None, unit) if moved else ("8", unit))
        revise(world, new, revision="B", values=_len(12))
        assert _credit(world, new) == (("12", unit) if moved else ("6", "inch-dia"))
        revise(world, given, revision="B", credit_qty="9", values=_sized(8))
        assert _credit(world, given) == ("9", unit)


def test_a_supersede_keeps_a_given_quantity_when_the_measure_is_as_before(
    world: ItemWorld,
) -> None:
    with upgrade.adopted(world) as registry:
        item = upgrade.weld(world, upgrade.line(world))
        revise(world, item, revision="1", credit_qty="9")
        upgrade.upgrade(registry)
        new = successor(supersede(world, item))
        assert _credit(world, new) == ("9", "inch-dia")  # as with no upgrade, not the size, 6


@pytest.mark.parametrize("what", list(CHANGES))
def test_a_supersede_under_a_changed_credit_rule(world: ItemWorld, what: str) -> None:
    change, unit = CHANGES[what]
    with upgrade.adopted(world) as registry:
        parent = upgrade.line(world)
        plain, measured = upgrade.weld(world, parent), upgrade.weld(world, parent)
        upgrade.upgrade(registry, **change)
        new = successor(supersede(world, plain))
        # the new rule's source: the size, or a length the old item has not
        assert _credit(world, new) == (("6", unit) if what == "unit" else (None, unit))
        given = successor(supersede(world, measured, values=_len(12)))
        assert _credit(world, given) == (("6" if what == "unit" else "12"), unit)


@pytest.mark.parametrize(
    ("first", "change", "expected"),
    [
        # no value at the source: the old quantity stands only for the same unit and source
        ({"source": "len_m"}, {"source": "len_m"}, ("5", "inch-dia")),
        ({"source": "len_m"}, {"source": "len_m", "unit": "m"}, (None, "m")),
        # a count stays only from a count to a count
        ({"unit": "count", "source": ""}, {"unit": "count", "source": ""}, ("5", "count")),
        ({"source": "len_m"}, {"unit": "count", "source": ""}, (None, "count")),
    ],
)
def test_a_successor_with_no_value_at_the_source(
    world: ItemWorld,
    first: dict[str, str],
    change: dict[str, str],
    expected: tuple[str | None, str],
) -> None:
    with upgrade.adopted(world, **first) as registry:
        item = upgrade.weld(world, upgrade.line(world))
        revise(world, item, revision="B", credit_qty="5")
        upgrade.upgrade(registry, **change)
        assert _credit(world, successor(supersede(world, item))) == expected


def test_a_supersede_after_the_project_went_back_reads_the_credit_anew(world: ItemWorld) -> None:
    with upgrade.adopted(world) as registry:
        item = upgrade.weld(world, upgrade.line(world))
        upgrade.upgrade(registry, unit="m")
        revise(world, item, revision="B", credit_qty="9")
        assert _credit(world, item) == ("9", "m")
        upgrade.go_back(registry)
        new = successor(supersede(world, item))
        assert _credit(world, new) == ("6", "inch-dia")  # the size, never the 9 m


def test_a_source_value_taken_away_leaves_no_credit(world: ItemWorld) -> None:
    with upgrade.adopted(world, source="len_m") as registry:
        item = upgrade.weld(world, upgrade.line(world))
        revise(world, item, revision="B", values=_len(5))
        upgrade.upgrade(registry, source="len_m")
        none: dict[str, Any] = {"pack_weld": {"len_m": None}}
        assert _credit(world, successor(supersede(world, item, values=none))) == (None, "inch-dia")


def test_a_key_made_from_the_parent_stays_so_when_the_pack_numbers_otherwise(
    world: ItemWorld,
) -> None:
    with upgrade.adopted(world) as registry:
        item = upgrade.weld(world, upgrade.line(world))
        upgrade.upgrade(registry, numbering="external")
        before = events_in(world)
        with pytest.raises(NumberingValueError, match=f"^{MSG_KEY_COMPOSED}$"):
            revise(world, item, revision="B", local_no="99")
        assert events_in(world) == before
        revise(world, item, revision="B", local_no=world.item_row(item)["local_no"])


def test_an_external_key_under_a_pack_that_now_composes(world: ItemWorld) -> None:
    with upgrade.adopted(world, numbering="external") as registry:
        parent = upgrade.line(world)
        item = str(
            world.create(
                "uma", item_type="piping.weld", pack=upgrade.OLD, parent_id=parent, key="W-1",
                values=_sized(6),
            ).stream_id
        )  # fmt: skip
        upgrade.upgrade(registry)
        # the version in force composes, and the key would not read so: refused
        with pytest.raises(NumberingValueError, match=f"^{MSG_KEY_COMPOSED}$"):
            revise(world, item, revision="B", local_no="7")
        revise(world, item, revision="B")
