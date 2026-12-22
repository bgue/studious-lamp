"""``KitProjector`` against the hand-written ``ScaffoldProjector``, live and on a rebuild (S2).

The script runs through the hand-written module. Its events are then applied, one by one, to two
empty ledgers' tables: one by the hand-written projector, one by ``KitProjector``. After every
event both must hold the same rows. ``ScaffoldProjector`` is the oracle until S8 removes it.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from sqlalchemy import text
from tl_adapters.db import DbTarget, create_schema, open_uow, rebuild_projections
from tl_core.kit.common import version_of
from tl_core.kit.projector import KitProjector
from tl_core.ledger import Event, NewEvent
from tl_core.projection.defaults import default_registry
from tl_core.projection.record import RecordProjector
from tl_core.projection.registry import InMemoryRegistry
from tl_core.projection.types import Projector
from tl_core.projection.workflow import WorkflowProjector
from tl_mod_scaffold._kit import KIT
from tl_mod_scaffold.names import SCAFFOLD, SCAFFOLD_EVENTS
from tl_mod_scaffold.projectors import ScaffoldProjector
from tl_testkit.scaffold.scaffold_world import SCOPE, World

TABLES = ("cur_scaffold_scaffold", "cur_scaffold_scaffold_inspection")


def _script(world: World) -> None:
    iwp = world.iwp("P123-IWP-0001")
    sid = world.register(world.request(for_record_id=iwp), location_text="Pipe rack")
    world.call("uma", "DesignScaffold", scaffold=sid, note="drawn")
    world.call("uma", "ErectScaffold", scaffold=sid)
    world.call(
        "uma", "InspectScaffold", scaffold=sid, result="conditional", note="toe board missing"
    )
    world.call("sue", "TagScaffoldGreen", scaffold=sid)
    world.call("uma", "ReleaseScaffold", scaffold=sid)
    world.call("uma", "ModifyScaffold", scaffold=sid, reason="widen")
    world.call("uma", "InspectScaffold", scaffold=sid, result="fail")
    with open_uow(world.db) as uow:
        uow.append(
            stream_id=sid,
            stream_type=SCAFFOLD,
            scope=SCOPE,
            expected_version=version_of(uow.conn(), sid),
            events=[
                NewEvent(
                    event_type="Scaffold.InspectionDue",
                    payload={
                        "record_id": sid,
                        "due_on": "2026-01-01",
                        "state": "Modify",
                        "feed_policy": "none",
                    },
                )
            ],
            actor="svc:test",
            source="test",
            correlation_id="due",
            causation_id=None,
        )
    world.call("uma", "DismantleScaffold", scaffold=sid, reason="done")
    world.call("uma", "RemoveScaffold", scaffold=sid, reason="gone")
    world.register()  # a second scaffold, without the optional fields


def _events(db: DbTarget) -> list[Event]:
    with open_uow(db, readonly=True) as uow:
        return uow.ledger.read_after(0, limit=10_000)


def _rows(db: DbTarget, streams: set[str]) -> dict[str, list[dict[str, Any]]]:
    with open_uow(db, readonly=True) as uow:
        conn = uow.conn()
        found = {
            t: [dict(r) for r in conn.execute(text(f"SELECT * FROM {t} ORDER BY id")).mappings()]
            for t in TABLES
        }
        records = conn.execute(text("SELECT * FROM cur_core_record ORDER BY id")).mappings()
        found["cur_core_record"] = [dict(r) for r in records if r["id"] in streams]
    return found


def _registry(module: Projector) -> InMemoryRegistry:
    return InMemoryRegistry([RecordProjector(), WorkflowProjector(), module])


def _apply(db: DbTarget, registry: InMemoryRegistry, event: Event) -> None:
    with open_uow(db) as uow:
        for projector in registry.for_event(event.event_type):
            projector.apply(uow.conn(), event)


def test_the_kit_writes_the_rows_of_the_module(
    world: World, new_db: Callable[[], DbTarget]
) -> None:
    _script(world)
    events = _events(world.db)
    assert {e.event_type for e in events} >= SCAFFOLD_EVENTS
    streams = {e.stream_id for e in events if e.stream_type.startswith("scaffold.")}

    old, new = new_db(), new_db()
    create_schema(old)
    create_schema(new)
    oracle, kit = _registry(ScaffoldProjector()), _registry(KitProjector(KIT))
    for event in events:
        _apply(old, oracle, event)
        _apply(new, kit, event)
        assert _rows(new, streams) == _rows(old, streams), (event.seq, event.event_type)

    live = _rows(world.db, streams)
    assert len(live[TABLES[0]]) == 2 and len(live[TABLES[1]]) == 3
    assert _rows(new, streams) == live

    swapped = InMemoryRegistry(
        [KitProjector(KIT) if p.name == KIT.projector else p for p in default_registry().all()]
    )
    assert any(isinstance(p, KitProjector) for p in swapped.all())
    rebuild_projections(world.db, registry=swapped)
    assert _rows(world.db, streams) == live


def test_the_ddl_is_the_modules() -> None:
    for dialect in ("sqlite", "postgres"):
        assert KitProjector(KIT).ddl(dialect) == ScaffoldProjector().ddl(dialect)
    assert KitProjector(KIT).name == ScaffoldProjector.name
    assert KitProjector(KIT).handles == ScaffoldProjector.handles
