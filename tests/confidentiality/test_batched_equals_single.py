"""P2-UX2-TW1: asking about many streams or events at once answers what asking about each one does.

``hidden_event_streams`` and ``hidden_event_ids`` ask the database once per page (the records the
streams are about, then every record named in a payload); the reference here asks the single-item
way (``is_hidden`` of each record a stream is about, one event at a time). A world of hidden,
readable and missing records is read as each kind of viewer, on SQLite and on Postgres, and the
answers must be equal: nothing widened, nothing dropped, a missing id never hidden.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pytest
from sqlalchemy import Connection, text
from test_hidden_sql_equal_old import (
    SCOPE,
    VIEWERS,
    _required,  # pyright: ignore[reportPrivateUsage]
    build_world,
    world_rows,
)
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core import confidentiality as cf
from tl_core.confidentiality import Viewer

#: ULID-shaped ids, the only ones a payload scan sees: a readable, a restricted and a privileged
#: correspondence item, a restricted document
U_INT, U_RES, U_PRIV, U_DOC = (f"{'0' * 22}A00{n}" for n in range(1, 5))
#: form templates, one a viewer below restricted may not read, one anyone may
T_RES, T_INT = (f"{'0' * 22}B00{n}" for n in range(1, 3))
EXTRA = [
    (U_INT, "correspondence.Correspondence", {"confidentiality": "internal"}),
    (U_RES, "correspondence.Correspondence", {"confidentiality": "restricted"}),
    (U_PRIV, "correspondence.Correspondence", {"confidentiality": "privileged"}),
    (U_DOC, "documents.Document", {"confidentiality": "restricted"}),
]
#: records of the world (hidden for some viewers, readable for others) and one that is missing
MIXED = ("c_int", "c_res", "c_priv", "d_int", "d_res", "d_priv", "wo_res", "f_own_res", "other_1")
MISSING = f"{'0' * 22}ZZZZ"
TEMPLATES = {T_RES: "restricted", T_INT: "internal"}
RECORDS = (*MIXED, U_INT, U_RES, U_PRIV, U_DOC, MISSING)

About = dict[str, tuple[str, list[str]]]  # stream id -> (stream type, the records it is about)


@dataclass
class Ev:
    event_id: str
    stream_id: str
    stream_type: str
    event_type: str
    payload: Any


def _put(conn: Connection, table: str, cols: dict[str, Any], n: int) -> None:
    required = _required(conn, table)
    make = {"int": n, "text": f"y{n}", "when": "2026-11-01T00:00:00+00:00"}
    values = {name: make[kind] for name, kind in required.items()}
    values.update(cols)
    names = ", ".join(values)
    marks = ", ".join(f":{k}" for k in values)
    conn.execute(text(f"INSERT INTO {table} ({names}) VALUES ({marks})"), values)


def _streams(conn: Connection) -> About:
    """Write one file, feed item, enrichment value and invocation for each record, and a link for
    each pair of records; return what each stream is about."""
    about: About = {}
    n = 0
    for rid in RECORDS:
        n += 1
        about[rid] = ("core.Record", [rid])
        about[f"thread:{rid}"] = ("core.Thread", [rid])  # a record's thread is as hidden as it
        _put(conn, "cur_files", {"file_id": f"file_{rid}", "scope": SCOPE, "record_id": rid}, n)
        about[f"file_{rid}"] = ("core.File", [rid])
        tag = {"tag_row_id": f"tag_{rid}", "item_id": f"item_{rid}", "scope": SCOPE}
        _put(conn, "cur_feed_tags", {**tag, "kind": "record", "record_id": rid}, n)
        about[f"item_{rid}"] = ("core.FeedItem", [rid])
        value = {"value_id": f"val_{rid}", "scope": SCOPE, "target_id": rid, "confidence": 0.5}
        _put(conn, "cur_enrichment_value", value, n)
        about[f"val_{rid}"] = ("core.Enrichment", [rid])
        run = {"target_id": f"tg_{rid}", "invocation_id": f"inv_{rid}", "record_id": rid}
        _put(conn, "cur_action_invocation_target", run, n)
        about[f"inv_{rid}"] = ("core.Invocation", [rid])
    for i, a in enumerate(RECORDS):  # every pair of a hidden, a readable and a missing end
        for j, b in enumerate(RECORDS):
            n += 1
            link = {"link_id": f"link_{i}_{j}", "scope": SCOPE, "from_id": a, "to_id": b}
            _put(conn, "cur_links", link, n)
            about[f"link_{i}_{j}"] = ("core.Link", [a, b])
    # a link whose ends are no records, and a tag of another kind on a hidden record
    _put(conn, "cur_links", {"link_id": "link_none", "from_id": "x1", "to_id": "x2"}, n + 1)
    about["link_none"] = ("core.Link", [])
    tag = {"tag_row_id": "tag_user", "item_id": "item_user", "scope": SCOPE}
    _put(conn, "cur_feed_tags", {**tag, "kind": "person", "record_id": "c_res"}, n + 2)
    about["item_user"] = ("core.FeedItem", [])
    return about


def _events() -> list[Ev]:
    out: list[Ev] = []
    for stream_type in ("numbering.Counter", "core.Proposal", "core.Note"):
        for names in (
            [T_RES],
            [T_INT],
            [T_RES, MISSING],
            [T_INT, U_INT],
            [],
            [U_INT],
            [U_RES],
            [U_PRIV, MISSING],
            [U_DOC, U_INT],
            [MISSING],
            [U_INT, MISSING],
        ):
            n = len(out) + 1
            payload = {"keys": [{"id": i} for i in names], "n": n}
            out.append(Ev(f"ev{n}", f"s{n}", stream_type, "X.Y", payload))
    return out


@pytest.fixture
def world(new_db: Callable[[], DbTarget]) -> tuple[DbTarget, About]:
    target = new_db()
    create_schema(target)
    with open_uow(target) as uow:
        build_world(uow.conn(), [*world_rows(), *EXTRA])
        about = _streams(uow.conn())
        for n, (tid, cls) in enumerate(TEMPLATES.items(), start=900):
            row = {"id": tid, "scope": SCOPE, "answer_class": cls}
            _put(uow.conn(), "cur_forms_template", row, n)
    return target, about


@pytest.mark.parametrize("who", sorted(VIEWERS))
def test_streams_asked_at_once_are_the_streams_asked_one_by_one(
    world: tuple[DbTarget, About], who: str
) -> None:
    target, about = world
    viewer: Viewer = VIEWERS[who]
    with open_uow(target, readonly=True) as uow:
        conn = uow.conn()
        pairs = [(sid, kind) for sid, (kind, _) in sorted(about.items())]
        batched = cf.hidden_event_streams(conn, pairs, viewer)
        # one at a time (a read-only pass remembers answers: each record is asked once)
        single: set[str] = set()
        with cf.remembered():
            for pair in pairs:
                single |= cf.hidden_event_streams(conn, [pair], viewer)
        assert batched == single
        # what each stream is about decides it, by the single-record question
        with cf.remembered():
            by_record = {
                sid
                for sid, (_, records) in about.items()
                if any(cf.is_hidden(conn, r, viewer) for r in records)
            }
        assert batched == by_record
        assert not {s for s in batched if about[s][1] == [MISSING]}
        if who == "lowest":  # the world is rich enough: hidden and readable both come back
            assert {"c_res", "link_1_5", "file_d_res", "item_c_priv", "inv_wo_res"} <= batched
            assert {"thread:c_res", "thread:d_priv"} <= batched  # a hidden record's thread
            assert not batched & {"thread:c_int", f"thread:{MISSING}"}  # a readable, a missing
            assert not batched & {"c_int", "link_0_0", "file_other_1", "link_none", "item_user"}


@pytest.mark.parametrize("who", sorted(VIEWERS))
def test_events_asked_at_once_are_the_events_asked_one_by_one(
    world: tuple[DbTarget, About], who: str
) -> None:
    target, _ = world
    viewer: Viewer = VIEWERS[who]
    events = _events()
    with open_uow(target, readonly=True) as uow:
        conn = uow.conn()
        batched = cf.hidden_event_ids(conn, events, viewer)
        single: set[str] = set()
        with cf.remembered():
            for e in events:
                single |= cf.hidden_event_ids(conn, [e], viewer)
        assert batched == single
        with cf.remembered():
            for e in events:  # a missing id alone hides nothing; a hidden one hides its event
                names = {i["id"] for i in e.payload["keys"]}
                scanned = e.stream_type in cf.SCANNED_STREAM_TYPES
                expect = scanned and any(cf.is_hidden(conn, i, viewer) for i in names)
                # a proposal naming a template whose answer class is above the viewer is hidden
                expect = expect or (
                    e.stream_type == "core.Proposal"
                    and any(TEMPLATES.get(i) == "restricted" and viewer.level < 1 for i in names)
                )
                assert (e.event_id in batched) == expect, (who, e)
        if who == "lowest":
            assert batched and len(batched) < len(events)
            # the proposals that name only a template show the rule alone decides them
            alone = {e.event_id: e for e in events if e.stream_type == "core.Proposal"}
            assert any(
                e.event_id in batched and {i["id"] for i in e.payload["keys"]} <= set(TEMPLATES)
                for e in alone.values()
            )


def test_one_hidden_id_among_readable_ones_hides_only_itself(
    world: tuple[DbTarget, About],
) -> None:
    """An id asked about twice is not lost, an empty or missing one is not hidden."""
    target, _ = world
    with open_uow(target, readonly=True) as uow:
        streams = [
            ("c_int", "x"),
            ("c_res", "x"),
            ("c_res", "x"),
            (U_RES, "x"),
            (MISSING, "x"),
            ("", "x"),
        ]
        got = cf.hidden_event_streams(uow.conn(), streams, VIEWERS["lowest"])
        assert got == {"c_res", U_RES}
