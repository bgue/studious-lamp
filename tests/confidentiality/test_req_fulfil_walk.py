"""P2-REQ1 S5: what a reader may not read about a fulfilled material requisition (ADR-0016,
ADR-0060).

First part: the requisition is readable and the item, cost code and locations its lines name are
not. Its history answers with those ids null and every line and quantity still there, for the lowest
reader on each path the events leave by. Second part: the requisition itself is hidden, and
answers as one that never existed."""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from tl_adapters.db import DbTarget, create_schema, make_engine, open_uow
from tl_api.feed import FeedHub
from tl_core import confidentiality as cf
from tl_core.auth import accounts, sessions
from tl_core.services.queries import record_history
from tl_core.webhooks.dispatch import Dispatcher
from tl_core.webhooks.rows import OutboxRow
from tl_lake import LakeConfig, read_snapshot, sync_lake
from tl_lake.duck import open_lake
from tl_testkit.api.harness import Harness
from tl_testkit.mcp.mcp_harness import McpHarness
from tl_testkit.requisitions.fulfil_world import FLANGE, Yard, restrict
from tl_testkit.requisitions.req_world import PASSWORD, SCOPE, World

PROJECT = SCOPE.removeprefix("project:")
HTTP_READERS = {"user": "rob", "controller": "dora", "admin": "ada", "agent": "bot"}


def world_of(db: DbTarget) -> World:
    create_schema(db)
    world = World(db)
    world.people()
    world.editions()
    world.person("dora", ("user", "document_controller"))
    return world


class Web:
    """The API over the same ledger: a session (an agent token) for each HTTP reader, so that
    each one reads at the class its account gives."""

    def __init__(self, root: Path, db: DbTarget) -> None:
        self.harness = Harness.build(root, target=db)
        with self.harness.backend(False) as uow:
            bot = accounts.create_account(
                uow, username="bot", display_name="Bot", kind="agent", roles=["user"],
                password=None, by="svc:test",
            )  # fmt: skip
            _, agent = accounts.issue_agent_token(
                uow,
                account_id=bot.account_id,
                label="walk",
                expires_at=datetime.now(UTC) + timedelta(days=1),
                by="svc:test",
            )
        self.tokens = {
            reader: sessions.sign_in(self.harness.backend, username=name, password=PASSWORD)[1]
            for reader, name in HTTP_READERS.items()
            if reader != "agent"
        }
        self.tokens["agent"] = agent
        self.client = self.harness.client_for(None)

    def get(self, reader: str, url: str, **params: Any) -> Any:
        headers = {"Authorization": f"Bearer {self.tokens[reader]}"}
        response = self.client.get(url, params=params, headers=headers)
        assert response.status_code < 500, (reader, url, response.text[:300])
        return response


@contextmanager
def serving(root: Path, db: DbTarget) -> Iterator[Web]:
    web = Web(root, db)
    try:
        yield web
    finally:
        web.harness.close()


def webhook_body(db: DbTarget, event: Any) -> str:
    """The signed body of ``event`` for a subscription whose owner reads at the lowest class."""
    row = OutboxRow(
        seq=event.seq,
        event_id=event.event_id,
        scope=event.scope,
        event_type=event.event_type,
        stream_id=event.stream_id,
        stream_type=event.stream_type,
        stream_version=event.stream_version,
        subject_id=event.stream_id,
        actor=event.actor,
        recorded_at=event.recorded_at.isoformat(),
        correlation_id=event.correlation_id,
        data={
            "origin": {"id": event.stream_id},
            "changes": {},
            "links": [],
            "detail": event.payload,
        },
    )
    with open_uow(db) as uow, cf.use_viewer(cf.LOWEST):
        dispatcher = Dispatcher(lambda readonly=False: uow)  # type: ignore[arg-type,misc,return-value]
        return dispatcher.render_body(uow, row, "full")


# --- the ids a readable requisition's lines name ------------------------------------------------


@dataclass
class Named:
    db: DbTarget
    requisition: str
    key: str
    hidden: tuple[str, ...]  # item, cost code and both from-location ids


@pytest.fixture
def named(new_db: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Named:
    db = new_db()
    world = world_of(db)
    yard = Yard(world, tmp_path / "objects")
    yard.lot("9")
    code = yard.cost_code()
    first, then = yard.mat.id_of("LB"), yard.mat.id_of("LA")
    rid = yard.raised((FLANGE, "4", code), from_location=first)
    world.call(
        "uma",
        "EditRequisition",
        requisition=rid,
        expected_version=world.version(rid),
        from_location_id=then,
        lines=[{"item_id": yard.items[FLANGE], "qty": "5", "uom": "EA", "cost_code_id": code}],
    )
    yard.approve(rid)
    yard.schedule(rid)
    yard.fulfil(rid)
    hidden = (yard.items[FLANGE], code, first, then)
    types = [
        str(r["type"])
        for r in world.rows(
            "SELECT DISTINCT type FROM cur_core_record WHERE id IN (:a, :b, :c, :d)",
            a=hidden[0],
            b=hidden[1],
            c=hidden[2],
            d=hidden[3],
        )
    ]
    key = str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=rid))
    restrict(world, monkeypatch, types, *hidden)
    return Named(db, rid, key, hidden)


def check_lines(named: Named, payloads: dict[str, dict[str, Any]]) -> None:
    """The three material events: no hidden id, and every line with its quantities."""
    text = json.dumps(payloads)
    for value in named.hidden:
        assert value not in text, value
    raised = payloads["Requisition.Raised"]
    assert raised["from_location_id"] is None
    assert [
        (x["item_id"], x["cost_code_id"], float(x["qty"]), x["uom"]) for x in raised["lines"]
    ] == [(None, None, 4, "EA")]
    changes = payloads["Requisition.Revised"]["changes"]
    assert changes["from_location_id"] == [None, None]
    assert [
        [(x["item_id"], x["cost_code_id"], float(x["qty"])) for x in side]
        for side in changes["lines"]
    ] == [[(None, None, 4)], [(None, None, 5)]]
    line = payloads["Requisition.Fulfilled"]["lines"][0]
    assert line["item_id"] is None
    assert (line["issued_qty"], line["short_qty"]) == ("5.000", "0.000")


def by_type(events: Any) -> dict[str, dict[str, Any]]:
    return {e.event_type: e.payload for e in events if e.event_type.startswith("Requisition.")}


def test_the_history_names_no_hidden_id_of_a_line(named: Named) -> None:
    with open_uow(named.db, readonly=True) as uow:
        check_lines(named, by_type(record_history(uow, named.requisition)))


def test_the_events_route_names_no_hidden_id_of_a_line(named: Named, tmp_path: Path) -> None:
    with serving(tmp_path / "api", named.db) as web:
        params = {"scope": SCOPE, "record_id": named.requisition, "limit": 1000}
        response = web.get("user", "/events", **params)
        cleared = web.get("controller", "/events", **params)
        url = f"/projects/{PROJECT}/requisitions/{named.key}"
        low = web.get("user", url)
        full = web.get("controller", url)
    assert response.status_code == 200, response.text
    check_lines(named, {e["event_type"]: e["payload"] for e in response.json()["events"]})
    for value in named.hidden:
        assert value in cleared.text, value
        assert value not in low.text, value
    assert full.json()["fulfilment"]["lines"][0]["item"] == FLANGE
    assert full.json()["fulfilment"]["from_location"] == "LA"
    shown = low.json()["fulfilment"]["lines"][0]
    assert (shown["item"], shown["asked"], shown["issued"]) == ("not available", "5", "5")


def test_the_stream_and_the_webhook_name_no_hidden_id_of_a_line(named: Named) -> None:
    with open_uow(named.db, readonly=True) as uow:
        events = list(uow.ledger.read_stream(named.requisition))
    hub = FeedHub.__new__(FeedHub)
    hub.backend = lambda readonly=False: open_uow(named.db, readonly=readonly)  # type: ignore[assignment]
    check_lines(named, by_type(hub.visible(events, cf.LOWEST)))
    bodies = {
        e.event_type: json.loads(webhook_body(named.db, e))["data"]["detail"]
        for e in events
        if e.event_type.startswith("Requisition.")
        and e.event_type in ("Requisition.Raised", "Requisition.Revised", "Requisition.Fulfilled")
    }
    check_lines(named, bodies)


def test_the_lake_and_mcp_name_no_hidden_id_of_a_line(named: Named, tmp_path: Path) -> None:
    root = tmp_path / "mcp"
    root.mkdir()
    lake = LakeConfig.at(root / "lake")
    engine = make_engine(named.db)
    try:
        with read_snapshot(engine) as conn:
            sync_lake(lake, conn)
    finally:
        engine.dispose()
    sql = (
        "SELECT event_type, payload FROM events "
        f"WHERE stream_id = '{named.requisition}' ORDER BY seq"
    )
    with open_lake(lake, write=False) as con:
        rows = con.execute(sql).fetchall()
    mcp = McpHarness.build(root, target=named.db, lake_dir=root / "lake")
    try:
        answered = mcp.structured("lake_query", sql=sql, limit=100)["rows"]
    finally:
        mcp.close()
    for found in (rows, answered):
        payloads = {
            str(kind): json.loads(payload) if isinstance(payload, str) else payload
            for kind, payload in found
            if str(kind).startswith("Requisition.")
        }
        check_lines(named, payloads)
