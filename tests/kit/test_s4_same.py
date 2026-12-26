"""S4, S8: the kit's reads and ``tl_mod_scaffold.views`` answer what the hand-written views did.

The answers of the hand-written views were recorded (``s8_oracle``); both are compared with them.
"""

from __future__ import annotations

import csv
import io
import json
from dataclasses import asdict, replace
from datetime import date, timedelta
from typing import Any

import pytest
from sqlalchemy import Connection, event, text
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.kit import reads
from tl_mod_scaffold import _kit, views
from tl_testkit.scaffold.scaffold_world import SCOPE, World
from tl_testkit.subjects import fill_subjects

from tests.kit import s8_oracle as s8
from tests.kit.s8_oracle import every_value_used  # noqa: F401

KIT = _kit.KIT
RECORD = KIT.record("Scaffold")
#: kit row name -> the oracle's field: the names are the same, mapped once here.
ROW = ("id", *views.EXPORT_COLUMNS)
CHILD = ("key", "inspected_on", "inspector", "result", "tag", "note")
STATES = RECORD.states
TAGS = ("green", "yellow", "red")


def _to(world: World, state: str, *, title: str, request: str | None = None) -> str:
    """A scaffold in ``state``, made by the hand-written module's commands."""
    rid = request or world.request()
    made = str(
        world.call("uma", "RegisterScaffold", request_id=rid, title=title).stream_id  # type: ignore[attr-defined]
    )
    if state == "Requested":
        return made
    if state == "Removed":
        world.call("uma", "RemoveScaffold", scaffold=made, reason="withdrawn")
        return made
    world.call("uma", "DesignScaffold", scaffold=made)
    if state == "Designed":
        return made
    world.call("uma", "ErectScaffold", scaffold=made)
    if state == "Erecting":
        return made
    world.call("sue", "TagScaffoldGreen", scaffold=made, note="=fine")
    if state == "Inspected":
        return made
    if state == "Modify":
        world.call("uma", "ModifyScaffold", scaffold=made, reason="+wider")
    elif state == "In Use":
        world.call("uma", "ReleaseScaffold", scaffold=made)
    else:
        world.call("uma", "DismantleScaffold", scaffold=made, reason="done")
    return made


def _build(world: World) -> list[str]:
    """About thirty scaffolds: every state, every tag, different due dates, one hidden."""
    secret = world.hidden_record()
    made: list[str] = []
    titles = ("Scaffold A", "=HYPERLINK(1)", "-minus", "@at")
    for n in range(28):
        state = STATES[n % len(STATES)]
        made.append(_to(world, state, title=titles[n % len(titles)]))
    for result, n in (("conditional", 3), ("fail", 4), ("fail", 11)):
        world.call("uma", "InspectScaffold", scaffold=made[n], result=result, note="look")
    today = date.today()
    with open_uow(world.db) as uow:
        conn = uow.conn()
        for n, scaffold in enumerate(made):
            conn.execute(
                text(
                    "UPDATE cur_scaffold_scaffold SET next_due_on = :due WHERE id = :id "
                    "AND next_due_on IS NOT NULL"
                ),
                {"due": (today + timedelta(days=(n % 5) - 2)).isoformat(), "id": scaffold},
            )
        for n in (5, 12, 20):  # served record restricted: hidden from the lowest viewer
            conn.execute(
                text("UPDATE cur_scaffold_scaffold SET for_record_id = :f WHERE id = :id"),
                {"f": secret, "id": made[n]},
            )
        fill_subjects(conn, [made[n] for n in (5, 12, 20)])
    return made


@pytest.fixture
def built(world: World) -> World:
    made = _build(world)
    world.ids = {sid: f"<made{n}>" for n, sid in enumerate(made)}  # type: ignore[attr-defined]
    return world


def _viewers(world: World) -> list[cf.Viewer]:
    with open_uow(world.db, readonly=True) as uow:
        return [cf.LOWEST, cf.viewer_for_actor(uow.conn(), "user:dora")]


def _row(row: dict[str, Any]) -> dict[str, Any]:
    return {name: row[name] for name in ROW}


def _list(conn: Connection, viewer: cf.Viewer, **kw: Any) -> reads.KitPage:
    kw.setdefault("today", date.today().isoformat())
    return reads.list_register(conn, RECORD, SCOPE, viewer=viewer, **kw)


CHOICES = [
    (state, tag, overdue)
    for state in (None, *STATES)
    for tag in (None, *TAGS)
    for overdue in (False, True)
]
PAGES = ((5, 0), (5, 5), (7, 21), (0, 0), (10_000, 3), (3, -1))


def _named(world: World, row: dict[str, Any]) -> dict[str, Any]:
    """A row with its id as the number of its creation and its days as distances from today."""
    ids = world.ids  # type: ignore[attr-defined]
    return s8.Ids().map({**row, "id": ids[row["id"]]})


def _page(world: World, total: int, rows: list[dict[str, Any]]) -> list[Any]:
    return [total, [_named(world, r) for r in rows]]


def _keys(total: int, rows: list[dict[str, Any]]) -> list[Any]:
    return [total, [r["key"] for r in rows]]


def _views_page(page: views.ScaffoldPage) -> tuple[int, list[dict[str, Any]]]:
    return page.total, [asdict(r) for r in page.rows]


def _kit_page(page: reads.KitPage) -> tuple[int, list[dict[str, Any]]]:
    return page.total, [_row(r) for r in page.rows]


def _asked(state: str | None, tag: str | None, overdue: bool) -> dict[str, str]:
    filters = {"overdue": "true" if overdue else "false"}
    if state is not None:
        filters["state"] = state
    if tag is not None:
        filters["tag"] = tag
    return filters


def test_every_filter_alone_and_combined(built: World) -> None:
    today = date.today().isoformat()
    with open_uow(built.db, readonly=True) as uow:
        conn = uow.conn()
        for viewer in _viewers(built):
            old: list[Any] = []
            new: list[Any] = []
            for state, tag, overdue in CHOICES:
                got = _list(conn, viewer, filters=_asked(state, tag, overdue), today=today)
                want = views.scaffold_list(
                    conn,
                    SCOPE,
                    state=state,
                    tag=tag,
                    overdue=overdue,
                    today=today,
                    viewer=viewer,
                )
                old.append(_keys(*_views_page(want)))
                new.append(_keys(*_kit_page(got)))
            full = _page(built, *_views_page(views.scaffold_list(conn, SCOPE, viewer=viewer)))
            s8.expect("s4_filters", [old, full])
            assert new == old
            assert _page(built, *_kit_page(_list(conn, viewer))) == full
        lowest, cleared = _viewers(built)
        assert _list(conn, cleared).total == 28
        assert _list(conn, lowest).total == 25


def test_paging_the_due_list_and_the_exports(built: World) -> None:
    today = date.today().isoformat()
    with open_uow(built.db, readonly=True) as uow:
        conn = uow.conn()
        for viewer in _viewers(built):
            for limit, offset in PAGES:
                got = _list(conn, viewer, limit=limit, offset=offset)
                want = views.scaffold_list(conn, SCOPE, limit=limit, offset=offset, viewer=viewer)
                old = _keys(*_views_page(want))
                s8.expect("s4_paging", old)
                assert _keys(*_kit_page(got)) == old
            for when in (today, "2000-01-01", "2999-01-01"):
                due = _list(conn, viewer, list_name="due", today=when)
                oracle = [asdict(r) for r in views.due_list(conn, SCOPE, when, viewer=viewer)]
                old = _page(built, len(oracle), oracle)
                s8.expect("s4_due", old)
                assert _page(built, *_kit_page(due)) == old
            page = _list(conn, viewer)
            oracle_rows = views.scaffold_list(conn, SCOPE, viewer=viewer).rows
            names = [c.name for c in RECORD.columns]
            twelve = list(views.EXPORT_COLUMNS)

            got_csv = list(csv.reader(io.StringIO(reads.export_register(RECORD, page, "csv"))))
            want_text = views.export_rows(oracle_rows, "csv")
            want_csv = list(csv.reader(io.StringIO(want_text)))
            want_json = views.export_rows(oracle_rows, "jsonl").splitlines()
            s8.expect("s4_export", s8.Ids().map([want_text, want_json]))
            assert got_csv[0] == names
            assert [line[:12] for line in got_csv] == want_csv
            assert any(line[1].startswith("'=") for line in got_csv)

            got_json = reads.export_register(RECORD, page, "jsonl").splitlines()
            assert [list(json.loads(x)) for x in got_json] == [names] * len(oracle_rows)
            assert [{n: json.loads(x)[n] for n in twelve} for x in got_json] == [
                json.loads(x) for x in want_json
            ]


def test_the_detail(built: World) -> None:
    extra = ("inspection_count", "modify_reason", "dismantle_reason", "for_key", "version")
    with open_uow(built.db, readonly=True) as uow:
        conn = uow.conn()
        lowest, cleared = _viewers(built)
        keys = [r["key"] for r in _list(conn, cleared).rows]
        for viewer in (lowest, cleared):
            for key in [*keys, "P123-SCF-9999"]:
                got = reads.read_register(conn, KIT, RECORD, SCOPE, key, viewer=viewer)
                want = views.scaffold_detail(conn, SCOPE, key, viewer=viewer)
                old = None
                if want is not None:
                    old = [
                        _named(built, asdict(want.row)),
                        [getattr(want, n) for n in extra],
                        s8.Ids().map([asdict(i) for i in want.inspections]),
                    ]
                s8.expect("s4_detail", old)
                new = None
                if got is not None:
                    children = got.children["inspections"]
                    new = [
                        _named(built, _row(got.row)),
                        [got.row[n] for n in extra],
                        s8.Ids().map([{n: c[n] for n in CHILD} for c in children]),
                    ]
                assert s8.plain(new) == s8.plain(old), key
        assert reads.read_register(conn, KIT, RECORD, "project:P999", keys[0]) is None


def _count(conn: Connection, run: Any) -> int:
    seen: list[str] = []

    def watch(*args: Any) -> None:
        seen.append(str(args[2]))

    event.listen(conn, "before_cursor_execute", watch)
    try:
        run()
    finally:
        event.remove(conn, "before_cursor_execute", watch)
    return len(seen)


def test_a_page_and_a_detail_run_a_fixed_number_of_statements(built: World) -> None:
    iwp = built.iwp("IWP-9")
    with open_uow(built.db) as uow:  # both reference columns filled on the rows read
        uow.conn().execute(
            text("UPDATE cur_scaffold_scaffold SET for_record_id = :i WHERE for_record_id IS NULL"),
            {"i": iwp},
        )
        fill_subjects(uow.conn())
    with open_uow(built.db, readonly=True) as uow:
        conn = uow.conn()
        lowest = cf.LOWEST
        rows = _list(conn, lowest).rows
        # total, page, one hidden lookup per reference column, one read of the references
        for limit in (3, 25):
            assert _count(conn, lambda limit=limit: _list(conn, lowest, limit=limit)) == 5
        with_children = next(r for r in rows if r["state"] == "Inspected")
        # row, one per child list, one hidden lookup per reference column, one read
        assert (
            _count(
                conn,
                lambda: reads.read_register(
                    conn, KIT, RECORD, SCOPE, with_children["key"], viewer=lowest
                ),
            )
            == 5
        )


@pytest.mark.parametrize(
    ("kw", "message"),
    [
        ({"list_name": "secret-list"}, reads.MSG_LIST),
        ({"filters": {"secret-filter": "x"}}, reads.MSG_FILTER),
        ({"filters": {"state": "secret-state"}}, reads.MSG_CHOICE),
        ({"filters": {"overdue": "secret-yes"}}, reads.MSG_FLAG),
        ({"today": "secret-day"}, reads.MSG_TODAY),
        ({"today": "2026-13-01"}, reads.MSG_TODAY),
        ({"today": "20260101"}, reads.MSG_TODAY),
    ],
)
def test_a_bad_argument_has_a_fixed_text(world: World, kw: dict[str, Any], message: str) -> None:
    with open_uow(world.db, readonly=True) as uow:
        with pytest.raises(ValueError) as refused:
            _list(uow.conn(), cf.LOWEST, **kw)
    assert str(refused.value) == message
    assert refused.value.__context__ is None or refused.value.__suppress_context__


def test_an_unknown_export_format(world: World) -> None:
    page = reads.KitPage(rows=[], total=0)
    with pytest.raises(ValueError, match=reads.MSG_FORMAT):
        reads.export_register(RECORD, page, "xlsx")


def test_empty_values_sort_last_both_ways_and_ties_end_in_the_id(world: World) -> None:
    made = [_to(world, "Requested", title=t) for t in ("b", "a", "a")]
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_scaffold_scaffold SET elevation = :e WHERE id = :i"),
            [{"e": "1", "i": made[0]}, {"e": None, "i": made[1]}, {"e": "2", "i": made[2]}],
        )
    base = RECORD.lists[0]
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        for direction, first in (("asc", [made[0], made[2]]), ("desc", [made[2], made[0]])):
            ordered = replace(RECORD, lists=(replace(base, order=(("elevation", direction),)),))
            got = reads.list_register(conn, ordered, SCOPE, today="2026-01-01")
            assert [r["id"] for r in got.rows] == [*first, made[1]]
        tied = replace(RECORD, lists=(replace(base, order=(("state", "asc"),)),))
        got = reads.list_register(conn, tied, SCOPE, today="2026-01-01")
        assert [r["id"] for r in got.rows] == sorted(made)


def test_the_order_of_every_list_ends_in_the_record_id(world: World) -> None:
    seen: list[str] = []

    def watch(*args: Any) -> None:
        seen.append(str(args[2]))

    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        event.listen(conn, "before_cursor_execute", watch)
        for listing in RECORD.lists:
            _list(conn, cf.LOWEST, list_name=listing.name)
        event.remove(conn, "before_cursor_execute", watch)
    pages = [s for s in seen if "ORDER BY" in s and "LIMIT" in s]
    assert len(pages) == len(RECORD.lists)
    assert all(", r.id LIMIT" in s for s in pages)


def test_a_register_reads_only_records_of_its_type(world: World) -> None:
    _to(world, "Requested", title="a")
    other = replace(RECORD, record_type="scaffold.Other")
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        number = _list(conn, cf.LOWEST).rows[0]["key"]
        got = reads.list_register(conn, other, SCOPE, today="2026-01-01")
        assert (got.total, got.rows) == (0, [])
        assert reads.read_register(conn, KIT, other, SCOPE, number) is None
        assert reads.read_register(conn, KIT, RECORD, SCOPE, number) is not None
