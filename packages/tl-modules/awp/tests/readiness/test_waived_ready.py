"""P2-REQ1-R2: a waived hold lets the package go Ready, for exactly the facts waived.

Most checks here are stand-ins whose whole answer the test sets; the real ones' facts are tested
beside their checks. ``uma`` is a plain user; ``ada`` (admin) may waive. Both
databases.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from sqlalchemy import text
from tl_adapters.db import open_uow, rebuild_projections
from tl_api.routes import awp as awp_routes
from tl_core import confidentiality as cf
from tl_core import constraints
from tl_core.auth.errors import ForbiddenError
from tl_core.constraints.commands import ClearConstraint, RaiseConstraint, WithdrawConstraint
from tl_core.constraints.handlers import (
    handle_clear_constraint,
    handle_raise_constraint,
    handle_withdraw_constraint,
)
from tl_core.constraints.queries import list_constraints
from tl_core.readiness.registry import load_checks
from tl_core.readiness.types import CheckResult, RecordRef, facts_fingerprint
from tl_core.services.queries import record_history
from tl_mod_awp import insight_checks, iwp_reports, iwp_views
from tl_mod_awp import readiness as rd
from tl_mod_awp.errors import IwpNotReadyError, IwpSignoffError
from tl_mod_awp.handlers import signoff
from tl_mod_awp.names import IWP
from tl_mod_awp.readiness import engine, views
from tl_mod_awp.readiness.checks import ConstraintsCleared
from tl_mod_documents.testing import DocumentsWorld
from tl_testkit.awp.awp_world import SCOPE, World, hidden_record

TODAY = date(2026, 11, 7)
NAME = "zz_stock"


@dataclass
class Stand:
    """A check whose answer is what the test says."""

    name: str = NAME
    state: str = "blocked"
    detail: str = "0/2 things met"
    ok: int | None = 0
    total: int | None = 2
    refs: list[str] = field(default_factory=list[str])
    #: What the answer rests on beside the refs and is in no other field.
    more: str = ""
    #: A check that gives no ``facts``.
    blind: bool = False
    version: str = "1"
    watches: frozenset[str] = frozenset({"awp.IWP"})

    def evaluate(self, conn: Any, iwp: Any, today: date) -> CheckResult:
        return CheckResult(
            name=self.name,
            version=self.version,
            state=self.state,  # pyright: ignore[reportArgumentType]
            detail=self.detail,
            resolve_via=[
                RecordRef(record_id=r, record_type="awp.IWP", key=r) for r in self.refs[:50]
            ],
            count_ok=self.ok,
            count_total=self.total,
            facts=None if self.blind else facts_fingerprint(self.more, *self.refs),
        )


def checks(*stands: Any) -> dict[str, Any]:
    return {c.name: c for c in (ConstraintsCleared(), *stands)}


def package(w: World, status: str | None = "Constraint check") -> str:
    iwp = w.iwp()
    if status is not None:
        w.set_status(iwp, status)
    return iwp


def things(w: World, n: int) -> list[str]:
    """``n`` records a check can name."""
    return [w.iwp(title=f"thing {k}") for k in range(n)]


def evaluate(w: World, iwp: str, cs: dict[str, Any]) -> views.ReadinessView:
    with open_uow(w.db) as uow:
        return rd.evaluate_now(uow, iwp, TODAY, cs)


def got(view: views.ReadinessView, name: str = NAME) -> CheckResult:
    return {c.name: c for c in view.checks}[name]


def holds(w: World, iwp: str, name: str = NAME) -> list[tuple[str, str]]:
    sql = (
        "SELECT c.id, r.status FROM cur_core_constraint c JOIN cur_core_record r ON r.id = c.id "
        "WHERE c.subject_id = :i AND c.check_name = :n ORDER BY r.key"
    )
    return [(str(r["id"]), str(r["status"] or "Open")) for r in w.rows(sql, i=iwp, n=name)]


def waive(w: World, iwp: str, name: str = NAME, who: str = "ada") -> str:
    """Clear the open hold of ``name`` as a person."""
    (hold,) = [i for i, status in holds(w, iwp, name) if status == "Open"]
    command = ClearConstraint(
        actor=f"user:{who}", source="test", scope=SCOPE, constraint=hold, reason="not needed"
    )
    with open_uow(w.db) as uow:
        handle_clear_constraint(uow, command)
    return hold


def waived_ready(w: World, stand: Stand, status: str | None = "Constraint check") -> str:
    iwp = package(w, status)
    assert not evaluate(w, iwp, checks(stand)).ready
    waive(w, iwp)
    assert evaluate(w, iwp, checks(stand)).ready
    return iwp


def statuses(w: World, iwp: str) -> list[str]:
    return [status for _, status in holds(w, iwp)]


# --- waive, then Ready ---------------------------------------------------------------------------


def test_a_waived_hold_lets_the_package_go_ready_and_a_rebuild_agrees(world: World) -> None:
    w = world
    stand = Stand()
    iwp = package(w)
    first = evaluate(w, iwp, checks(stand))
    assert not first.ready and got(first).detail == stand.detail
    assert statuses(w, iwp) == ["Open"]
    # an open hold is not a waived one, however often it is met again
    again = evaluate(w, iwp, checks(stand))
    assert not again.ready and got(again).detail == stand.detail

    waive(w, iwp)
    view = evaluate(w, iwp, checks(stand))
    assert view.ready and w.state(iwp) == "Ready"
    assert got(view).state == "blocked" and got(view).detail == "0/2 things met; waived"
    assert got(view, "constraints_cleared").state == "ok"
    later = evaluate(w, iwp, checks(stand))
    assert later.ready and got(later).detail == got(view).detail  # the mark is not in the hash
    assert statuses(w, iwp) == ["Cleared"]
    events = "SELECT COUNT(*) FROM events WHERE stream_id = :i AND event_type = 'IWP.Ready'"
    assert w.scalar(events, i=iwp) == 1

    rebuild_projections(w.db)
    with open_uow(w.db, readonly=True) as uow:
        assert views.readiness_of(uow.conn(), iwp) == later


def test_a_waiver_before_issue_of_a_draft_package_counts(world: World) -> None:
    iwp = waived_ready(world, Stand(), status=None)
    assert world.state(iwp) not in ("Ready", "Constraint check")


def test_the_mark_stays_within_the_detail_bound(world: World) -> None:
    w = world
    stand = Stand(detail="x" * 495)
    iwp = waived_ready(w, stand)
    with open_uow(w.db, readonly=True) as uow:
        view = views.readiness_of(uow.conn(), iwp)
    assert view is not None and got(view).detail == "waived"
    assert engine.is_waived("blocked", "waived") and not engine.is_waived("ok", "waived")


def test_the_order_of_the_ids_is_not_a_fact(world: World) -> None:
    stand = Stand(refs=things(world, 3))
    iwp = waived_ready(world, stand)
    stand.refs.reverse()
    assert evaluate(world, iwp, checks(stand)).ready


# --- it ends when the facts change ---------------------------------------------------------------


@pytest.mark.parametrize(
    "change", ["detail", "count_ok", "count_total", "other_id", "third_id", "facts"]
)
def test_changed_facts_raise_a_new_hold_and_take_ready_back(world: World, change: str) -> None:
    w = world
    a, b, c = things(w, 3)
    stand = Stand(refs=[a, b] if change == "third_id" else [a])
    iwp = waived_ready(w, stand)
    assert w.state(iwp) == "Ready"
    if change == "detail":
        stand.detail = "0/2 things met; quantity short 400"
    elif change == "count_ok":
        stand.ok = 1
    elif change == "count_total":
        stand.total = 3
    elif change == "other_id":
        stand.refs = [b]  # A is gone, B has the same counts
    elif change == "third_id":
        stand.refs = [a, b, c]
    else:
        stand.more = "4 to 400"  # nothing shown changes
    view = evaluate(w, iwp, checks(stand))
    assert not view.ready and w.state(iwp) == "Constraint check"
    assert not got(view).detail.endswith("waived")
    assert statuses(w, iwp) == ["Cleared", "Open"]


@pytest.mark.parametrize("state", ["unknown", "pending", "blocked"])
def test_nothing_else_beside_a_waived_check_counts(world: World, state: str) -> None:
    w = world
    stand, other = Stand(), Stand("zz_other", "ok")
    cs = checks(stand, other)
    iwp = package(w)
    evaluate(w, iwp, cs)
    waive(w, iwp)
    other.state = state
    view = evaluate(w, iwp, cs)
    assert not view.ready and w.state(iwp) == "Constraint check"
    assert got(view).detail.endswith("; waived")
    assert got(view, "zz_other").detail == other.detail


def test_two_blocked_checks_need_two_waivers(world: World) -> None:
    w = world
    cs = checks(Stand(), Stand("zz_other"))
    iwp = package(w)
    evaluate(w, iwp, cs)
    waive(w, iwp)
    assert not evaluate(w, iwp, cs).ready
    waive(w, iwp, "zz_other")
    assert evaluate(w, iwp, cs).ready


def test_more_than_fifty_records_are_waived_and_one_outside_the_list_ends_it(
    world: World,
) -> None:
    w = world
    records = things(w, 52)
    stand = Stand(refs=records[:51])
    iwp = waived_ready(w, stand)
    assert len(got(evaluate(w, iwp, checks(stand))).resolve_via) == 50
    stand.refs = [*records[:50], records[51]]  # the list is as it was
    view = evaluate(w, iwp, checks(stand))
    assert not view.ready and statuses(w, iwp) == ["Cleared", "Open"]


def test_a_check_without_facts_cannot_be_waived(world: World) -> None:
    w = world
    stand = Stand(blind=True)
    iwp = package(w)
    evaluate(w, iwp, checks(stand))
    assert statuses(w, iwp) == ["Open"]  # the hold is raised as ever
    waive(w, iwp)
    view = evaluate(w, iwp, checks(stand))
    assert not view.ready and got(view).detail == stand.detail
    assert statuses(w, iwp) == ["Cleared"]


def test_a_dropped_reference_does_not_remove_the_facts(world: World) -> None:
    stand = Stand(refs=[*things(world, 1), "01MISSING0000000000000000"])
    iwp = waived_ready(world, stand)
    assert "1 reference not found" in got(evaluate(world, iwp, checks(stand))).detail


def test_the_registered_checks_stay_under_the_call_bound() -> None:
    assert len(load_checks()) < engine.MAX_CONSTRAINT_CALLS


def test_a_check_past_the_call_bound_is_not_counted(world: World) -> None:
    w = world
    stands = [Stand(f"zz_{n:02d}") for n in range(engine.MAX_CONSTRAINT_CALLS + 1)]
    iwp = package(w)
    evaluate(w, iwp, checks(*stands))
    for stand in stands[:-1]:
        waive(w, iwp, stand.name)
    view = evaluate(w, iwp, checks(*stands))
    assert not view.ready and holds(w, iwp, stands[-1].name) == []
    assert got(view, stands[0].name).detail.endswith("; waived")
    assert got(view, stands[-1].name).detail == stands[-1].detail


def test_constraints_cleared_is_never_waived(world: World) -> None:
    w = world
    stand = Stand()
    iwp = waived_ready(w, stand)
    command = RaiseConstraint(
        actor="user:uma",
        source="test",
        scope=SCOPE,
        subject=iwp,
        phase="ready",
        severity="blocking",
        category="other",
        owner="user:uma",
    )
    with open_uow(w.db) as uow:
        handle_raise_constraint(uow, command)
    view = evaluate(w, iwp, checks(stand))
    assert not view.ready and got(view, "constraints_cleared").state == "blocked"
    assert got(view, "constraints_cleared").detail == "1 open blocking constraints"


# --- other ways a hold ends ----------------------------------------------------------------------


def test_a_withdrawn_hold_is_raised_again(world: World) -> None:
    w = world
    stand = Stand()
    iwp = package(w)
    evaluate(w, iwp, checks(stand))
    ((hold, _),) = holds(w, iwp)
    command = WithdrawConstraint(
        actor="user:ada", source="test", scope=SCOPE, constraint=hold, reason="no"
    )
    with open_uow(w.db) as uow:
        handle_withdraw_constraint(uow, command)
    view = evaluate(w, iwp, checks(stand))
    assert not view.ready and statuses(w, iwp) == ["Withdrawn", "Open"]


def test_a_hold_a_module_cleared_is_raised_again(world: World) -> None:
    w = world
    stand = Stand()
    iwp = package(w)
    evaluate(w, iwp, checks(stand))
    ((hold, _),) = holds(w, iwp)
    with open_uow(w.db) as uow:
        constraints.clear_constraint(uow, constraint_id=hold, reason="x", by_module="awp")
    assert not evaluate(w, iwp, checks(stand)).ready
    assert statuses(w, iwp) == ["Cleared", "Open"]


def test_a_waiver_with_the_old_hash_is_asked_once_more(world: World) -> None:
    w = world
    stand = Stand()
    iwp = package(w)
    old = hashlib.sha256(f"{NAME}\nblocked\n{stand.detail}".encode()).hexdigest()
    with open_uow(w.db) as uow:
        constraints.raise_constraint(
            uow,
            subject_id=iwp,
            phase="ready",
            severity="blocking",
            category="other",
            source="check",
            check_name=NAME,
            facts_hash=old,
            by_module="awp",
        )
    waive(w, iwp)
    assert not evaluate(w, iwp, checks(stand)).ready
    assert statuses(w, iwp) == ["Cleared", "Open"]
    waive(w, iwp)
    assert evaluate(w, iwp, checks(stand)).ready


def test_a_plain_user_cannot_get_there(world: World) -> None:
    w = world
    stand = Stand()
    iwp = package(w)
    evaluate(w, iwp, checks(stand))
    ((hold, _),) = holds(w, iwp)
    who: dict[str, Any] = {"actor": "user:uma", "source": "test", "scope": SCOPE}
    clear = ClearConstraint(**who, constraint=hold, reason="x")
    withdraw = WithdrawConstraint(**who, constraint=hold, reason="x")
    with pytest.raises(ForbiddenError), open_uow(w.db) as uow:
        handle_clear_constraint(uow, clear)
    with pytest.raises(ForbiddenError), open_uow(w.db) as uow:
        handle_withdraw_constraint(uow, withdraw)
    assert not evaluate(w, iwp, checks(stand)).ready and w.state(iwp) == "Constraint check"


# --- what else reads the checks ------------------------------------------------------------------


def signers(w: World, iwp: str) -> str:
    """A second signer, and the hash both sign."""
    w.person("amy", ("admin",))
    with open_uow(w.db, readonly=True) as uow:
        return signoff.iwp_record_hash(uow.conn(), iwp)


def refused(w: World, name: str, iwp: str, who: str = "ada") -> None:
    with open_uow(w.db, readonly=True) as uow:
        current = signoff.iwp_record_hash(uow.conn(), iwp)
    with pytest.raises(IwpNotReadyError):
        w.call(who, name, iwp=iwp, record_hash=current)


def issued(w: World, iwp: str) -> None:
    current = signers(w, iwp)
    for who in ("ada", "amy"):
        w.call(who, "SignOffIwp", iwp=iwp, record_hash=current)
    w.call("ada", "IssueIwp", iwp=iwp, record_hash=current, foreman="user:uma")
    assert w.state(iwp) == "Issued"


def signed_by(w: World, iwp: str) -> list[str]:
    """Who ``iwp show`` and the screens list as signers."""
    number = str(w.column("cur_core_record", "key", iwp))
    with open_uow(w.db, readonly=True) as uow:
        found = iwp_views.iwp_detail(uow.conn(), SCOPE, number)
    assert found is not None
    return [str(s["by"]) for s in found.signoffs]


@pytest.mark.parametrize("by", ["job", "release by hand"])
def test_two_signers_sign_one_state_of_affairs(
    world: World, monkeypatch: pytest.MonkeyPatch, by: str
) -> None:
    """A sign-off counts only when given after the package last made the move ready; a release
    from a hold is not that move, the evaluation that follows it is."""
    w = world
    stand = Stand(state="ok", detail="fine")
    cs = checks(stand)
    monkeypatch.setattr(engine, "load_checks", lambda: cs)
    iwp = package(w)
    assert evaluate(w, iwp, cs).ready and w.state(iwp) == "Ready"
    current = signers(w, iwp)
    w.call("ada", "SignOffIwp", iwp=iwp, record_hash=current)
    assert signed_by(w, iwp) == ["user:ada"]
    if by == "job":
        stand.state = "blocked"
        evaluate(w, iwp, cs)
        assert w.state(iwp) == "Constraint check"
        stand.state = "ok"
    else:
        w.call("ada", "HoldIwp", iwp=iwp, reason="x")
        w.call("ada", "ReleaseHold", iwp=iwp, reason="y")
        assert w.state(iwp) == "Constraint check"
        assert signed_by(w, iwp) == ["user:ada"]  # nothing has moved it to ready since
    evaluate(w, iwp, cs)
    assert w.state(iwp) == "Ready" and signed_by(w, iwp) == []
    w.call("amy", "SignOffIwp", iwp=iwp, record_hash=current)
    with pytest.raises(IwpSignoffError):
        w.call("ada", "IssueIwp", iwp=iwp, record_hash=current, foreman="user:uma")
    w.call("ada", "SignOffIwp", iwp=iwp, record_hash=current)
    with pytest.raises(IwpSignoffError):  # one that counts is still not given twice
        w.call("ada", "SignOffIwp", iwp=iwp, record_hash=current)
    w.call("ada", "IssueIwp", iwp=iwp, record_hash=current, foreman="user:uma")
    assert w.state(iwp) == "Issued"
    rebuild_projections(w.db)
    assert signed_by(w, iwp) == ["user:amy", "user:ada"]


def test_a_waived_package_is_signed_and_issued_and_then_the_hold_rule_is_as_ever(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    w = world
    stand = Stand()
    iwp = waived_ready(w, stand)
    monkeypatch.setattr(engine, "load_checks", lambda: checks(stand))
    issued(w, iwp)
    assert evaluate(w, iwp, checks(stand)).ready and statuses(w, iwp) == ["Cleared"]
    stand.more = "another"
    assert not evaluate(w, iwp, checks(stand)).ready
    assert w.state(iwp) == "Issued" and statuses(w, iwp) == ["Cleared", "Open"]


@pytest.mark.parametrize("change", ["facts", "blind", "unknown", "pending"])
def test_sign_off_refuses_what_is_not_waived_now(
    world: World, monkeypatch: pytest.MonkeyPatch, change: str
) -> None:
    """The saved answer still says ready: the job has not run."""
    w = world
    stand = Stand()
    iwp = waived_ready(w, stand)
    monkeypatch.setattr(engine, "load_checks", lambda: checks(stand))
    signers(w, iwp)
    if change == "facts":
        stand.more = "another"
    elif change == "blind":
        stand.blind = True
    else:
        stand.state = change
    refused(w, "SignOffIwp", iwp)


def test_a_waiver_of_one_check_does_not_pass_another(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    w = world
    stand, other = Stand(), Stand("zz_other", "ok")
    cs = checks(stand, other)
    iwp = package(w)
    evaluate(w, iwp, cs)
    waive(w, iwp)
    assert evaluate(w, iwp, cs).ready
    monkeypatch.setattr(engine, "load_checks", lambda: cs)
    signers(w, iwp)
    other.state = "blocked"  # the same answer and facts as the waived one, under another name
    refused(w, "SignOffIwp", iwp)


def test_is_suppressed_answers_for_the_subject_the_check_and_the_hash(world: World) -> None:
    w = world
    stand = Stand()
    iwp = waived_ready(w, stand)
    held = engine._waiver_hash(stand.evaluate(None, None, TODAY))  # pyright: ignore[reportPrivateUsage]
    with open_uow(w.db, readonly=True) as uow:
        conn = uow.conn()
        assert constraints.is_suppressed(conn, iwp, NAME, held)
        assert not constraints.is_suppressed(conn, iwp, "zz_other", held)
        assert not constraints.is_suppressed(conn, "01NOONE", NAME, held)
        assert not constraints.is_suppressed(conn, iwp, NAME, "0" * 64)


def stale_pin(w: World, tmp_path: Path) -> tuple[str, Callable[[str], None], dict[str, Any]]:
    """A package that pins revision A of a drawing whose current revision is B."""
    objects = tmp_path / "objects"
    drawing = w.documents(objects, "ISO-1")["ISO-1"]
    docs = DocumentsWorld(w.db, objects)

    def newer(code: str) -> None:
        docs.create_revision("ISO-1")
        docs.attach("ISO-1", code)
        docs.issue("ISO-1", code, "IFR")

    iwp = package(w, status=None)
    w.call("uma", "PinIwpDocument", iwp=iwp, document=drawing, pin="A")
    w.set_status(iwp, "Constraint check")
    newer("B")
    found = load_checks()
    return iwp, newer, checks(found["documents_current"])


def test_a_stale_pin_is_waived_to_issue_and_a_newer_revision_ends_it(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    w = world
    iwp, newer, cs = stale_pin(w, tmp_path)
    monkeypatch.setattr(engine, "load_checks", lambda: cs)
    evaluate(w, iwp, cs)
    waive(w, iwp, "documents_current")
    assert evaluate(w, iwp, cs).ready
    current = signers(w, iwp)
    w.call("ada", "SignOffIwp", iwp=iwp, record_hash=current)
    before = got(evaluate(w, iwp, cs), "documents_current")

    newer("C")  # the job has not run: the saved answer says ready
    refused(w, "SignOffIwp", iwp, "amy")
    view = evaluate(w, iwp, cs)
    after = got(view, "documents_current")
    assert (after.count_ok, after.count_total) == (before.count_ok, before.count_total)
    assert not view.ready and w.state(iwp) == "Constraint check"
    assert [s for _, s in holds(w, iwp, "documents_current")] == ["Cleared", "Open"]

    waive(w, iwp, "documents_current")
    assert evaluate(w, iwp, cs).ready
    # ada's sign-off was of the package before it left Ready: it counts no longer
    w.call("amy", "SignOffIwp", iwp=iwp, record_hash=current)
    with pytest.raises(IwpSignoffError):
        w.call("ada", "IssueIwp", iwp=iwp, record_hash=current, foreman="user:uma")
    assert signed_by(w, iwp) == ["user:amy"]
    w.call("ada", "SignOffIwp", iwp=iwp, record_hash=current)  # no "repeat" for a lapsed one
    w.call("ada", "IssueIwp", iwp=iwp, record_hash=current, foreman="user:uma")
    assert w.state(iwp) == "Issued" and signed_by(w, iwp) == ["user:amy", "user:ada"]


def test_a_labour_window_moved_after_the_waiver_ends_it(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    w = world
    cs = checks(load_checks()["labour_requested"])
    iwp = w.iwp(estimated_hours="40", planned_start="2026-11-16", planned_finish="2026-11-20")
    w.set_status(iwp, "Constraint check")
    monkeypatch.setattr(engine, "load_checks", lambda: cs)
    evaluate(w, iwp, cs)
    waive(w, iwp, "labour_requested")
    assert evaluate(w, iwp, cs).ready
    signers(w, iwp)
    with open_uow(w.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_awp_iwp SET planned_finish = '2026-12-18' WHERE id = :i"), {"i": iwp}
        )
    refused(w, "SignOffIwp", iwp)
    assert not evaluate(w, iwp, cs).ready
    assert [s for _, s in holds(w, iwp, "labour_requested")] == ["Cleared", "Open"]


def test_a_split_needs_the_waive_word_and_the_waiver_does_not_travel(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    w = world
    stand = Stand(refs=things(w, 1))
    iwp = package(w, status=None)
    w.call("uma", "AddIwpScope", iwp=iwp, items=w.items(["10.0"] * 2))
    evaluate(w, iwp, checks(stand))
    waive(w, iwp)
    assert evaluate(w, iwp, checks(stand)).ready
    monkeypatch.setattr(engine, "load_checks", lambda: checks(stand))
    items = [
        str(r["from_id"])
        for r in w.rows(
            "SELECT from_id FROM cur_links WHERE to_id = :i AND relation = 'belongs_to'", i=iwp
        )
    ]
    split: dict[str, Any] = {
        "iwp": iwp,
        "mode": "by_scope",
        "groups": [items[:1], items[1:]],
        "reason": "x",
    }
    with pytest.raises(ForbiddenError):
        w.call("uma", "SplitIwp", **split)
    made = w.call("ada", "SplitIwp", **split)
    for new in next(e.payload["new_ids"] for e in made.events if e.event_type == "IWP.Split"):
        view = evaluate(w, new, checks(stand))
        assert not view.ready and not got(view).detail.endswith("waived")
        assert statuses(w, new) == ["Open"]


def test_an_issued_package_keeps_its_waiver_until_the_facts_change(world: World) -> None:
    w = world
    stand = Stand()
    iwp = waived_ready(w, stand)
    w.set_status(iwp, "Issued")
    assert evaluate(w, iwp, checks(stand)).ready and statuses(w, iwp) == ["Cleared"]
    stand.total = 3
    assert not evaluate(w, iwp, checks(stand)).ready
    assert w.state(iwp) == "Issued" and statuses(w, iwp) == ["Cleared", "Open"]


def test_the_report_and_the_checks_panel_say_waived(world: World) -> None:
    w = world
    iwp = waived_ready(w, Stand())
    key = str(w.column("cur_core_record", "key", iwp))
    with open_uow(w.db, readonly=True) as uow:
        conn = uow.conn()
        (row,) = [r for r in iwp_reports.iwp_readiness(conn, SCOPE) if r.ready == "yes"]
        facts = cast("Any", SimpleNamespace(record_type=IWP, record_id=iwp, scope=SCOPE, key=key))
        (finding,) = insight_checks.findings(conn, facts, None)
    assert row.blocked == f"{NAME} (waived)"
    assert finding.severity == "warning" and finding.text.endswith("; waived")


def test_a_low_reader_learns_nothing_of_a_hidden_record(world: World) -> None:
    w = world
    secret = hidden_record(w)
    stand = Stand(refs=[secret])
    iwp = package(w)

    def seen() -> str:
        with cf.use_viewer(cf.LOWEST), open_uow(w.db, readonly=True) as uow:
            conn = uow.conn()
            number = str(w.column("cur_core_record", "key", iwp))
            view = views.visible_readiness(conn, SCOPE, number)
            listed = list_constraints(conn, SCOPE, subject_id=iwp)
            history = [
                e.payload["checks"]
                for e in record_history(uow, iwp)
                if e.event_type == "IWP.ReadinessEvaluated"
            ]
        assert view is not None and got(view).resolve_via == []
        return f"{got(view).detail} {listed} {history}"

    evaluate(w, iwp, checks(stand))
    before = seen()
    assert secret not in before
    waive(w, iwp)
    assert evaluate(w, iwp, checks(stand)).ready
    after = seen()
    assert secret not in after and "0/2 things met; waived" in after


def test_the_facts_are_in_no_event_view_body_or_text(world: World) -> None:
    w = world
    stand = Stand(refs=[hidden_record(w)])
    iwp = package(w)
    answer = stand.evaluate(None, None, TODAY)
    secret = answer.facts
    assert secret is not None
    with open_uow(w.db, readonly=True) as uow:
        held = engine.evaluate(uow.conn(), iwp, TODAY, checks(stand))
    texts = [repr(answer), str(answer), answer.model_dump_json(), repr(held)]
    texts.append(json.dumps(CheckResult.model_json_schema()))
    evaluate(w, iwp, checks(stand))
    waive(w, iwp)
    returned = evaluate(w, iwp, checks(stand))
    assert returned.ready and all(c.facts is None for c in returned.checks)
    number = str(w.column("cur_core_record", "key", iwp))
    ctx = SimpleNamespace(backend=lambda readonly: open_uow(w.db, readonly=readonly))
    with cf.use_viewer(cf.LOWEST):
        body = awp_routes.get_iwp_readiness(cast("Any", ctx), cast("Any", None), "P123", number)
        with open_uow(w.db, readonly=True) as uow:
            conn = uow.conn()
            texts.append(body.model_dump_json())
            texts.append(str(list_constraints(conn, SCOPE, subject_id=iwp)))
            texts.append(str(record_history(uow, iwp)))
            for hold, _ in holds(w, iwp):
                texts.append(str(record_history(uow, hold)))
    texts += [str(r) for r in w.rows("SELECT event_type, payload FROM events")]
    assert not [t for t in texts if secret in t or '"facts"' in t or "'facts'" in t]
