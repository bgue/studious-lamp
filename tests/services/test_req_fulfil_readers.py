"""A lot classed after it was issued: every path a ``Requisition.Fulfilled`` payload leaves by
drops the pick whole and keeps the quantities (ADR-0060, ``PAYLOAD_REFS``). One test per path,
each as the lowest reader."""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from tl_adapters.db import DbTarget, create_schema, make_engine, open_uow
from tl_api.feed import FeedHub
from tl_api.tokens import add_token
from tl_core import confidentiality as cf
from tl_core.services.queries import record_history
from tl_core.webhooks.dispatch import Dispatcher
from tl_core.webhooks.rows import OutboxRow
from tl_lake import LakeConfig, read_snapshot, sync_lake
from tl_lake.duck import open_lake
from tl_testkit.api.harness import Harness
from tl_testkit.requisitions.req_world import SCOPE, World

sys.path.insert(
    0, str(Path(__file__).resolve().parents[2] / "packages/tl-modules/requisitions/tests")
)

from fulfil_world import (  # noqa: E402  # pyright: ignore[reportMissingImports]
    FLANGE,
    Yard,
    restrict,
)


@dataclass
class Issued:
    db: DbTarget
    requisition: str
    absent: tuple[str, ...]  # lot, location, movement event ids and the lot key
    fulfilled_event: str


@pytest.fixture
def issued(new_db: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Issued:
    db = new_db()
    create_schema(db)
    world = World(db)
    world.people()
    world.editions()
    yard = Yard(world, tmp_path / "objects")
    lot = yard.lot("6")
    rid = yard.approved((FLANGE, "4"))
    yard.fulfil(rid)
    pick = yard.payloads(rid)[-1]["lines"][0]["picks"][0]
    key = yard.mat.lot_key(lot)
    event = world.scalar(
        "SELECT event_id FROM events WHERE event_type = 'Requisition.Fulfilled' AND stream_id = :i",
        i=rid,
    )
    restrict(world, monkeypatch, ["materials.StockLot"], lot)
    return Issued(db, rid, (lot, pick["location_id"], pick["movement_event_id"], key), str(event))


def check(issued: Issued, text: str) -> None:
    for value in issued.absent:
        assert value not in text, value
    assert "4.000" in text  # the line's quantities stay


def test_record_history(issued: Issued) -> None:
    with open_uow(issued.db, readonly=True) as uow:
        events = record_history(uow, issued.requisition)
    body = "".join(e.model_dump_json() for e in events)
    check(issued, body)
    fulfilled = next(e for e in events if e.event_type == "Requisition.Fulfilled")
    assert fulfilled.payload["lines"][0]["picks"] == []


def test_the_events_route(issued: Issued, tmp_path: Path) -> None:
    harness = Harness.build(tmp_path / "api", target=issued.db)
    try:
        harness.tokens["user:uma"] = add_token(harness.settings.tokens_path, "user:uma")
        response = harness.client_for("user:uma").get(
            "/events", params={"scope": SCOPE, "record_id": issued.requisition, "limit": 1000}
        )
    finally:
        harness.close()
    assert response.status_code == 200, response.text
    assert issued.fulfilled_event in response.text
    check(issued, response.text)


def test_the_stream(issued: Issued) -> None:
    with open_uow(issued.db, readonly=True) as uow:
        events = list(uow.ledger.read_stream(issued.requisition))
    hub = FeedHub.__new__(FeedHub)
    hub.backend = lambda readonly=False: open_uow(issued.db, readonly=readonly)  # type: ignore[assignment]
    shown = hub.visible(events, cf.LOWEST)
    body = "".join(e.model_dump_json() for e in shown)
    assert issued.fulfilled_event in body
    check(issued, body)


def test_the_webhook_body(issued: Issued) -> None:
    with open_uow(issued.db, readonly=True) as uow:
        event = next(
            e
            for e in uow.ledger.read_stream(issued.requisition)
            if e.event_id == issued.fulfilled_event
        )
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
    with open_uow(issued.db) as uow, cf.use_viewer(cf.LOWEST):
        body = Dispatcher(lambda readonly=False: uow).render_body(uow, row, "delta")  # type: ignore[arg-type,misc]
    assert json.loads(body)["data"]["detail"]["lines"][0]["picks"] == []
    check(issued, body)


def test_the_lake(issued: Issued, tmp_path: Path) -> None:
    lake = LakeConfig.at(tmp_path / "lake")
    engine = make_engine(issued.db)
    try:
        with read_snapshot(engine) as conn:
            sync_lake(lake, conn)
    finally:
        engine.dispose()
    with open_lake(lake, write=False) as con:
        rows = con.execute(
            "SELECT * FROM events WHERE stream_id = ?", [issued.requisition]
        ).fetchall()
    body = "\n".join(" ".join(str(v) for v in row) for row in rows)
    assert issued.fulfilled_event in body
    check(issued, body)
