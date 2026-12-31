"""Review-queue routes: list, show, accept (also when it fails), reject, and who may decide."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient
from tl_api.tokens import add_token
from tl_core.proposals.types import ProposalView
from tl_core.services import proposals
from tl_core.services.commands import CreateRecord
from tl_core.services.psets import SetPsetValues
from tl_testkit.api.harness import ALICE, BOB, SCOPE, Harness, ensure_agent

AGENT = "agent:triage"


def propose_create(h: Harness, key: str = "P123-REC-0042", scope: str = SCOPE) -> ProposalView:
    command = CreateRecord(
        actor=AGENT,
        source="mcp:triage",
        scope=scope,
        record_type="core.Record",
        title="Weld NCR",
        key=key,
    )
    ensure_agent(h)
    return proposals.submit(
        h.backend, tool="create_record", agent=AGENT, command=command, summary="Create NCR"
    )


def as_agent(h: Harness) -> TestClient:
    ensure_agent(h)  # S1: an agent files only under an explicit grant
    token = add_token(h.settings.tokens_path, AGENT)
    client = TestClient(h.app, raise_server_exceptions=False)
    client.headers.update({"Authorization": f"Bearer {token}"})
    return client


def test_the_queue_lists_pending_proposals_oldest_first_with_their_command(
    harness: Harness,
) -> None:
    first, second = propose_create(harness), propose_create(harness, "P123-REC-0043")
    propose_create(harness, "P999-REC-0001", scope="project:P999")
    listed = harness.client.get("/proposals", params={"scope": SCOPE})
    assert listed.status_code == 200
    rows = listed.json()
    assert [r["proposal_id"] for r in rows] == [first.proposal_id, second.proposal_id]
    assert rows[0]["status"] == "pending" and rows[0]["agent"] == AGENT
    assert rows[0]["command"]["title"] == "Weld NCR" and rows[0]["summary"] == "Create NCR"
    one = harness.client.get(f"/proposals/{first.proposal_id}", params={"scope": SCOPE})
    assert one.status_code == 200 and one.json()["command_type"] == "CreateRecord"
    foreign = harness.client.get(f"/proposals/{first.proposal_id}", params={"scope": "company"})
    assert foreign.status_code == 404 and foreign.json()["error"] == "proposal_not_found"
    assert harness.client.get("/proposals/01NOSUCH", params={"scope": SCOPE}).status_code == 404
    unscoped = harness.client.get(f"/proposals/{first.proposal_id}")  # the scope is required
    assert unscoped.status_code == 422


def test_accepting_creates_the_record_as_the_caller_from_the_agent(harness: Harness) -> None:
    proposal = propose_create(harness)
    done = harness.client.post(f"/proposals/{proposal.proposal_id}/accept")
    assert done.status_code == 200, done.text
    body = done.json()
    assert (body["status"], body["decided_by"]) == ("accepted", ALICE)
    record = harness.client.get("/records/lookup", params={"scope": SCOPE, "key": "P123-REC-0042"})
    assert record.json()["id"] == body["result_stream_id"]
    history = harness.client.get(f"/records/{body['result_stream_id']}/history").json()
    assert [(e["actor"], e["source"]) for e in history] == [(ALICE, "mcp:triage")]
    again = harness.client.post(f"/proposals/{proposal.proposal_id}/accept")
    assert again.status_code == 409 and again.json()["error"] == "proposal_not_pending"
    assert harness.client.get("/proposals", params={"scope": SCOPE}).json() == []
    everything = harness.client.get("/proposals", params={"scope": SCOPE, "all": True})
    assert [r["status"] for r in everything.json()] == ["accepted"]
    only = harness.client.get("/proposals", params={"scope": SCOPE, "status": "accepted"})
    assert len(only.json()) == 1


def test_a_proposal_the_command_can_no_longer_satisfy_is_answered_failed(
    harness: Harness,
) -> None:
    rid = harness.create_record("P123-REC-0001").stream_id
    command = SetPsetValues(
        actor=AGENT,
        source="mcp:triage",
        scope=SCOPE,
        stream_id=rid,
        expected_version=1,
        pset="valve_data",
        layer="standard",
        values={"manufacturer": "Acme"},
    )
    ensure_agent(harness)
    proposal = proposals.submit(
        harness.backend, tool="update_psets", agent=AGENT, command=command, summary="Set maker"
    )
    changed = harness.client.post(
        "/commands/UpdateRecord",
        json={"scope": SCOPE, "stream_id": rid, "expected_version": 1, "changes": {"title": "X"}},
    )
    assert changed.status_code == 200
    done = harness.client.post(f"/proposals/{proposal.proposal_id}/accept")
    assert done.status_code == 200
    assert done.json()["status"] == "failed" and done.json()["reason"].startswith(
        "ConcurrencyError"
    )
    history = harness.client.get(f"/records/{rid}/history").json()
    assert [e["event_type"] for e in history] == ["Record.Created", "Record.Updated"]


def test_rejecting_needs_a_reason_and_runs_nothing(harness: Harness) -> None:
    proposal = propose_create(harness)
    path = f"/proposals/{proposal.proposal_id}/reject"
    assert harness.client.post(path, json={}).status_code == 422
    assert harness.client.post(path, json={"reason": ""}).status_code == 422
    assert harness.client.post(path, json={"reason": "x" * 1001}).status_code == 422
    assert harness.client.post(path, json={"reason": "no", "by": "user:x"}).status_code == 422
    done = harness.client.post(path, json={"reason": "Duplicate of NCR-0040"})
    assert done.status_code == 200
    assert (done.json()["status"], done.json()["reason"]) == ("rejected", "Duplicate of NCR-0040")
    lookup = harness.client.get("/records/lookup", params={"scope": SCOPE, "key": "P123-REC-0042"})
    assert lookup.status_code == 404
    late = harness.client.post(path, json={"reason": "again"})
    assert late.status_code == 409


def test_an_agent_token_cannot_accept_or_reject(harness: Harness) -> None:
    proposal = propose_create(harness)
    agent = as_agent(harness)
    accept = agent.post(f"/proposals/{proposal.proposal_id}/accept")
    assert accept.status_code == 403 and accept.json()["error"] == "proposal_decider"
    reject = agent.post(f"/proposals/{proposal.proposal_id}/reject", json={"reason": "mine"})
    assert reject.status_code == 403 and reject.json()["error"] == "proposal_decider"
    assert agent.get("/proposals", params={"scope": SCOPE}).status_code == 200  # reading is open
    assert (
        harness.client.get(f"/proposals/{proposal.proposal_id}", params={"scope": SCOPE}).json()[
            "status"
        ]
        == "pending"
    )


def test_the_accept_body_carries_no_roles(harness: Harness) -> None:
    """P1-SEC1: the accepting person's workflow roles come from the account, never the body."""
    proposal = propose_create(harness)
    path = f"/proposals/{proposal.proposal_id}/accept"
    for body in ({"roles": ["manager"]}, {"roles": []}, {"actor_roles": ["manager"]}):
        refused = harness.client.post(path, json=body)
        assert refused.status_code == 422, (body, refused.text)
        assert refused.json()["error"] == "role_claim_refused"
    assert harness.client.post(path, json={"actor": BOB}).status_code == 422
    assert harness.client.post(path, json={}).json()["status"] == "accepted"


def test_the_queue_needs_a_token(harness: Harness) -> None:
    anon = harness.client_for(None)
    proposal = propose_create(harness)
    assert anon.get("/proposals", params={"scope": SCOPE}).status_code == 401
    assert (
        anon.get(f"/proposals/{proposal.proposal_id}", params={"scope": SCOPE}).status_code == 401
    )
    assert anon.post(f"/proposals/{proposal.proposal_id}/accept").status_code == 401
    bad: dict[str, Any] = {"scope": SCOPE, "limit": 0}
    assert harness.client.get("/proposals", params=bad).status_code == 422
    assert (
        harness.client.get("/proposals", params={"scope": SCOPE, "status": "x"}).status_code == 422
    )


# --- B15: an agent token proposes, it does not change records ----------------------------------

FEED_COMMANDS = {
    "PostToFeed",
    "EditPost",
    "RetractPost",
    "ReactToPost",
    "PostThreadMessage",  # P1-I7 WS-B: a message, not a record change
    "EditThreadMessage",
    "RetractThreadMessage",
}
MESSAGE = "agents propose record changes through MCP (P0-I6 D4); a human accepts them"


def dummy(schema: dict[str, Any], defs: dict[str, Any]) -> Any:
    """A value of the JSON schema's type (enough to pass request validation, not to succeed)."""
    if "$ref" in schema:
        return dummy(defs[schema["$ref"].rsplit("/", 1)[1]], defs)
    if "enum" in schema:
        return schema["enum"][0]
    if "anyOf" in schema:
        options = [o for o in schema["anyOf"] if o.get("type") != "null"]
        return dummy(options[0], defs)
    kind = schema.get("type")
    if kind == "integer":
        return 1
    if kind == "boolean":
        return False
    if kind == "array":
        return []
    if kind == "object":
        return {}
    if "pattern" in schema:
        return "project:P123"
    return "x"


def body_for(h: Harness, name: str) -> dict[str, Any]:
    doc = h.app.openapi()
    ref = doc["paths"][f"/commands/{name}"]["post"]["requestBody"]["content"]["application/json"][
        "schema"
    ]["$ref"]
    defs = doc["components"]["schemas"]
    model = defs[ref.rsplit("/", 1)[1]]
    required = set(model.get("required", []))
    return {
        key: dummy(prop, defs)
        for key, prop in model["properties"].items()
        if key in required or key == "scope"
    }


def test_an_agent_token_cannot_run_any_record_changing_command(harness: Harness) -> None:
    from tl_api.commands import COMMANDS

    agent = as_agent(harness)
    seen: set[str] = set()
    for spec in COMMANDS:
        response = agent.post(f"/commands/{spec.name}", json=body_for(harness, spec.name))
        refused = response.status_code == 403 and response.json()["error"] == "agent_must_propose"
        if spec.name in FEED_COMMANDS:
            assert not refused, spec.name  # a post is a message: allowed for an agent
            continue
        assert refused, (spec.name, response.status_code, response.text)
        assert response.json()["message"] == MESSAGE
        seen.add(spec.name)
    # pins-update: + 2 (commands of assign, channel, forms, models, route, schedule)
    # pins-update: + 1 (commands of permits)
    assert (
        len(seen)
        == len(COMMANDS) - len(FEED_COMMANDS)
        == 118
        + 19
        + 14
        + 25
        + 10
        + 4
        + 24
        + 4
        + 10
        + 6
        + 2
        + 10
        + 9
        + 15
        + 16
        + 3
        + 11
        + 7
        + 1
        + 11
        + 6
        + 3
        + 2
        + 1
        + 1
        + 1
        + 3
        + 1
        + 1
        + 3
        + 2
        + 1
        + 1
        + 5
        + 5
        + 1
        + 3
        + 5
        + 3
        + 3
        + 1
        + 1
        + 1  # P2-COMPLETIONS S10: WithdrawCertificate
        + 1  # P2-COMPLETIONS S11: RedoItrs
    )  # forms (15), permits (16), qr (3), inspection commands of quality (11),
    # the models module (7: five of P2-VP2-T25, CreateFromFragment and AttachView of P2-MOD3 S1),
    # the schedule module's certify command (P2-SCH2 S2: 1)
    # P2-RT1: the route and assign modules' eleven commands (excluded:reserved), refused to agents
    # P2-RT2A S4: decline, counter and answer a counter (excluded:reserved), 3
    # P2-RT2A S5: on the way, on site and missed (excluded:reserved), the last 3
    # P2-RT2A S6a: ReconfigureTraveler (excluded:reserved), 1
    # P2-RT2A S6b: SetTravelerLocation (excluded:reserved), 1
    # P2-FIELD S2b: the channel module's six binding commands (excluded:reserved), refused to agents
    # P2-FIELD S5: its three relay commands (excluded:reserved), refused to agents
    # P2-REGISTER S1: the techreg module's CreateItem (excluded:reserved), refused to agents
    # P2-REGISTER S5: its SetItemClass (excluded:reserved), refused to agents
    # P2-REGISTER S6a: its ReviseRegisterItem, SupersedeItem and VoidItem, refused to agents
    # P2-REGISTER S6b: its ApplyRegisterImport, refused to agents
    # P2-REGISTER S4c: its CreateTravelers, refused to agents
    # P2-QUAL-U0b: WaiveStep, AddStep and VoidTraveler (excluded:reserved), refused to agents
    # P2-I4A: the requisitions module's ten rows (REQUISITIONS_COMMANDS), all refused to agents
    # P2-REQ1 S3: its FulfilRequisition, refused to agents
    # P2-QUAL-U1a: RaiseIssue (proposable since Q3a) and EditIssue, refused
    # P2-QUAL-Q3a: VoidIssue (excluded:reserved), refused to agents
    # P2-QUAL-Q3b: the five step commands of an issue (excluded:reserved), refused to agents
    # P2-QUAL-U4a: the five instrument commands (excluded:reserved), refused to agents
    # and the scaffold module's nine (P2-I4B S1); numbers only: `just pins-update` edits this sum
    # incl. P1-I5, P1-I7 WS-A, RFIs, Commercial (P1-I6: 19), the registry (P1-I8: 14), awp (25),
    # awp IWP and scope commands (P2-I2: 10, the constraint ones left for the core; S3: 4),
    # materials (P2-I3: 24), the core constraint commands (P2-I2 C2: 4),
    # awp weekly plan and progress entry (P2-I5: 10: OpenWeeklyPlan, CommitIwpToWeek,
    # RecordWeekOutcome, CloseWeek, InstallScopeItem, ReturnScopeItem, VerifyScopeItem,
    # RecordManualProgress, StartIwpWork, CompleteIwpField), the scaffold module (P2-I4B S1: 9)
    # and the agent stop switch (P2-X2 S3: StopAgent, ResumeAgent: 2)
    # P2-COMPLETIONS S2: CreateSystem (proposable as propose_system): 1
    # P2-COMPLETIONS S3: AssignMembers (proposable), RemoveMembers and GenerateItrs: 3
    # P2-RT2A S2: the five crew commands (excluded:reserved), refused to agents


def test_an_agent_is_refused_a_waive_and_a_week_close_with_the_reason(harness: Harness) -> None:
    """P2-I5-T12a: a waived clear and closing a weekly plan are a person's acts; the refusal names
    the reason (agents propose) and no body detail gets past it."""
    agent = as_agent(harness)
    for name in ("ClearConstraint", "CloseWeek"):
        body = body_for(harness, name)
        response = agent.post(f"/commands/{name}", json=body)
        assert response.status_code == 403, (name, response.text)
        assert response.json()["error"] == "agent_must_propose", name
        assert response.json()["message"] == MESSAGE, name


def test_an_agent_token_can_still_post_and_read_and_a_person_can_still_change_records(
    harness: Harness,
) -> None:
    agent = as_agent(harness)
    posted = agent.post("/commands/PostToFeed", json={"scope": SCOPE, "body": "found a leak"})
    assert posted.status_code == 200, posted.text
    assert posted.json()["events"][0]["actor"] == AGENT
    assert agent.get("/feed", params={"scope": SCOPE}).status_code == 200
    assert agent.get("/records", params={"scope": SCOPE}).status_code == 200
    made = harness.client.post(
        "/commands/CreateRecord",
        json={"scope": SCOPE, "record_type": "core.Record", "title": "T", "key": "P123-REC-0001"},
    )
    assert made.status_code == 200


def test_an_agent_token_cannot_write_files(harness: Harness) -> None:
    agent = as_agent(harness)
    for method, path in (
        ("post", "/uploads"),
        ("put", "/uploads/x/content?scope=project:P123"),
        ("post", "/uploads/x/complete?scope=project:P123"),
        ("post", "/files/attach"),
    ):
        response = agent.request(method, path, json={})
        assert response.status_code == 403, (path, response.status_code, response.text)
        assert response.json()["error"] == "agent_must_propose", path


def test_the_rule_does_not_hide_a_missing_token(harness: Harness) -> None:
    anon = harness.client_for(None)
    assert anon.post("/commands/CreateRecord", json={}).status_code == 401


# --- simulated time on a decision (FANOUT D5) ---------------------------------------------------

SIM = "project:sim-r1"
AT = "2026-11-02T09:30:00Z"


def test_a_decision_in_a_simulation_scope_takes_the_simulated_time(harness: Harness) -> None:
    proposal = propose_create(harness, "SIM-1", scope=SIM)
    done = harness.client.post(
        f"/proposals/{proposal.proposal_id}/accept", headers={"X-TL-Effective-At": AT}
    )
    assert done.status_code == 200, done.text
    history = harness.client.get(f"/records/{done.json()['result_stream_id']}/history").json()
    assert history[0]["effective_at"].startswith("2026-11-02T09:30:00")
    events = harness.client.get("/events", params={"scope": SIM}).json()["events"]
    accepted = [e for e in events if e["event_type"] == "Proposal.Accepted"]
    assert accepted and accepted[0]["effective_at"].startswith("2026-11-02T09:30:00")
    created = [e for e in events if e["event_type"] == "Proposal.Created"]
    assert created[0]["effective_at"] == created[0]["recorded_at"]  # the agent's call is real time


def test_a_rejection_in_a_simulation_scope_takes_the_simulated_time(harness: Harness) -> None:
    proposal = propose_create(harness, "SIM-2", scope=SIM)
    done = harness.client.post(
        f"/proposals/{proposal.proposal_id}/reject",
        json={"reason": "no"},
        headers={"X-TL-Effective-At": AT},
    )
    assert done.status_code == 200, done.text
    events = harness.client.get("/events", params={"scope": SIM}).json()["events"]
    rejected = [e for e in events if e["event_type"] == "Proposal.Rejected"]
    assert rejected and rejected[0]["effective_at"].startswith("2026-11-02T09:30:00")


def test_the_header_is_refused_for_a_real_project_and_nothing_is_decided(
    harness: Harness,
) -> None:
    proposal = propose_create(harness)
    refused = harness.client.post(
        f"/proposals/{proposal.proposal_id}/accept", headers={"X-TL-Effective-At": AT}
    )
    assert refused.status_code == 400 and refused.json()["error"] == "effective_time_forbidden"
    again = harness.client.post(f"/proposals/{proposal.proposal_id}/accept")
    assert again.status_code == 200  # still pending: the refusal decided nothing


def test_an_unknown_proposal_with_the_header_is_a_404(harness: Harness) -> None:
    gone = harness.client.post("/proposals/01NOSUCH/accept", headers={"X-TL-Effective-At": AT})
    assert gone.status_code == 404
