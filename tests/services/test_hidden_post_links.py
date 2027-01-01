"""The events of a link from a hidden post are hidden too (ADR-0016, P2-READY S7).

A post that tags a record the reader may not read does not exist for that reader, and so neither do
the events of its links: the link of the *open* record names the post, its author and the time.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from typing import Any

import pytest
from sqlalchemy import event
from tl_adapters.db import DbTarget, create_schema, make_uow_factory, open_uow
from tl_core import confidentiality as cf
from tl_core.auth import accounts
from tl_core.insights.activity import record_activity
from tl_core.ledger import NewEvent
from tl_core.services.commands import Command, CreateRecord
from tl_core.services.errors import LinkNotFoundError
from tl_core.services.feed import PostToFeed, handle_post
from tl_core.services.feed_queries import list_feed
from tl_core.services.links import (
    AcceptLink,
    AddLink,
    DeclineLink,
    RetractLink,
    handle_accept_link,
    handle_add_link,
    handle_decline_link,
    handle_retract_link,
)
from tl_core.services.queries import record_history
from tl_core.services.records import handle_create_record
from tl_core.util import new_ulid
from tl_core.webhooks.dispatch import Dispatcher
from tl_core.webhooks.subscriptions import CreateWebhookSubscription, create_subscription
from tl_mod_correspondence.handlers.confidentiality import (
    SetCorrespondenceConfidentiality,
    handle_set_confidentiality,
)
from tl_mod_correspondence.handlers.create import create_item

SCOPE = "project:P123"
WHO: dict[str, Any] = {"actor": "user:seed", "source": "t", "scope": SCOPE}
#: account name -> (roles, kind); bob has no clearance, bot is an agent
ACCOUNTS = {
    "bob": (["user"], "person"),
    "ctl": (["document_controller"], "person"),
    "boss": (["admin"], "person"),
    "bot": (["user"], "agent"),
}
BLIND = ("bob", "bot")
CLEARED = ("ctl", "boss")
MODES = ("full", "thin")


class _Cmd(Command):
    """A command carrier for seeding."""


@pytest.fixture
def db(new_db: Callable[[], DbTarget]) -> DbTarget:
    target = new_db()
    create_schema(target)
    with open_uow(target) as uow:
        for name, (roles, kind) in ACCOUNTS.items():
            accounts.create_account(
                uow,
                username=name,
                display_name=name,
                kind=kind,  # type: ignore[arg-type]
                roles=roles,  # type: ignore[arg-type]
                password=None,
                by="svc:test",
            )
    return target


def open_record(db: DbTarget, n: int) -> tuple[str, str]:
    key = f"P123-REC-{n:04d}"
    cmd = CreateRecord(**WHO, record_type="core.Record", title=f"open {n}", key=key)
    with open_uow(db) as uow:
        return handle_create_record(uow, cmd).stream_id, key


def item(db: DbTarget, klass: str = "internal") -> tuple[str, str]:
    """A correspondence item: a record whose class can be changed."""
    today = date.today().isoformat()
    with cf.system_view(), open_uow(db) as uow:
        made = create_item(
            uow,
            _Cmd(**WHO),
            subject="subject",
            direction="in",
            medium="letter",
            received_via="manual",
            confidentiality=klass,
            received_on=today,
            received=True,
        )
    return made.stream_id, made.key or ""


def set_class(db: DbTarget, record_id: str, klass: str) -> None:
    cmd = SetCorrespondenceConfidentiality(
        actor="user:ctl",
        source="t",
        scope=SCOPE,
        stream_id=record_id,
        to_class=klass,  # type: ignore[arg-type]
        reason="test",
    )
    with cf.use_viewer(viewer(db, "ctl")), open_uow(db) as uow:
        handle_set_confidentiality(uow, cmd)


def viewer(db: DbTarget, name: str) -> cf.Viewer:
    with open_uow(db, readonly=True) as uow:
        return cf.viewer_for_actor(uow.conn(), f"user:{name}")


@contextmanager
def reading(db: DbTarget, name: str) -> Iterator[None]:
    if name == "system":
        with cf.system_view():
            yield
    else:
        with cf.use_viewer(viewer(db, name)):
            yield


def subscribe(db: DbTarget) -> dict[tuple[str, str], str]:
    made: dict[tuple[str, str], str] = {}
    for name in ACCOUNTS:
        for mode in MODES:
            cmd = CreateWebhookSubscription(
                actor=f"user:{name}",
                source="t",
                scope=SCOPE,
                name=f"{name} {mode}",
                target_url="https://hook.test/in",
                filter={},
                payload_mode=mode,  # type: ignore[arg-type]
            )
            with open_uow(db) as uow:
                made[(name, mode)] = create_subscription(uow, cmd).subscription_id
    return made


def dispatch(db: DbTarget) -> None:
    factory = make_uow_factory(db)
    try:
        Dispatcher(factory).run_until_idle()
    finally:
        factory.dispose()


def delivered(db: DbTarget, subscription_id: str) -> set[str]:
    from sqlalchemy import text

    with open_uow(db, readonly=True) as uow:
        rows = uow.conn().execute(
            text("SELECT event_id FROM wh_delivery WHERE subscription_id = :s"),
            {"s": subscription_id},
        )
        return {str(r[0]) for r in rows}


@dataclass
class Linked:
    """One post and the events of its links to open records."""

    post: str
    records: list[str]
    links: list[str]
    events: dict[str, str]  # event id -> event type


def post(db: DbTarget, keys: list[str]) -> tuple[str, dict[str, str]]:
    """The post id and ``{record id: link id}`` of its suggestions."""
    body = "see " + " and ".join(f"#{k}" for k in keys)
    with cf.system_view(), open_uow(db) as uow:
        made = handle_post(uow, PostToFeed(**WHO, body=body))
    links = {
        str(e.payload["to_ref"]): e.stream_id
        for e in made.events
        if e.event_type == "Link.Suggested"
    }
    assert len(links) == len(keys), "every tag resolved and was suggested"
    return made.stream_id, links


def lifecycle(db: DbTarget, extra_key: str | None = None) -> Linked:
    """A post of three open records (and ``extra_key``): one link accepted, one declined, one
    accepted and retracted."""
    made = [open_record(db, n) for n in (1, 2, 3)]
    records = [rid for rid, _ in made]
    keys = [key for _, key in made] + ([extra_key] if extra_key else [])
    post_id, by_record = post(db, keys)
    links = [by_record[rid] for rid in records]
    with cf.system_view(), open_uow(db) as uow:
        handle_accept_link(uow, AcceptLink(**WHO, link_id=links[0]))
        handle_decline_link(uow, DeclineLink(**WHO, link_id=links[1], reason="no"))
        handle_accept_link(uow, AcceptLink(**WHO, link_id=links[2]))
        handle_retract_link(uow, RetractLink(**WHO, link_id=links[2], reason="no"))
    linked = Linked(post_id, records, links, link_events(db, links))
    assert sorted(linked.events.values()) == [
        "Link.Accepted",
        "Link.Accepted",
        "Link.Declined",
        "Link.Retracted",
        "Link.Suggested",
        "Link.Suggested",
        "Link.Suggested",
    ]
    return linked


def link_events(db: DbTarget, links: list[str]) -> dict[str, str]:
    with open_uow(db, readonly=True) as uow:
        return {e.event_id: e.event_type for link in links for e in uow.ledger.read_stream(link)}


def surfaces(db: DbTarget, name: str, linked: Linked) -> dict[str, set[str]]:
    """The link event ids each read path shows ``name``."""
    found: dict[str, set[str]] = {"events": set(), "activity": set(), "history": set()}
    with reading(db, name), open_uow(db, readonly=True) as uow:
        stored = [e for link in linked.links for e in uow.ledger.read_stream(link)]
        found["events"] = {e.event_id for e in cf.filter_events(uow.conn(), stored)}
        for record_id in linked.records:
            page = record_activity(uow, record_id)
            found["activity"] |= {r.event.event_id for r in page.rows} & set(linked.events)
        for link in linked.links:
            found["history"] |= {e.event_id for e in record_history(uow, link)}
    return found


def assert_shown(db: DbTarget, linked: Linked, name: str, shown: bool) -> None:
    expected = set(linked.events) if shown else set[str]()
    for path, seen in surfaces(db, name, linked).items():
        assert seen == expected, (name, path, sorted(linked.events[i] for i in seen))


def assert_hooks(
    db: DbTarget, subs: dict[tuple[str, str], str], linked: Linked, shown: tuple[str, ...]
) -> None:
    for (name, mode), sid in subs.items():
        expected = set(linked.events) if name in shown else set[str]()
        assert delivered(db, sid) & set(linked.events) == expected, (name, mode)


def test_the_link_events_of_a_post_with_a_restricted_record_are_hidden(db: DbTarget) -> None:
    subs = subscribe(db)
    _, secret = item(db, "restricted")
    linked = lifecycle(db, secret)
    dispatch(db)
    for name in BLIND:
        assert_shown(db, linked, name, False)
    for name in (*CLEARED, "system"):
        assert_shown(db, linked, name, True)
    assert_hooks(db, subs, linked, CLEARED)


def test_a_post_of_open_records_hides_nothing(db: DbTarget) -> None:
    subs = subscribe(db)
    linked = lifecycle(db)
    dispatch(db)
    for name in (*BLIND, *CLEARED, "system"):
        assert_shown(db, linked, name, True)
    assert_hooks(db, subs, linked, tuple(ACCOUNTS))


def test_a_direct_link_between_open_records_is_shown_to_everyone(db: DbTarget) -> None:
    (a, _), (b, _) = open_record(db, 1), open_record(db, 2)
    with open_uow(db) as uow:
        made = handle_add_link(uow, AddLink(**WHO, from_id=a, to_id=b, relation="references"))
    link = made.stream_id
    linked = Linked("", [a, b], [link], link_events(db, [link]))
    for name in (*BLIND, *CLEARED, "system"):
        assert_shown(db, linked, name, True)


def test_restricting_the_record_later_hides_the_link_events_and_lowering_returns_them(
    db: DbTarget,
) -> None:
    secret_id, secret = item(db)
    linked = lifecycle(db, secret)
    assert_shown(db, linked, "bob", True)
    set_class(db, secret_id, "restricted")
    assert_shown(db, linked, "bob", False)
    assert_shown(db, linked, "ctl", True)
    set_class(db, secret_id, "internal")
    assert_shown(db, linked, "bob", True)


def raw_link(uow: Any, link_id: str, from_id: str, to_id: str) -> None:
    payload = {
        "link_id": link_id,
        "from_ref": from_id,
        "to_ref": to_id,
        "relation": "references",
        "pin": None,
        "source": "manual",
        "note": None,
    }
    uow.append(
        stream_id=link_id,
        stream_type="core.Link",
        scope=SCOPE,
        expected_version=0,
        events=[NewEvent(event_type="Link.Added", payload=payload)],
        actor="user:seed",
        source="t",
        correlation_id=new_ulid(),
    )


def test_a_link_that_ends_at_a_hidden_post_is_hidden(db: DbTarget) -> None:
    """``to_id``: no handler makes such a link today, and the stored rows allow it."""
    (a, _), (b, _) = open_record(db, 1), open_record(db, 2)
    _, secret = item(db, "restricted")
    _, key = open_record(db, 3)
    hidden_post, _links = post(db, [key, secret])
    to_post, plain = new_ulid(), new_ulid()
    with open_uow(db) as uow:
        raw_link(uow, to_post, a, hidden_post)
        raw_link(uow, plain, a, b)
    streams = [(to_post, "core.Link"), (plain, "core.Link")]
    with open_uow(db, readonly=True) as uow:
        assert cf.hidden_event_streams(uow.conn(), streams, viewer(db, "bob")) == {to_post}
        assert cf.hidden_event_streams(uow.conn(), streams, viewer(db, "ctl")) == set()


def test_only_a_record_tag_makes_a_post_about_a_record(db: DbTarget) -> None:
    """The rule of ``not_hidden_item``: a tag of another kind hides neither the post nor its
    links, and does not stop the linked records of a feed."""
    secret_id, _ = item(db, "restricted")  # first, so that its card is not the records' card
    (a, _), (b, _) = open_record(db, 1), open_record(db, 2)
    post_id, link = new_ulid(), new_ulid()
    tag = {"text": "x", "kind": "topic", "start": 0, "end": 2, "record_id": secret_id}
    payload = {
        "post_id": post_id,
        "body": "#x",
        "author": "user:seed",
        "importance": "normal",
        "tags": [tag],
        "record_ids": [],
    }
    with open_uow(db) as uow:
        uow.append(
            stream_id=post_id,
            stream_type="core.ActivityPost",
            scope=SCOPE,
            expected_version=0,
            events=[NewEvent(event_type="Feed.Posted", payload=payload)],
            actor="user:seed",
            source="t",
            correlation_id=new_ulid(),
        )
        raw_link(uow, link, post_id, a)
        raw_link(uow, new_ulid(), post_id, b)
    with reading(db, "bob"), open_uow(db, readonly=True) as uow:
        assert cf.hidden_event_streams(uow.conn(), [(link, "core.Link")]) == set()
        page = list_feed(uow, SCOPE, record_id=post_id, include_linked=True)
        listed = [i.summary for i in page.items if b in i.record_ids]
        assert "seed created 2 records" in listed, "the linked records still come with it"


def test_the_statements_do_not_grow_with_the_links_of_a_chunk(db: DbTarget) -> None:
    (a, key_a), (b, _) = open_record(db, 1), open_record(db, 2)
    _, secret = item(db, "restricted")
    hidden_post, _ = post(db, [key_a, secret])
    open_post, _ = post(db, [key_a])
    ends = [(hidden_post, a), (open_post, a), (a, hidden_post), (a, b)]
    links: list[str] = []
    expected: set[str] = set()
    with open_uow(db) as uow:
        for n in range(600):
            link_id = new_ulid()
            from_id, to_id = ends[n % 4]
            raw_link(uow, link_id, from_id, to_id)
            links.append(link_id)
            if hidden_post in (from_id, to_id):
                expected.add(link_id)
    who = viewer(db, "bob")

    def run(count: int) -> tuple[set[str], int]:
        statements: list[str] = []

        def seen(*args: Any) -> None:
            statements.append(json.dumps(str(args[2])))

        with open_uow(db, readonly=True) as uow:
            conn = uow.conn()
            event.listen(conn, "before_cursor_execute", seen)
            streams = [(link, "core.Link") for link in links[:count]]
            found = cf.hidden_event_streams(conn, streams, who)
            event.remove(conn, "before_cursor_execute", seen)
        return found, len(statements)

    found, _ = run(600)  # over one chunk of 500
    assert found == expected and len(found) == 300
    assert run(40)[1] == run(480)[1] > 0


def _act_on(db: DbTarget, name: str, act: str, link_id: str) -> str:
    """Run one act on a link as ``name``: ``ok``, or the text of its refusal."""
    who: dict[str, Any] = {**WHO, "actor": f"user:{name}", "link_id": link_id}
    with reading(db, name), open_uow(db) as uow:
        try:
            if act == "accept":
                handle_accept_link(uow, AcceptLink(**who))
            elif act == "decline":
                handle_decline_link(uow, DeclineLink(**who, reason="no"))
            else:
                handle_retract_link(uow, RetractLink(**who, reason="no"))
        except LinkNotFoundError as exc:
            return str(exc)
    return "ok"


@pytest.mark.parametrize("act", ["accept", "decline", "retract"])
def test_the_link_of_a_hidden_post_cannot_be_acted_on(db: DbTarget, act: str) -> None:
    """Knowing the id of the link does not help: the answer is the one for an unknown id."""
    open_id, open_key = open_record(db, 1)
    _secret_id, secret_key = item(db, "restricted")
    _post_id, by_record = post(db, [open_key, secret_key])
    link = by_record[open_id]
    if act == "retract":
        assert _act_on(db, "ctl", "accept", link) == "ok"
    before = link_events(db, [link])
    unknown = new_ulid()
    for name in BLIND:
        refused = _act_on(db, name, act, link)
        assert refused == _act_on(db, name, act, unknown).replace(unknown, link), name
        assert refused != "ok"
    assert link_events(db, [link]) == before, "a refusal writes nothing"
    assert _act_on(db, "ctl", act, link) == "ok"


def test_the_link_of_an_open_post_can_be_accepted_by_anyone(db: DbTarget) -> None:
    open_id, open_key = open_record(db, 1)
    _post_id, by_record = post(db, [open_key])
    assert _act_on(db, "bob", "accept", by_record[open_id]) == "ok"
