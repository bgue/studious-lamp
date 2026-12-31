"""Driver for dev/demos/P2-RT2A.sh: demo clause 8 of P2-RT2A (ticket P2-RT2A-T10a).

Mode ``agents``: the agent ``scout`` (its account and token are made by the shell, as
``p2_qual_demo.py`` makes its agent) reads the travelers, the assignments and the crews over MCP and
REST, every row at the lowest class; the three REST work reads are refused to it. It proposes a
traveler of its own, which mokafor accepts. On that traveler it files three
pending proposals: a step record of a photo-free step, a location and an offer of another
photo-free step to a person. The ledger holds no event of those commands. lhartmann accepts the
record (``recorded_by`` is lhartmann; the event names the proposal and its proposer), is refused
the confirm of that step, and mokafor confirms it. lhartmann accepts the location and the offer
(``offered_by`` is lhartmann). An offer to ``agent:scout`` is refused at propose. No tool name of
the server holds a confirm, refuse, waive, lift, accept, missed or reconfigure word together with
traveler, step or assignment.

Prints ``ok <what>`` lines and a final ``RESULT <line>``; a miss prints ``FAIL`` and exits 1. The
ledger is only read. Every act goes through the API or MCP as the person or the agent would.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from p2_mod3_demo import check, ok  # noqa: E402
from p2_rt1_demo import run_clause  # noqa: E402
from p2_rt1_world import (  # noqa: E402
    PACKAGE,
    PROJECT,
    ROUTE_ID,
    SCOPE,
    TODAY,
    Api,
    Work,
    World,
    assignment_key,
    ensure_iwp,
    steps_of,
)
from p2_rt2a_demo import (  # noqa: E402
    CREW_NAME,
    FOREMAN,
    MEMBERS,
    crew_id,
    post,
    refused_json,
)
from p2_rt2a_demo_c import EDITION, EDITION_VERSION  # noqa: E402

AGENT = "scout"
TITLE = "Agent slab"  # the scope item the clause makes
#: the refusal of the doer rule as the API words it (the step, not the work)
DOER = "the person who did a step may not confirm it"
AGENT_ACTOR = f"agent:{AGENT}"
LOCATION = "Grid D2, level 3"
OFFER_TO = "user:pnair"
#: the steps of concrete-pour version 1 that need no photo (no evidence in the route)
PHOTO_FREE = ("formwork", "rebar", "embeds")
COMMAND_EVENTS = "('Step.Recorded', 'Traveler.LocationSet', 'Assignment.Offered')"
VERBS = ("confirm", "refuse", "waive", "lift", "accept", "missed", "reconfigure")
NOUNS = ("traveler", "step", "assignment")
NOT_OPEN = "is not open to agents"


def agent_session(calls: list[tuple[str, dict[str, Any]]]) -> tuple[list[str], list[Any]]:
    """One MCP session of the agent on the stdio server: the tool names, and for each call
    ``(failed, structured result, text)``."""
    from mcp import Client, StdioServerParameters

    env = {
        "TL_AGENT_TOKEN": os.environ["P2_RT2A_AGENT_TOKEN"],
        **{k: os.environ[k] for k in ("TL_DB", "TL_ENV", "TL_OBJECT_ROOT", "TL_SCHEMA_DIR")},
        "PATH": os.environ.get("PATH", ""),
    }
    params = StdioServerParameters(command=sys.executable, args=["-m", "tl_mcp"], env=env)

    async def session() -> tuple[list[str], list[Any]]:
        async with Client(params) as mcp:
            names = [t.name for t in (await mcp.list_tools()).tools]
            done: list[Any] = []
            for tool, arguments in calls:
                result = await mcp.call_tool(tool, arguments)
                said = " ".join(getattr(block, "text", "") for block in result.content)
                done.append((result.is_error, result.structured_content, said))
            return names, done

    return asyncio.run(session())


def keys_of(value: Any) -> set[str]:
    """Every record key in an answer: the ``key`` field of each object, however it is wrapped."""
    if isinstance(value, dict):
        found = {str(value["key"])} if isinstance(value.get("key"), str) else set()
        for field, inner in value.items():  # pyright: ignore[reportUnknownVariableType]
            if field != "key":
                found |= keys_of(inner)
        return found
    if isinstance(value, list):
        return set().union(*(keys_of(v) for v in value)) if value else set()
    return set()


def command_events(world: World) -> int:
    return int(
        world.scalar(f"SELECT COUNT(*) AS n FROM events WHERE event_type IN {COMMAND_EVENTS}")
    )


def proposal_of(got: Any) -> dict[str, Any]:
    return got["proposal"]


def lowest_keys(world: World, sql: str) -> set[str]:
    return {str(r["key"]) for r in world.rows(sql, s=SCOPE)}


TRAVELERS_AT_LOWEST = (
    "SELECT r.key AS key FROM cur_core_record r JOIN cur_route_traveler t ON t.id = r.id "
    "JOIN cur_route_traveler_class c ON c.id = r.id "
    "WHERE r.scope = :s AND NOT r.voided AND (c.class IS NULL OR c.class = 'internal')"
)
ASSIGNMENTS_AT_LOWEST = (
    "SELECT r.key AS key FROM cur_core_record r JOIN cur_assign_assignment a ON a.id = r.id "
    "JOIN cur_route_traveler_class c ON c.id = a.traveler_id "
    "WHERE r.scope = :s AND NOT r.voided AND (c.class IS NULL OR c.class = 'internal') "
    "UNION SELECT r.key AS key FROM cur_core_record r JOIN cur_assign_assignment a ON a.id = r.id "
    "WHERE r.scope = :s AND NOT r.voided AND a.traveler_id IS NULL"
)


def reads(world: World) -> tuple[int, int, int]:
    """The travelers, assignments and crews the agent gets, over MCP and REST, each equal to the
    rows of the ledger at the lowest class. Returns the three counts."""
    api = Api(world.url, os.environ["P2_RT2A_AGENT_TOKEN"])
    names, done = agent_session(
        [
            ("list_travelers", {"project": PROJECT, "limit": 500}),
            ("list_assignments", {"project": PROJECT, "limit": 500}),
            ("list_register", {"project": PROJECT, "register": "crews"}),
        ]
    )
    for (failed, _, said), label in zip(done, ("travelers", "assignments", "crews"), strict=True):
        check(not failed, f"the agent's MCP list of {label}: {said[:200]}")
    rest = {
        "travelers": api.get(f"/projects/{PROJECT}/travelers", limit=500),
        "assignments": api.get(f"/projects/{PROJECT}/assignments", limit=500),
        "crews": api.get(f"/projects/{PROJECT}/registers/crews"),
    }
    mcp = {
        label: keys_of(got[1])
        for label, got in zip(("travelers", "assignments", "crews"), done, strict=True)
    }
    for label, (status, body) in rest.items():
        check(status == 200, f"the agent's REST list of {label} answered {status}")
        check(keys_of(body) == mcp[label], f"REST and MCP lists of {label} differ")
    want = {
        "travelers": lowest_keys(world, TRAVELERS_AT_LOWEST),
        "assignments": lowest_keys(world, ASSIGNMENTS_AT_LOWEST),
    }
    for label in ("travelers", "assignments"):
        check(mcp[label] == want[label], f"the agent's {label} are not the lowest-class rows")
    check(len(mcp["crews"]) > 0, "the agent reads no crew")
    ok(
        f"{AGENT} reads {len(mcp['travelers'])} travelers, {len(mcp['assignments'])} assignments "
        f"and {len(mcp['crews'])} crews over MCP and REST: each is at the lowest class"
    )
    return len(mcp["travelers"]), len(mcp["assignments"]), len(mcp["crews"])


def rest_refused(world: World, key: str) -> None:
    api = Api(world.url, os.environ["P2_RT2A_AGENT_TOKEN"])
    paths = {
        "my-work": f"/projects/{PROJECT}/my-work",
        "reconfiguration-due": f"/projects/{PROJECT}/reconfiguration-due",
        "the reconfiguration preview": f"/projects/{PROJECT}/travelers/{key}/reconfiguration",
    }
    for label, path in paths.items():
        status, body = api.get(path)
        check(status == 403 and NOT_OPEN in json.dumps(body), f"{label}: {status} {body}")
    ok(f"{AGENT}: my-work, reconfiguration-due and the preview answer 403 '{NOT_OPEN}'")


def own_traveler(world: World) -> Work:
    """A traveler of this clause's own, which the agent proposes and mokafor accepts: the earlier
    clauses use up the steps of the working traveler. It is on the edition P200 has adopted."""
    api, mo = world.api("lhartmann"), world.api("mokafor")
    made = api.ok(
        "CreateScopeItem",
        commodity="concrete",
        description=TITLE,
        qty="10",
        uom="m3",
        est_hours="6.0",
    )
    item_id = str(made["stream_id"])
    iwp = ensure_iwp(world, item_id)
    subject = world.one("SELECT key FROM cur_core_record WHERE id = :i", i=item_id)["key"]
    adopted = world.rows(
        "SELECT semver AS v FROM cur_schemareg_adoption WHERE project = :p AND package = :n",
        p=PROJECT,
        n=EDITION,
    )
    newer = bool(adopted) and adopted[0]["v"] == EDITION_VERSION
    arguments: dict[str, Any] = {
        "project": PROJECT,
        "subject_key": subject,
        "route_package": f"{EDITION}@{EDITION_VERSION}" if newer else PACKAGE,
        "route_id": ROUTE_ID,
        "route_version": 2 if newer else 1,
    }
    count = "SELECT COUNT(*) AS n FROM cur_route_traveler"
    before = int(world.scalar(count))
    _, [(failed, got, said)] = agent_session([("propose_traveler", arguments)])
    check(not failed, f"the proposal of a traveler was refused: {said[:300]}")
    check(proposal_of(got)["status"] == "pending", f"it is {proposal_of(got)['status']}")
    check(int(world.scalar(count)) == before, "a proposed traveler exists before the accept")
    pid = proposal_of(got)["proposal_id"]
    status, done = mo.raw("POST", f"/proposals/{pid}/accept", b"{}", "application/json")
    check(status == 200 and done["status"] == "accepted", f"accept it: {status} {done}")
    found = world.one(
        "SELECT r.id AS id, r.key AS key FROM cur_route_traveler t "
        "JOIN cur_core_record r ON r.id = t.id WHERE t.subject_id = :i",
        i=item_id,
    )
    status, history = mo.get(f"/records/{found['id']}/history")
    check(status == 200, f"the history of the traveler answered {status}")
    check(history[0]["actor"] == "user:mokafor", f"its actor is {history[0]['actor']}")
    ok(f"{AGENT} proposes a traveler for {subject}; mokafor accepts: {found['key']}, actor mokafor")
    return Work(str(found["key"]), str(found["id"]), item_id, iwp)


def agents(world: World) -> str:
    mo, lh = world.api("mokafor"), world.api("lhartmann")
    if crew_id(world) is None:  # the crew clause 1 forms; a run of this clause alone forms it
        status, made = post(mo, "FormCrew", name=CREW_NAME, members=MEMBERS, foreman=FOREMAN)
        check(status == 200 and isinstance(made, dict), f"mokafor FormCrew: {status} {made}")
    work = own_traveler(world)
    travelers, assignments, crews = reads(world)
    rest_refused(world, work.key)

    steps = steps_of(world, work.key)
    ready = [
        s
        for s in PHOTO_FREE
        if s in steps and steps[s]["state"] == "ready" and assignment_key(world, work.id, s) is None
    ]
    check(len(ready) >= 2, f"fewer than two photo-free ready steps: {ready}")
    record_step, offer_step = ready[0], ready[1]

    before = command_events(world)
    names, done = agent_session(
        [
            (
                "propose_step_record",
                {"project": PROJECT, "traveler_key": work.key, "step_key": record_step},
            ),
            (
                "propose_traveler_location",
                {"project": PROJECT, "traveler_key": work.key, "location_ref": LOCATION},
            ),
            (
                "propose_assignment_offer",
                {
                    "project": PROJECT,
                    "assignee": OFFER_TO,
                    "window_start": TODAY.isoformat(),
                    "window_end": (TODAY + timedelta(days=1)).isoformat(),
                    "lines": [{"kind": "step", "traveler_key": work.key, "step_key": offer_step}],
                },
            ),
        ]
    )
    for failed, got, said in done:
        check(not failed, f"a proposal was refused: {said[:300]}")
        check(
            proposal_of(got)["status"] == "pending", f"a proposal is {proposal_of(got)['status']}"
        )
    record_pid, loc_pid, offer_pid = (proposal_of(got)["proposal_id"] for _, got, _ in done)
    check(command_events(world) == before, "a proposal wrote an event of its command")
    ok(f"{AGENT} files three pending proposals: {record_step} recorded, a location, an offer")
    bad = [n for n in names if any(v in n for v in VERBS) and any(x in n for x in NOUNS)]
    check(not bad, f"tools that act on a step, traveler or assignment: {bad}")
    ok(f"no tool of the server holds {', '.join(VERBS)} with traveler, step or assignment")

    # an offer to the agent itself is refused at propose, and nothing is written
    before = world.events()
    _, [(failed, _, said)] = agent_session(
        [
            (
                "propose_assignment_offer",
                {
                    "project": PROJECT,
                    "assignee": AGENT_ACTOR,
                    "window_start": TODAY.isoformat(),
                    "window_end": TODAY.isoformat(),
                    "lines": [
                        {"kind": "work", "text": "Sweep the deck", "qty": "1", "unit": "lot"}
                    ],
                },
            )
        ]
    )
    check(failed, f"an offer to {AGENT_ACTOR} was accepted: {said[:200]}")
    check(world.events() == before, "a refused offer to the agent wrote events")
    ok(f"an offer to {AGENT_ACTOR} is refused at propose, nothing written")

    # lhartmann accepts the record: recorded by lhartmann, the event names the proposal
    status, done = lh.raw("POST", f"/proposals/{record_pid}/accept", b"{}", "application/json")
    check(status == 200 and done["status"] == "accepted", f"accept the record: {status} {done}")
    status, history = mo.get(f"/records/{work.id}/history")
    check(status == 200, f"the history answered {status}")
    recorded = [
        e
        for e in history
        if e["event_type"] == "Step.Recorded" and e["payload"]["step_key"] == record_step
    ]
    check(bool(recorded), "no Step.Recorded event for the proposed step")
    event = recorded[-1]
    payload = event["payload"]
    check(payload["recorded_by"] == "user:lhartmann", f"recorded_by is {payload['recorded_by']}")
    check(
        payload["proposal"] == {"id": record_pid, "proposer": AGENT_ACTOR},
        f"the event names {payload['proposal']}, not the proposal",
    )
    ok(
        f"lhartmann accepts it: Step.Recorded recorded_by user:lhartmann, "
        f"proposal {record_pid[:12]} proposer {AGENT_ACTOR}"
    )
    attempt = steps_of(world, work.key)[record_step]["attempt"]
    before = world.events()
    refused_json(
        world,
        before,
        post(
            lh,
            "ConfirmStep",
            traveler_id=work.id,
            step_key=record_step,
            attempt=attempt,
            seen_fact_event_ids=[event["event_id"]],
        ),
        DOER,
        "lhartmann confirms the step they recorded",
    )
    status, got = post(
        mo,
        "ConfirmStep",
        traveler_id=work.id,
        step_key=record_step,
        attempt=attempt,
        seen_fact_event_ids=[event["event_id"]],
    )
    check(status == 200, f"mokafor confirms {record_step}: {status} {got}")
    check(
        steps_of(world, work.key)[record_step]["state"] == "confirmed",
        f"{record_step} is not confirmed",
    )
    ok(f"mokafor confirms {record_step}")

    # lhartmann accepts the location and the offer: the offer names lhartmann as its offerer
    for pid, label in ((loc_pid, "the location"), (offer_pid, "the offer")):
        status, done = lh.raw("POST", f"/proposals/{pid}/accept", b"{}", "application/json")
        check(status == 200 and done["status"] == "accepted", f"accept {label}: {status} {done}")
    status, page = lh.get(f"/projects/{PROJECT}/travelers/{work.key}")
    check(status == 200 and LOCATION in json.dumps(page), "the traveler does not show the location")
    ok(f"lhartmann accepts the location {LOCATION}")
    akey = assignment_key(world, work.id, offer_step)
    check(akey is not None, "the accepted offer wrote no assignment line")
    offered = world.one(
        "SELECT a.offered_by AS who FROM cur_assign_assignment a "
        "JOIN cur_core_record r ON r.id = a.id WHERE r.key = :k",
        k=akey,
    )
    check(offered["who"] == "user:lhartmann", f"offered_by is {offered['who']}")
    ok(f"lhartmann accepts the offer of {offer_step} to {OFFER_TO}: offered_by user:lhartmann")
    return (
        f"{AGENT} reads {travelers} travelers, {assignments} assignments and {crews} crews at the "
        "lowest class and is refused the three REST work reads; it files a traveler, "
        "a step record, a "
        "location and an offer; lhartmann accepts them (recorded_by and offered_by are "
        "lhartmann), the recorder is refused the confirm and mokafor confirms; an offer to the "
        "agent is refused"
    )


CLAUSES: dict[str, Callable[[World], str]] = {"agents": agents}

if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) == 2 else ""
    if mode in CLAUSES:
        run_clause(mode, CLAUSES)
    else:
        print("usage: p2_rt2a_demo_d.py agents", file=sys.stderr)
        raise SystemExit(2)
