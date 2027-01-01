# ruff: noqa: F811 - the imported fixture `db` is every test's argument
"""The first text of an edited post stays hidden (ADR-0016, P2-READY S8).

A post that tagged a restricted record and was edited so that it no longer does is readable again.
Its earlier events are not: an event of a post is also hidden when a tag of its *own* payload names
a record the reader may not read. Only the tags count; the body is never looked at.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from sqlalchemy import event, text
from test_hidden_post_links import (
    BLIND,
    CLEARED,
    SCOPE,
    WHO,
    db,  # the fixture
    delivered,
    dispatch,
    item,
    open_record,
    reading,
    set_class,
    subscribe,
    viewer,
)
from tl_adapters.db import DbTarget, make_engine, open_uow
from tl_core import confidentiality as cf
from tl_core.insights import activity
from tl_core.integration.rules.engine import read_outbox
from tl_core.integration.visibility import event_hidden
from tl_core.ledger import Event, NewEvent
from tl_core.services.feed import EditPost, PostToFeed, handle_edit_post, handle_post
from tl_core.services.feed_actions import RetractPost, handle_retract_post
from tl_core.services.idempotency import shown_events
from tl_core.services.queries import record_history
from tl_core.util import new_ulid
from tl_lake import LakeConfig, read_snapshot, sync_lake
from tl_lake.duck import open_lake
from tl_mod_correspondence.handlers.confidentiality import (
    SetCorrespondenceConfidentiality,
    handle_set_confidentiality,
)

POST = "core.ActivityPost"
EVERYONE = (*BLIND, *CLEARED, "system")
__all__ = ["db"]  # the fixture, imported for pytest


def say(db: DbTarget, body: str) -> str:
    with cf.system_view(), open_uow(db) as uow:
        return handle_post(uow, PostToFeed(**WHO, body=body)).stream_id


def edit(db: DbTarget, post_id: str, body: str) -> None:
    with cf.system_view(), open_uow(db) as uow:
        handle_edit_post(uow, EditPost(**WHO, post_id=post_id, body=body))


def stream(db: DbTarget, post_id: str) -> list[Event]:
    with open_uow(db, readonly=True) as uow:
        return uow.ledger.read_stream(post_id)


visible_in_activity = activity._visible  # pyright: ignore[reportPrivateUsage]


def surfaces(db: DbTarget, name: str, post_id: str) -> dict[str, set[str]]:
    """The event ids of the post that each read path shows ``name``."""
    stored = stream(db, post_id)
    with reading(db, name), open_uow(db, readonly=True) as uow:
        conn = uow.conn()
        columns = "event_id, stream_id, stream_type, event_type, payload"
        rows = [
            dict(r)
            for r in conn.execute(
                text(f"SELECT {columns} FROM events WHERE stream_id = :s"), {"s": post_id}
            ).mappings()
        ]
        who = cf.current_viewer()
        outbox = [r for r in read_outbox(conn, 0, 10_000) if r.stream_id == post_id]
        return {
            "events": {e.event_id for e in cf.filter_events(conn, stored)},
            "history": {e.event_id for e in record_history(uow, post_id)},
            "rows": {r["event_id"] for r in rows} - cf.hidden_row_ids(conn, rows),
            "activity": {e.event_id for e in visible_in_activity(conn, stored)},
            "answer": {e.event_id for e in shown_events(conn, stored, who)},
            "own answer": {e.event_id for e in shown_events(conn, stored, who, own=post_id)},
            "automation": {r.event_id for r in outbox if not event_hidden(conn, r, who)},
        }


def assert_seen(
    db: DbTarget,
    post_id: str,
    hidden: set[str],
    names: tuple[str, ...] = EVERYONE,
) -> None:
    """``names`` see every event of the post except those in ``hidden``, on every path."""
    every = {e.event_id for e in stream(db, post_id)}
    for name in names:
        for path, seen in surfaces(db, name, post_id).items():
            assert seen == every - hidden, (name, path)


def assert_split(db: DbTarget, post_id: str, hidden: set[str]) -> None:
    """``hidden`` is absent for the reader without clearance and the agent, and only for them."""
    assert_seen(db, post_id, hidden, BLIND)
    assert_seen(db, post_id, set(), (*CLEARED, "system"))


def shown_post(db: DbTarget, name: str, post_id: str) -> bool:
    """Whether the post as it is today reads as there for ``name``."""
    with reading(db, name), open_uow(db, readonly=True) as uow:
        clause, params = cf.not_hidden_item("CAST(:p AS TEXT)")
        return (
            uow.conn().execute(text(f"SELECT 1 WHERE {clause}"), {"p": post_id, **params}).first()
            is not None
        )


def test_the_first_event_of_a_post_edited_away_from_a_restricted_record(db: DbTarget) -> None:
    subs = subscribe(db)
    _, key = open_record(db, 1)
    _, secret = item(db, "restricted")
    post_id = say(db, f"SECRETWORD on #{secret}")
    edit(db, post_id, f"nothing much on #{key}")
    first, second = (e.event_id for e in stream(db, post_id) if e.stream_id == post_id)
    assert_split(db, post_id, {first})
    for name in EVERYONE:
        assert shown_post(db, name, post_id), name
    dispatch(db)
    for (name, mode), sid in subs.items():
        got = delivered(db, sid) & {first, second}
        assert got == ({second} if name in BLIND else {first, second}), (name, mode)
    with open_uow(db, readonly=True) as uow:
        bodies = (
            uow.conn()
            .execute(
                text("SELECT event_id, body FROM wh_delivery WHERE event_id IN (:a, :b)"),
                {"a": first, "b": second},
            )
            .all()
        )
    for event_id, body in bodies:  # the old text goes out thin, to the cleared only
        assert ("SECRETWORD" in body) is False, event_id
    assert any("nothing much" in body for _, body in bodies)


def bodies(db: DbTarget, event_id: str) -> list[str]:
    with open_uow(db, readonly=True) as uow:
        sql = text("SELECT body FROM wh_delivery WHERE event_id = :e")
        return [str(r[0]) for r in uow.conn().execute(sql, {"e": event_id})]


def test_a_privileged_tag_is_delivered_to_nobody(db: DbTarget) -> None:
    """Also not to an owner who is named on the record (``RESTRICTED_ONLY``)."""
    subscribe(db)
    _, key = open_record(db, 1)
    secret_id, secret = item(db)
    cmd = SetCorrespondenceConfidentiality(
        **{**WHO, "actor": "user:ctl"},
        stream_id=secret_id,
        to_class="privileged",
        reason="test",
        grant=["user:ctl"],
    )
    with cf.use_viewer(viewer(db, "ctl")), open_uow(db) as uow:
        handle_set_confidentiality(uow, cmd)
    post_id = say(db, f"#{secret}")
    edit(db, post_id, f"#{key}")
    first, second = (e.event_id for e in stream(db, post_id)[:2])
    with open_uow(db, readonly=True) as uow:
        assert not cf.is_hidden(uow.conn(), secret_id, viewer(db, "ctl"))
    dispatch(db)
    assert bodies(db, first) == [] and bodies(db, second) != []


def test_a_proposal_that_names_a_restricted_record_goes_thin(db: DbTarget) -> None:
    """Its payload holds the change that was proposed: a cleared owner gets the notice only."""
    subs = subscribe(db)
    _, key = open_record(db, 1)
    restricted_id, _ = item(db, "restricted")
    internal_id, _ = item(db)
    made: dict[str, str] = {}
    for record_id in (restricted_id, internal_id):
        with cf.system_view(), open_uow(db) as uow:
            payload = {
                "proposal_id": (proposal := new_ulid()),
                "tool": "link_records",
                "agent": "agent:bot",
                "summary": f"PROPOSEDWORD {key}",
                "command_type": "AddLink",
                "command": {"from_id": record_id, "to_id": record_id},
            }
            result = uow.append(
                stream_id=proposal,
                stream_type="core.Proposal",
                scope=SCOPE,
                expected_version=0,
                events=[NewEvent(event_type="Proposal.Created", payload=payload)],
                actor="agent:bot",
                source="t",
                correlation_id=proposal,
            )
            made[record_id] = result.events[0].event_id
    dispatch(db)
    for (name, mode), sid in subs.items():
        got = delivered(db, sid)
        assert (made[restricted_id] in got) is (name in CLEARED), (name, mode)
        assert made[internal_id] in got, (name, mode)
    assert not any("PROPOSEDWORD" in b for b in bodies(db, made[restricted_id]))
    assert any("PROPOSEDWORD" in b for b in bodies(db, made[internal_id]))


def test_only_the_middle_event_of_a_post_that_was_restricted_for_a_while(db: DbTarget) -> None:
    _, key = open_record(db, 1)
    _, secret = item(db, "restricted")
    post_id = say(db, f"start #{key}")
    edit(db, post_id, f"middle #{secret}")
    edit(db, post_id, f"end #{key}")
    middle = stream(db, post_id)[1].event_id
    assert_split(db, post_id, {middle})


def test_restricting_after_the_post_hides_the_old_event_and_lowering_returns_it(
    db: DbTarget,
) -> None:
    _, key = open_record(db, 1)
    secret_id, secret = item(db)
    post_id = say(db, f"about #{secret}")
    edit(db, post_id, f"about #{key}")
    first = stream(db, post_id)[0].event_id
    assert_seen(db, post_id, set())
    set_class(db, secret_id, "restricted")
    assert_split(db, post_id, {first})
    set_class(db, secret_id, "internal")
    assert_seen(db, post_id, set())


def test_an_id_typed_in_the_body_says_nothing(db: DbTarget) -> None:
    secret_id, _ = item(db, "restricted")
    for typed in (secret_id, new_ulid()):
        post_id = say(db, f"see {typed}")
        edit(db, post_id, f"see again {typed}")
        assert_seen(db, post_id, set())


def test_open_records_and_a_retracted_post_are_as_before(db: DbTarget) -> None:
    (_, key), (_, other) = open_record(db, 1), open_record(db, 2)
    post_id = say(db, f"#{key}")
    edit(db, post_id, f"#{other}")
    with cf.system_view(), open_uow(db) as uow:
        handle_retract_post(uow, RetractPost(**WHO, post_id=post_id, reason="done"))
    assert len(stream(db, post_id)) == 3
    assert_seen(db, post_id, set())


def test_a_tag_of_another_kind_hides_no_event(db: DbTarget) -> None:
    secret_id, _ = item(db, "restricted")
    tag = {"text": "x", "kind": "topic", "start": 0, "end": 2, "record_id": secret_id}
    fake = SimpleNamespace(event_id="e", stream_id="p", stream_type=POST, event_type="Feed.Posted")
    fake.payload = {"post_id": "p", "body": "#x", "tags": [tag]}
    with reading(db, "bob"), open_uow(db, readonly=True) as uow:
        assert cf.hidden_event_ids(uow.conn(), [fake]) == set()


def test_six_hundred_events_and_no_statement_for_each(db: DbTarget) -> None:
    unknown = [new_ulid() for _ in range(599)]
    secret_id, _ = item(db, "restricted")  # made last: its id sorts into the second chunk
    events: list[Any] = []
    for n, record_id in enumerate([*unknown, secret_id]):
        tag = {"text": "x", "kind": "record", "start": 0, "end": 2, "record_id": record_id}
        events.append(
            SimpleNamespace(
                event_id=f"e{n}",
                stream_id=new_ulid(),
                stream_type=POST,
                event_type="Feed.Edited",
                payload=json.dumps({"tags": [tag]}),
            )
        )
    who = viewer(db, "bob")

    def run(chosen: list[Any]) -> tuple[set[str], int]:
        statements: list[str] = []

        def seen(*args: Any) -> None:
            statements.append(str(args[2]))

        with open_uow(db, readonly=True) as uow:
            conn = uow.conn()
            event.listen(conn, "before_cursor_execute", seen)
            found = cf.hidden_event_ids(conn, chosen, who)
            event.remove(conn, "before_cursor_execute", seen)
        return found, len(statements)

    assert run(events)[0] == {"e599"}
    assert run(events[-40:])[1] == run(events[-480:])[1] > 0


def raw_post(db: DbTarget, record_id: str) -> str:
    """A post event stream with one record tag, appended as it is."""
    post_id = new_ulid()
    tag = {"text": "x", "kind": "record", "start": 0, "end": 2, "record_id": record_id}
    with open_uow(db) as uow:
        uow.append(
            stream_id=post_id,
            stream_type=POST,
            scope=SCOPE,
            expected_version=0,
            events=[
                NewEvent(
                    event_type="Feed.Posted",
                    payload={
                        "post_id": post_id,
                        "body": "OLDTEXT",
                        "author": "user:seed",
                        "importance": "normal",
                        "tags": [tag],
                        "record_ids": [record_id],
                    },
                )
            ],
            actor="user:seed",
            source="t",
            correlation_id=new_ulid(),
        )
    return post_id


def lake_payloads(db: DbTarget, lake: LakeConfig, post_id: str) -> list[str]:
    engine = make_engine(db)
    try:
        with read_snapshot(engine) as conn:
            sync_lake(lake, conn)
    finally:
        engine.dispose()
    with open_lake(lake, write=False) as con:
        found = con.execute(
            "SELECT payload FROM events WHERE stream_id = ? ORDER BY seq", [post_id]
        ).fetchall()
    return [str(r[0]) for r in found]


def test_the_lake_never_copies_the_hidden_text_and_brings_it_when_lowered(
    db: DbTarget,
    tmp_path: Path,
) -> None:
    secret_id, _ = item(db, "restricted")
    open_id, key = open_record(db, 1)
    post_id = raw_post(db, secret_id)
    edit(db, post_id, f"NEWTEXT #{key}")
    lake = LakeConfig.at(tmp_path / "lake")
    (only,) = lake_payloads(db, lake, post_id)
    assert "NEWTEXT" in only and "OLDTEXT" not in only
    set_class(db, secret_id, "internal")
    old, new = lake_payloads(db, lake, post_id)
    assert "OLDTEXT" in old and "NEWTEXT" in new
