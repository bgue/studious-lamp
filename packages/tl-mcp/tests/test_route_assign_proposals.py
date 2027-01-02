"""P2-RT2A S7b: ``propose_traveler``, ``propose_step_record``, ``propose_traveler_location`` and
``propose_assignment_offer``: file, accept as a person, and what no key or text may tell."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
import yaml
from mcp.server.mcpserver.exceptions import ToolError
from sqlalchemy import text
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_cli.proposal import queue_line, show_lines
from tl_core import confidentiality as cf
from tl_core.auth import accounts
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import holder_for_actor
from tl_core.services import agent_scope, proposals
from tl_core.services.agent_stop import StopAgent, handle_stop_agent
from tl_core.services.errors import (
    ProposalAccessError,
    ProposalDeciderError,
    ProposalNotFoundError,
)
from tl_core.util import new_ulid
from tl_mcp.identity import MCP_ACTIONS
from tl_mcp.server import build_server
from tl_mod_assign.testing import PACKAGE, PACKAGE_NAME, provider, write_package
from tl_mod_assign.walk_world import WalkWorld
from tl_mod_quality.testing import provider as quality_provider
from tl_mod_route import reconfigure_reads
from tl_mod_route.errors import (
    MSG_ATTEMPT_MOVED,
    MSG_EVIDENCE,
    MSG_ID_VALUE,
    MSG_ROUTE_MOVED,
    RouteStateError,
)
from tl_mod_route.handlers import step as step_handlers
from tl_testkit.mcp.mcp_harness import McpHarness

SCOPE = "project:P123"
AGENT = "agent:bot"
NAMES = (
    "propose_traveler",
    "propose_step_record",
    "propose_traveler_location",
    "propose_assignment_offer",
)
NO_KEY = "no record with that key"
NUL_TEXT = "a name must not hold a null character"
NO_ASSIGNEE = "no such account"
WINDOW = {"window_start": "2026-12-02", "window_end": "2026-12-03"}
STEPS_SQL = "SELECT COUNT(*) FROM events WHERE event_type NOT LIKE 'Proposal.%'"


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
    with open_uow(db) as uow:
        accounts.create_account(
            uow, username="bot", display_name="Bot", kind="agent", roles=["user"], password=None,
            by="svc:test",
        )  # fmt: skip
    for module in ("route", "assign", "quality"):
        w.grant("bot", module, "user")
    return w


@pytest.fixture
def env(tmp_path: Path, world: WalkWorld) -> Iterator[McpHarness]:
    built = McpHarness.build(tmp_path, target=world.db)
    try:
        yield built
    finally:
        built.close()


# --- helpers ------------------------------------------------------------------------------------


def call(env: McpHarness, tool: str, **arguments: Any) -> str:
    """The reply or the error of one call by the agent, as one text."""
    arguments.setdefault("project", "P123")
    try:
        result = asyncio.run(build_server(env.factory, actor=AGENT).call_tool(tool, arguments))
    except ToolError as exc:
        return f"ERROR {exc}"
    return json.dumps(result.structured_content, sort_keys=True)  # type: ignore[union-attr]


def filed(env: McpHarness, tool: str, **arguments: Any) -> str:
    said = call(env, tool, **arguments)
    assert not said.startswith("ERROR"), said
    proposal = json.loads(said)["proposal"]
    assert (proposal["status"], proposal["agent"], proposal["tool"]) == ("pending", AGENT, tool)
    return str(proposal["proposal_id"])


def refused(env: McpHarness, tool: str, **arguments: Any) -> str:
    said = call(env, tool, **arguments)
    assert said.startswith("ERROR"), said
    return said.split(": ", 1)[1]


def accept(world: WalkWorld, env: McpHarness, proposal_id: str, by: str) -> Any:
    """Accept as the API does: the person's module roles and the person's viewer."""
    with env.factory(True) as uow:
        holder = holder_for_actor(uow.conn(), by)
        viewer = cf.viewer_for_actor(uow.conn(), by)
    with cf.use_viewer(viewer):
        return proposals.accept_or_fail(env.factory, proposal_id=proposal_id, by=by, holder=holder)


def queue(env: McpHarness, by: str) -> list[Any]:
    with env.factory(True) as uow:
        with cf.use_viewer(cf.viewer_for_actor(uow.conn(), by)):
            return proposals.list_proposals(uow.conn(), SCOPE)


def things(world: WalkWorld) -> int:
    """Events that are not of a proposal."""
    return int(world.scalar(STEPS_SQL))


def payload(world: WalkWorld, event_type: str) -> tuple[dict[str, Any], str, str]:
    """Payload, actor and source of the latest event of a type."""
    row = world.rows(
        "SELECT payload, actor, source FROM events WHERE event_type = :t ORDER BY seq DESC LIMIT 1",
        t=event_type,
    )[0]
    body = row["payload"]
    return (json.loads(body) if isinstance(body, str) else body), row["actor"], row["source"]


def new_item(world: WalkWorld) -> str:
    item = world.scope_item()
    world.set_class(item, "internal")
    return item


def traveler_args(world: WalkWorld, item_key: str) -> dict[str, Any]:
    return {
        "subject_key": item_key,
        "route_package": PACKAGE_NAME,
        "route_id": "concrete-pour",
        "route_version": 1,
    }


def offer_args(traveler_key: str, assignee: str = "user:rob") -> dict[str, Any]:
    return {
        "assignee": assignee,
        **WINDOW,
        "lines": [{"kind": "step", "traveler_key": traveler_key, "step_key": "formwork"}],
    }


def fresh_traveler(world: WalkWorld) -> tuple[str, str]:
    """(id, key) of a traveler on a new item, with no assignment."""
    traveler = world.open_traveler_on_new_item()
    return traveler, world.key(traveler)


def form_crew(world: WalkWorld) -> str:
    made = world.run(
        "con",
        "FormCrew",
        {"name": "Concrete A", "members": "user:rob, user:ria", "foreman": "user:rob"},
    )
    return str(made.stream_id)


# --- the surface --------------------------------------------------------------------------------


def test_the_four_tools_propose_and_no_name_says_more(env: McpHarness) -> None:
    tools = {t.name: t for t in asyncio.run(env.server.list_tools())}
    for name in NAMES:
        notes = tools[name].annotations
        assert notes is not None and notes.read_only_hint is False, name
        assert f"mcp.{name}" in MCP_ACTIONS
    assert "reassigned_from" not in tools["propose_assignment_offer"].input_schema["properties"]
    assert not {"evidence", "assignment_id", "assignment_key"} & set(
        tools["propose_step_record"].input_schema["properties"]
    )
    verbs = ("confirm", "accept", "decline", "answer", "mark", "done", "missed", "cancel")
    for name in tools:
        assert not [v for v in (*verbs, "reconfigure") if v in name], name


# --- file, then a person accepts ----------------------------------------------------------------


def test_a_traveler_is_made_only_when_a_person_accepts(env: McpHarness, world: WalkWorld) -> None:
    item = new_item(world)
    before = things(world)
    pid = filed(env, "propose_traveler", **traveler_args(world, world.key(item)))
    assert things(world) == before
    done = accept(world, env, pid, "user:uma")
    assert done.status == "accepted", done.reason
    body, actor, source = payload(world, "Traveler.Created")
    assert (body["created_by"], actor, source) == ("user:uma", "user:uma", "mcp:bot")
    assert body["subject_id"] == item


def test_a_record_names_the_accepting_person_who_may_then_not_confirm(
    env: McpHarness, world: WalkWorld
) -> None:
    traveler, key = fresh_traveler(world)
    world.grant("rob", "route", "superuser")
    before = things(world)
    pid = filed(env, "propose_step_record", traveler_key=key, step_key="formwork")
    assert things(world) == before
    assert accept(world, env, pid, "user:rob").status == "accepted"
    body, actor, source = payload(world, "Step.Recorded")
    assert (body["recorded_by"], actor, source) == ("user:rob", "user:rob", "mcp:bot")
    seen = world.fact_ids(traveler, "formwork")
    args = {"traveler_id": traveler, "step_key": "formwork", "attempt": 1}
    with pytest.raises(ForbiddenError):
        world.call("rob", "ConfirmStep", seen_fact_event_ids=seen, **args)
    world.call("con", "ConfirmStep", seen_fact_event_ids=seen, **args)


def test_a_location_is_set_by_the_accepting_person(env: McpHarness, world: WalkWorld) -> None:
    _, key = fresh_traveler(world)
    before = things(world)
    pid = filed(env, "propose_traveler_location", traveler_key=key, location_ref="Bay 4")
    assert things(world) == before
    assert accept(world, env, pid, "user:uma").status == "accepted"
    body, actor, source = payload(world, "Traveler.LocationSet")
    assert (body["set_by"], body["location_ref"]) == ("user:uma", "Bay 4")
    assert (actor, source) == ("user:uma", "mcp:bot")


@pytest.mark.parametrize("to_crew", [False, True])
def test_an_offer_is_offered_by_the_accepting_person(
    env: McpHarness, world: WalkWorld, to_crew: bool
) -> None:
    _, key = fresh_traveler(world)
    crew = form_crew(world) if to_crew else None
    assignee = "user:rob" if crew is None else world.key(crew)
    before = things(world)
    pid = filed(env, "propose_assignment_offer", **offer_args(key, assignee))
    assert things(world) == before
    done = accept(world, env, pid, "user:uma")
    assert done.status == "accepted", done.reason
    body, actor, source = payload(world, "Assignment.Offered")
    assert (body["offered_by"], actor, source) == ("user:uma", "user:uma", "mcp:bot")
    assert body["assignee_id"] == (crew or "user:rob")
    assert body["assignee_kind"] == ("crew" if to_crew else "person")


def test_only_a_person_with_the_word_accepts(env: McpHarness, world: WalkWorld) -> None:
    _, key = fresh_traveler(world)
    pid = filed(env, "propose_step_record", traveler_key=key, step_key="formwork")
    offer = filed(env, "propose_assignment_offer", **offer_args(key))
    before = things(world)
    for one in (pid, offer):
        with pytest.raises(ProposalAccessError):
            accept(world, env, one, "user:vera")  # reads every module, writes none
        with pytest.raises(ProposalDeciderError):
            accept(world, env, one, AGENT)
    assert things(world) == before and len(queue(env, "user:uma")) == 2


def test_the_handler_decides_again_at_accept(env: McpHarness, world: WalkWorld) -> None:
    traveler, key = fresh_traveler(world)
    pid = filed(env, "propose_step_record", traveler_key=key, step_key="formwork")
    world.call("con", "HoldStep", traveler_id=traveler, step_key="formwork", reason="Wait")
    before = things(world)
    assert accept(world, env, pid, "user:uma").status == "failed"
    assert things(world) == before


def test_the_late_window_holds_at_propose_and_at_accept(
    env: McpHarness, world: WalkWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, key = fresh_traveler(world)
    args = {"traveler_key": key, "step_key": "formwork"}
    old = (datetime.now(UTC) - timedelta(hours=73)).isoformat()
    assert "too long ago" in refused(env, "propose_step_record", done_at=old, **args)
    # a time that has no UTC form is refused like any other old or future one
    for odd, said in (("0001-01-01T00:00:00+23:59", "too long ago"),
                      ("9999-12-31T23:59:59-23:59", "in the future")):  # fmt: skip
        assert said in refused(env, "propose_step_record", done_at=odd, **args)
    recent = (datetime.now(UTC) - timedelta(hours=71)).isoformat()
    pid = filed(env, "propose_step_record", done_at=recent, **args)
    later = datetime.now(UTC) + timedelta(hours=2)
    monkeypatch.setattr(step_handlers, "utcnow", lambda: later)
    before = things(world)
    assert accept(world, env, pid, "user:uma").status == "failed"
    assert things(world) == before


def test_a_step_that_needs_a_photo_is_refused_at_propose(
    env: McpHarness, world: WalkWorld, schema_dir: Path
) -> None:
    write_package(schema_dir, evidence={"form": "pour-record", "version": 1, "min_photos": 1})
    traveler = world.open_traveler_on_new_item()
    world.verify_gate(traveler)
    with env.factory(True) as uow:
        before = len(proposals.list_proposals(uow.conn(), SCOPE))
    said = refused(
        env,
        "propose_step_record",
        traveler_key=world.key(traveler),
        step_key="pour",
        quantity="12",
    )
    assert said == MSG_EVIDENCE, said
    assert len(queue(env, "user:uma")) == before


# --- what no key and no text may tell -----------------------------------------------------------


def issue_keys(world: WalkWorld) -> tuple[str, str]:
    """(the key of an issue, the key of its traveler)."""
    issue = str(
        world.call("uma", "RaiseIssue", issue_type="ncr", title="Crack", severity="minor").stream_id
    )
    traveler = str(world.scalar("SELECT id FROM cur_route_traveler WHERE subject_id = :i", i=issue))
    return world.key(issue), world.key(traveler)


def test_every_key_that_names_nothing_for_the_agent_answers_one_text(
    env: McpHarness, world: WalkWorld, tmp_path: Path
) -> None:
    (tmp_path / "quality").mkdir()
    with quality_provider(tmp_path / "quality"):
        issue, issue_traveler = issue_keys(world)
    secret = world.key(world.secret_traveler)
    shown = world.key(world.open_traveler)
    travelers = [secret, f"{secret[:-4]}9999", issue_traveler]
    for key in travelers:
        assert (
            refused(env, "propose_step_record", traveler_key=key, step_key="formwork") == NO_KEY
        ), key
        assert (
            refused(env, "propose_traveler_location", traveler_key=key, location_ref="x") == NO_KEY
        ), key
        assert refused(env, "propose_assignment_offer", **offer_args(key)) == NO_KEY, key
    subjects = [world.key(world.secret_item), "P123-SI-9999", issue, travelers[0], shown]
    for key in subjects:
        assert refused(env, "propose_traveler", **traveler_args(world, key)) == NO_KEY, key
    for project in ("P1", "P1\x00"):  # another project, and a null character (P2-READY T3)
        for tool, args in (
            ("propose_step_record", {"traveler_key": shown, "step_key": "formwork"}),
            ("propose_traveler_location", {"traveler_key": shown, "location_ref": "x"}),
            ("propose_assignment_offer", offer_args(shown)),
            ("propose_traveler", traveler_args(world, world.key(world.open_item))),
        ):
            said = refused(env, tool, project=project, **args)
            if "\x00" in project:
                assert said == NUL_TEXT, (tool, said)
            else:
                assert said == NO_KEY or "needs the" in said, (tool, project, said)
    for crew in ("P123-CRW-9999", "a\x00", shown, "user:a\x00", "user:ghost"):
        said = refused(env, "propose_assignment_offer", **offer_args(shown, crew))
        assert said == NO_ASSIGNEE, (crew, said)


def test_a_null_character_in_a_key_is_refused_by_name(env: McpHarness, world: WalkWorld) -> None:
    """Before any lookup, so the other text tells nothing of a record (P2-READY T3)."""
    bad = "a\x00"
    for tool, args in (
        ("propose_step_record", {"traveler_key": bad, "step_key": "formwork"}),
        ("propose_traveler_location", {"traveler_key": bad, "location_ref": "x"}),
    ):
        assert refused(env, tool, **args) == NUL_TEXT, tool
    # these two do not name the key in the resource of the call: it is looked up as any other
    assert refused(env, "propose_assignment_offer", **offer_args(bad)) == NO_KEY
    assert refused(env, "propose_traveler", **traveler_args(world, bad)) == NO_KEY


def test_a_null_character_in_a_text_is_a_plain_refusal(env: McpHarness, world: WalkWorld) -> None:
    _, key = fresh_traveler(world)
    item = world.key(new_item(world))
    bad = "a\x00"
    step = {"traveler_key": key, "step_key": "formwork"}
    offer = offer_args(key)
    work = {"kind": "work", "text": "Sweep"}
    cases: list[tuple[str, dict[str, Any]]] = [
        ("propose_step_record", {**step, "step_key": bad}),
        ("propose_step_record", {**step, "quantity": bad}),
        ("propose_step_record", {**step, "done_at": bad}),
        ("propose_step_record", {**step, "summary": bad}),
        ("propose_step_record", {**step, "intent": {"why": bad}}),
        ("propose_traveler_location", {"traveler_key": key, "location_ref": bad}),
        ("propose_assignment_offer", {**offer, "shift": bad}),
        ("propose_assignment_offer", {**offer, "place": bad}),
        ("propose_assignment_offer", {**offer, "location_ref": bad}),
        ("propose_assignment_offer", {**offer, "window_start": bad}),
        ("propose_assignment_offer", {**offer, "lines": [{**offer["lines"][0], "step_key": bad}]}),
        ("propose_assignment_offer", {**offer, "lines": [{**work, "text": bad}]}),
        ("propose_assignment_offer", {**offer, "lines": [{**work, "unit": bad}]}),
        ("propose_assignment_offer", {**offer, "lines": [{**work, "qty": bad}]}),
    ]
    for name in ("route_package", "route_id", "activity_ref", "location_ref"):
        cases.append(("propose_traveler", {**traveler_args(world, item), name: bad}))
    for inputs in ({bad: 1}, {"area": bad}):
        cases.append(("propose_traveler", {**traveler_args(world, item), "inputs": inputs}))
    for tool, args in cases:
        said = call(env, tool, project="P123", **args)
        # a bare "Error executing tool x" is an unhandled error, a database one included
        assert said.startswith("ERROR") and said != f"ERROR Error executing tool {tool}", (
            tool,
            args,
            said,
        )
    assert queue(env, "user:dora") == []


def test_the_queue_shows_nothing_of_a_record_the_reviewer_may_not_read(
    env: McpHarness, world: WalkWorld
) -> None:
    item = new_item(world)
    traveler = world.traveler("uma", item)
    key, item_key = world.key(traveler), world.key(item)
    other = world.key(new_item(world))
    ids = [
        filed(env, "propose_step_record", traveler_key=key, step_key="formwork"),
        filed(env, "propose_traveler_location", traveler_key=key, location_ref="Bay 4"),
        filed(env, "propose_assignment_offer", **offer_args(key)),
        filed(env, "propose_traveler", **traveler_args(world, other)),
    ]
    other_id = str(world.scalar("SELECT id FROM cur_core_record WHERE key = :k", k=other))
    assert len(queue(env, "user:uma")) == 4
    world.set_class(item, "restricted")
    world.set_class(other_id, "restricted")
    assert queue(env, "user:uma") == []
    shown = json.dumps([p.model_dump(mode="json") for p in queue(env, "user:uma")])
    assert key not in shown and item_key not in shown
    for one in ids:
        with pytest.raises(ProposalNotFoundError):
            accept(world, env, one, "user:uma")
    assert sorted(p.proposal_id for p in queue(env, "user:dora")) == sorted(ids)


def test_an_offer_to_an_agent_or_a_sim_account_is_refused(
    env: McpHarness, world: WalkWorld
) -> None:
    _, key = fresh_traveler(world)
    with open_uow(world.db) as uow:
        accounts.create_account(
            uow, username="sim", display_name="Sim", kind="sim", roles=["user"], password=None,
            by="svc:test",
        )  # fmt: skip
    for name in (AGENT, "user:bot", "user:sim"):
        said = refused(env, "propose_assignment_offer", **offer_args(key, name))
        assert said == NO_ASSIGNEE, (name, said)
    assert queue(env, "user:dora") == []


# --- the limits of an agent ---------------------------------------------------------------------


def all_four(world: WalkWorld) -> list[tuple[str, dict[str, Any]]]:
    _, key = fresh_traveler(world)
    return [
        ("propose_traveler", traveler_args(world, world.key(new_item(world)))),
        ("propose_step_record", {"traveler_key": key, "step_key": "formwork"}),
        ("propose_traveler_location", {"traveler_key": key, "location_ref": "Bay 4"}),
        ("propose_assignment_offer", offer_args(key)),
    ]


def test_the_daily_budget_applies(
    env: McpHarness, world: WalkWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    cases = all_four(world)
    monkeypatch.setenv("TL_AGENT_DAILY_PROPOSALS", "0")
    for tool, args in cases:
        assert "proposals for today" in refused(env, tool, **args), tool


def test_the_queue_cap_applies(
    env: McpHarness, world: WalkWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    cases = all_four(world)
    monkeypatch.setattr(agent_scope, "_queue_limit", lambda *_: 0)
    for tool, args in cases:
        assert refused(env, tool, **args) == agent_scope.QUEUE_FULL_TEXT, tool


def test_a_stopped_agent_files_nothing_and_nothing_of_it_is_accepted(
    env: McpHarness, world: WalkWorld
) -> None:
    cases = all_four(world)
    pid = filed(env, cases[1][0], **cases[1][1])
    with open_uow(world.db) as uow:
        handle_stop_agent(uow, StopAgent(actor="user:ada", source="test", agent=AGENT))
    for tool, args in cases:
        assert "stopped" in refused(env, tool, **args), tool
    with pytest.raises(Exception, match="stopped"):
        accept(world, env, pid, "user:uma")


def test_an_agent_with_no_grant_on_the_module_files_nothing(
    env: McpHarness, world: WalkWorld
) -> None:
    cases = all_four(world)
    with open_uow(world.db) as uow:
        sql = "DELETE FROM cur_account_module_role WHERE module IN ('route', 'assign')"
        uow.conn().execute(text(sql))
    for tool, args in cases:
        refused(env, tool, **args)
    assert queue(env, "user:dora") == []


# --- what the review of the proposals asked for (P2-RT2A S7c) ------------------------------------


def stored(env: McpHarness, proposal_id: str) -> Any:
    with env.factory(True) as uow:
        return proposals.get_proposal(uow.conn(), proposal_id)


def later_by(monkeypatch: pytest.MonkeyPatch, **ahead: int) -> None:
    moment = datetime.now(UTC) + timedelta(**ahead)
    monkeypatch.setattr(step_handlers, "utcnow", lambda: moment)


def test_a_record_left_without_a_time_keeps_the_time_it_was_proposed(
    env: McpHarness, world: WalkWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    traveler = world.open_traveler_on_new_item()
    world.verify_gate(traveler)
    key = world.key(traveler)
    before = datetime.now(UTC)
    pid = filed(env, "propose_step_record", traveler_key=key, step_key="pour", quantity="12.5")
    view = stored(env, pid)
    done_at = datetime.fromisoformat(view.command["done_at"])
    assert before - timedelta(seconds=1) <= done_at <= datetime.now(UTC)
    assert view.summary.startswith(f"Record step pour of {key}, done {done_at:%Y-%m-%dT%H:%M}")
    assert view.summary.endswith(", quantity 12.5 m3, by concrete-pour v1")
    later_by(monkeypatch, hours=73)
    seen = things(world)
    assert accept(world, env, pid, "user:uma").status == "failed"
    assert things(world) == seen
    tools = {t.name: t for t in asyncio.run(env.server.list_tools())}
    said = json.dumps(tools["propose_step_record"].input_schema["properties"]["done_at"])
    assert "time of this proposal" in said


def test_a_subject_of_a_type_closed_to_agents_answers_as_no_record(
    env: McpHarness, world: WalkWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert "techreg.Item" in agent_scope.closed_record_types()
    item = world.key(new_item(world))
    monkeypatch.setattr(agent_scope, "closed_record_types", lambda: frozenset({"awp.ScopeItem"}))
    assert refused(env, "propose_traveler", **traveler_args(world, item)) == NO_KEY
    assert queue(env, "user:dora") == []


def test_a_subject_with_a_hidden_live_traveler_answers_as_no_record(
    env: McpHarness, world: WalkWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    item = new_item(world)
    traveler = world.traveler("uma", item)
    args = traveler_args(world, world.key(item))
    original = cf.is_hidden

    def hidden(conn: Any, record_id: str, *rest: Any, **kw: Any) -> bool:
        return record_id == traveler or original(conn, record_id, *rest, **kw)

    monkeypatch.setattr(cf, "is_hidden", hidden)
    assert refused(env, "propose_traveler", **args) == NO_KEY


def free_text_arguments(world: WalkWorld) -> list[tuple[str, Callable[[str], dict[str, Any]]]]:
    """Every free-text argument of the four tools, as (tool, arguments given the value)."""
    _, key = fresh_traveler(world)
    item = world.key(new_item(world))
    traveler = traveler_args(world, item)
    step = {"traveler_key": key, "step_key": "formwork"}
    place = {"traveler_key": key, "location_ref": "Bay 4"}
    offer = offer_args(key)
    line = offer["lines"][0]
    work = {"kind": "work", "text": "Sweep"}

    def with_(tool: str, base: dict[str, Any], name: str) -> Any:
        return (tool, lambda value: {**base, name: value})

    def with_line(base: dict[str, Any], name: str) -> Any:
        return ("propose_assignment_offer", lambda v: {**offer, "lines": [{**base, name: v}]})

    names = ("subject_key", "route_package", "route_id", "activity_ref", "location_ref")
    cases = [with_("propose_traveler", traveler, n) for n in (*names, "summary")]
    cases.append(("propose_traveler", lambda v: {**traveler, "inputs": {"area": v}}))
    for name in ("traveler_key", "step_key", "quantity", "done_at", "summary"):
        cases.append(with_("propose_step_record", step, name))
    for name in ("traveler_key", "location_ref", "summary"):
        cases.append(with_("propose_traveler_location", place, name))
    for name in ("assignee", "shift", "place", "location_ref", "summary"):
        cases.append(with_("propose_assignment_offer", offer, name))
    cases += [with_line(line, n) for n in ("traveler_key", "step_key")]
    cases += [with_line(work, n) for n in ("text", "unit", "qty")]
    return cases


def test_an_id_in_a_text_answers_alike_hidden_or_never_made(
    env: McpHarness, world: WalkWorld
) -> None:
    ids = (world.secret_item, world.secret_traveler, world.open_item, new_ulid())
    #: longer than the schema allows: refused before the tool runs, with the caller's own value
    short = ("quantity", "unit", "qty")
    for tool, make in free_text_arguments(world):
        said = {call(env, tool, **make(one)) for one in ids}
        if any(f"'{name}': '?'" in str(make("?")) for name in short):
            assert all("string_too_long" in one for one in said), (tool, make("?"), said)
            continue
        assert len(said) == 1, (tool, make("?"), said)
        one = said.pop()
        assert one.startswith("ERROR") and one.endswith(MSG_ID_VALUE), (tool, make("?"), one)
    assert queue(env, "user:dora") == []


@pytest.mark.parametrize("refused_between", [True, False])
def test_an_old_proposal_does_not_record_the_next_attempt(
    env: McpHarness, world: WalkWorld, refused_between: bool
) -> None:
    traveler, key = fresh_traveler(world)
    pid = filed(env, "propose_step_record", traveler_key=key, step_key="formwork")
    assert stored(env, pid).command["attempt"] == 1
    if refused_between:
        world.call("rob", "RecordStep", traveler_id=traveler, step_key="formwork")
        world.call(
            "con",
            "RefuseStep",
            traveler_id=traveler,
            step_key="formwork",
            attempt=1,
            reason="Crooked",
        )
    before = things(world)
    done = accept(world, env, pid, "user:uma")
    if refused_between:
        assert done.status == "failed" and things(world) == before
        assert world.fact_ids(traveler, "formwork", 2) == []
        with pytest.raises(RouteStateError, match=MSG_ATTEMPT_MOVED):
            world.call("uma", "RecordStep", traveler_id=traveler, step_key="formwork", attempt=1)
    else:
        assert done.status == "accepted", done.reason
        assert len(world.fact_ids(traveler, "formwork")) == 1


def test_a_wrong_offer_answers_alike_whoever_it_is_for(env: McpHarness, world: WalkWorld) -> None:
    _, key = fresh_traveler(world)
    _, other = fresh_traveler(world)
    crew = world.key(form_crew(world))
    offer = offer_args(key)
    step = offer["lines"][0]
    wrong = [
        {**offer, "window_start": "2026-12-09", "window_end": "2026-12-01"},
        {**offer, "window_end": "2026-13-01"},
        {**offer, "lines": [{**step, "text": "Sweep"}]},
        {**offer, "lines": [step, step]},
        {**offer, "lines": [step, {**step, "traveler_key": other}]},
    ]
    for args in wrong:
        said = {
            call(env, "propose_assignment_offer", **{**args, "assignee": who})
            for who in ("user:rob", "user:ghost", crew, "P123-CRW-9999")
        }
        assert len(said) == 1, (args, said)
        assert NO_ASSIGNEE not in said.pop()


def test_an_agent_links_to_a_traveler_an_assignment_and_a_crew_and_nothing_more(
    env: McpHarness, world: WalkWorld
) -> None:
    """The core commands on the records of route and assign (S7b deviation 3; review Q3)."""
    traveler, key = fresh_traveler(world)
    record = world.key(new_item(world))
    crew = world.key(form_crew(world))
    assignment = world.key(world.open_assignment)

    def core(tool: str, **arguments: Any) -> str:
        try:
            result = asyncio.run(build_server(env.factory, actor=AGENT).call_tool(tool, arguments))
        except ToolError as exc:
            return f"ERROR {exc}"
        return json.dumps(result.structured_content)  # type: ignore[union-attr]

    before = things(world)
    for target in (key, assignment, crew):
        said = core(
            "link_records",
            from_record=record,
            to_record=target,
            scope=SCOPE,
            relation="references",
        )
        assert not said.startswith("ERROR"), (target, said)
        for tool, args in (
            (
                "link_records",
                {"from_record": target, "to_record": record, "relation": "references"},
            ),
            (
                "update_psets",
                {"record": target, "pset": "p", "layer": "custom", "values": {"a": 1}},
            ),
            ("transition_workflow", {"record": target, "transition": "start"}),
        ):
            said = core(tool, scope=SCOPE, **args)
            assert said.startswith("ERROR"), (tool, target, said)
    assert things(world) == before and len(queue(env, "user:dora")) == 3
    assert world.fact_ids(traveler, "formwork") == []


# --- a step is recorded against the definition the agent saw (S11 F1) -----------------------------


def next_route(schema_dir: Path, change: Callable[[dict[str, Any]], None]) -> None:
    """Route version 2 in ``co.acme.routes@1.1.0``: version 1 with ``change`` on its steps."""
    data = yaml.safe_load((schema_dir / f"{PACKAGE}.yaml").read_text(encoding="utf-8"))
    data["version"] = "1.1.0"
    data["routes"][0]["version"] = 2
    change({s["key"]: s for s in data["routes"][0]["steps"]})
    (schema_dir / "co.acme.routes@1.1.0.yaml").write_text(
        yaml.safe_dump(data, sort_keys=False), encoding="utf-8"
    )


def reconfigure(world: WalkWorld, traveler: str) -> None:
    key = world.key(traveler)
    with open_uow(world.db, readonly=True) as uow:
        with cf.use_viewer(cf.viewer_for_actor(uow.conn(), "user:con")):
            found = reconfigure_reads.preview(uow.conn(), SCOPE, key, 2)
    assert found is not None
    world.call(
        "con",
        "ReconfigureTraveler",
        traveler_id=traveler,
        target_version=2,
        delta_hash=found.delta_hash,
        reason="new revision",
    )


@pytest.mark.parametrize("step", ["formwork", "rebar"])
def test_an_old_proposal_does_not_record_after_a_reconfigure(
    env: McpHarness, world: WalkWorld, schema_dir: Path, step: str
) -> None:
    """``rebar`` is kept as it was: its proposal is refused too (the accepted cost)."""
    traveler, key = fresh_traveler(world)
    pid = filed(env, "propose_step_record", traveler_key=key, step_key=step)
    held = world.traveler_row(traveler)["route_hash"]
    assert stored(env, pid).command["route_hash"] == held

    def change(steps: dict[str, Any]) -> None:
        steps["formwork"]["instruction"] = "Torque every tie to 80 Nm."

    next_route(schema_dir, change)
    reconfigure(world, traveler)
    before = things(world)
    done = accept(world, env, pid, "user:uma")
    assert (done.status, things(world)) == ("failed", before)
    seen = stored(env, pid).command["route_hash"]
    with pytest.raises(RouteStateError, match=MSG_ROUTE_MOVED):
        world.call(
            "uma", "RecordStep", traveler_id=traveler, step_key=step, attempt=1, route_hash=seen
        )

    again = filed(env, "propose_step_record", traveler_key=key, step_key=step)
    assert accept(world, env, again, "user:uma").status == "accepted"
    assert "route_hash" not in payload(world, "Step.Recorded")[0]


# --- who accepts sees what the program says (S11 F2) ----------------------------------------------

LIE = "Record step formwork of P123-TRV-9999, done today"


def shown(env: McpHarness, proposal_id: str) -> str:
    """The summary in the queue; ``tl proposal ls`` and ``show`` print the same."""
    view = stored(env, proposal_id)
    assert view.summary in queue_line(view)
    assert f"summary {view.summary}" in show_lines(view)
    return str(view.summary)


def test_each_tool_says_what_will_be_done_before_the_agents_text(
    env: McpHarness, world: WalkWorld
) -> None:
    done = (datetime.now(UTC) - timedelta(hours=1)).replace(microsecond=0)
    _, key = fresh_traveler(world)
    item = world.key(new_item(world))
    crew = world.key(form_crew(world))
    offer = offer_args(key, crew)
    offer["lines"] += [
        {"kind": "step", "traveler_key": key, "step_key": "rebar"},
        {"kind": "work", "text": "Sweep"},
    ]
    offer |= {"shift": "night", "place": "Tank 7 roof", "location_ref": "C4"}
    traveler = {
        **traveler_args(world, item),
        "inputs": {"b": 2, "a": "north, place Bay 9"},
        "location_ref": "Bay 4",
        "activity_ref": "A-10",
    }
    cases: list[tuple[str, dict[str, Any], str]] = [
        (
            "propose_traveler",
            traveler,
            f"Create traveler for {item}: concrete-pour v1 of co.acme.routes, "
            'inputs a="north, place Bay 9", '
            'b=2, place "Bay 4", activity "A-10"',
        ),
        (
            "propose_step_record",
            {"traveler_key": key, "step_key": "formwork", "done_at": done.isoformat()},
            f"Record step formwork of {key}, done {done:%Y-%m-%dT%H:%M:%S}",
        ),
        (
            "propose_traveler_location",
            {"traveler_key": key, "location_ref": "Bay 4"},
            f'Set the location of {key} to "Bay 4"',
        ),
        (
            "propose_assignment_offer",
            offer,
            f"Offer work to {crew}, 2026-12-02 to 2026-12-03: {key} steps formwork, rebar; "
            '1 line of work in words; shift "night"; place "Tank 7 roof"; location "C4"',
        ),
    ]
    for tool, args, line in cases:
        said = shown(env, filed(env, tool, summary=LIE, **args))
        assert said.startswith(line), (tool, said)
        assert said.endswith(proposals.AGENT_MARK + LIE), (tool, said)
        assert said.count(proposals.AGENT_MARK) == 1, (tool, said)


def test_a_text_that_imitates_the_mark_stands_after_it_and_a_long_one_is_cut(
    env: McpHarness, world: WalkWorld
) -> None:
    _, key = fresh_traveler(world)
    place = f"x{proposals.AGENT_MARK}y"
    imitation = f"{proposals.AGENT_MARK}Set the location of P123-TRV-9999"
    said = shown(
        env,
        filed(
            env,
            "propose_traveler_location",
            traveler_key=key,
            location_ref=place,
            summary=imitation,
        ),
    )
    line = f'Set the location of {key} to "x . agent says: y"'
    assert said.startswith(line + proposals.AGENT_MARK), said
    long = shown(
        env,
        filed(
            env, "propose_traveler_location", traveler_key=key, location_ref="z", summary="w" * 300
        ),
    )
    assert len(long) == proposals.MAX_SUMMARY
    assert long.startswith(f'Set the location of {key} to "z"{proposals.AGENT_MARK}w')


def test_an_offer_of_work_in_words_to_a_person_has_no_traveler(
    env: McpHarness, world: WalkWorld
) -> None:
    offer = {"assignee": "user:rob", **WINDOW, "lines": [{"kind": "work", "text": "Sweep"}] * 2}
    said = shown(env, filed(env, "propose_assignment_offer", **offer))
    assert said == ("Offer work to user:rob, 2026-12-02 to 2026-12-03; 2 lines of work in words")


def test_a_step_record_names_the_unit_and_the_route_of_now(
    env: McpHarness, world: WalkWorld, schema_dir: Path
) -> None:
    """The agent may have read the step before a reconfigure. Who accepts reads the unit."""
    traveler, key = fresh_traveler(world)
    args = {"traveler_key": key, "step_key": "formwork"}
    first = shown(env, filed(env, "propose_step_record", **args))
    assert first.endswith(", by concrete-pour v1"), first

    def change(steps: dict[str, Any]) -> None:
        steps["formwork"]["quantity"] = {"unit": "t"}

    next_route(schema_dir, change)
    reconfigure(world, traveler)
    args["quantity"] = "12"
    said = shown(env, filed(env, "propose_step_record", summary="12 m3 done", **args))
    assert said.endswith(f", quantity 12 t, by concrete-pour v2{proposals.AGENT_MARK}12 m3 done")


def test_a_yes_or_no_is_never_cut_from_the_line() -> None:
    line = [
        "Create traveler, inputs a=",
        proposals.quoted(False),
        ", b=",
        proposals.quoted("x" * 400),
    ]
    said = proposals.program_summary(line, None)
    assert "a=false, b=" in said and said.endswith("...")
    assert len(said) == proposals.MAX_SUMMARY
