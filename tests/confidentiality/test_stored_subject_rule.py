"""P2-HSQL-B: the hidden statement follows ``cur_core_subject``, and a record on the way with no
stored row is hidden from everyone.

The world is the hand-written one of ``test_hidden_sql_equal_old``, all of it readable by every
viewer along the chains used here: ``wo_int`` is about ``lab_int``, which is about ``c_int``; a
constraint on ``wo_int`` follows ``wo_int`` and ``lab_int`` and ends at ``c_int``. A row is deleted
and every read path is asked, as each kind of viewer. Only a constraint's own row in the stored
table is not looked up (its subject is in ``cur_core_constraint``).
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Connection, text
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core import confidentiality as cf
from tl_core.modules import use_modules
from tl_core.projection.subject import subject_drift
from tl_core.schema_provider import use_provider
from tl_core.services.errors import RecordNotFoundError
from tl_mod_forms.module import FORMS_COMMANDS
from tl_testkit.forms.forms_world import SCOPE as FORMS_SCOPE
from tl_testkit.forms.forms_world import World, answer
from tl_testkit.permits.permit_world import shared_provider

from tests.confidentiality.test_hidden_sql_equal_old import (
    SCOPE,
    VIEWERS,
    Row,
    _required,  # pyright: ignore[reportPrivateUsage]
    build_world,
    ids_of,
    old_hidden_sql,
    world_rows,
)

EXTRA: list[Row] = [("con_wo_int", "core.Constraint", {"subject_id": "wo_int"})]
#: The record whose row is deleted: the records then hidden from everyone who could read them.
CASES = {
    "its own": ("wo_int", {"wo_int", "con_wo_int"}),
    "its subject": ("lab_int", {"lab_int", "wo_int", "con_wo_int"}),
    "the end of a chain": ("c_int", {"c_int", "lab_int", "wo_int", "con_wo_int"}),
}
CHAIN = ["c_int", "lab_int", "wo_int", "con_wo_int"]


def _put(conn: Connection, table: str, count: int, **cols: Any) -> None:
    kinds = _required(conn, table)
    make = {"int": count, "text": f"p{count}", "when": "2026-11-01T00:00:00+00:00"}
    values = {name: make[kind] for name, kind in kinds.items()}
    values.update(cols)
    names = ", ".join(values)
    marks = ", ".join(f":{name}" for name in values)
    conn.execute(text(f"INSERT INTO {table} ({names}) VALUES ({marks})"), values)


@pytest.fixture
def world(new_db: Callable[[], DbTarget]) -> tuple[DbTarget, list[str]]:
    target = new_db()
    create_schema(target)
    with open_uow(target) as uow:
        conn = uow.conn()
        ids = build_world(conn, [*world_rows(), *EXTRA])
        # a link, a file and a feed item about each record of the chain
        for n, rid in enumerate(CHAIN):
            _put(conn, "cur_links", n, link_id=f"ln-{rid}", from_id=rid, to_id="other_2")
            _put(conn, "cur_files", n, file_id=f"fl-{rid}", record_id=rid)
            _put(conn, "cur_feed_tags", n, item_id=f"fd-{rid}", kind="record", record_id=rid)
    return target, ids


def _delete_row(target: DbTarget, record_id: str) -> None:
    with open_uow(target) as uow:
        found = uow.conn().execute(
            text("DELETE FROM cur_core_subject WHERE id = :i RETURNING id"), {"i": record_id}
        )
        assert found.all(), "the record had a stored row"


def _paths(conn: Connection, ids: list[str], viewer: cf.Viewer) -> dict[str, set[str]]:
    """The records each read path keeps from ``viewer``, asked about the whole world."""
    every = set(ids)
    listed = ids_of(conn, cf.hidden_sql(viewer), viewer)
    rows_sql = "SELECT id FROM cur_core_record WHERE scope = :scope ORDER BY id"
    out = {"statement": listed, "hidden_among": cf.hidden_among(conn, ids, viewer)}
    out["is_hidden"] = {i for i in CHAIN if cf.is_hidden(conn, i, viewer)} | (listed - set(CHAIN))
    for limit in (len(ids), cf.PAGE_ROWS_MAX + 1):
        got = cf.visible_rows(conn, rows_sql, {"scope": SCOPE}, limit=limit, viewer=viewer)
        out[f"visible_rows {limit}"] = every - {str(r.id) for r in got}
    for path, prefix, kind in (
        ("events", "", "core.Record"),
        ("link events", "ln-", "core.Link"),
        ("file events", "fl-", "core.File"),
        ("feed events", "fd-", "core.FeedItem"),
    ):
        streams = [(prefix + r, kind) for r in CHAIN]
        hidden = cf.hidden_event_streams(conn, streams, viewer)
        out[path] = {s.removeprefix(prefix) for s in hidden} | (listed - set(CHAIN))
    clause, params = cf.not_hidden("f.record_id", viewer)
    shown = conn.execute(text(f"SELECT f.record_id FROM cur_files f WHERE {clause}"), params)
    out["file list"] = (set(CHAIN) - {str(r[0]) for r in shown}) | (listed - set(CHAIN))
    clause, params = cf.not_hidden_item("t.item_id", viewer)
    shown = conn.execute(text(f"SELECT t.record_id FROM cur_feed_tags t WHERE {clause}"), params)
    out["feed list"] = (set(CHAIN) - {str(r[0]) for r in shown}) | (listed - set(CHAIN))
    clause, params = cf.not_hidden_each("l.from_id", viewer)
    shown = conn.execute(text(f"SELECT l.from_id FROM cur_links l WHERE {clause}"), params)
    out["link list"] = (set(CHAIN) - {str(r[0]) for r in shown}) | (listed - set(CHAIN))
    return out


@pytest.mark.parametrize("case", sorted(CASES))
@pytest.mark.parametrize("who", sorted(VIEWERS))
def test_a_record_on_the_way_without_its_row_is_hidden_on_every_path(
    world: tuple[DbTarget, list[str]], who: str, case: str
) -> None:
    target, ids = world
    viewer = VIEWERS[who]
    deleted, gone = CASES[case]
    with open_uow(target, readonly=True) as uow:
        before = ids_of(uow.conn(), cf.hidden_sql(viewer), viewer)
    assert not before & set(CHAIN), "the chain is readable by everyone to start with"
    _delete_row(target, deleted)
    with open_uow(target, readonly=True) as uow:
        conn = uow.conn()
        listed = ids_of(conn, cf.hidden_sql(viewer), viewer)
        assert listed & set(CHAIN) == gone and before <= listed
        if deleted != "c_int":  # many other records end at c_int and are about it one hop away
            assert listed == before | gone
        for path, hidden in _paths(conn, ids, viewer).items():
            assert hidden == listed, path
        with cf.use_viewer(viewer):
            for record_id in sorted(gone):
                with pytest.raises(RecordNotFoundError, match=f"no record '{record_id}'"):
                    cf.require_visible(conn, record_id)
        with cf.system_view():
            assert cf.hidden_sql() is None
            assert not cf.hidden_among(conn, ids)


@pytest.mark.parametrize("who", sorted(VIEWERS))
def test_a_missing_row_hides_with_no_confidential_source_installed(
    world: tuple[DbTarget, list[str]], who: str
) -> None:
    target, ids = world
    viewer = VIEWERS[who]
    _delete_row(target, "other_1")
    with use_modules([]), open_uow(target, readonly=True) as uow:
        sql = cf.hidden_sql(viewer)
        assert sql is not None
        assert ids_of(uow.conn(), sql, viewer) == {"other_1"}
        assert cf.hidden_among(uow.conn(), ids, viewer) == {"other_1"}


@pytest.mark.parametrize("who", sorted(VIEWERS))
def test_a_record_of_an_absent_modules_type_is_the_one_difference(
    new_db: Callable[[], DbTarget], who: str
) -> None:
    """The one allowed difference from the old statement (T, F1): the projector writes no row for a
    type whose module is not installed, so such a record is hidden from everyone."""
    target = new_db()
    create_schema(target)
    absent: Row = ("gone_1", "absent.Thing", {})
    with open_uow(target) as uow:
        ids = build_world(uow.conn(), [*world_rows(), absent])
    viewer = VIEWERS[who]
    with open_uow(target, readonly=True) as uow:
        conn = uow.conn()
        old = ids_of(conn, old_hidden_sql(viewer), viewer)
        new = ids_of(conn, cf.hidden_sql(viewer), viewer)
        assert "gone_1" not in old and new == old | {"gone_1"}
        assert cf.hidden_among(conn, ids, viewer) == new


@pytest.mark.parametrize("who", sorted(VIEWERS))
def test_a_constraint_without_its_constraint_row_is_hidden_on_every_path(
    world: tuple[DbTarget, list[str]], who: str
) -> None:
    """Without the row the constraint would be its own subject, which everyone reads."""
    target, ids = world
    viewer = VIEWERS[who]
    with open_uow(target, readonly=True) as uow:
        before = ids_of(uow.conn(), cf.hidden_sql(viewer), viewer)
    assert "con_wo_int" not in before
    with open_uow(target) as uow:
        uow.conn().execute(text("DELETE FROM cur_core_constraint WHERE id = 'con_wo_int'"))
    with open_uow(target, readonly=True) as uow:
        conn = uow.conn()
        for path, hidden in _paths(conn, ids, viewer).items():
            assert hidden == before | {"con_wo_int"}, path
        with cf.system_view():
            assert not cf.hidden_among(conn, ids)


def test_a_constraints_own_stored_row_is_not_looked_up(
    world: tuple[DbTarget, list[str]],
) -> None:
    target, ids = world
    _delete_row(target, "con_wo_int")
    with open_uow(target, readonly=True) as uow:
        assert "con_wo_int" not in cf.hidden_among(uow.conn(), ids, cf.LOWEST)


def test_the_check_names_a_constraint_without_its_constraint_row(
    world: tuple[DbTarget, list[str]],
) -> None:
    target, _ = world
    with open_uow(target) as uow:
        conn = uow.conn()
        conn.execute(text("DELETE FROM cur_core_constraint WHERE id = 'con_wo_int'"))
        conn.execute(text("DELETE FROM cur_core_subject WHERE id = 'con_wo_int'"))
        found = [d for d in subject_drift(conn) if d.record_id == "con_wo_int"]
        assert [d.reason for d in found] == ["no row in cur_core_constraint: full rebuild needed"]


def test_the_check_finds_a_stored_subject_that_differs(world: tuple[DbTarget, list[str]]) -> None:
    target, _ = world
    with open_uow(target) as uow:
        conn = uow.conn()
        assert "wo_int" not in {d.record_id for d in subject_drift(conn)}
        conn.execute(text("UPDATE cur_core_subject SET subject_id = 'c_res' WHERE id = 'wo_int'"))
        found = [d for d in subject_drift(conn) if d.record_id == "wo_int"]
        assert [(d.stored, d.declared) for d in found] == [("c_res", "lab_int")]


@pytest.mark.parametrize("sent", [False, True], ids=["draft", "resubmission"])
def test_a_changed_subject_hides_the_form_in_the_same_transaction(
    tmp_path: Path, sent: bool
) -> None:
    """A submission's subject is the one link a command changes: a save of a draft, or the
    resubmission of a returned form. A reader without clearance for the new subject loses the form
    before the transaction ends. A draft is read by its author alone, so there the reader is the
    author at the lowest level."""
    db = tmp_path / "tl.db"
    create_schema(db)
    w = World(db)
    w.people()
    with use_provider(shared_provider()):
        x = w.record("awp.IWP", "OPEN-1")
        secret = w.hidden_record()
        tpl = w.template()
        if sent:
            made = w.submit("dora", tpl, subject_id=x, answers=[answer("topic", "sent")])
            w.call("bea", "ReturnFormSubmission", submission_id=str(made.stream_id), note="Redo")
            reader = cf.Viewer(actor="user:rob", level=0, account="user:rob")
            name = "SubmitForm"
        else:
            made = w.save("dora", tpl, subject_id=x)
            reader = cf.Viewer(actor="user:dora", level=0, account="user:dora")
            name = "SaveFormDraft"
        sub = str(made.stream_id)
        cmd = w.command(
            "dora", name, FORMS_SCOPE, draft_id=sub, subject_id=secret,
            answers=[answer("topic", "redo")],
        )  # fmt: skip
        handler = next(c.handler for c in FORMS_COMMANDS if c.model.__name__ == name)
        with open_uow(db) as uow:
            conn = uow.conn()
            assert not cf.is_hidden(conn, sub, reader)
            with cf.use_viewer(cf.viewer_for_actor(conn, "user:dora")):
                handler(uow, cmd)
            assert cf.is_hidden(conn, sub, reader)
