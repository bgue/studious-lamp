"""The fixes of the wave security review on the shipped quality routes (P2-QUAL SR1): an issue is
raised against the issue (F1), a signature comes after what it signs (F2, D20), an edit never
skips a step (F4, D21), evidence is younger than the work (F5) and a form says who wrote it (F6).
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from test_issue_commands import raise_issue, row, schema_dir, traveler_of
from test_issue_hold import make_world
from test_issue_reinspection import gate_of, record, reinspect, verify
from test_issue_step_acts import SHIPPED, Site, _value, do, offers, refused, site
from tl_adapters.db import DbTarget, open_uow
from tl_core import confidentiality as cf
from tl_core.auth.module_roles import holder_for_actor
from tl_core.routes import RouteDef
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_core.services import proposals
from tl_mod_assign.testing import RtWorld, write_package
from tl_mod_quality.errors import PunchRuleError
from tl_mod_quality.handlers import issue as issue_handlers
from tl_mod_quality.handlers import issue_steps as steps
from tl_mod_quality.testing import PACKAGE
from tl_mod_route import errors
from tl_mod_route.errors import MSG_LINKED, RouteRuleError, RouteStateError
from tl_mod_route.handlers.confirm import steps_before
from tl_testkit.mcp.mcp_harness import McpHarness

__all__ = ["schema_dir", "site"]


def waits(*named: str) -> str:
    """The refusal of a signature, listing the steps that are not signed yet."""
    return errors.MSG_BEFORE.format(steps=", ".join(named))


CORRECT = "Correction (correct)"
VERIFY = "Verification (verify)"
DISPOSITION = "Disposition (disposition)"


# --- F1: an issue is raised against the issue ----------------------------------------------------


def test_an_issue_is_not_raised_beside_another(site: Site) -> None:
    world = site.world
    ncr = raise_issue(world, "ncr", about_id=world.scope_item())
    events = world.count("events")
    refused(
        lambda: raise_issue(world, "car", about_id=traveler_of(world, ncr)),
        PunchRuleError,
        issue_handlers.MSG_BESIDE,
    )
    assert world.count("events") == events
    raise_issue(world, "car", about_id=ncr)
    for key in ("disposition", "correct", "verify"):
        site.pass_step(ncr, key)
    with pytest.raises(RouteStateError, match=MSG_LINKED):
        site.record(ncr, "close")  # the CAR on the NCR still holds it


def test_the_traveler_of_a_void_issue_is_not_raised_against_either(site: Site) -> None:
    world = site.world
    ncr = raise_issue(world, "ncr")
    traveler = traveler_of(world, ncr)
    do(world, "con", "VoidIssue", issue=ncr, reason="no")
    refused(  # any state of the issue
        lambda: raise_issue(world, "car", about_id=traveler),
        PunchRuleError,
        issue_handlers.MSG_BESIDE,
    )


def test_the_traveler_and_gate_of_another_record_are_raised_against(
    new_db: Callable[[], DbTarget], schema_dir: Path
) -> None:
    write_package(schema_dir)  # a route of scope items beside the issue routes
    with use_provider(DirectorySchemaProvider(schema_dir)):
        world = make_world(new_db())
        traveler = world.traveler(item=world.scope_item())
        raise_issue(world, "car", about_id=world.gate_inspection(traveler))
        raise_issue(world, "car", about_id=traveler)


@pytest.fixture
def routed(new_db: Callable[[], DbTarget], schema_dir: Path) -> RtWorld:
    """The test routes: ``fix``, the gate ``verify``, then ``close``."""
    return make_world(new_db())


def _planned(world: RtWorld, subject: str) -> str:
    made = world.call("uma", "PlanInspection", title="Check", subject_id=subject, point="hold")
    return str(made.stream_id)


@pytest.mark.parametrize("about", ["the NCR", "the traveler", "a reinspection"])
def test_a_record_whose_chain_names_an_issue_is_not_raised_against(
    routed: RtWorld, about: str
) -> None:
    world = routed
    rooted = {"about_id": world.scope_item()} if about == "the NCR" else {}
    ncr = raise_issue(world, "ncr", **rooted)
    subject = ncr if about == "the NCR" else traveler_of(world, ncr)
    target = _planned(world, subject)
    if about == "a reinspection":
        record(world, target, "no")
        verify(world, target)
        target = reinspect(world, target)
    events = world.count("events")
    refused(
        lambda: raise_issue(world, "car", about_id=target),
        PunchRuleError,
        issue_handlers.MSG_BESIDE,
    )
    assert world.count("events") == events
    raise_issue(world, "car", about_id=ncr)  # against the issue itself


def test_a_punch_item_is_not_made_on_an_issue_and_ordinary_records_are_raised_against(
    routed: RtWorld,
) -> None:
    world = routed
    item = world.scope_item()
    ncr = raise_issue(world, "ncr", about_id=item)
    events = world.count("events")
    for source in (ncr, traveler_of(world, ncr)):
        with pytest.raises(PunchRuleError):
            world.call("uma", "RaisePunchItem", subject="Rail loose", from_record_id=source)
    assert world.count("events") == events
    punch = world.call("uma", "RaisePunchItem", subject="Rail loose", from_record_id=item)
    for about in (str(punch.stream_id), _planned(world, item)):
        raise_issue(world, "car", about_id=about)


# --- F2: a signature comes after what it signs ----------------------------------------------------


def test_close_is_not_signed_before_what_it_closes(site: Site) -> None:
    world = site.world
    ncr = raise_issue(world, "ncr")
    site.pass_step(ncr, "disposition")
    for key in ("correct", "verify", "close"):
        site.record(ncr, key)
    events = world.count("events")
    for key, said in (("close", waits(CORRECT, VERIFY)), ("verify", waits(CORRECT))):
        refused(lambda key=key: site.sign(ncr, key), RouteStateError, said)
        traveler = traveler_of(world, ncr)
        refused(
            lambda key=key, traveler=traveler: world.call(
                "con",
                "ConfirmStep",
                traveler_id=traveler,
                step_key=key,
                attempt=1,
                seen_fact_event_ids=world.fact_ids(traveler, key),
            ),
            RouteStateError,
            said,
        )
    assert world.count("events") == events
    offer = offers(world, ncr, "con")["SignIssueStep"]
    assert offer.carries["step"] == "correct"
    offered = offers(world, ncr, "con")
    assert "RefuseIssueStep" in offered  # a refusal stays free
    do(world, "con", "RefuseIssueStep", issue=ncr, step="verify", reason="not ok")
    assert site.state(ncr, "verify") == "ready"


def test_a_reopened_disposition_holds_the_signature_on_close(site: Site) -> None:
    world = site.world
    ncr = raise_issue(world, "ncr")
    for key in ("disposition", "correct", "verify"):
        site.pass_step(ncr, key)
    site.record(ncr, "close")
    do(world, "con", "ReopenIssueStep", issue=ncr, step="disposition")
    assert "SignIssueStep" not in offers(world, ncr, "con")
    refused(lambda: site.sign(ncr, "close"), RouteStateError, waits(DISPOSITION))
    assert row(world, ncr)["issue_status"] == "Open"
    site.pass_step(ncr, "disposition")
    said = errors.MSG_REDONE.format(step=DISPOSITION)  # close was recorded before (SR2a)
    refused(lambda: site.sign(ncr, "close"), RouteStateError, said)
    do(world, "con", "RefuseIssueStep", issue=ncr, step="close", reason="again")
    site.record(ncr, "close")
    site.sign(ncr, "close")
    assert row(world, ncr)["issue_status"] == "Closed"


def test_a_whole_ncr_is_waived_in_route_order(site: Site) -> None:
    world = site.world
    ncr = raise_issue(world, "ncr")

    def waive(key: str) -> Any:
        return do(world, "con", "WaiveIssueStep", issue=ncr, step=key, reason="n/a")

    events = world.count("events")
    refused(lambda: waive("close"), RouteStateError, waits(DISPOSITION, CORRECT, VERIFY))
    refused(lambda: waive("verify"), RouteStateError, waits(DISPOSITION, CORRECT))
    assert world.count("events") == events
    refused(lambda: waive("correct"), RouteStateError, waits(DISPOSITION))
    offered = offers(world, ncr, "con")["WaiveIssueStep"]
    assert [line.split(" (")[1].rstrip(")") for line in offered.shows] == ["disposition"]
    for key in ("disposition", "correct", "verify", "close"):
        waive(key)
    assert row(world, ncr)["issue_status"] == "Closed"


def test_the_last_act_on_each_shipped_quality_route_is_on_close() -> None:
    package = yaml.safe_load(SHIPPED.read_text("utf-8"))
    for data in package["routes"]:
        route = RouteDef.model_validate(data)
        others = {s.key for s in route.steps} - {"close"}
        assert steps_before(route, "close") == others, route.id
        for at, step in enumerate(route.steps):  # route order always finishes it
            assert steps_before(route, step.key) <= {s.key for s in route.steps[:at]}
    demo = yaml.safe_load((SHIPPED.parent / "co.acme.routes@1.0.0.yaml").read_text("utf-8"))
    assert not [s for r in demo["routes"] for s in r["steps"] if s.get("sign")]


def test_the_steps_before_are_followed_through_left_out_steps() -> None:
    plain = {"instruction": "Do it."}
    listed = [
        {"key": "a", "name": "A", **plain},
        {"key": "g", "name": "G", "gate": True, **plain},
        {"key": "b", "name": "B", "after": ["a"], **plain},
        {"key": "c", "name": "C", "after": ["b"], **plain},
    ]
    route = RouteDef.model_validate(
        {
            "id": "r",
            "version": 1,
            "title": "R",
            "applies_to": {"record_type": "quality.Issue", "subtype": "ncr"},
            "dial": "controlled",
            "steps": listed,
        }
    )
    assert steps_before(route, "c") == {"a", "b", "g"}
    assert steps_before(route, "g") == {"a"}  # a gate follows every earlier step


@pytest.fixture
def signed_close(new_db: Callable[[], DbTarget], schema_dir: Path) -> RtWorld:
    """The test route ``fix``, ``concur`` (left out of a minor NCR), the gate ``verify``, then a
    signed ``close`` that names only the gate in ``after``."""
    path = schema_dir / f"{PACKAGE}.yaml"
    package = yaml.safe_load(path.read_text("utf-8"))
    for route in package["routes"]:
        route["steps"][-1]["sign"] = "quality.issue.close"
    path.write_text(yaml.safe_dump(package, sort_keys=False), "utf-8")
    with use_provider(DirectorySchemaProvider(schema_dir)):
        return make_world(new_db())


def test_a_step_ahead_of_a_gate_is_signed_before_what_follows_the_gate(
    signed_close: RtWorld,
) -> None:
    world = signed_close
    ncr = raise_issue(world, "ncr")
    traveler = traveler_of(world, ncr)
    gate = gate_of(world, ncr)
    record(world, gate)
    verify(world, gate)
    do(world, "rob", "RecordIssueStep", issue=ncr, step="close")
    step = {"traveler_id": traveler, "step_key": "close", "attempt": 1}
    seen = world.fact_ids(traveler, "close")
    events = world.count("events")
    acts: list[Callable[[], Any]] = [
        lambda: world.call("con", "ConfirmStep", seen_fact_event_ids=seen, **step),
        lambda: world.call("con", "WaiveStep", reason="n/a", **step),
        lambda: do(world, "con", "SignIssueStep", issue=ncr, step="close"),
        lambda: do(world, "con", "WaiveIssueStep", issue=ncr, step="close", reason="n/a"),
    ]
    for act in acts:
        refused(act, RouteStateError, waits("Fix (fix)"))
    assert world.count("events") == events
    offered = offers(world, ncr, "con")
    assert "SignIssueStep" not in offered
    assert "close" not in " ".join(offered["WaiveIssueStep"].shows)
    do(world, "con", "WaiveIssueStep", issue=ncr, step="fix", reason="n/a")
    world.call("con", "ConfirmStep", seen_fact_event_ids=seen, **step)
    assert row(world, ncr)["issue_status"] == "Closed"


# --- F4: an edit never skips a step ---------------------------------------


def test_an_edit_that_needs_a_left_out_step_waits_for_a_controller(site: Site) -> None:
    world = site.world
    ncr = raise_issue(world, "ncr")  # minor: no client concurrence
    events = world.count("events")
    for severity in ("major", "critical"):
        refused(
            lambda severity=severity: world.call("uma", "EditIssue", issue=ncr, severity=severity),
            PunchRuleError,
            issue_handlers.MSG_NEEDS_STEP.format(steps="Client concurrence (client-concurrence)"),
        )
    assert world.count("events") == events
    world.call("uma", "EditIssue", issue=ncr, title="Other", area="A2")
    do(world, "con", "ReopenIssueStep", issue=ncr, step="client-concurrence")
    world.call("uma", "EditIssue", issue=ncr, severity="critical")
    assert row(world, ncr)["severity"] == "critical"
    world.call("uma", "EditIssue", issue=ncr, severity="minor")  # leaves a step: as now
    assert site.state(ncr, "client-concurrence") == "not_ready"


def test_an_edit_on_a_route_that_no_longer_loads_is_as_before(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = site.world
    ncr = raise_issue(world, "ncr")

    def gone(traveler: Any) -> Any:
        raise RouteRuleError(errors.MSG_ROUTE_CHANGED)

    monkeypatch.setattr(issue_handlers, "route_of", gone)
    world.call("uma", "EditIssue", issue=ncr, severity="critical")


# --- F5: the evidence is younger than the work ---------------------------------------


def test_a_verification_sent_before_the_correction_is_not_taken(site: Site) -> None:
    world = site.world
    ncr = raise_issue(world, "ncr")
    site.pass_step(ncr, "disposition")
    site.form("ncr-verify", ncr)
    site.record(ncr, "correct")

    def verify_step() -> Any:
        return do(world, "rob", "RecordIssueStep", issue=ncr, step="verify")

    events = world.count("events")
    refused(verify_step, PunchRuleError, steps.MSG_NO_FORM.format(form="ncr-verify"))
    assert world.count("events") == events
    good = site.form("ncr-verify", ncr)
    verify_step()
    assert site.recorded(ncr, "verify")["submission_id"] == good


# --- F6: who wrote the form ---------------------------------------


def test_a_form_an_agent_proposed_says_so(site: Site, tmp_path: Path) -> None:
    world = site.world
    ncr = raise_issue(world, "ncr")
    key = "SELECT key FROM cur_core_record WHERE id = :i"
    (tmp_path / "mcp").mkdir()
    env = McpHarness.build(tmp_path / "mcp", target=world.db)
    try:
        answers = [
            {"q": f["id"], "value": _value(f), "note": None}
            for f in site.fields["ncr-disposition"]
            if f["required"]
        ]
        made = env.structured(
            "propose_form_submission",
            project="P123",
            template_key=world.scalar(key, i=site.templates["ncr-disposition"]),
            answers=answers,
            subject_key=world.scalar(key, i=ncr),
        )["proposal"]
    finally:
        env.close()
    with open_uow(world.db) as uow:
        with cf.use_viewer(cf.viewer_for_actor(uow.conn(), "user:uma")):
            proposals.accept_proposal(
                uow,
                proposal_id=made["proposal_id"],
                by="user:uma",
                holds=lambda level: level == "user",
                holder=holder_for_actor(uow.conn(), "user:uma"),
            )
    do(world, "rob", "RecordIssueStep", issue=ncr, step="disposition")
    line = offers(world, ncr, "con")["SignIssueStep"].shows[1]
    assert "(Submitted, by Uma, proposed by " in line
    do(world, "con", "RefuseIssueStep", issue=ncr, step="disposition", reason="again")
    site.record(ncr, "disposition")  # typed by a person
    assert "proposed by" not in offers(world, ncr, "con")["SignIssueStep"].shows[1]
    do(world, "con", "RefuseIssueStep", issue=ncr, step="disposition", reason="again")
    sql = "SELECT s.id FROM cur_forms_submission s JOIN events e ON e.stream_id = s.id "
    (sent,) = world.rows(
        sql + "WHERE e.source LIKE 'mcp:%' AND e.event_type = 'Submission.Submitted'"
    )
    site.forms.call("ada", "ReturnFormSubmission", submission_id=sent["id"], note="again")
    site.forms.submit("uma", None, draft_id=sent["id"], answers=answers, subject_id=ncr)
    do(world, "rob", "RecordIssueStep", issue=ncr, step="disposition")
    line = offers(world, ncr, "con")["SignIssueStep"].shows[1]
    assert "(Submitted, by Uma, proposed by " in line
