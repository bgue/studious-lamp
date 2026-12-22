"""``KitProjector`` writes the rows the hand-written ``ScaffoldProjector`` wrote (S2, S8).

``s2`` of the recorded file holds a ledger the hand-written module wrote and the rows it had after
each of its events. The module's projector applies the same events one by one, and rebuilds the
same ledger from nothing.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from sqlalchemy import text
from tl_adapters.db import DbTarget, create_schema, open_uow, rebuild_projections
from tl_core.kit.common import version_of
from tl_core.ledger import Event, NewEvent
from tl_core.projection.record import RecordProjector
from tl_core.projection.registry import InMemoryRegistry
from tl_core.projection.types import Projector
from tl_core.projection.workflow import WorkflowProjector
from tl_mod_scaffold.module import spec
from tl_mod_scaffold.names import SCAFFOLD
from tl_testkit.scaffold.scaffold_world import SCOPE, World

from tests.kit import s8_oracle as s8
from tests.kit.s8_oracle import every_value_used  # noqa: F401

TABLES = ("cur_scaffold_scaffold", "cur_scaffold_scaffold_inspection")
OLD = s8.recorded()["s2"]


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


def _projector() -> Projector:
    (found,) = spec().projectors()
    return found


def _rows(db: DbTarget, streams: set[str]) -> dict[str, list[dict[str, Any]]]:
    with open_uow(db, readonly=True) as uow:
        conn = uow.conn()
        found = {
            t: [dict(r) for r in conn.execute(text(f"SELECT * FROM {t} ORDER BY id")).mappings()]
            for t in TABLES
        }
        records = conn.execute(text("SELECT * FROM cur_core_record ORDER BY id")).mappings()
        found["cur_core_record"] = [dict(r) for r in records if r["id"] in streams]
    return s8.plain(found)


def test_the_recorded_events_give_the_recorded_rows(new_db: Callable[[], DbTarget]) -> None:
    db = new_db()
    create_schema(db)
    registry = InMemoryRegistry([RecordProjector(), WorkflowProjector(), _projector()])
    streams = set(OLD["streams"])
    for row, want in zip(OLD["events"], OLD["rows"], strict=True):
        event = Event.model_validate(row)
        with open_uow(db) as uow:
            for projector in registry.for_event(event.event_type):
                projector.apply(uow.conn(), event)
        assert _rows(db, streams) == want, (event.seq, event.event_type)


def test_a_rebuild_of_an_old_ledger_gives_the_old_rows(new_db: Callable[[], DbTarget]) -> None:
    db = new_db()
    create_schema(db)
    columns = list(OLD["ledger"][0])
    insert = text(
        f"INSERT INTO events ({', '.join(columns)}) VALUES ({', '.join(f':{c}' for c in columns)})"
    )
    with open_uow(db) as uow:
        for row in OLD["ledger"]:
            uow.conn().execute(
                insert,
                {k: json.dumps(v) if isinstance(v, dict | list) else v for k, v in row.items()},
            )
    rebuild_projections(db)
    assert _rows(db, set(OLD["streams"])) == OLD["rows"][-1]


def test_the_script_run_now_gives_the_same_rows(world: World) -> None:
    _script(world)
    streams = {
        str(r["stream_id"])
        for r in world.rows("SELECT stream_id FROM events WHERE stream_type LIKE 'scaffold.%'")
    }
    s8.expect("s2_live", s8.Ids().map(_rows(world.db, streams)))


def test_the_ddl_is_the_modules() -> None:
    projector = _projector()
    for dialect in ("sqlite", "postgres"):
        assert projector.ddl(dialect) == OLD["ddl"][dialect]
    assert projector.name == OLD["name"]
    assert sorted(projector.handles) == OLD["handles"]
