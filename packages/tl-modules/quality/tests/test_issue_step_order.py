"""A check never outlives the work it checked (P2-QUAL SR2a F2, F3): the steps of an issue's
traveler are confirmed and waived in order, and a step recorded before an earlier one was done
again is not confirmed. On the shipped routes, edition 1.2.0.
"""

from __future__ import annotations

import shutil
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml
from test_calibration_block import calibrate, fail, instrument
from test_issue_commands import raise_issue, row, schema_dir, traveler_of
from test_issue_hold import make_world
from test_issue_step_acts import Site, _check_offers, do, offers, refused
from tl_adapters.db import DbTarget
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_mod_assign.testing import FIXTURES, RtWorld, write_package
from tl_mod_assign.testing import PACKAGE as ITEM_ROUTES
from tl_mod_quality.testing import PACKAGE
from tl_mod_route import errors
from tl_mod_route.errors import RouteStateError

__all__ = ["schema_dir"]

SHIPPED = FIXTURES / "packages" / "co.acme.quality-routes@1.2.0.yaml"
#: ``(issue type, step)`` to the form the step asks for, where ``Site.evidence`` has none.
FORMS = {
    ("deficiency", "fix"): "deficiency-fix",
    ("calibration", "impact"): "cal-impact",
    ("calibration", "disposition"): "cal-disposition",
    ("qsr", "issue"): "qsr-report",
    ("qsr", "response"): "qsr-response",
}
NAMES = {
    (route["id"].removeprefix("issue-"), step["key"]): f"{step['name']} ({step['key']})"
    for route in yaml.safe_load(SHIPPED.read_text("utf-8"))["routes"]
    for step in route["steps"]
}


@pytest.fixture
def site(new_db: Callable[[], DbTarget], schema_dir: Path, tmp_path: Path) -> Iterator[Site]:
    (schema_dir / f"{PACKAGE}.yaml").unlink()
    shutil.copy(SHIPPED, schema_dir / SHIPPED.name)
    with use_provider(DirectorySchemaProvider(schema_dir)):
        yield Site(make_world(new_db()), tmp_path, SHIPPED)


def _type(site: Site, issue: str) -> str:
    return str(row(site.world, issue)["issue_type"])


def record(site: Site, issue: str, key: str, who: str = "rob") -> None:
    if form := FORMS.get((_type(site, issue), key)):
        site.form(form, issue)
    else:
        site.evidence(issue, key)
    do(site.world, who, "RecordIssueStep", issue=issue, step=key)


def passed(site: Site, issue: str, key: str) -> None:
    record(site, issue, key)
    site.sign(issue, key)


def refuse(site: Site, issue: str, key: str) -> None:
    do(site.world, "con", "RefuseIssueStep", issue=issue, step=key, reason="Not good")


def redo(site: Site, issue: str, key: str) -> None:
    refuse(site, issue, key)
    record(site, issue, key)


def redone(site: Site, issue: str, key: str) -> str:
    return errors.MSG_REDONE.format(step=NAMES[_type(site, issue), key])


def waits(site: Site, issue: str, *keys: str) -> str:
    return errors.MSG_BEFORE.format(steps=", ".join(NAMES[_type(site, issue), k] for k in keys))


def not_signable(site: Site, issue: str, key: str, said: str) -> None:
    """No offer to sign the step, and both ways to confirm it are refused with ``said``."""
    world = site.world
    offer = offers(world, issue, "con").get("SignIssueStep")
    assert offer is None or offer.carries["step"] != key
    events = world.count("events")
    refused(lambda: site.sign(issue, key), RouteStateError, said)
    traveler = traveler_of(world, issue)
    attempt = world.views(traveler, "con")[key].attempt
    refused(
        lambda: world.call(
            "con",
            "ConfirmStep",
            traveler_id=traveler,
            step_key=key,
            attempt=attempt,
            seen_fact_event_ids=world.fact_ids(traveler, key, attempt),
        ),
        RouteStateError,
        said,
    )
    assert world.count("events") == events


def closed(site: Site, issue: str) -> bool:
    return bool(row(site.world, issue)["issue_status"] == "Closed")


# --- F2: every step of an issue is confirmed in order --------------------------------------------


def test_a_deficiency_is_not_closed_on_a_check_of_a_refused_fix(site: Site) -> None:
    world = site.world
    issue = raise_issue(world, "deficiency")
    record(site, issue, "fix")
    record(site, issue, "verify", "uma")
    not_signable(site, issue, "verify", waits(site, issue, "fix"))
    refused(
        lambda: do(world, "con", "WaiveIssueStep", issue=issue, step="verify", reason="n/a"),
        RouteStateError,
        waits(site, issue, "fix"),
    )
    redo(site, issue, "fix")
    site.sign(issue, "fix")
    not_signable(site, issue, "verify", redone(site, issue, "fix"))
    assert offers(world, issue, "con")["RefuseIssueStep"].carries["step"] == "verify"
    redo(site, issue, "verify")
    assert not closed(site, issue)
    site.sign(issue, "verify")
    assert closed(site, issue)


# --- F3: a check recorded before the work was done again ------------------------------------------


@pytest.mark.parametrize(
    ("kind", "first", "work", "check", "last"),
    [
        ("ncr", ("disposition",), "correct", "verify", ("close",)),
        ("car", ("root-cause", "actions"), "actions-done", "effectiveness", ("close",)),
        ("calibration", (), "impact", "disposition", ("close",)),
        ("qsr", ("issue",), "response", "accept", ("close",)),
    ],
)
def test_a_check_made_before_the_work_was_done_again_is_refused_and_recorded_again(
    site: Site,
    kind: str,
    first: tuple[str, ...],
    work: str,
    check: str,
    last: tuple[str, ...],
) -> None:
    world = site.world
    if kind == "calibration":
        item = instrument(world)
        calibrate(world, item, -30)
        fail(world, item)
        issue = str(world.scalar("SELECT id FROM cur_quality_issue"))
    else:
        issue = raise_issue(world, kind)
    for key in first:
        passed(site, issue, key)
    record(site, issue, work)
    record(site, issue, check, "uma")
    redo(site, issue, work)
    site.sign(issue, work)
    not_signable(site, issue, check, redone(site, issue, work))
    assert offers(world, issue, "con")["RefuseIssueStep"].carries["step"] == check
    redo(site, issue, check)
    site.sign(issue, check)
    for key in last:
        passed(site, issue, key)
    assert closed(site, issue)


def test_every_offer_is_accepted_around_a_stale_check(site: Site) -> None:
    ncr = raise_issue(site.world, "ncr")
    passed(site, ncr, "disposition")
    record(site, ncr, "correct")
    record(site, ncr, "verify", "uma")
    _check_offers(site, ncr)
    redo(site, ncr, "correct")
    _check_offers(site, ncr)
    site.sign(ncr, "correct")
    _check_offers(site, ncr)


def test_work_done_twice_over_and_a_signed_step_reopened_both_hold_the_check(site: Site) -> None:
    ncr = raise_issue(site.world, "ncr")
    passed(site, ncr, "disposition")
    record(site, ncr, "correct")
    record(site, ncr, "verify", "uma")
    redo(site, ncr, "correct")
    redo(site, ncr, "correct")
    site.sign(ncr, "correct")
    not_signable(site, ncr, "verify", redone(site, ncr, "correct"))
    redo(site, ncr, "verify")
    do(site.world, "con", "ReopenIssueStep", issue=ncr, step="correct")
    passed(site, ncr, "correct")
    not_signable(site, ncr, "verify", redone(site, ncr, "correct"))
    redo(site, ncr, "verify")
    site.sign(ncr, "verify")


def test_a_second_record_of_the_check_after_the_redone_work_is_signed(site: Site) -> None:
    ncr = raise_issue(site.world, "ncr")
    passed(site, ncr, "disposition")
    record(site, ncr, "correct")
    record(site, ncr, "verify", "uma")
    redo(site, ncr, "correct")
    record(site, ncr, "verify", "ria")  # the newest fact of the attempt is after the redo
    site.sign(ncr, "correct")
    site.sign(ncr, "verify")


def test_a_later_step_recorded_since_holds_nothing_before_it(site: Site) -> None:
    ncr = raise_issue(site.world, "ncr")
    passed(site, ncr, "disposition")  # client concurrence is left out of a minor NCR
    for key in ("correct", "verify", "close"):
        record(site, ncr, key)
    for key in ("correct", "verify", "close"):
        site.sign(ncr, key)
    assert closed(site, ncr)


def test_a_waived_step_before_holds_only_what_was_recorded_before_it(site: Site) -> None:
    world = site.world
    ncr = raise_issue(world, "ncr")
    passed(site, ncr, "disposition")
    do(world, "con", "WaiveIssueStep", issue=ncr, step="correct", reason="n/a")
    passed(site, ncr, "verify")
    other = raise_issue(world, "ncr")
    passed(site, other, "disposition")
    record(site, other, "correct")
    record(site, other, "verify", "uma")
    redo(site, other, "correct")
    do(world, "con", "WaiveIssueStep", issue=other, step="correct", reason="n/a")
    not_signable(site, other, "verify", redone(site, other, "correct"))
    # a waiver of the stale step itself is free of the rule
    do(world, "con", "WaiveIssueStep", issue=other, step="verify", reason="n/a")
    assert site.state(other, "verify") == "waived"


# --- an unordered traveler is as it was -----------------------------------------------------------


def test_the_steps_of_a_scope_item_are_confirmed_beside_each_other(
    new_db: Callable[[], DbTarget], schema_dir: Path
) -> None:
    write_package(schema_dir)  # a route of scope items
    path = schema_dir / f"{ITEM_ROUTES}.yaml"
    package = yaml.safe_load(path.read_text("utf-8"))
    (rebar,) = [s for s in package["routes"][0]["steps"] if s["key"] == "rebar"]
    rebar["after"] = ["formwork"]
    path.write_text(yaml.safe_dump(package, sort_keys=False), "utf-8")
    with use_provider(DirectorySchemaProvider(schema_dir)):
        world = make_world(new_db())
        traveler = world.traveler(item=world.scope_item())
        world.step("rob", traveler, "formwork")
        world.step("rob", traveler, "rebar")
        _confirm(world, traveler, "rebar")  # formwork is only recorded
        world.step("rob", traveler, "embeds")
        other = world.traveler(item=world.scope_item())
        world.step("rob", other, "formwork")
        world.step("rob", other, "rebar")
        world.call(
            "con", "RefuseStep", traveler_id=other, step_key="formwork", attempt=1, reason="x"
        )
        world.step("rob", other, "formwork")
        _confirm(world, other, "rebar")  # recorded before the formwork was done again


def _confirm(world: RtWorld, traveler: str, key: str) -> Any:
    return world.call(
        "con",
        "ConfirmStep",
        traveler_id=traveler,
        step_key=key,
        attempt=1,
        seen_fact_event_ids=world.fact_ids(traveler, key),
    )
