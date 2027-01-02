"""P2-RT1 S4: a traveler and an assignment hidden with their scope item answer as ones that never
existed, on every surface that exists after S3, for five kinds of reader (ADR-0016, ADR-0040 d27).

The world is ``tl_mod_assign.walk_world.WalkWorld``: an open scope item and a restricted one (the
real filter, a test-only class source on ``awp.ScopeItem``), a traveler and an assignment on each.
A surface ticket (web, QR, CLI) adds one row here: call the surface as each reader for the open
record, the restricted one and an id that was never made, and compare the answers with
``assert_hidden_equals_missing`` (see the README of ``tl-mod-assign``).
"""

from __future__ import annotations

import hashlib
import json
import re
import tomllib
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core import confidentiality as cf
from tl_core.auth import accounts, sessions
from tl_core.modules import GENERIC_COMMANDS, module_proposables, require_generic_command
from tl_core.services.errors import UnsupportedRecordTypeError
from tl_mod_assign import views as assign_views
from tl_mod_assign.testing import PASSWORD, provider
from tl_mod_assign.walk_world import (
    MAY_READ_SECRET,
    MISSING_ID,
    MISSING_KEY,
    READERS,
    SECRET_WORD,
    Answer,
    WalkWorld,
    answer_of_error,
    answer_of_response,
    assert_hidden_equals_missing,
)
from tl_mod_route import reconfigure_reads
from tl_mod_route import views as route_views
from tl_testkit.api.harness import Harness

OTHERS = tuple(
    r for r in READERS if r not in MAY_READ_SECRET
)  # user, agent: read the open one only
HTTP_READERS = {"user": "rob", "controller": "dora", "admin": "ada", "agent": "bot"}
ROUTE_TYPE = "route.Traveler"
ASSIGN_TYPE = "assign.Assignment"
TOOLS = Path(__file__).resolve().parents[1] / "tools"
NAMED = (
    "CreateTraveler",
    "RecordStep",
    "ConfirmStep",
    "RefuseStep",
    "HoldStep",
    "LiftHold",
    "WaiveStep",
    "AddStep",
    "VoidTraveler",
    "ReconfigureTraveler",
    "SetTravelerLocation",
    "OfferAssignment",
    "AcceptAssignment",
    "DeclineAssignment",
    "CounterAssignment",
    "AnswerCounter",
    "MarkOnTheWay",
    "MarkOnSite",
    "MarkMissed",
    "MarkAssignmentDone",
    "CancelAssignment",
    "ConfirmAssignment",
)


@pytest.fixture
def schema_dir(tmp_path: Path) -> Iterator[Path]:
    with provider(tmp_path) as directory:
        yield directory


@pytest.fixture
def db(new_db: Callable[[], DbTarget], schema_dir: Path) -> DbTarget:
    target = new_db()
    create_schema(target)
    return target


@pytest.fixture
def world(db: DbTarget, monkeypatch: pytest.MonkeyPatch) -> WalkWorld:
    w = WalkWorld(db)
    w.people()
    w.editions()
    w.build()
    w.classify(monkeypatch)
    return w


@pytest.fixture
def web(world: WalkWorld, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Web]:
    """The API over the same ledger, one session (or agent token) for each HTTP reader."""
    monkeypatch.delenv("TL_SCHEMA_DIR", raising=False)
    root = tmp_path / "http"
    root.mkdir()
    harness = Harness.build(root, target=world.db)
    with harness.backend(False) as uow:
        bot = accounts.create_account(
            uow, username="bot", display_name="Bot", kind="agent", roles=["user"], password=None,
            by="svc:test",
        )  # fmt: skip
        _, agent_token = accounts.issue_agent_token(
            uow,
            account_id=bot.account_id,
            label="walk",
            expires_at=datetime.now(UTC) + timedelta(days=1),
            by="svc:test",
        )
    tokens = {
        reader: sessions.sign_in(harness.backend, username=name, password=PASSWORD)[1]
        for reader, name in HTTP_READERS.items()
        if reader != "agent"
    }
    tokens["agent"] = agent_token
    try:
        yield Web(harness, tokens)
    finally:
        harness.close()


class Web:
    def __init__(self, harness: Harness, tokens: dict[str, str]) -> None:
        self.harness = harness
        self.tokens = tokens
        self.client = harness.client_for(None)

    def get(self, reader: str, url: str, **params: Any) -> Answer:
        response = self.client.get(
            url, params=params, headers={"Authorization": f"Bearer {self.tokens[reader]}"}
        )
        assert response.status_code < 500, (reader, url, response.text[:300])
        return answer_of_response(response)

    def post(self, reader: str, url: str, body: dict[str, Any]) -> Answer:
        response = self.client.post(
            url, json=body, headers={"Authorization": f"Bearer {self.tokens[reader]}"}
        )
        assert response.status_code < 500, (reader, url, response.text[:300])
        return answer_of_response(response)


def moved(key: str) -> str:
    """A key of the same kind that was never made."""
    return f"{key[:-4]}9999"


def hidden_things(w: WalkWorld) -> dict[str, str]:
    """Every word of the restricted line that no reader of the open one may be given: ids, keys,
    the words of the restricted item and the ids of the inspection planned for its gate."""
    gates = w.traveler_gates(w.secret_traveler)
    return {
        "item id": w.secret_item,
        "item key": w.key(w.secret_item),
        "traveler id": w.secret_traveler,
        "traveler key": w.key(w.secret_traveler),
        "assignment id": w.secret_assignment,
        "assignment key": w.key(w.secret_assignment),
        "inspection id": gates["client-hold"],
        "inspection key": w.key(gates["client-hold"]),
        "word": SECRET_WORD,
    }


# --- the views (S4's read layer) as five readers -------------------------------------------------


@pytest.mark.parametrize("reader", OTHERS)
def test_the_views_answer_a_hidden_record_as_a_missing_one(world: WalkWorld, reader: str) -> None:
    t_key, a_key = world.key(world.secret_traveler), world.key(world.secret_assignment)
    calls: list[tuple[Callable[..., Any], str, str]] = [
        (route_views.traveler_detail, t_key, MISSING_KEY),
        (route_views.next_ready_step, t_key, MISSING_KEY),
        (assign_views.assignment_detail, a_key, moved(a_key)),
    ]
    for fn, hidden_key, missing_key in calls:
        hidden = Answer("ok", repr(world.read(reader, fn, hidden_key)))
        missing = Answer("ok", repr(world.read(reader, fn, missing_key)))
        assert_hidden_equals_missing(hidden, missing, swap={hidden_key: missing_key})
    for fn, wanted in (
        (route_views.traveler_list, {"state": "Open"}),
        (assign_views.assignment_list, {"assignee_id": "user:rob"}),
    ):
        page = world.read(reader, fn, **wanted)
        assert page.total == len(page.rows) == 1  # only the open one, counted and listed
    today = world.read(reader, assign_views.my_work_today, "user:rob", "2026-12-02")
    assert [d.row.id for d in today] == [world.open_assignment]
    for word in hidden_things(world).values():
        assert word not in repr(page) + repr(today), word


@pytest.mark.parametrize("reader", sorted(MAY_READ_SECRET))
def test_the_readers_of_the_restricted_item_read_the_whole_line(
    world: WalkWorld, reader: str
) -> None:
    assert route_views.traveler_detail  # the walk can fail: these readers do get an answer
    assert world.read(reader, route_views.traveler_list).total == 2
    assert world.read(reader, assign_views.assignment_list).total == 2
    detail = world.read(reader, route_views.traveler_detail, world.key(world.secret_traveler))
    assert detail is not None and detail.row.subject_title == SECRET_WORD
    today = world.read(reader, assign_views.my_work_today, "user:rob", "2026-12-02")
    assert len(today) == 2


# --- the generic record routes, the history and the event log ------------------------------------


def swap_for(world: WalkWorld, kind: str) -> dict[str, str]:
    things = hidden_things(world)
    return {things[f"{kind} id"]: MISSING_ID, things[f"{kind} key"]: moved(things[f"{kind} key"])}


@pytest.mark.parametrize("reader", ["user", "agent"])
@pytest.mark.parametrize("kind", ["traveler", "assignment", "item", "inspection"])
def test_the_generic_record_routes_answer_a_hidden_record_as_a_missing_one(
    world: WalkWorld, web: Web, reader: str, kind: str
) -> None:
    things = hidden_things(world)
    swap = swap_for(world, kind)
    for path in ("/records/{}", "/records/{}/history"):
        hidden = web.get(reader, path.format(things[f"{kind} id"]))
        missing = web.get(reader, path.format(MISSING_ID))
        assert hidden.status == 404
        assert_hidden_equals_missing(hidden, missing, swap=swap)
    hidden = web.get(reader, "/records/lookup", scope="project:P123", key=things[f"{kind} key"])
    missing = web.get(
        reader, "/records/lookup", scope="project:P123", key=moved(things[f"{kind} key"])
    )
    assert hidden.status == 404
    assert_hidden_equals_missing(hidden, missing, swap=swap)


@pytest.mark.parametrize("reader", sorted(HTTP_READERS))
def test_the_record_lists_count_only_what_the_reader_may_read(
    world: WalkWorld, web: Web, reader: str
) -> None:
    may = reader in MAY_READ_SECRET
    for record_type in (ROUTE_TYPE, ASSIGN_TYPE):
        listed = web.get(reader, "/records", scope="project:P123", record_type=record_type)
        counted = web.get(reader, "/records/count", scope="project:P123", record_type=record_type)
        assert listed.status == 200 and counted.status == 200, (listed, counted)
        assert len(json.loads(listed.body)) == (2 if may else 1)
        assert json.loads(counted.body)["count"] == (2 if may else 1)
    everything = web.get(reader, "/records", scope="project:P123", limit=5000).body
    for word in hidden_things(world).values():
        assert (word in everything) is may, (reader, word)


@pytest.mark.parametrize("reader", sorted(HTTP_READERS))
def test_the_readers_of_the_restricted_item_read_the_record_and_its_history(
    world: WalkWorld, web: Web, reader: str
) -> None:
    may = reader in MAY_READ_SECRET
    for record in (world.secret_traveler, world.secret_assignment):
        found = web.get(reader, f"/records/{record}")
        history = web.get(reader, f"/records/{record}/history")
        assert (found.status, history.status) == ((200, 200) if may else (404, 404))
    assert web.get(reader, f"/records/{world.open_traveler}").status == 200  # all read the open one


def scan_events(web: Web, reader: str, **params: Any) -> list[dict[str, Any]]:
    """Every event the reader is given, page by page (``/events`` leaves out what is hidden)."""
    found: list[dict[str, Any]] = []
    after = 0
    while True:
        page = web.get(reader, "/events", after=after, limit=1000, **params)
        assert page.status == 200, page
        body = json.loads(page.body)
        found += body["events"]
        if not body["has_more"]:
            return found
        after = body["next_seq"]


@pytest.mark.parametrize("reader", sorted(HTTP_READERS))
def test_the_event_log_names_nothing_of_the_restricted_line(
    world: WalkWorld, web: Web, reader: str
) -> None:
    may = reader in MAY_READ_SECRET
    events = scan_events(web, reader, scope="project:P123")
    text = json.dumps(events)
    types = {e["event_type"] for e in events}
    assert {"Traveler.Created", "Assignment.Offered"} <= types or reader == "agent"
    # the payload scan: ``Step.Recorded`` and ``Assignment.Offered`` name the traveler, the
    # assignment and the steps; the open line's events are read by all, the restricted one's by
    # the readers of the item and nobody else
    for word in hidden_things(world).values():
        assert (word in text) is may or reader == "agent", (reader, word)
    by_stream = {e["stream_id"] for e in events}
    assert (world.secret_traveler in by_stream) is may and world.open_traveler in by_stream
    assert (world.secret_assignment in by_stream) is may and world.open_assignment in by_stream


def test_an_offer_does_not_tell_which_hidden_assignment_it_replaces(
    world: WalkWorld, web: Web
) -> None:
    """``Assignment.Offered`` names the source (P2-RT2A S5): an open offer, a restricted source."""
    source = world.secret_assignment
    world.call("dora", "CancelAssignment", assignment_id=source, reason="moved")
    fields = {"window_start": "2026-12-01", "window_end": "2026-12-03", "assignee_id": "user:rob"}
    lines = [{"kind": "work", "text": "Sweep"}]
    made = world.call("dora", "OfferAssignment", reassigned_from=source, lines=lines, **fields)
    new = str(made.stream_id)
    for reader in sorted(HTTP_READERS):
        pages = [
            web.get(reader, f"/records/{new}"),
            web.get(reader, f"/records/{new}/history"),
            web.get(reader, f"/records/{new}/activity"),
        ]
        assert pages[0].status == pages[1].status == 200
        told = json.dumps(scan_events(web, reader, scope="project:P123"))
        shown = any(source in page.body for page in pages[1:]) or source in told
        assert shown is (reader in MAY_READ_SECRET), reader
        assert reader in MAY_READ_SECRET or source not in pages[0].body, reader


@pytest.mark.parametrize("reader", OTHERS)
@pytest.mark.parametrize("kind", ["traveler", "assignment", "item"])
def test_the_event_log_of_a_hidden_stream_is_the_log_of_a_missing_one(
    world: WalkWorld, web: Web, reader: str, kind: str
) -> None:
    things = hidden_things(world)
    hidden = web.get(reader, "/events", scope="project:P123", record_id=things[f"{kind} id"])
    missing = web.get(reader, "/events", scope="project:P123", record_id=MISSING_ID)
    assert hidden.status == 200
    assert_hidden_equals_missing(hidden, missing, swap=swap_for(world, kind))
    assert json.loads(hidden.body)["events"] == []


@pytest.mark.parametrize("reader", sorted(HTTP_READERS))
def test_no_new_event_makes_a_card(world: WalkWorld, web: Web, reader: str) -> None:
    """Every route and assign event says ``feed_policy: none`` and so makes no card: a card of
    these events names no record, so no class filter could hide it (L-P1-I6-6). Each reader's feed
    holds no card of a traveler or an assignment, and a reader below the restricted line holds as
    many cards as the plain user."""
    page = web.get(reader, "/feed", scope="project:P123", limit=200)
    assert page.status == 200, page
    items = json.loads(page.body)["items"]
    summaries = [str(i.get("summary", "")) for i in items]
    assert not [s for s in summaries if re.search(r"traveler|assignment|\bstep", s)], summaries
    text = json.dumps(items)
    for word in hidden_things(world).values():
        assert word not in text or reader in MAY_READ_SECRET, (reader, word)
    # the open records may still be named by the generic card of their creation (``Record.Created``
    # is not a route or assign event); no other card names them, and that card counts its records
    for item in items:
        if {world.open_traveler, world.open_assignment} & set(item["record_ids"]):
            made = re.fullmatch(r"\w+ created (a record|\d+ records)", item["summary"])
            assert made, item
            count = 1 if made.group(1) == "a record" else int(made.group(1).split()[0])
            assert count == len(item["record_ids"]), item
    if reader not in MAY_READ_SECRET:  # the restricted line adds no card for a reader below it
        plain = web.get("user", "/feed", scope="project:P123", limit=200)
        assert len(json.loads(plain.body)["items"]) == len(items), reader


def feed_items(web: Web, reader: str) -> list[dict[str, Any]]:
    page = web.get(reader, "/feed", scope="project:P123", limit=200)
    assert page.status == 200, page
    return list(json.loads(page.body)["items"])


@pytest.mark.parametrize("reader", sorted(OTHERS))
def test_a_reader_below_the_restricted_line_holds_the_cards_it_may_see_and_no_gate_card(
    world: WalkWorld, web: Web, reader: str
) -> None:
    """The ``Inspection.Planned`` card of every gate ``CreateTraveler`` plans said "uma planned an
    inspection" with no record id, so no class filter could hide it from a reader of a hidden
    traveler (F1 of the RT-1 interim security review). The events say ``feed_policy: none`` and
    make no card. A reader's cards are the controller's cards less those all of whose records
    the real filter hides from it, and no card of it names an inspection."""
    secret = {
        world.secret_item,
        world.secret_traveler,
        world.secret_assignment,
        *world.traveler_gates(world.secret_traveler).values(),
    }
    assert world.traveler_gates(world.secret_traveler), "the world plans a gate inspection"
    full = feed_items(web, "controller")
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        expected = [
            i
            for i in full
            if not i["record_ids"]
            or not all(cf.is_hidden(conn, rid, READERS[reader]) for rid in i["record_ids"])
        ]
    mine = feed_items(web, reader)
    assert len(mine) == len(expected), (reader, [i["summary"] for i in mine])
    assert not [i for i in mine if re.search(r"inspection", i["summary"])], mine
    assert not [i for i in full if re.search(r"inspection", i["summary"])], full
    assert not secret & {rid for i in mine for rid in i["record_ids"]}, reader


# --- the commands: a hidden traveler or assignment answers as an id that never existed -----------


def refusal(world: WalkWorld, who: str, name: str, **fields: Any) -> Answer:
    with pytest.raises(Exception) as caught:  # noqa: PT011
        world.call(who, name, **fields)
    return answer_of_error(caught.value)


def command_calls(
    world: WalkWorld, traveler: str, assignment: str, item: str
) -> dict[str, dict[str, Any]]:
    step = {"traveler_id": traveler, "step_key": "formwork"}
    return {
        "CreateTraveler": {
            "subject_id": item,
            "route_package": "co.acme.routes",
            "route_id": "concrete-pour",
            "route_version": 1,
        },
        "RecordStep": step,
        "ConfirmStep": {**step, "attempt": 1, "seen_fact_event_ids": ["x"]},
        "RefuseStep": {**step, "attempt": 1, "reason": "Out of plumb"},
        "HoldStep": {**step, "reason": "Wrong grade"},
        "LiftHold": {**step, "reason": "Fixed"},
        "WaiveStep": {**step, "attempt": 1, "reason": "Not needed"},
        "AddStep": {**step, "cause_ref": item},
        "VoidTraveler": {"traveler_id": traveler, "reason": "Wrong item"},
        "ReconfigureTraveler": {
            "traveler_id": traveler,
            "target_version": 1,
            "delta_hash": "0" * 64,
            "reason": "New revision",
        },
        "SetTravelerLocation": {"traveler_id": traveler, "location_ref": "Grid B4"},
        "OfferAssignment": {
            "assignee_id": "user:ria",
            "window_start": "2026-12-02",
            "window_end": "2026-12-03",
            "lines": [{"kind": "step", "traveler_id": traveler, "step_key": "embeds"}],
        },
        "AcceptAssignment": {"assignment_id": assignment},
        "DeclineAssignment": {"assignment_id": assignment, "reason": "No crane"},
        "CounterAssignment": {
            "assignment_id": assignment,
            "window_start": "2026-12-04",
            "window_end": "2026-12-05",
            "reason": "Pour moved",
        },
        "AnswerCounter": {"assignment_id": assignment, "accept": True},
        "MarkOnTheWay": {"assignment_id": assignment},
        "MarkOnSite": {"assignment_id": assignment},
        "MarkMissed": {"assignment_id": assignment, "reason": "Nobody came"},
        "MarkAssignmentDone": {"assignment_id": assignment},
        "CancelAssignment": {"assignment_id": assignment, "reason": "Plan changed"},
        "ConfirmAssignment": {"assignment_id": assignment, "seen": []},
    }


@pytest.mark.parametrize("who", ["con", "rob", "uma"])
def test_every_command_answers_a_hidden_record_as_a_missing_one(world: WalkWorld, who: str) -> None:
    hidden = command_calls(world, world.secret_traveler, world.secret_assignment, world.secret_item)
    missing = command_calls(world, MISSING_ID, MISSING_ID, MISSING_ID)
    assert set(hidden) == set(NAMED)
    for name in NAMED:
        seen = refusal(world, who, name, **hidden[name])
        gone = refusal(world, who, name, **missing[name])
        assert_hidden_equals_missing(seen, gone)
        if who == "con":  # holds every word: the refusal is the unknown id, for each command
            assert (seen.status, seen.body) == ("RecordNotFoundError", "no record with that id")


def test_a_hidden_traveler_is_not_offered_to_a_person_who_cannot_read_it(
    world: WalkWorld,
) -> None:
    """The controller offers a step of the restricted traveler to ``rob``, who cannot read it:
    the answer is that of an account that does not exist."""
    lines = [{"kind": "step", "traveler_id": world.secret_traveler, "step_key": "embeds"}]
    fields = {"window_start": "2026-12-02", "window_end": "2026-12-03", "lines": lines}
    cannot = refusal(world, "dora", "OfferAssignment", assignee_id="user:rob", **fields)
    unknown = refusal(world, "dora", "OfferAssignment", assignee_id="user:nobody", **fields)
    assert_hidden_equals_missing(cannot, unknown)
    assert cannot.status == "AssignRuleError"
    made = world.call("dora", "OfferAssignment", assignee_id="user:ada", **fields)  # who can
    assert made.stream_id


# --- the generic commands ------------------------------------------------------------------------


@pytest.mark.parametrize("record_type", [ROUTE_TYPE, ASSIGN_TYPE])
def test_no_generic_command_reaches_a_traveler_or_an_assignment(record_type: str) -> None:
    assert len(GENERIC_COMMANDS) >= 13
    for command in sorted(GENERIC_COMMANDS):
        with pytest.raises(UnsupportedRecordTypeError, match="changes through the"):
            require_generic_command(record_type, command)


def test_a_link_to_or_from_a_hidden_record_answers_as_a_missing_one(
    world: WalkWorld, web: Web
) -> None:
    reader = "user"
    other = str(web.harness.create_record("NOTE-1").stream_id)  # a plain record: it takes links
    for kind in ("traveler", "assignment"):
        hidden_id = hidden_things(world)[f"{kind} id"]
        for field in ("from_id", "to_id"):
            body = {
                "scope": "project:P123",
                field: hidden_id,
                "from_id" if field == "to_id" else "to_id": other,
            }
            seen = web.post(reader, "/commands/AddLink", body)
            gone = web.post(reader, "/commands/AddLink", {**body, field: MISSING_ID})
            assert seen.status == 404 and '"record_not_found"' in seen.body, seen
            assert_hidden_equals_missing(seen, gone, swap={hidden_id: MISSING_ID})
            if field == "from_id":  # the reader of the restricted item is told what it is
                told = web.post("controller", "/commands/AddLink", body)
                assert told.status == 422 and "unsupported_record_type" in told.body


GENERIC_BODIES: dict[str, dict[str, Any]] = {
    "UpdateRecord": {"expected_version": 1, "changes": {"title": "x"}},
    "SetPsetValues": {"expected_version": 1, "pset": "x", "layer": "custom", "values": {}},
    "TransitionWorkflow": {"expected_version": 1, "transition": "start"},
}


def test_a_generic_command_or_an_upload_to_a_hidden_record_answers_as_a_missing_one(
    world: WalkWorld, web: Web
) -> None:
    upload = {
        "scope": "project:P123",
        "slot": None,
        "filename": "a.pdf",
        "content_type": "application/pdf",
        "size": 4,
        "sha256": "0" * 64,
    }
    for kind in ("traveler", "assignment"):
        hidden_id = hidden_things(world)[f"{kind} id"]
        calls = [
            (f"/commands/{name}", {"scope": "project:P123", **body})
            for name, body in GENERIC_BODIES.items()
        ] + [("/uploads", upload), ("/files/attach", upload)]
        for url, body in calls:
            key = (
                "record_id"
                if "record_id" in body or url in ("/uploads", "/files/attach")
                else "stream_id"
            )
            seen = web.post("user", url, {**body, key: hidden_id})
            gone = web.post("user", url, {**body, key: MISSING_ID})
            assert seen.status == 404 and '"record_not_found"' in seen.body, (url, seen)
            assert_hidden_equals_missing(seen, gone, swap={hidden_id: MISSING_ID})


def test_two_words_are_needed_to_confirm_an_assignment(world: WalkWorld) -> None:
    """``assign.confirm`` alone and ``route.step.confirm`` alone are each refused; both succeed
    when the confirmer is not a doer; ``ConfirmStep`` refuses a holder of ``assign.confirm``
    only."""
    traveler = world.open_traveler_on_new_item()
    assignment = world.offer(traveler, to="rob")
    world.call("rob", "AcceptAssignment", assignment_id=assignment)
    world.step("rob", traveler, "formwork", assignment_id=assignment)
    world.step("rob", traveler, "rebar", assignment_id=assignment)
    world.call("rob", "MarkAssignmentDone", assignment_id=assignment)
    seen = [
        {
            "traveler_id": traveler,
            "step_key": key,
            "attempt": 1,
            "seen_fact_event_ids": world.fact_ids(traveler, key),
        }
        for key in ("formwork", "rebar")
    ]
    from tl_core.auth.errors import ForbiddenError

    for who in ("aco", "rco"):  # assign.confirm only; route.step.confirm only
        with pytest.raises(ForbiddenError):
            world.call(who, "ConfirmAssignment", assignment_id=assignment, seen=seen)
    with pytest.raises(ForbiddenError):  # assign.confirm only may not confirm a step either
        world.call(
            "aco",
            "ConfirmStep",
            traveler_id=traveler,
            step_key="formwork",
            attempt=1,
            seen_fact_event_ids=seen[0]["seen_fact_event_ids"],
        )
    assert world.state_of(assignment, "Offered") == "Done"
    world.call("con", "ConfirmAssignment", assignment_id=assignment, seen=seen)
    assert world.state_of(assignment, "Offered") == "Confirmed"


def test_the_doers_and_the_assignee_may_not_confirm_whichever_words_they_hold(
    world: WalkWorld,
) -> None:
    traveler = world.open_traveler_on_new_item()
    assignment = world.offer(traveler, to="rob")
    for who in ("rob", "ria"):  # both hold both words
        world.grant(who, "route", "superuser")
        world.grant(who, "assign", "superuser")
    world.call("rob", "AcceptAssignment", assignment_id=assignment)
    world.step("rob", traveler, "formwork", assignment_id=assignment)  # the recorder and assignee
    world.step("ria", traveler, "formwork")  # a corroborating recorder
    world.step("rob", traveler, "rebar", assignment_id=assignment)
    world.call("rob", "MarkAssignmentDone", assignment_id=assignment)
    from tl_core.auth.errors import ForbiddenError

    seen = [
        {
            "traveler_id": traveler,
            "step_key": key,
            "attempt": 1,
            "seen_fact_event_ids": world.fact_ids(traveler, key),
        }
        for key in ("formwork", "rebar")
    ]
    for who in ("rob", "ria"):
        with pytest.raises(ForbiddenError):
            world.call(who, "ConfirmAssignment", assignment_id=assignment, seen=seen)
        with pytest.raises(ForbiddenError):
            world.call(
                who,
                "ConfirmStep",
                traveler_id=traveler,
                step_key="formwork",
                attempt=1,
                seen_fact_event_ids=seen[0]["seen_fact_event_ids"],
            )
    world.call("con", "ConfirmAssignment", assignment_id=assignment, seen=seen)


# --- the agent walk ------------------------------------------------------------------------------


def test_an_agent_reads_at_the_lowest_class_and_no_route_or_assign_command_runs_for_it() -> None:
    agent = READERS["agent"]
    assert (agent.level, agent.account, agent.system) == (0, "", False)
    proposed = {item.model.__name__ for item in module_proposables().values()}
    # P2-RT2A S7b: four are proposable, and a person accepts each (tests/services/
    # test_never_delegable.py holds the closed list)
    offered = {"CreateTraveler", "RecordStep", "SetTravelerLocation", "OfferAssignment"}
    assert proposed & set(NAMED) == offered
    marks = tomllib.loads((TOOLS / "delegation_marks.toml").read_text())
    assert not set(marks.get("eligible", {})) & set(NAMED)
    from tl_mod_assign.module import ASSIGN_COMMANDS
    from tl_mod_route.module import ROUTE_COMMANDS

    rows = {c.model.__name__: c for c in (*ROUTE_COMMANDS, *ASSIGN_COMMANDS)}
    # P2-RT2A S2: who is in a crew decides who may not sign its work
    crews = {"FormCrew", "AddCrewMember", "EndCrewMember", "SetForeman", "DisbandCrew"}
    assert set(rows) == set(NAMED) | crews
    assert not proposed & crews and not set(marks.get("eligible", {})) & crews
    for name in (*crews, "ConfirmStep", "RefuseStep", "LiftHold", "ConfirmAssignment"):
        assert rows[name].meta["delegation"] == "excluded:reserved", name
    assert all(c.meta["delegation"].startswith("excluded:") for c in rows.values())


def test_the_two_new_subject_rows_are_the_ones_the_spec_names() -> None:
    rows = {x.record_type: (x.table, x.id_column, x.column) for x in cf.subject_links()}
    assert rows[ROUTE_TYPE] == ("cur_route_traveler", "id", "subject_id")
    assert rows[ASSIGN_TYPE] == ("cur_assign_assignment", "id", "traveler_id")


def evidence_file(web: Web, record: str) -> str:
    """A file attached to ``record`` by the controller (who may read it); its id."""
    body = b"%PDF-1.7 evidence"
    declared = {
        "scope": "project:P123",
        "record_id": record,
        "slot": "attachment",
        "filename": "e.pdf",
        "content_type": "application/pdf",
        "size": len(body),
        "sha256": hashlib.sha256(body).hexdigest(),
    }
    headers = {"Authorization": f"Bearer {web.tokens['controller']}"}
    ticket = web.client.post("/uploads", json=declared, headers=headers)
    assert ticket.status_code == 200, ticket.text
    sent = web.client.put(
        f"/uploads/{ticket.json()['upload_id']}/content",
        params={"scope": "project:P123"},
        content=body,
        headers=headers,
    )
    assert sent.status_code == 200, sent.text
    return str(sent.json()["file_id"])


def restricted_submission(world: WalkWorld) -> str:
    """A submitted form whose answers are restricted (the template's ``answer_class``), made by
    the admin: its author reads it whatever its class, so not the plain reader ``rob``."""
    from tl_testkit.forms.forms_world import World as Forms

    forms = Forms(world.db)
    template = forms.template(answer_class="restricted")
    return str(forms.submit("ada", template).stream_id)


def history_and_events_hold(web: Web, world: WalkWorld, evidence_id: str) -> list[str]:
    """The readers (user, agent) whose history or events of the open traveler name the id."""
    named = []
    for reader in ("user", "agent"):
        history = web.get(reader, f"/records/{world.open_traveler}/history")
        events = json.dumps(scan_events(web, reader, scope="project:P123"))
        assert history.status == 200
        if evidence_id in history.body or evidence_id in events:
            named.append(reader)
    return named


def test_an_evidence_file_of_a_hidden_record_stays_out_of_the_history_of_a_traveler_others_read(
    world: WalkWorld, web: Web
) -> None:
    """``Step.Recorded`` carries the ids of the files and lots a recorder attached as evidence. A
    controller attaches a file of a restricted record; the traveler is open: the id of that file
    is in the fact, and a plain user reads that traveler's history."""
    file_id = evidence_file(web, world.hidden_record())
    # the recorder is a controller who can see the file; the fact would carry its id to every
    # reader, so the handler checks the id as the lowest viewer and refuses it as a missing one
    fields = {"traveler_id": world.open_traveler, "step_key": "embeds"}
    hidden = refusal(world, "dora", "RecordStep", evidence={"file_ids": [file_id]}, **fields)
    missing = refusal(world, "dora", "RecordStep", evidence={"file_ids": ["never-made"]}, **fields)
    assert hidden == missing
    assert history_and_events_hold(web, world, file_id) == []


def test_a_restricted_submission_stays_out_of_the_history_of_a_traveler_others_read(
    world: WalkWorld, web: Web
) -> None:
    """The submission id goes into ``Step.Recorded`` too: a submission a plain reader cannot read
    (its answers are restricted) answers as an id that was never made, and is in no history."""
    submission = restricted_submission(world)
    with cf.use_viewer(READERS["controller"]):
        with open_uow(world.db, readonly=True) as uow:
            assert not cf.is_hidden(uow.conn(), submission)  # the recorder reads it
    with cf.use_viewer(READERS["user"]):
        with open_uow(world.db, readonly=True) as uow:
            assert cf.is_hidden(uow.conn(), submission)  # a plain reader does not
    fields = {"traveler_id": world.open_traveler, "step_key": "embeds"}
    hidden = refusal(world, "dora", "RecordStep", evidence={"submission_id": submission}, **fields)
    missing = refusal(world, "dora", "RecordStep", evidence={"submission_id": MISSING_ID}, **fields)
    assert hidden == missing
    assert history_and_events_hold(web, world, submission) == []


def test_evidence_of_a_restricted_traveler_is_checked_as_a_viewer_who_reads_it(
    world: WalkWorld, web: Web
) -> None:
    """The readers of a restricted traveler are controllers: a controller recording on it may
    attach what controllers read (a file of a restricted record, a restricted submission), and the
    ids are in the fact only they read. An open traveler refuses the same ids (above)."""
    file_id = evidence_file(web, world.hidden_record())
    submission = restricted_submission(world)
    fields = {"traveler_id": world.secret_traveler, "step_key": "embeds"}
    world.call("dora", "RecordStep", evidence={"file_ids": [file_id]}, **fields)
    evidence = {"submission_id": submission, "file_ids": [file_id]}
    world.grant("ada", "route", "superuser")  # an admin reads restricted too
    world.call("ada", "RecordStep", evidence=evidence, **fields)  # a corroborating fact
    # an id nobody can read is still refused, and the answer is the one of a never-made id
    ghost = refusal(world, "dora", "RecordStep", evidence={"file_ids": ["never-made"]}, **fields)
    assert (
        ghost.body
        == refusal(world, "dora", "RecordStep", evidence={"lot_ids": [MISSING_ID]}, **fields).body
    )
    facts = world.fact_ids(world.secret_traveler, "embeds")
    assert len(facts) == 2


# --- the duplicate check of CreateTraveler (D20) -------------------------------------------------

CREATE = {"route_package": "co.acme.routes", "route_id": "concrete-pour", "route_version": 1}


def test_a_live_traveler_the_creator_cannot_read_answers_as_an_unknown_id(
    world: WalkWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The item is readable and its live traveler is not (the real filter hides a traveler with its
    item, so this one is hidden by hand): ``traveler_exists`` would tell the creator that a record
    they may not read exists. A readable live traveler still answers ``traveler_exists``."""
    fields = {"subject_id": world.open_item, **CREATE}
    exists = refusal(world, "uma", "CreateTraveler", **fields)
    assert (exists.status, exists.body) == (
        "RouteStateError",
        "that record already has a traveler for that route",
    )
    real = cf.is_hidden
    monkeypatch.setattr(
        cf,
        "is_hidden",
        lambda conn, rid, viewer=None: rid == world.open_traveler or real(conn, rid, viewer),
    )
    hidden = refusal(world, "uma", "CreateTraveler", **fields)
    missing = refusal(world, "uma", "CreateTraveler", subject_id=MISSING_ID, **CREATE)
    assert_hidden_equals_missing(hidden, missing)
    assert (hidden.status, hidden.body) == ("RecordNotFoundError", "no record with that id")


def test_a_restricted_item_with_a_traveler_answers_the_creator_below_it_as_an_unknown_id(
    world: WalkWorld,
) -> None:
    fields = {"subject_id": world.secret_item, **CREATE}
    hidden = refusal(world, "con", "CreateTraveler", **fields)
    missing = refusal(world, "con", "CreateTraveler", subject_id=MISSING_ID, **CREATE)
    assert_hidden_equals_missing(hidden, missing)
    told = refusal(world, "dora", "CreateTraveler", **fields)  # who may read it is told
    assert told.status == "RouteStateError"


# --- the harness itself --------------------------------------------------------------------------


def test_the_harness_compares_status_text_and_counts() -> None:
    hidden = Answer(404, '{"message":"no record \'AAA\'"}', 0)
    swap = {"AAA": "BBB"}
    assert_hidden_equals_missing(
        hidden, Answer(404, hidden.body.replace("AAA", "BBB"), 0), swap=swap
    )
    differs = (
        Answer(422, hidden.body.replace("AAA", "BBB"), 0),  # another status
        Answer(404, hidden.body.replace("AAA", "BBB").replace("no record", "no such record"), 0),
        Answer(404, hidden.body.replace("AAA", "BBB"), 1),  # another count
        Answer(404, hidden.body, 0),  # the id was not swapped
    )
    for other in differs:
        with pytest.raises(AssertionError):
            assert_hidden_equals_missing(hidden, other, swap=swap)


def test_the_world_hides_the_restricted_line_from_the_lowest_readers_only(world: WalkWorld) -> None:
    low, high = READERS["user"], READERS["controller"]
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        for record in (world.secret_item, world.secret_traveler, world.secret_assignment):
            assert cf.is_hidden(conn, record, low) and not cf.is_hidden(conn, record, high)
            assert cf.is_hidden(conn, record, READERS["agent"])
            assert not cf.is_hidden(conn, record, READERS["system"])
        for record in (world.open_item, world.open_traveler, world.open_assignment):
            assert not cf.is_hidden(conn, record, low)


# --- the reads before a reconfigure (P2-RT2A S6b) ------------------------------------------------


@pytest.mark.parametrize("reader", sorted(READERS))
def test_the_due_list_and_the_preview_as_five_readers(
    world: WalkWorld, web: Web, schema_dir: Path, reader: str
) -> None:
    newer = world.open_traveler_on_new_item()  # its key sorts after the restricted one
    path = schema_dir / "co.acme.routes@1.0.0.yaml"
    text = path.read_text(encoding="utf-8").replace("version: 1.0.0", "version: 1.1.0")
    text = text.replace("  version: 1\n", "  version: 2\n")
    (schema_dir / "co.acme.routes@1.1.0.yaml").write_text(text, "utf-8")
    keys = [world.key(t) for t in (world.open_traveler, world.secret_traveler, newer)]
    may = reader in MAY_READ_SECRET
    readable = keys if may else [keys[0], keys[2]]
    if reader == "system":  # no HTTP caller is the system: the view itself
        with open_uow(world.db, readonly=True) as uow, cf.system_view():
            page = reconfigure_reads.due(uow.conn(), "project:P123")
            assert [r.key for r in page.rows] == readable
            assert reconfigure_reads.preview(uow.conn(), "project:P123", keys[1]) is not None
        return
    due = "/projects/P123/reconfiguration-due"
    one = "/projects/{}/travelers/{}/reconfiguration"
    answers = [web.get(reader, due), web.get(reader, one.format("P123", keys[0]))]
    if reader == "agent":
        answers.append(web.get(reader, one.format("P123", keys[1])))
        answers.append(web.get(reader, one.format("P123", MISSING_KEY)))
        for traveler in (world.open_traveler, MISSING_ID):
            body = {"scope": "project:P123", "traveler_id": traveler, "location_ref": "Grid B4"}
            answers.append(web.post(reader, "/commands/SetTravelerLocation", body))
        assert [a.status for a in answers] == [403] * 6
        assert not any(key in a.body for a in answers for key in keys)
        return
    body = json.loads(answers[0].body)
    assert answers[0].status == 200 and answers[1].status == 200, answers
    assert [r["key"] for r in body["rows"]] == readable and body["next"] is None
    assert {r["why"] for r in body["rows"]} == {"version"}
    seen: list[str] = []
    after = ""
    while after is not None:
        page = json.loads(web.get(reader, due, limit=1, after=after).body)
        assert len(page["rows"]) == 1
        seen.append(page["rows"][0]["key"])
        after = page["next"]
    assert seen == readable
    for answer in answers:
        assert world.secret_traveler not in answer.body and SECRET_WORD not in answer.body
        assert not any(i in answer.body for i in (world.open_traveler, newer))
    hidden = web.get(reader, one.format("P123", keys[1]))
    if may:
        assert hidden.status == 200
        return
    missing = web.get(reader, one.format("P123", MISSING_KEY))
    other = web.get(reader, one.format("P999", keys[0]))
    assert hidden.status == 404 and "no traveler" in hidden.body
    assert_hidden_equals_missing(hidden, missing)
    assert_hidden_equals_missing(other, missing)
