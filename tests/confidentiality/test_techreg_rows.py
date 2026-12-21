"""Register item confidentiality row (P2-REGISTER S1): an item is its own source (ADR-0016,
ADR-0043).

``cur_techreg_item.class`` is NULL for an internal item and ``restricted`` otherwise; the module
adds no ``SUBJECT_LINKS`` row. Five readers walk a restricted item and the items made under it: the
user with no clearance, the register controller (a module grant raises no clearance), the agent
token, a reader with no name (``LOWEST``) hidden; the cleared reader and the admin read it. Records
are made through the module's own command; the class by the item's own ``Item.ClassSet``.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from sqlalchemy import text
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core import confidentiality as cf
from tl_core.modules import confidential_sources
from tl_core.services import queries
from tl_core.services.errors import RecordNotFoundError
from tl_core.util import new_ulid
from tl_mod_techreg.testing import PACK, RULES, ItemWorld, provider, use_rules
from tl_testkit.quality.punch_world import SCOPE

LOW = cf.Viewer(actor="user:vera", level=0, account="user:vera")
CONTROLLER = cf.Viewer(actor="user:con", level=0, account="user:con")  # a grant: no clearance
AGENT = cf.Viewer(actor="agent:bot", level=0, account="")
NOBODY = cf.LOWEST
CLEARED = cf.Viewer(actor="user:dora", level=1, account="user:dora")
ADMIN = cf.Viewer(actor="user:ada", level=1, account="user:ada")
LOWS = {"user": LOW, "controller": CONTROLLER, "agent": AGENT, "nobody": NOBODY}
READERS = {"cleared": CLEARED, "admin": ADMIN}


@pytest.fixture
def world(new_db: Callable[[], DbTarget], tmp_path: Path) -> Iterator[ItemWorld]:
    with provider(tmp_path):
        target = new_db()
        create_schema(target)
        made = ItemWorld(target)
        made.people()
        with use_rules(RULES):
            yield made


def hidden(world: ItemWorld, record: str, viewer: cf.Viewer) -> bool:
    with open_uow(world.db, readonly=True) as uow:
        return cf.is_hidden(uow.conn(), record, viewer)


def listing(
    world: ItemWorld, viewer: cf.Viewer, tail: str = "", limit: int | None = None
) -> list[str]:
    """The keys of the items a reader lists, the class filter in the statement (before LIMIT)."""
    with open_uow(world.db, readonly=True) as uow, cf.use_viewer(viewer):
        clause, params = cf.not_hidden("r.id", viewer)
        sql = f"SELECT r.item_key FROM cur_techreg_item r WHERE {clause} ORDER BY r.item_key {tail}"
        if limit is not None:
            sql += f" LIMIT {limit}"
        return [str(row[0]) for row in uow.conn().execute(text(sql), params)]


def test_the_row_is_a_source_not_a_subject_row() -> None:
    assert "techreg.Item" not in {row[0] for row in cf.SUBJECT_LINKS}
    assert {s.table for s in confidential_sources()} >= {"cur_techreg_item"}
    assert cf._HOPS == 2  # pyright: ignore[reportPrivateUsage]


def test_a_restricted_item_is_absent_for_the_readers_without_clearance(world: ItemWorld) -> None:
    line = world.item("6-P-200", "piping.line")
    secret = world.item("200-1045-01", "piping.iso", line)
    world.set_class(secret, "restricted")
    plain = world.item("200-1045-02", "piping.iso", line)
    ghost = new_ulid()
    rows = world.rows("SELECT event_id, stream_id, stream_type, event_type, payload FROM events")
    own = {r["event_id"] for r in rows if r["stream_id"] == secret}
    assert len(own) == 3  # Record.Created, Item.Created and Item.ClassSet
    with open_uow(world.db, readonly=True) as uow:
        events = uow.ledger.read_after(0, scope=SCOPE, limit=1000)
    for name, viewer in LOWS.items():
        assert hidden(world, secret, viewer) and not hidden(world, plain, viewer), name
        with open_uow(world.db, readonly=True) as uow, cf.use_viewer(viewer):
            conn = uow.conn()
            assert queries.record_history(uow, secret) == queries.record_history(uow, ghost), name
            assert queries.get_record_by_id(uow, secret) is None
            with pytest.raises(RecordNotFoundError) as caught:
                cf.require_visible(conn, secret, viewer)
            assert str(caught.value) == f"no record {secret!r}"
            assert queries.get_record_by_id(uow, ghost) is None
            shown = {e.event_id for e in cf.filter_events(conn, events, viewer)}
            assert not own & shown, name
            assert cf.hidden_row_ids(conn, rows, viewer) & own == own, name
        assert listing(world, viewer) == ["200-1045-02", "6-P-200"], name
    for name, viewer in READERS.items():
        assert not hidden(world, secret, viewer), name
        assert listing(world, viewer) == ["200-1045-01", "200-1045-02", "6-P-200"], name
        with open_uow(world.db, readonly=True) as uow:
            shown = {e.event_id for e in cf.filter_events(uow.conn(), events, viewer)}
            assert own <= shown, name
    assert plain


def test_the_hidden_filter_runs_before_limit_and_before_a_count(world: ItemWorld) -> None:
    line = world.item("L-1", "piping.line")
    for n in range(1, 5):
        world.set_class(world.item(f"A-{n}", "piping.line"), "restricted")  # sorts before B
    for n in range(1, 4):
        world.item(f"B-{n}", "piping.line")
    for name, viewer in LOWS.items():
        assert listing(world, viewer, limit=2) == ["B-1", "B-2"], name
        with open_uow(world.db, readonly=True) as uow:
            clause, params = cf.not_hidden("r.id", viewer)
            counted = (
                uow.conn()
                .execute(text(f"SELECT COUNT(*) FROM cur_techreg_item r WHERE {clause}"), params)
                .scalar_one()
            )
        assert counted == 4, name  # L-1 and the three B items
    assert listing(world, CLEARED, limit=2) == ["A-1", "A-2"]
    assert line


def test_everything_made_under_a_restricted_item_is_restricted_and_hidden(world: ItemWorld) -> None:
    line = world.item("6-P-200", "piping.line")
    iso = world.item("200-1045-01", "piping.iso", line)
    world.set_class(iso, "restricted")
    weld = world.create("dora", item_type="piping.weld", pack=PACK, parent_id=iso)
    for name, viewer in LOWS.items():
        assert hidden(world, weld.stream_id, viewer), name
        assert listing(world, viewer) == ["6-P-200"], name
    assert not hidden(world, weld.stream_id, CLEARED)
    assert not hidden(world, weld.stream_id, ADMIN)
    # the allocation of the weld's number names the weld, so it is hidden with it
    rows = world.rows("SELECT event_id, stream_id, stream_type, event_type, payload FROM events")
    allocated = {r["event_id"] for r in rows if r["event_type"] == "Numbering.Allocated"}
    assert len(allocated) == 1
    with open_uow(world.db, readonly=True) as uow:
        for name, viewer in LOWS.items():
            assert cf.hidden_row_ids(uow.conn(), rows, viewer) >= allocated, name
        assert not cf.hidden_row_ids(uow.conn(), rows, CLEARED) & allocated


def test_an_item_with_no_class_is_internal_and_a_bogus_or_privileged_one_is_hidden_from_all(
    world: ItemWorld,
) -> None:
    open_item = world.item("6-P-200", "piping.line")
    privileged = world.item("6-P-201", "piping.line")
    bogus = world.item("6-P-202", "piping.line")
    world.run_sql("UPDATE cur_techreg_item SET class = 'privileged' WHERE id = :i", i=privileged)
    world.run_sql("UPDATE cur_techreg_item SET class = 'secret' WHERE id = :i", i=bogus)
    assert world.item_row(open_item)["class"] is None
    for viewer in (*LOWS.values(), CLEARED, ADMIN):  # the register has no clearance table
        assert not hidden(world, open_item, viewer)
        assert hidden(world, privileged, viewer) and hidden(world, bogus, viewer)


def test_an_item_whose_row_is_missing_is_hidden(world: ItemWorld) -> None:
    line = world.item("6-P-200", "piping.line")
    world.run_sql("DELETE FROM cur_techreg_item WHERE id = :i", i=line)
    for viewer in (*LOWS.values(), CLEARED, ADMIN):
        assert hidden(world, line, viewer)


def test_a_reader_who_cannot_read_a_restricted_item_cannot_tell_it_from_a_missing_one(
    world: ItemWorld,
) -> None:
    from tl_core.services.errors import DuplicateKeyError

    line = world.item("6-P-200", "piping.line")
    secret = world.item("200-1045-01", "piping.iso", line)
    world.set_class(secret, "restricted")
    ghost = new_ulid()
    texts = set()
    for parent in (secret, ghost):  # as a parent
        with pytest.raises(RecordNotFoundError) as caught:
            world.create("uma", item_type="piping.weld", pack=PACK, parent_id=parent)
        texts.add(str(caught.value))
    assert texts == {"parent not found"}
    taken = world.item("200-1045-02", "piping.iso", line)  # a key, as the key of a visible item
    keys = set()
    for key in ("200-1045-01", "200-1045-02"):
        with pytest.raises(DuplicateKeyError) as caught:
            world.item(key, "piping.iso", line)
        keys.add(str(caught.value))
    assert keys == {"key not available"} and taken
