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
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from tl_adapters.db import DbTarget, create_schema, make_engine, open_uow
from tl_api.feed import FeedHub
from tl_cli.main import app
from tl_core import confidentiality as cf
from tl_core.auth import accounts, sessions
from tl_core.constraints.queries import list_constraints
from tl_core.services.queries import record_history
from tl_core.webhooks.dispatch import Dispatcher
from tl_core.webhooks.rows import OutboxRow
from tl_lake import LakeConfig, read_snapshot, sync_lake
from tl_lake.duck import open_lake
from tl_mod_assign.walk_world import (
    READERS,
    Answer,
    answer_of_response,
    assert_hidden_equals_missing,
)
from tl_mod_awp.readiness import views as readiness_views
from tl_mod_awp.readiness.engine import evaluate_now
from tl_mod_materials.reports import build_report, to_csv
from tl_mod_requisitions import views as requisition_views
from tl_testkit.api.harness import Harness
from tl_testkit.awp.awp_world import World as AwpWorld
from tl_testkit.mcp.mcp_harness import McpHarness
from tl_testkit.requisitions.fulfil_world import FLANGE, Yard, restrict
from tl_testkit.requisitions.req_world import PASSWORD, SCOPE, World
from typer.testing import CliRunner, Result

PROJECT = SCOPE.removeprefix("project:")
HTTP_READERS = {"user": "rob", "controller": "dora", "admin": "ada", "agent": "bot"}
#: ``system`` reads through view functions only; it has no HTTP reader.
LOW, CLEARED = ("user", "agent"), ("controller", "admin")
#: The requisition and constraint routes are closed to agents: refused, whatever is asked for.
REFUSED = {"agent": 403}
MISSING_REQUISITION = "P123-REQ-MAT-9999"
MISSING_CONSTRAINT = "P123-CON-9999"
MISSING_IWP = "P123-IWP-PIP-9999"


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


# --- the hidden requisition ---------------------------------------------------------------------


@dataclass
class Served:
    """One IWP, its material requisition (fulfilled short) and what hangs on them."""

    iwp: str
    iwp_key: str
    requisition: str
    key: str
    shortage: str  # the constraint's key
    lot: str
    constraints: tuple[str, ...]  # keys: the shortage and the IWP's own
    words: tuple[str, ...]  # every id and key that names the IWP or the requisition


@dataclass
class Walk:
    db: DbTarget
    world: World
    open: Served
    hidden: Served


def keys_on(world: World, *subjects: str) -> list[dict[str, Any]]:
    statement = (
        "SELECT r.id, r.key FROM cur_core_constraint c JOIN cur_core_record r ON r.id = c.id "
        "WHERE c.subject_id IN (:a, :b) ORDER BY r.key"
    )
    return world.rows(statement, a=subjects[0], b=subjects[-1])


def key_of(world: World, record: str) -> str:
    return str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=record))


@pytest.fixture
def walk(new_db: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Walk:
    db = new_db()
    world = world_of(db)
    awp = AwpWorld(db)
    iwps = [awp.iwp(title) for title in ("Rack A", "Rack B")]
    yard = Yard(world, tmp_path / "objects")
    served: list[tuple[str, str, str]] = []
    for n, iwp in enumerate(iwps):
        lot = yard.lot("2", day=2 + n)
        rid = yard.approved((FLANGE, "4"), for_record_id=iwp)
        if n == 1:  # its issue then carries the work package's id on the movement
            yard.reserve(lot, "1", yard.mto("1", wp=iwp))
        yard.schedule(rid)
        yard.fulfil(rid, who="dora")
        served.append((iwp, rid, lot))
    for iwp, _, _ in served:
        with open_uow(db) as uow:
            evaluate_now(uow, iwp, date(2026, 11, 1))
    built: list[Served] = []
    for iwp, rid, lot in served:
        (shortage,) = yard.open_constraints(rid)
        on = keys_on(world, rid, iwp)
        iwp_key, key = key_of(world, iwp), key_of(world, rid)
        built.append(
            Served(
                iwp=iwp,
                iwp_key=iwp_key,
                requisition=rid,
                key=key,
                shortage=str(shortage["key"]),
                lot=lot,
                constraints=tuple(str(c["key"]) for c in on),
                words=(iwp, iwp_key, rid, key, *(str(v) for c in on for v in (c["id"], c["key"]))),
            )
        )
    restrict(world, monkeypatch, ["awp.IWP"], built[1].iwp)
    return Walk(db, world, built[0], built[1])


def names_none(found: str, *served: Served) -> None:
    for one in served:
        for word in one.words:
            assert word not in found, word


def names_no_requisition(found: str, walk: Walk) -> None:
    """No movement surface names a requisition, open or hidden, nor the hidden work package."""
    for word in (walk.open.requisition, walk.open.key, *walk.hidden.words):
        assert word not in found, word


def test_the_requisition_route_answers_hidden_as_missing(walk: Walk, tmp_path: Path) -> None:
    base = f"/projects/{PROJECT}/requisitions"
    hidden = walk.hidden
    with serving(tmp_path / "api", walk.db) as web:
        for reader in LOW:
            answer = answer_of_response(web.get(reader, f"{base}/{hidden.key}"))
            assert answer.status == REFUSED.get(reader, 404), answer
            assert_hidden_equals_missing(
                answer,
                answer_of_response(web.get(reader, f"{base}/{MISSING_REQUISITION}")),
                swap={hidden.key: MISSING_REQUISITION},
            )
            assert web.get(reader, f"{base}/{walk.open.key}").status_code == REFUSED.get(
                reader, 200
            )
        for reader in CLEARED:
            body = web.get(reader, f"{base}/{hidden.key}")
            assert body.status_code == 200 and hidden.requisition in body.text, reader
    with open_uow(walk.db, readonly=True) as uow:
        for viewer, seen in ((READERS["system"], True), (cf.LOWEST, False)):
            found = requisition_views.requisition_detail(
                uow.conn(), SCOPE, hidden.key, viewer=viewer
            )
            assert (found is not None) is seen


def test_the_requisition_list_counts_no_hidden_one(walk: Walk, tmp_path: Path) -> None:
    url = f"/projects/{PROJECT}/requisitions"
    with serving(tmp_path / "api", walk.db) as web:
        for reader, status in REFUSED.items():  # closed: nothing is listed or counted
            response = web.get(reader, url)
            assert response.status_code == status and "total" not in response.json()
            names_none(response.text, walk.hidden)
        for reader in ("user",):
            response = web.get(reader, url)
            assert response.json()["total"] == 1, reader
            assert [r["key"] for r in response.json()["rows"]] == [walk.open.key]
            names_none(response.text, walk.hidden)
            assert_hidden_equals_missing(
                answer_of_response(web.get(reader, url, **{"for": walk.hidden.iwp_key})),
                answer_of_response(web.get(reader, url, **{"for": MISSING_IWP})),
                swap={walk.hidden.iwp_key: MISSING_IWP},
            )
        for reader in CLEARED:
            assert web.get(reader, url).json()["total"] == 2, reader
    with open_uow(walk.db, readonly=True) as uow:
        rows = requisition_views.requisition_list(uow.conn(), SCOPE, viewer=READERS["system"])
    assert len(rows) == 2


class Cli:
    """``tl`` over the walk's ledger, signed in (a server ledger refuses a bare ``--actor``)."""

    def __init__(self, db: DbTarget, root: Path, who: str) -> None:
        self.db = str(db)
        self.env = {"TL_ENV": "dev", "TL_SESSION_FILE": str(root / f"{who}.json")}
        signed = self.run("login", who, "--password-stdin", stdin=PASSWORD + "\n")
        assert signed.exit_code == 0, signed.output

    def run(self, *argv: str, stdin: str | None = None) -> Result:
        return CliRunner().invoke(app, ["--db", self.db, *argv], input=stdin, env=self.env)


def said(result: Result) -> Answer:
    assert "Traceback" not in result.output
    return Answer(result.exit_code, result.output)


def test_tl_req_show_and_fulfil_answer_hidden_as_missing(walk: Walk, tmp_path: Path) -> None:
    rob, dora = Cli(walk.db, tmp_path, "rob"), Cli(walk.db, tmp_path, "dora")
    hidden = walk.hidden
    before = walk.world.scalar("SELECT COUNT(*) FROM events")
    for verb, more in (("show", ()), ("fulfil", ("--actor", "user:rob"))):
        rest = ("--project", PROJECT, *more)
        answer = said(rob.run("req", verb, hidden.key, *rest))
        assert answer.status != 0, answer
        assert_hidden_equals_missing(
            answer,
            said(rob.run("req", verb, MISSING_REQUISITION, *rest)),
            swap={hidden.key: MISSING_REQUISITION},
        )
    assert walk.world.scalar("SELECT COUNT(*) FROM events") == before
    shown = dora.run("req", "show", hidden.key, "--project", PROJECT)
    assert shown.exit_code == 0 and f"shortage {hidden.shortage}" in shown.output, shown.output


def test_mcp_get_requisition_answers_hidden_as_missing(walk: Walk, tmp_path: Path) -> None:
    root = tmp_path / "mcp"
    root.mkdir()
    mcp = McpHarness.build(root, target=walk.db)

    def ask(key: str) -> Answer:
        result = mcp.wire_call("get_requisition", project=PROJECT, key=key)
        said_ = " ".join(getattr(c, "text", "") for c in result.content)
        return Answer(int(result.is_error), said_)

    try:
        answer = ask(walk.hidden.key)
        assert answer.status == 1, answer
        assert_hidden_equals_missing(
            answer, ask(MISSING_REQUISITION), swap={walk.hidden.key: MISSING_REQUISITION}
        )
        assert ask(walk.open.key).status == 0
    finally:
        mcp.close()


def test_the_constraint_routes_list_and_count_no_hidden_shortage(
    walk: Walk, tmp_path: Path
) -> None:
    base = f"/projects/{PROJECT}/constraints"
    hidden = walk.hidden
    with serving(tmp_path / "api", walk.db) as web:
        for reader, status in REFUSED.items():  # closed: nothing is listed, counted or read
            for url in (base, f"{base}/groups?by=category", f"{base}/{hidden.shortage}"):
                response = web.get(reader, url)
                assert response.status_code == status, (url, response.text)
                names_none(response.text.replace(hidden.shortage, ""), hidden)
        for reader in ("user",):
            listed = web.get(reader, base)
            assert [r["key"] for r in listed.json()["rows"]] == list(walk.open.constraints)
            assert listed.json()["total"] == len(walk.open.constraints)
            names_none(listed.text, hidden)
            grouped = web.get(reader, f"{base}/groups", by="category")
            assert sum(g["count"] for g in grouped.json()["groups"]) == len(walk.open.constraints)
            names_none(grouped.text, hidden)
            for key in hidden.constraints:
                answer = answer_of_response(web.get(reader, f"{base}/{key}"))
                assert answer.status == 404, answer
                assert_hidden_equals_missing(
                    answer,
                    answer_of_response(web.get(reader, f"{base}/{MISSING_CONSTRAINT}")),
                    swap={key: MISSING_CONSTRAINT},
                )
        every = len(walk.open.constraints) + len(hidden.constraints)
        for reader in CLEARED:
            assert web.get(reader, base).json()["total"] == every, reader
            assert web.get(reader, f"{base}/{hidden.shortage}").status_code == 200
    with open_uow(walk.db, readonly=True) as uow, cf.system_view():
        assert len(list_constraints(uow.conn(), SCOPE)) == every


def movement_events(walk: Walk, served: Served) -> list[Any]:
    """The ``StockLot`` events of the requisition's fulfil, from its lot."""
    with open_uow(walk.db, readonly=True) as uow:
        fulfilled = next(
            e
            for e in uow.ledger.read_stream(served.requisition)
            if e.event_type == "Requisition.Fulfilled"
        )
        found = [
            e
            for e in uow.ledger.read_stream(served.lot)
            if e.correlation_id == fulfilled.correlation_id
        ]
    assert found and all(e.stream_type == "materials.StockLot" for e in found)
    return found


def test_the_lot_history_names_no_requisition(walk: Walk, tmp_path: Path) -> None:
    params = {"scope": SCOPE, "record_id": walk.hidden.lot, "limit": 1000}
    moved = {e.event_id for e in movement_events(walk, walk.hidden)}
    with serving(tmp_path / "api", walk.db) as web:
        for reader in LOW:
            response = web.get(reader, "/events", **params)
            assert moved <= {e["event_id"] for e in response.json()["events"]}, reader
            names_no_requisition(response.text, walk)
        for reader in CLEARED:
            full = web.get(reader, "/events", **params).text
            assert walk.hidden.iwp in full and walk.hidden.requisition not in full, reader


def test_the_webhook_body_of_a_movement_names_no_requisition(walk: Walk) -> None:
    for served in (walk.open, walk.hidden):
        for event in movement_events(walk, served):
            body = webhook_body(walk.db, event)
            assert json.loads(body)["data"]["detail"]["kind"] == "issue"
            names_no_requisition(body, walk)


def test_the_movement_log_and_its_csv_name_no_requisition(walk: Walk, tmp_path: Path) -> None:
    lots = [
        str(walk.world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=s.lot))
        for s in (walk.open, walk.hidden)
    ]
    with serving(tmp_path / "api", walk.db) as web:
        for reader in LOW:
            response = web.get(reader, f"/projects/{PROJECT}/materials/movements")
            assert [r for r in response.json() if r["kind"] == "issue"], reader
            assert all(lot in response.text for lot in lots)
            names_no_requisition(response.text, walk)
    for viewer in (cf.LOWEST, READERS["system"]):
        reading = cf.system_view() if viewer.system else cf.use_viewer(viewer)
        with open_uow(walk.db, readonly=True) as uow, reading:
            sheet = to_csv(build_report(uow.conn(), SCOPE, "movement_log"))
        assert all(lot in sheet for lot in lots)
        assert walk.open.requisition not in sheet and walk.hidden.requisition not in sheet
        if viewer == cf.LOWEST:
            names_no_requisition(sheet, walk)


def test_readiness_of_a_restricted_iwp_answers_as_missing(walk: Walk, tmp_path: Path) -> None:
    hidden = walk.hidden
    base = f"/projects/{PROJECT}/awp/iwps"
    with serving(tmp_path / "api", walk.db) as web:
        for reader in LOW:
            answer = answer_of_response(web.get(reader, f"{base}/{hidden.iwp_key}/readiness"))
            assert answer.status == 404, answer
            assert_hidden_equals_missing(
                answer,
                answer_of_response(web.get(reader, f"{base}/{MISSING_IWP}/readiness")),
                swap={hidden.iwp_key: MISSING_IWP},
            )
        for reader in CLEARED:
            assert web.get(reader, f"{base}/{hidden.iwp_key}/readiness").status_code == 200
    rob = Cli(walk.db, tmp_path, "rob")
    show = ("awp", "readiness", "show")
    answer = said(rob.run(*show, hidden.iwp_key, "--project", PROJECT))
    assert answer.status != 0, answer
    assert_hidden_equals_missing(
        answer,
        said(rob.run(*show, MISSING_IWP, "--project", PROJECT)),
        swap={hidden.iwp_key: MISSING_IWP},
    )
    with open_uow(walk.db, readonly=True) as uow, cf.system_view():
        assert readiness_views.visible_readiness(uow.conn(), SCOPE, hidden.iwp_key) is not None


def test_the_open_iwps_readiness_names_nothing_of_the_restricted_one(
    walk: Walk, tmp_path: Path
) -> None:
    url = f"/projects/{PROJECT}/awp/iwps/{walk.open.iwp_key}/readiness"
    with serving(tmp_path / "api", walk.db) as web:
        for reader in LOW:
            response = web.get(reader, url)
            assert response.status_code == 200, response.text
            assert "requisitions_fulfilled" in response.text
            names_none(response.text, walk.hidden)


def test_the_feed_shows_nothing_of_the_hidden_requisition(walk: Walk, tmp_path: Path) -> None:
    with serving(tmp_path / "api", walk.db) as web:
        for reader in LOW:
            response = web.get(reader, "/feed", scope=SCOPE, limit=200)
            assert response.status_code == 200, response.text
            assert walk.open.key in response.text, reader  # its approval card
            names_none(response.text, walk.hidden)
        for reader in CLEARED:
            assert walk.hidden.key in web.get(reader, "/feed", scope=SCOPE, limit=200).text
