"""G1 (P2-KIT-K1): a register narrowed by the key of a referenced record. The key is read as the
viewer inside the count and the page statement, so an unknown, hidden and other project's key give
the same empty page.
"""

from __future__ import annotations

import re
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import replace
from typing import Any

import pytest
from sqlalchemy import Connection, event, text
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.kit import reads
from tl_core.modules import ModuleLoadError
from tl_mod_scaffold import _kit
from tl_schema.kit.ir import FilterIR, RecordIR, Term
from tl_testkit.scaffold.scaffold_world import SCOPE, World
from tl_testkit.subjects import fill_subjects

SCAFFOLD = _kit.KIT.record("Scaffold")
BY_REQUEST = FilterIR("request_key", "Request", "ref", (Term("typed", "request_id", "eq"),))
BY_SERVED = FilterIR("for_key", "For", "ref", (Term("typed", "for_record_id", "eq"),))
RECORD = replace(SCAFFOLD, filters=(*SCAFFOLD.filters, BY_REQUEST, BY_SERVED))
TODAY = "2999-01-01"
CAP = 20_000
REQUESTS = "cur_requisitions_scaffold_request"
READERS = ("sue", "uma", "vera", "rob", "dora")


def _set(world: World, table: str, column: str, value: str, record: str) -> None:
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text(f"UPDATE {table} SET {column} = :v WHERE id = :i"), {"v": value, "i": record}
        )
        fill_subjects(uow.conn(), [record])


def _scalar(world: World, sql: str, **params: Any) -> Any:
    with open_uow(world.db, readonly=True) as uow:
        return uow.conn().execute(text(sql), params).scalar_one()


def _key(world: World, record: str) -> str:
    return str(_scalar(world, "SELECT key FROM cur_core_record WHERE id = :i", i=record))


def _request_of(world: World, scaffold: str) -> str:
    sql = "SELECT request_id FROM cur_scaffold_scaffold WHERE id = :i"
    return str(_scalar(world, sql, i=scaffold))


def _viewer(world: World, name: str) -> cf.Viewer:
    with open_uow(world.db, readonly=True) as uow:
        return cf.viewer_for_actor(uow.conn(), f"user:{name}")


def _system() -> cf.Viewer:
    with cf.system_view():
        return cf.current_viewer()


def _list(
    world: World,
    filters: dict[str, str] | None,
    viewer: cf.Viewer = cf.LOWEST,
    record: RecordIR = RECORD,
    list_name: str = "all",
) -> reads.KitPage:
    with open_uow(world.db, readonly=True) as uow:
        return reads.list_register(
            uow.conn(),
            record,
            SCOPE,
            today=TODAY,
            list_name=list_name,
            filters=filters,
            viewer=viewer,
        )


@contextmanager
def _statements(monkeypatch: pytest.MonkeyPatch) -> Generator[list[str]]:
    """The text of every statement ``reads`` writes."""
    seen: list[str] = []
    real = reads.text  # pyright: ignore[reportPrivateImportUsage]

    def written(sql: str) -> Any:
        seen.append(sql)
        return real(sql)

    with monkeypatch.context() as patch:
        patch.setattr(reads, "text", written)
        yield seen


def _executed(world: World, filters: dict[str, str] | None) -> int:
    with open_uow(world.db, readonly=True) as uow:
        conn: Connection = uow.conn()
        count = [0]

        def one(*_: Any) -> None:
            count[0] += 1

        event.listen(conn, "before_cursor_execute", one)
        reads.list_register(conn, RECORD, SCOPE, today=TODAY, filters=filters)
        return count[0]


def test_a_key_keeps_what_names_it(world: World) -> None:
    served = world.record("awp.IWP", "IWP-1")
    plain = world.register()
    other = world.register(world.request(for_record_id=served))
    for name, record in (("for_key", served), ("request_key", _request_of(world, other))):
        page = _list(world, {name: _key(world, record)})
        assert (page.total, [r["id"] for r in page.rows]) == (1, [other]), name
    assert _list(world, {"request_key": _key(world, _request_of(world, plain))}).rows[0]["id"] == (
        plain
    )
    both = {"for_key": "IWP-1", "request_key": _key(world, _request_of(world, other))}
    assert _list(world, both).total == 1
    mismatch = {"for_key": "IWP-1", "request_key": _key(world, _request_of(world, plain))}
    assert _list(world, mismatch).total == 0


def test_unknown_hidden_and_another_projects_key_answer_alike(world: World) -> None:
    made = world.register()
    request = _request_of(world, made)
    key = _key(world, request)
    assert _list(world, {"request_key": key}).total == 1
    elsewhere = world.record("awp.IWP", "IWP-9", scope="project:P999")
    _set(world, "cur_scaffold_scaffold", "for_record_id", elsewhere, made)
    assert _list(world, {}).total == 1  # the row itself stays visible
    assert _list(world, {"for_key": "IWP-9"}) == reads.KitPage([], 0)
    assert _list(world, {"for_key": "no-such-key"}) == reads.KitPage([], 0)
    assert _list(world, {"for_key": ""}) == reads.KitPage([], 0)
    # the request now serves a restricted record: hidden, though the scaffold is not
    _set(world, REQUESTS, "for_record_id", world.hidden_record(), request)
    assert _list(world, {}).total == 1
    assert _list(world, {"request_key": key}) == reads.KitPage([], 0)
    assert _list(world, {"request_key": key}, _viewer(world, "dora")).total == 1
    assert _list(world, {"request_key": key}, _system()).total == 1


@pytest.mark.parametrize("name", READERS)
def test_five_readers_get_their_own_rows_and_totals(world: World, name: str) -> None:
    served = world.record("awp.IWP", "IWP-1")
    shown = world.register(world.request(for_record_id=served))
    hidden = world.register(world.request(for_record_id=served))
    _set(world, "cur_scaffold_scaffold", "for_record_id", world.hidden_record(), hidden)
    viewer = _viewer(world, name)
    page = _list(world, {"for_key": "IWP-1"}, viewer)
    assert (page.total, [r["id"] for r in page.rows]) == (1, [shown])
    restricted = _key(world, _served_of(world, hidden))
    page = _list(world, {"for_key": restricted}, viewer)
    expected = [hidden] if name == "dora" else []
    assert (page.total, [r["id"] for r in page.rows]) == (len(expected), expected)


def _served_of(world: World, scaffold: str) -> str:
    sql = "SELECT for_record_id FROM cur_scaffold_scaffold WHERE id = :i"
    return str(_scalar(world, sql, i=scaffold))


def test_the_filter_runs_no_statement_of_its_own(world: World) -> None:
    served = world.record("awp.IWP", "IWP-1")
    world.register(world.request(for_record_id=served))
    assert _executed(world, {"for_key": "IWP-1"}) == _executed(world, None)


@pytest.mark.parametrize("given", [{}, {"tag": "green"}])
def test_without_a_reference_filter_the_text_is_as_before(
    world: World, monkeypatch: pytest.MonkeyPatch, given: dict[str, str]
) -> None:
    world.register()
    viewer = _viewer(world, "uma")
    with _statements(monkeypatch) as seen:
        # the count is the core's own statement: it is written down with those of ``reads``
        monkeypatch.setattr(cf, "text", reads.text)  # pyright: ignore[reportPrivateImportUsage]
        _list(world, given, viewer)
    # PF3: the first statement is the core's bounded count (it only chooses the form of the
    # filter); the page holds the filter (by row, for so few rows) and counts the total itself
    visible = cf.not_hidden_each("r.id", viewer)[0]
    where = (
        "FROM cur_scaffold_scaffold t CROSS JOIN cur_core_record r WHERE r.id = t.id AND "
        "r.scope = :scope AND r.type = :type AND r.voided = :k_no"
    )
    count, page = seen[:2]
    if given:  # the number in the bind name follows the parameters bound before it
        mark = count[count.index(" AND t.tag = :k_") : count.index(" LIMIT ")]
        assert re.fullmatch(r" AND t\.tag = :k_[0-9]+", mark)
        where += mark
    bounded = f"SELECT 1 {where} LIMIT {cf.EACH_ROWS_MAX + 1}"
    assert count == f"SELECT COUNT(*) FROM ({bounded}) AS k_rows"
    head = page[: page.index(" FROM cur_scaffold_scaffold t")]
    assert head.startswith("SELECT r.id, r.version, ")
    assert head.endswith(", COUNT(*) OVER () AS k_total")
    order = " ORDER BY (r.key IS NULL), r.key ASC, r.id LIMIT :k_limit OFFSET :k_offset"
    assert page == f"{head} {where} AND {visible}{order}"


def test_the_hidden_set_is_named_once(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    viewer = _viewer(world, "uma")
    hidden = cf.hidden_sql(viewer)
    assert hidden is not None
    with _statements(monkeypatch) as seen:
        _list(world, {"for_key": "a", "request_key": "b"}, viewer)
    for statement in seen[:2]:
        assert statement.startswith(f"WITH k_hidden(id) AS MATERIALIZED ({hidden}) SELECT ")
        assert statement.count(hidden) == 1
        assert statement.count("NOT IN (SELECT id FROM k_hidden)") == 3
        assert "'a'" not in statement and "'b'" not in statement


def test_nothing_hidden_means_no_set_and_no_test(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _statements(monkeypatch) as seen:
        _list(world, {"for_key": "a"}, _system())
    assert "k_hidden" not in seen[0] + seen[1] and "1 = 1" not in seen[0]


@pytest.mark.parametrize("name", [None, "uma", "dora"])
@pytest.mark.parametrize("list_name", ["all", "due"])
def test_both_statements_stay_under_the_cap_with_every_reference_filter(
    world: World, monkeypatch: pytest.MonkeyPatch, name: str | None, list_name: str
) -> None:
    viewer = cf.LOWEST if name is None else _viewer(world, name)
    given = {"state": "Requested", "tag": "green", "overdue": "true"}
    given |= {"for_key": "a", "request_key": "b"}
    with _statements(monkeypatch) as seen:
        _list(world, given, viewer, list_name=list_name)
    assert max(len(s.encode()) for s in seen[:2]) < CAP


def test_an_unstorable_key_is_an_unknown_value(world: World) -> None:
    for value in ("a\x00b", "\ud800"):
        with pytest.raises(ValueError, match=reads.MSG_CHOICE):
            _list(world, {"for_key": value})


@pytest.mark.parametrize(
    "broken",
    [
        replace(BY_SERVED, terms=(Term("typed", "tag", "eq"),)),
        replace(BY_SERVED, terms=()),
        replace(BY_SERVED, terms=(Term("envelope", "for_record_id", "eq"),)),
        replace(BY_SERVED, kind="choice"),
        replace(BY_SERVED, kind="flag"),
    ],
)
def test_only_a_ref_filter_on_a_reference_key_narrows_by_one(broken: FilterIR) -> None:
    with pytest.raises(ModuleLoadError):
        reads.check_record(replace(SCAFFOLD, filters=(broken,)))
