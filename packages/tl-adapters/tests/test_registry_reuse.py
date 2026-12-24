"""The shared projector instances write the rows that fresh instances write, on each adapter."""

from __future__ import annotations

import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from sqlalchemy import inspect, text
from tl_adapters.db import DbTarget, create_schema, open_uow, rebuild_projections
from tl_core.modules import load_modules
from tl_core.projection import defaults
from tl_core.projection.registry import InMemoryRegistry
from tl_testkit.scaffold.scaffold_world import World


def fresh() -> InMemoryRegistry:
    return InMemoryRegistry(defaults._build(load_modules()))  # pyright: ignore[reportPrivateUsage]


def script(db: DbTarget, meet: Callable[[], object] = lambda: None) -> None:
    """A scaffold from request to removal: core, correspondence, requisitions and kit rows."""
    world = World(db)
    world.people()
    meet()
    sid = world.register(world.request(for_record_id=world.iwp("P123-IWP-0001")))
    world.call("uma", "DesignScaffold", scaffold=sid, note="drawn")
    world.call("uma", "ErectScaffold", scaffold=sid)
    meet()
    world.call("sue", "TagScaffoldGreen", scaffold=sid)
    world.call("uma", "ReleaseScaffold", scaffold=sid)
    world.call("uma", "ModifyScaffold", scaffold=sid, reason="widen")
    world.call("uma", "DismantleScaffold", scaffold=sid, reason="done")
    world.call("uma", "RemoveScaffold", scaffold=sid, reason="gone")
    world.register()


def dump(db: DbTarget) -> dict[str, list[str]]:
    with open_uow(db, readonly=True) as uow:
        conn = uow.conn()
        return {
            table: sorted(
                repr(sorted(dict(r).items()))
                for r in conn.execute(text(f"SELECT * FROM {table}")).mappings()  # noqa: S608
            )
            for table in inspect(conn).get_table_names()
        }


def filled(rows: dict[str, list[str]]) -> int:
    return sum(1 for name, found in rows.items() if name.startswith("cur_") and found)


def check(db: DbTarget) -> None:
    """The rows as written, rebuilt through the shared instances, and rebuilt through fresh ones."""
    written: dict[str, Any] = dump(db)
    assert filled(written) >= 8
    assert rebuild_projections(db) > 0
    shared = dump(db)
    assert rebuild_projections(db, registry=fresh()) > 0
    assert shared == written
    assert dump(db) == written


def test_a_ledger_rebuilt_through_shared_and_fresh_instances_is_the_same(
    new_db: Callable[[], DbTarget],
) -> None:
    db = new_db()
    create_schema(db)
    script(db)
    check(db)


def test_two_threads_on_two_databases(new_db: Callable[[], DbTarget]) -> None:
    targets = [new_db(), new_db()]
    for db in targets:
        create_schema(db)
    barrier = threading.Barrier(len(targets), timeout=120)
    with ThreadPoolExecutor(len(targets)) as pool:
        for done in [pool.submit(script, db, barrier.wait) for db in targets]:
            done.result()
    for db in targets:
        check(db)
