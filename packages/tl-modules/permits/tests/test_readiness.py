"""The readiness check ``permits_planned`` (P2-PTW-S4). Permits are made by the real commands of
``permit_world``; ``today`` is the only clock the check sees."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime, time
from functools import partial
from importlib.metadata import entry_points
from typing import Any

import pytest
from sqlalchemy import Engine
from tl_adapters.db import make_engine, open_uow
from tl_core import util
from tl_core.readiness import (
    READINESS_ENTRY_POINT,
    CheckResult,
    ContractWorld,
    IwpFacts,
    check_readiness_contract,
    load_checks,
)
from tl_core.services.settings import ChangeSetting
from tl_core.services.settings import handle_change_setting as _handle_change_setting
from tl_mod_permits import views
from tl_mod_permits.checks import VERSION, PermitsPlanned
from tl_testkit.permits.permit_world import IWP, SCOPE, START, World

# D5: a test world seeds settings as the system, not as a person who needs the layer right
handle_change_setting = partial(_handle_change_setting, check_writer=False)

# The world issues at 07:00 on 2026-12-01 and the general permit runs to the 18:00 shift end.
DAY = date(2026, 12, 1)
NEXT_DAY = date(2026, 12, 2)
SETTING = "permits.required_for_iwp"
RECORD_TYPES = frozenset({"awp.IWP", "permits.Permit"})
DESCRIPTION = "Weld repair, rack 12"
HOLDER = "Rob"


@pytest.fixture
def engine(world: World) -> Iterator[Engine]:
    found = make_engine(world.db)
    yield found
    found.dispose()


def facts(iwp: str) -> IwpFacts:
    return IwpFacts(record_id=iwp, scope=SCOPE, key="P123-IWP-0001", status="Issued")


def answer(engine: Engine, iwp: str, today: date = DAY, now: datetime = START) -> CheckResult:
    with engine.connect() as conn:
        return PermitsPlanned(lambda: now).evaluate(conn, facts(iwp), today)


def require(world: World) -> None:
    with open_uow(world.db) as uow:
        handle_change_setting(
            uow,
            ChangeSetting(
                actor="user:ada",
                source="test",
                scope=SCOPE,
                key=SETTING,
                layer=SCOPE,
                value=True,
                reason="test",
                accept_risk=True,
            ),
        )


def iwp_of(world: World) -> str:
    return world.record(IWP, "IWP-0001")


def for_iwp(world: World, iwp: str, kind: str = "general", state: str = "requested") -> str:
    """A permit of ``kind`` for the IWP, taken to ``state`` (requested, approved, active)."""
    if state == "requested":
        return world.request(permit_kind=kind, for_record_id=iwp)
    if state == "approved":
        return world.approved(kind, for_record_id=iwp)
    return world.active(kind, for_record_id=iwp)


def test_none_with_the_setting_off_is_n_a_and_on_is_blocked(world: World, engine: Engine) -> None:
    iwp = iwp_of(world)
    off = answer(engine, iwp)
    assert (off.state, off.count_ok, off.count_total, off.resolve_via) == ("n_a", None, None, [])
    require(world)
    on = answer(engine, iwp)
    assert (on.state, on.resolve_via) == ("blocked", [])


def test_a_requested_permit_is_pending_and_approved_or_active_is_ok(
    world: World, engine: Engine
) -> None:
    iwp = iwp_of(world)
    asked = for_iwp(world, iwp)
    found = answer(engine, iwp)
    assert (found.state, found.count_ok, found.count_total) == ("pending", 0, 1)
    assert [r.record_id for r in found.resolve_via] == [asked]
    world.call("sue", "ApprovePermit", permit=asked)
    approved = answer(engine, iwp)
    assert (approved.state, approved.count_ok, approved.count_total) == ("ok", 1, 1)
    world.issue(asked)
    active = answer(engine, iwp)
    assert (active.state, active.count_ok, active.count_total) == ("ok", 1, 1)
    assert active.resolve_via == []


def test_cancelled_closed_and_rejected_count_in_neither(world: World, engine: Engine) -> None:
    iwp = iwp_of(world)
    live = for_iwp(world, iwp, "general", "approved")
    cancelled = for_iwp(world, iwp, "hot_work")
    world.call("pam", "CancelPermit", permit=cancelled, reason="Moved")
    ended = for_iwp(world, iwp, "general", "active")
    world.call("rob", "HandBackPermit", permit=ended, handback_note="Site clear")
    world.call("pam", "ClosePermit", permit=ended)
    refused = for_iwp(world, iwp, "excavation")
    world.call("sue", "RejectPermit", permit=refused, reason="No")
    # the refused excavation has no live permit of its type: that alone blocks
    blocked = answer(engine, iwp)
    assert blocked.state == "blocked"
    assert [r.record_id for r in blocked.resolve_via] == [refused]
    assert (blocked.count_ok, blocked.count_total) == (1, 1)
    again = for_iwp(world, iwp, "excavation", "approved")
    found = answer(engine, iwp)
    assert (found.state, found.count_ok, found.count_total) == ("ok", 2, 2)
    assert live != again


def test_a_rejected_suspended_or_lapsed_permit_blocks_without_another_live_one(
    world: World, engine: Engine
) -> None:
    iwp = iwp_of(world)
    rejected = for_iwp(world, iwp, "hot_work")
    world.call("sue", "RejectPermit", permit=rejected, reason="No")
    found = answer(engine, iwp)
    assert (found.state, [r.record_id for r in found.resolve_via]) == ("blocked", [rejected])
    suspended = for_iwp(world, iwp, "general", "active")
    world.call("uma", "SuspendPermit", permit=suspended, reason="Stop")
    found = answer(engine, iwp)
    assert found.state == "blocked"
    assert {r.record_id for r in found.resolve_via} == {rejected, suspended}
    assert found.resolve_via[0].record_type == "permits.Permit"


def test_a_lapsed_permit_blocks_and_another_live_one_of_its_type_unblocks(
    world: World, engine: Engine
) -> None:
    iwp = iwp_of(world)
    old = for_iwp(world, iwp, "general", "active")
    assert answer(engine, iwp, DAY).state == "ok"
    lapsed = answer(engine, iwp, NEXT_DAY)
    assert (lapsed.state, [r.record_id for r in lapsed.resolve_via]) == ("blocked", [old])
    for_iwp(world, iwp, "hot_work", "approved")
    assert answer(engine, iwp, NEXT_DAY).state == "blocked"
    fresh = for_iwp(world, iwp, "general", "approved")
    found = answer(engine, iwp, NEXT_DAY)
    assert found.state == "pending"  # the lapsed one is counted and not in force
    assert found.resolve_via and found.resolve_via[0].record_id == old
    assert fresh != old


def test_a_suspended_permit_with_another_live_one_is_not_blocked(
    world: World, engine: Engine
) -> None:
    iwp = iwp_of(world)
    suspended = for_iwp(world, iwp, "general", "active")
    world.call("uma", "SuspendPermit", permit=suspended, reason="Stop")
    for_iwp(world, iwp, "general", "approved")
    found = answer(engine, iwp)
    assert found.state != "blocked"
    assert (found.count_ok, found.count_total) == (1, 2)


def test_a_lapsed_permit_is_not_ok_and_agrees_with_permit_detail(
    world: World, engine: Engine
) -> None:
    iwp = iwp_of(world)
    permit = for_iwp(world, iwp, "general", "active")
    assert world.state(permit) == "Active"  # stored Active
    for today, shown in ((DAY, "Active"), (NEXT_DAY, "Lapsed")):
        now = datetime.combine(today, time.min, tzinfo=UTC)
        with engine.connect() as conn:
            number = str(
                conn.exec_driver_sql(
                    f"SELECT key FROM cur_core_record WHERE id = '{permit}'"
                ).scalar()
            )
            detail = views.permit_detail(conn, SCOPE, number, now=now)
        assert detail is not None and detail.row.state == shown
        found = answer(engine, iwp, today)
        assert (found.state == "ok") == (shown == "Active")
    assert answer(engine, iwp, NEXT_DAY).state != "ok"


def test_the_contract_the_registry_and_a_detail_without_text(world: World, engine: Engine) -> None:
    iwp = iwp_of(world)
    check = load_checks()["permits_planned"]
    assert isinstance(check, PermitsPlanned)
    assert check.watches == {"permits.Permit"}
    clocked = PermitsPlanned(lambda: START)
    check_readiness_contract(
        clocked, ContractWorld(engine.connect, facts(iwp), DAY, RECORD_TYPES, True)
    )
    for_iwp(world, iwp, "general", "approved")
    for_iwp(world, iwp)
    check_readiness_contract(clocked, ContractWorld(engine.connect, facts(iwp), DAY, RECORD_TYPES))
    named = [e for e in entry_points(group=READINESS_ENTRY_POINT) if e.name == "permits_planned"]
    assert len(named) == 1 and named[0].value.startswith("tl_mod_permits.checks")
    found = answer(engine, iwp)
    assert DESCRIPTION not in found.detail and HOLDER not in found.detail
    assert "Weld" not in found.detail and "Pump" not in found.detail


# --- the moment a permit is judged at (P2-SITEFORMS-S13) -----------------------------------------


def at_utc(month: int, day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2027, month, day, hour, minute, tzinfo=UTC)


def site_zone(world: World, zone: str = "America/Toronto") -> None:
    with open_uow(world.db) as uow:
        handle_change_setting(
            uow,
            ChangeSetting(
                actor="user:ada",
                source="test",
                scope=SCOPE,
                key="project.time_zone",
                layer=SCOPE,
                value=zone,
                reason="test",
                accept_risk=True,
            ),
        )


def issued_at(world: World, iwp: str, at: datetime, day: str) -> str:
    """A permit for the IWP asked for the one day ``day`` and issued at ``at``."""
    world.at = at
    return for_iwp_on(world, iwp, day, "active")


def for_iwp_on(world: World, iwp: str, day: str, state: str) -> str:
    more: dict[str, Any] = {"for_record_id": iwp, "needed_from": day, "needed_until": day}
    return world.active(**more) if state == "active" else world.approved(**more)


@pytest.mark.parametrize(
    ("zone", "issue", "day", "today", "ends"),
    [
        ("America/Toronto", at_utc(1, 15, 12), "2027-01-15", date(2027, 1, 15), at_utc(1, 15, 23)),
        ("America/Toronto", at_utc(7, 15, 11), "2027-07-15", date(2027, 7, 15), at_utc(7, 15, 22)),
        ("America/Vancouver", at_utc(7, 15, 14), "2027-07-15", date(2027, 7, 15), at_utc(7, 16, 1)),
    ],
)
def test_a_permit_counts_until_its_end_and_not_after(
    world: World, engine: Engine, zone: str, issue: datetime, day: str, today: date, ends: datetime
) -> None:
    site_zone(world, zone)
    iwp = iwp_of(world)
    issued_at(world, iwp, issue, day)
    before = ends.replace(hour=ends.hour - 1, minute=59)
    assert answer(engine, iwp, today, before).state == "ok"
    assert answer(engine, iwp, today, ends).state == "blocked"


def test_a_night_permit_counts_tonight_and_not_for_tomorrow(world: World, engine: Engine) -> None:
    site_zone(world)
    iwp = iwp_of(world)
    issued_at(world, iwp, at_utc(1, 16, 0, 30), "2027-01-15")
    now = at_utc(1, 16, 1)
    assert answer(engine, iwp, date(2027, 1, 16), now).state == "ok"
    assert answer(engine, iwp, date(2027, 1, 17), now).state == "blocked"


def test_a_plan_day_is_judged_at_its_first_shift_and_a_past_day_now(
    world: World, engine: Engine
) -> None:
    site_zone(world)
    iwp = iwp_of(world)
    issued_at(world, iwp, at_utc(1, 15, 12), "2027-01-15")
    assert answer(engine, iwp, date(2027, 1, 16), at_utc(1, 15, 12)).state == "blocked"
    assert answer(engine, iwp, date(2027, 1, 10), at_utc(1, 15, 22, 59)).state == "ok"
    assert answer(engine, iwp, date(2027, 1, 10), at_utc(1, 15, 23)).state == "blocked"


def test_a_plan_day_is_never_judged_before_now(world: World, engine: Engine) -> None:
    """A site east of UTC: on Jan 14 (UTC) the plan day Jan 15 has already begun there. Its first
    shift started 17:00Z; the permit, issued 18:00Z on a four-hour shift, ends 21:00Z."""
    site_zone(world, "Pacific/Auckland")  # UTC+13 in January
    with open_uow(world.db) as uow:
        handle_change_setting(
            uow,
            ChangeSetting(
                actor="user:ada",
                source="test",
                scope=SCOPE,
                key="permits.shift_hours",
                layer=SCOPE,
                value=4,
                reason="test",
                accept_risk=True,
            ),
        )
    iwp = iwp_of(world)
    issued_at(world, iwp, at_utc(1, 14, 18), "2027-01-15")
    day = date(2027, 1, 15)
    assert answer(engine, iwp, day, at_utc(1, 14, 5)).state == "ok"  # judged 17:00Z
    assert answer(engine, iwp, day, at_utc(1, 14, 20, 59)).state == "ok"
    assert answer(engine, iwp, day, at_utc(1, 14, 22)).state == "blocked"  # judged now


def test_an_approved_permit_lapses_when_it_can_no_longer_be_issued(
    world: World, engine: Engine
) -> None:
    site_zone(world)
    iwp = iwp_of(world)
    world.at = at_utc(1, 15, 12)
    permit = for_iwp_on(world, iwp, "2027-01-15", "approved")
    today = date(2027, 1, 15)
    assert answer(engine, iwp, today, at_utc(1, 16, 10, 59)).state == "ok"
    gone = answer(engine, iwp, today, at_utc(1, 16, 11))
    assert (gone.state, gone.count_ok, gone.count_total) == ("blocked", 0, 1)
    assert [r.record_id for r in gone.resolve_via] == [permit]


@pytest.mark.parametrize("state", ["approved", "active"])
def test_a_naive_clock_answers_unknown(world: World, engine: Engine, state: str) -> None:
    iwp = iwp_of(world)
    for_iwp(world, iwp, "general", state)
    naive = START.replace(tzinfo=None)
    assert answer(engine, iwp, DAY, naive).state == "unknown"
    assert answer(engine, iwp, NEXT_DAY, naive).state == "unknown"


def test_a_naive_clock_answers_unknown_with_no_permit(world: World, engine: Engine) -> None:
    found = answer(engine, iwp_of(world), DAY, START.replace(tzinfo=None))
    assert found.state == "unknown"


def test_with_no_clock_given_the_check_reads_utcnow_at_each_call(
    world: World, engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    iwp = iwp_of(world)
    for_iwp(world, iwp, "general", "active")  # ends 18:00Z on DAY
    check = PermitsPlanned()
    found = []
    for hour in (17, 18):
        monkeypatch.setattr(util, "utcnow", lambda hour=hour: START.replace(hour=hour))
        with engine.connect() as conn:
            found.append(check.evaluate(conn, facts(iwp), DAY).state)
    assert found == ["ok", "blocked"]
    assert check.version == VERSION == "3"


def test_a_requested_permit_past_its_window_does_not_cover_a_lapsed_one(
    world: World, engine: Engine
) -> None:
    """It can no longer be issued, so it is Lapsed too: blocked stays blocked (S13)."""
    iwp = iwp_of(world)
    lapsed = for_iwp(world, iwp, "general", "active")  # ends 18:00Z on DAY
    asked = world.request(
        for_record_id=iwp, needed_from="2026-12-01", needed_until="2026-12-01"
    )  # its window ends 06:00Z on NEXT_DAY
    before = datetime(2026, 12, 2, 5, 59, tzinfo=UTC)
    open_still = answer(engine, iwp, DAY, before)
    assert (open_still.state, open_still.count_ok, open_still.count_total) == ("pending", 0, 2)
    gone = answer(engine, iwp, DAY, before.replace(hour=6, minute=0))
    assert (gone.state, gone.count_ok, gone.count_total) == ("blocked", 0, 2)
    assert {r.record_id for r in gone.resolve_via} == {lapsed, asked}


def test_the_same_permit_lapsed_and_then_suspended_moves_the_facts_alone(
    world: World, engine: Engine
) -> None:
    """P2-REQ1-R2: a waiver ends although no count, id or text moves."""
    iwp = iwp_of(world)
    permit = for_iwp(world, iwp, "general", "active")
    before = answer(engine, iwp, NEXT_DAY)
    check_readiness_contract(
        PermitsPlanned(lambda: START),
        ContractWorld(engine.connect, facts(iwp), NEXT_DAY, RECORD_TYPES),
    )
    world.call("uma", "SuspendPermit", permit=permit, reason="Stop")
    after = answer(engine, iwp, NEXT_DAY)
    assert before.state == "blocked" and before.model_dump() == after.model_dump()
    assert before.facts is not None and before.facts != after.facts


def test_a_blocked_answer_covers_the_permits_that_alone_would_be_pending(
    world: World, engine: Engine
) -> None:
    """P2-REQ1-R2 (review F1): a waiver of a rejected permit must not hide a waiting one."""
    iwp = iwp_of(world)
    refused = for_iwp(world, iwp, "hot_work")
    world.call("sue", "RejectPermit", permit=refused, reason="No")
    asked = for_iwp(world, iwp, "general")
    covered = answer(engine, iwp)
    assert covered.state == "blocked" and covered.detail.endswith("; 1 awaiting approval")
    assert answer(engine, iwp).facts == covered.facts is not None
    # swapped for another kind: the same text, other facts
    world.call("pam", "CancelPermit", permit=asked, reason="Moved")
    for_iwp(world, iwp, "excavation")
    swapped = answer(engine, iwp)
    assert swapped.model_dump() == covered.model_dump() and swapped.facts != covered.facts
    for_iwp(world, iwp, "general")
    more = answer(engine, iwp)
    assert more.detail.endswith("; 2 awaiting approval") and more.facts != swapped.facts
