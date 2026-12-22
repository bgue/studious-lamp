"""The kit's handlers do for scaffold's nine commands exactly what the hand-written ones do.

Two ledgers, one script: one runs the module's command table, the other the kit's rows over the
real hooks. Both are projected by the hand-written projector. Ids, and the clock's times, differ
between two ledgers, so they are replaced by the order of their first appearance.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core import confidentiality as cf
from tl_core.auth.module_roles import require_command_access
from tl_core.intent import check_intent, intent_scope
from tl_core.kit.engine import command_rows
from tl_core.kit.errors import KitErrors
from tl_mod_scaffold import _kit
from tl_mod_scaffold.errors import (
    ScaffoldRuleError,
    ScaffoldScopeError,
    ScaffoldStateError,
    StaleVersionError,
)
from tl_mod_scaffold.hooks import HOOKS
from tl_mod_scaffold.names import INSPECTION_DUE, SCAFFOLD_EVENTS
from tl_testkit.scaffold.scaffold_world import SCOPE, SPEC, World

ERRORS = KitErrors(
    scope=ScaffoldScopeError,
    rule=ScaffoldRuleError,
    state=ScaffoldStateError,
    stale=StaleVersionError,
)
KIT_SPEC = {
    **SPEC,
    **{r.model.__name__: r for r in command_rows(_kit.KIT, _kit.MODELS, HOOKS, ERRORS)},
}
_ULID = re.compile(r"[0-9A-HJKMNP-TV-Z]{26}")
_TIME = re.compile(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d[0-9:.+Z-]*")


class KitWorld(World):
    """The scaffold world with its command table replaced by the kit's rows."""

    def call(self, who: str, name: str, scope: str = SCOPE, **fields: Any) -> Any:
        return run(self, KIT_SPEC, who, name, scope, **fields)


class OldWorld(World):
    def call(self, who: str, name: str, scope: str = SCOPE, **fields: Any) -> Any:
        return run(self, SPEC, who, name, scope, **fields)


def run(
    world: World,
    table: dict[str, Any],
    who: str,
    name: str,
    scope: str = SCOPE,
    **fields: Any,
) -> Any:
    """``World.call`` over a command table of the caller's."""
    spec = table[name]
    cmd = spec.model(actor=f"user:{who}", source="test", scope=scope, **fields)
    with open_uow(world.db) as uow:
        conn = uow.conn()
        require_command_access(conn, cmd)
        viewer = cf.viewer_for_actor(conn, cmd.actor)
        cmd = check_intent(cmd, conn, viewer)
        with cf.use_viewer(viewer), intent_scope(cmd.intent):
            return spec.handler(uow, cmd)


class Ids:
    """Every id and time as the number of its first appearance in one ledger."""

    def __init__(self, keep: tuple[str, ...] = ()) -> None:
        self.seen: dict[str, str] = {}
        self.keep = keep

    def map(self, value: Any) -> Any:
        if isinstance(value, dict):
            return {self.map(k): self.map(v) for k, v in sorted(value.items())}
        if isinstance(value, list | tuple):
            return [self.map(v) for v in value]
        if not isinstance(value, str) or value in self.keep:
            return value
        value = _ULID.sub(lambda m: self.seen.setdefault(m.group(), f"<id{len(self.seen)}>"), value)
        return _TIME.sub("<time>", value)


def ledger(world: World, after: int, ids: Ids) -> list[Any]:
    found = world.rows("SELECT * FROM events WHERE seq > :s ORDER BY seq", s=after)
    return [
        ids.map(
            [
                e["event_type"],
                e["stream_type"],
                e["stream_id"],
                e["stream_version"],
                e["scope"],
                e["actor"],
                e["source"],
                e["correlation_id"],
                e["causation_id"],
                json.loads(e["payload"]) if isinstance(e["payload"], str) else e["payload"],
            ]
        )
        for e in found
    ]


TABLES = {
    "cur_scaffold_scaffold": ("id", (), "request_id"),
    "cur_scaffold_scaffold_inspection": ("id", (), "id"),
    "cur_core_record": ("id", ("created_at", "updated_at"), "last_seq"),
    "cur_links": ("link_id", ("created_at", "updated_at"), "last_seq"),
}


def rows(world: World, ids: Ids) -> dict[str, list[Any]]:
    out: dict[str, list[Any]] = {}
    for table, (key, drop, _) in TABLES.items():
        found = world.rows(f"SELECT * FROM {table}")
        # ids are made in time order, so the order of the key is the order of creation
        out[table] = [
            ids.map({k: v for k, v in r.items() if k not in drop})
            for r in sorted(found, key=lambda r: (r.get("last_seq", 0), str(r[key])))
        ]
    return out


class Script:
    """One world running the script; ``results`` collects what every scaffold command answered."""

    def __init__(self, world: World, at: datetime) -> None:
        self.w, self.at = world, at
        self.results: list[Any] = []

    def do(self, who: str, name: str, **fields: Any) -> Any:
        made = self.w.call(who, name, **fields)
        self.results.append(
            (
                made.stream_id,
                made.key,
                made.version,
                [(e.event_type, e.stream_id, e.stream_version) for e in made.events],
            )
        )
        return made

    def refused(self, who: str, name: str, **fields: Any) -> None:
        with pytest.raises(Exception) as caught:
            self.w.call(who, name, **fields)
        self.results.append((type(caught.value).__name__, str(caught.value)))

    def register(self, request: str | None = None, **more: Any) -> str:
        rid = request or self.w.request()
        return str(
            self.do("uma", "RegisterScaffold", request_id=rid, title="Scaffold A", **more).stream_id
        )


def the_life(s: Script) -> None:
    w, at = s.w, s.at
    iwp = w.iwp("IWP-1", "Closed")
    request = w.request(for_record_id=iwp)
    s1 = s.register(request, location_text="North face")
    s.refused("uma", "RegisterScaffold", request_id=request, title="Again")
    s.refused("uma", "RegisterScaffold", request_id=w.request(approve=False), title="Early")
    s.do("uma", "DesignScaffold", scaffold=s1, note="SD-12")
    s.do("uma", "ErectScaffold", scaffold=s1, expected_version=w.version(s1))
    s.do("sue", "TagScaffoldGreen", scaffold=s1, note="Good", at=at)  # Erecting: pass
    s.do("uma", "ReleaseScaffold", scaffold=s1)
    s.do("uma", "ModifyScaffold", scaffold=s1, reason="Add a lift")  # from In Use
    s.do("uma", "InspectScaffold", scaffold=s1, result="conditional", note="Toe")  # no move
    s.do("uma", "InspectScaffold", scaffold=s1, result="fail")  # from Modify: no move
    s.refused("uma", "ReleaseScaffold", scaffold=s1)
    s.do("sue", "TagScaffoldGreen", scaffold=s1)  # Modify: pass
    s.do("uma", "InspectScaffold", scaffold=s1, result="conditional")
    s.refused("uma", "ReleaseScaffold", scaffold=s1)  # not green
    s.do("uma", "InspectScaffold", scaffold=s1, result="fail", at=at)  # Inspected: to Modify
    s.do("sue", "TagScaffoldGreen", scaffold=s1)
    s.do("sue", "TagScaffoldGreen", scaffold=s1)  # Inspected: no move
    s.do("uma", "ReleaseScaffold", scaffold=s1)
    s.do("sue", "TagScaffoldGreen", scaffold=s1)  # green from In Use does not move
    s.do("uma", "InspectScaffold", scaffold=s1, result="fail", note="Ledger")  # In Use: to Modify
    s.do("sue", "TagScaffoldGreen", scaffold=s1)
    s.do("uma", "ModifyScaffold", scaffold=s1, reason="Again")  # from Inspected
    s.do("uma", "DismantleScaffold", scaffold=s1, reason="From Modify")
    s.do("uma", "RemoveScaffold", scaffold=s1)  # from Dismantle
    s.refused("uma", "DesignScaffold", scaffold=s1)

    s2 = s.register()
    s.do("uma", "RemoveScaffold", scaffold=s2, reason="Not needed")  # from Requested
    s3 = s.register()
    s.do("uma", "DesignScaffold", scaffold=s3)
    s.do("uma", "RemoveScaffold", scaffold=s3)  # from Designed

    s4 = s.register()
    s.do("uma", "DesignScaffold", scaffold=s4)
    s.do("uma", "ErectScaffold", scaffold=s4, note="Base")
    s.do("uma", "InspectScaffold", scaffold=s4, result="conditional")  # from Erecting
    s.do("uma", "InspectScaffold", scaffold=s4, result="fail")  # from Erecting: no move
    s.refused("sue", "TagScaffoldGreen", scaffold=s4, expected_version=1)
    s.refused("sue", "TagScaffoldGreen", scaffold=s4, at=datetime(2020, 1, 1, tzinfo=UTC))
    s.refused("sue", "TagScaffoldGreen", scaffold=s4, at=datetime(2999, 1, 1, tzinfo=UTC))
    s.do("sue", "TagScaffoldGreen", scaffold=s4, expected_version=w.version(s4))
    s.do("uma", "DismantleScaffold", scaffold=s4, reason="From Inspected")

    s5 = w.advance(s.register(), "In Use")
    s.do("uma", "DismantleScaffold", scaffold=s5, reason="From In Use")


def the_dismantle_check(s: Script) -> None:
    w = s.w
    seen = w.iwp("IWP-8", "Issued")
    s1 = w.advance(s.register(w.request(for_record_id=seen)), "Inspected")
    w.require(seen, s1)
    w.require(w.iwp("IWP-9", "On hold"), s1)
    w.require(w.iwp("IWP-10", "In progress"), s1)
    w.request(for_record_id=seen, approve=False)
    s.refused("uma", "DismantleScaffold", scaffold=s1, reason="x")


def both(
    db: DbTarget,
    new_db: Callable[[], DbTarget],
    script: Callable[[Script], None],
) -> list[tuple[list[Any], list[Any], dict[str, list[Any]]]]:
    other = new_db()
    create_schema(other)
    at = datetime.now(UTC)
    seen = []
    for world in (OldWorld(db), KitWorld(other)):
        world.people()
        after = world.count()
        run_ = Script(world, at)
        script(run_)
        ids = Ids()
        events = ledger(world, after, ids)
        seen.append((events, ids.map(run_.results), rows(world, ids)))
    return seen


@pytest.mark.parametrize("script", [the_life, the_dismantle_check], ids=lambda f: f.__name__)
def test_the_kit_does_what_the_module_does(
    db: DbTarget, new_db: Callable[[], DbTarget], script: Callable[[Script], None]
) -> None:
    old, new = both(db, new_db, script)
    assert new[0] == old[0]  # events: type, stream, versions, actor, source, payload
    assert new[1] == old[1]  # results and refusals
    assert new[2] == old[2]  # rows
    # the script compared something: every command ran, and each refusal is a rule's own
    ran = {e[0] for e in old[0]}
    refused = {r[0] for r in old[1] if len(r) == 2}
    assert (
        refused
        <= {"DismantleRefused", "ScaffoldRuleError", "ScaffoldStateError", "StaleVersionError"}
        and refused
    )
    if script is the_life:
        assert ran >= SCAFFOLD_EVENTS - {INSPECTION_DUE}


def test_hidden_work_packages_are_counted_and_never_named(
    db: DbTarget, new_db: Callable[[], DbTarget], monkeypatch: pytest.MonkeyPatch
) -> None:
    for module in ("tl_mod_scaffold.handlers.scaffold", "tl_mod_scaffold.hooks"):
        monkeypatch.setattr(f"{module}._hidden", lambda conn, ids: set(ids))
    old, new = both(db, new_db, the_dismantle_check)
    assert new[1] == old[1]
    kind, message = new[1][-1]
    assert kind == "DismantleRefused"
    assert "3 work packages you cannot see" in message and "IWP" not in message
