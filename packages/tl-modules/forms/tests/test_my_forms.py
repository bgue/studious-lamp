"""My forms (P2-SITEFORMS S4; ADR-0080 decision 2): what is due from one person.

Leg (b), the step-evidence forms of open assignments, is not built (the forms package may not import
the assign and route views); its rows are in the report under *Blocked*.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_mod_forms import my_forms as my_forms_module
from tl_mod_forms.my_forms import MyFormRow, my_forms, period_of, shift_window
from tl_testkit.clock import pinned_clock
from tl_testkit.forms.forms_world import SCOPE, World

UMA = cf.Viewer(actor="user:uma", level=0, account="user:uma")
ROB = cf.Viewer(actor="user:rob", level=0, account="user:rob")
BOT = cf.Viewer(actor="agent:bot", level=0, account="")

NOW = datetime(2026, 12, 21, 10, 0, tzinfo=UTC)  # the one instant of the writes and the reads
TODAY = NOW.date()
DAY = timedelta(days=1)


@pytest.fixture(autouse=True)
def clock() -> Iterator[None]:
    with pinned_clock(NOW):
        yield


def distribute(world: World, audience: list[str], **more: Any) -> str:
    fields: dict[str, Any] = {
        "form_code": "daily-prestart",
        "audience": audience,
        "cadence": "daily",
        "active_from": (TODAY - DAY).isoformat(),
        "heading": "Daily pre-start",
    }
    made = world.call("ada", "DistributeForm", **{**fields, **more})
    return str(made.key)


def mine(
    world: World,
    viewer: cf.Viewer = UMA,
    today: date = TODAY,
    now: datetime = NOW,
    **more: Any,
) -> list[MyFormRow]:
    with open_uow(world.db, readonly=True) as uow:
        return my_forms(uow.conn(), viewer, today, now, scope=SCOPE, **more).rows


def headings(rows: list[MyFormRow]) -> list[str]:
    return [r.label for r in rows]


@pytest.fixture
def prestart(world: World) -> str:
    return world.template(form_code="daily-prestart")


# --- (a) distributions --------------------------------------------------------------------------


def test_a_distribution_is_listed_for_the_audience_and_for_no_one_else(
    world: World, prestart: str
) -> None:
    key = distribute(world, ["account:uma"], due_time="06:30")
    (row,) = mine(world, UMA)
    assert (row.kind, row.form_code, row.label, row.due_time, row.key) == (
        "distribution",
        "daily-prestart",
        "Daily pre-start",
        "06:30",
        key,
    )
    assert row.links.web == f"/web/forms/t/{prestart}?project=P123"
    assert row.links.message is False
    assert mine(world, ROB) == []
    assert mine(world, cf.LOWEST) == []  # nobody


def test_an_audience_by_role_and_by_word_reaches_the_holders(world: World, prestart: str) -> None:
    distribute(world, ["role:user"], heading="By role")
    distribute(world, ["word:forms.distribute"], heading="By word")
    assert headings(mine(world, UMA)) == ["By role"]
    ada = cf.Viewer(actor="user:ada", level=1, account="user:ada")
    assert headings(mine(world, ada)) == ["By role", "By word"]


def test_the_days_it_runs_bound_the_list_and_a_withdrawal_ends_it(
    world: World, prestart: str
) -> None:
    started = distribute(world, ["account:uma"], active_from=(TODAY + DAY).isoformat(), heading="A")
    ended = distribute(
        world,
        ["account:uma"],
        active_from=(TODAY - 3 * DAY).isoformat(),
        active_until=(TODAY - DAY).isoformat(),
        heading="B",
    )
    last_day = distribute(
        world, ["account:uma"], active_until=TODAY.isoformat(), active_from=TODAY.isoformat(),
        heading="C",
    )  # fmt: skip
    withdrawn = distribute(world, ["account:uma"], heading="D")
    assert headings(mine(world)) == ["C", "D"]
    assert headings(mine(world, today=TODAY + DAY, now=NOW + DAY)) == ["A", "D"]
    assert headings(mine(world, today=TODAY - 2 * DAY, now=NOW - 2 * DAY)) == ["B"]
    gone = world.rows("SELECT id FROM v_forms_distribution WHERE key = :k", k=withdrawn)[0]["id"]
    world.call("ada", "WithdrawDistribution", distribution_id=gone)
    assert headings(mine(world)) == ["C"]
    assert started and ended and last_day


def test_a_form_sent_in_the_period_leaves_the_list_and_any_version_counts(
    world: World, prestart: str
) -> None:
    distribute(world, ["account:uma", "account:rob"])
    world.submit("uma", prestart)
    assert mine(world, UMA) == []
    assert len(mine(world, ROB)) == 1  # their own, not uma's
    # a new version of the lineage: rob sends version 2, matched by form code
    revised = world.call("ada", "ReviseFormTemplate", template_id=prestart)
    world.call("ada", "PublishFormTemplate", template_id=revised.stream_id)
    world.submit("rob", str(revised.stream_id))
    assert mine(world, ROB) == []
    # a voided submission is not a submission
    world.call("ada", "VoidFormSubmission", submission_id=world.rows(
        "SELECT id FROM cur_forms_submission WHERE author = 'user:rob'")[0]["id"], reason="wrong"
    )  # fmt: skip
    assert len(mine(world, ROB)) == 1


def test_a_draft_alone_does_not_count_as_sent(world: World, prestart: str) -> None:
    distribute(world, ["account:uma"])
    world.save("uma", prestart)
    kinds = [r.kind for r in mine(world, UMA)]
    assert kinds == ["distribution", "draft"]


def test_the_period_of_each_cadence(world: World, prestart: str) -> None:
    """daily: this day; each shift: this shift (from the injected clock); once: ever."""
    distribute(world, ["account:uma"], cadence="daily", heading="D")
    distribute(world, ["account:uma"], cadence="each_shift", heading="S")
    distribute(world, ["account:uma"], cadence="once", heading="O")
    world.submit("uma", prestart)
    assert mine(world, UMA) == []
    tomorrow = NOW + DAY
    assert headings(mine(world, today=tomorrow.date(), now=tomorrow)) == ["D", "S"]
    next_shift = NOW + timedelta(hours=12)
    after = mine(world, today=next_shift.date(), now=next_shift)
    assert "S" in headings(after) and "O" not in headings(after)


def test_the_shift_comes_from_the_two_settings(world: World, prestart: str) -> None:
    """With the default shift (06:00, 12 hours) the next shift is at most 12 hours away; one long
    shift that holds the send keeps the form sent 12 hours later."""
    distribute(world, ["account:uma"], cadence="each_shift", heading="S")
    world.submit("uma", prestart)
    later = NOW + timedelta(hours=12)
    assert headings(mine(world, today=later.date(), now=later)) == ["S"]
    world.setting("permits.shift_start", (NOW - timedelta(hours=1)).strftime("%H:%M"))
    world.setting("permits.shift_hours", 24)
    assert mine(world, today=later.date(), now=later) == []


def test_shift_window_and_period_of() -> None:
    at = datetime(2026, 12, 21, 10, 0, tzinfo=UTC)
    assert shift_window(at, "06:00", 12) == (
        datetime(2026, 12, 21, 6, tzinfo=UTC),
        datetime(2026, 12, 21, 18, tzinfo=UTC),
    )
    before_start = datetime(2026, 12, 21, 3, 0, tzinfo=UTC)
    assert shift_window(before_start, "06:00", 12) == (
        datetime(2026, 12, 20, 18, tzinfo=UTC),
        datetime(2026, 12, 21, 6, tzinfo=UTC),
    )
    # 8-hour blocks from 07:00: 07-15, 15-23, then 23-07 cut short at the next start (8 hours)
    late = datetime(2026, 12, 21, 23, 30, tzinfo=UTC)
    assert shift_window(late, "07:00", 8) == (
        datetime(2026, 12, 21, 23, tzinfo=UTC),
        datetime(2026, 12, 22, 7, tzinfo=UTC),
    )
    # 10-hour blocks from 06:00: 06-16, 16-02, then 02-06 is cut short
    cut = datetime(2026, 12, 22, 3, 0, tzinfo=UTC)
    assert shift_window(cut, "06:00", 10) == (
        datetime(2026, 12, 22, 2, tzinfo=UTC),
        datetime(2026, 12, 22, 6, tzinfo=UTC),
    )
    assert period_of("once", at.date(), at, "06:00", 12) is None
    assert period_of("daily", at.date(), at, "06:00", 12) == (
        datetime(2026, 12, 21, tzinfo=UTC),
        datetime(2026, 12, 22, tzinfo=UTC),
    )
    naive = datetime(2026, 12, 21, 10, 0)
    assert period_of("each_shift", naive.date(), naive, "06:00", 12) == shift_window(
        at, "06:00", 12
    )


def test_message_is_a_link_only_when_the_surface_and_the_template_both_have_it(
    world: World,
) -> None:
    world.template(form_code="toolbox", channels=["web", "message"])
    world.template(form_code="daily-prestart")
    distribute(
        world, ["account:uma"], form_code="toolbox", surfaces=["web", "message"], heading="T"
    )
    distribute(world, ["account:uma"], form_code="toolbox", surfaces=["web"], heading="U")
    rows = {r.label: r.links.message for r in mine(world)}
    assert rows == {"T": True, "U": False}


def test_a_pinned_version_opens_that_version(world: World) -> None:
    first = world.template(form_code="daily-prestart")
    second = world.call("ada", "ReviseFormTemplate", template_id=first)
    world.call("ada", "PublishFormTemplate", template_id=second.stream_id)
    distribute(world, ["account:uma"], version_policy=1, heading="P")
    distribute(world, ["account:uma"], heading="L")
    rows = {r.label: r.links.web for r in mine(world)}
    assert rows["P"].endswith(f"/forms/t/{first}?project=P123")
    assert rows["L"].endswith(f"/forms/t/{second.stream_id}?project=P123")


def test_a_form_with_no_published_version_left_is_not_listed(world: World) -> None:
    only = world.template(form_code="daily-prestart")
    distribute(world, ["account:uma"])
    world.call("ada", "RetireFormTemplate", template_id=only)
    assert mine(world) == []


# --- (d) drafts ---------------------------------------------------------------------------------


def test_own_drafts_are_listed_for_their_author_alone(world: World, prestart: str) -> None:
    draft = world.save("uma", prestart)
    (row,) = mine(world, UMA)
    assert (row.kind, row.form_code, row.label, row.key) == (
        "draft",
        "daily-prestart",
        "Toolbox talk",
        None,
    )
    assert row.links.web == f"/web/forms/t/{prestart}?project=P123&draft={draft.stream_id}"
    assert mine(world, ROB) == []
    world.call("uma", "DiscardFormDraft", submission_id=draft.stream_id)
    assert mine(world, UMA) == []


def test_a_sent_form_is_not_a_draft(world: World, prestart: str) -> None:
    world.submit("uma", prestart)
    assert mine(world, UMA) == []


# --- filter before limit and count --------------------------------------------------------------


def test_the_viewer_filter_comes_before_the_limit_and_the_count(
    world: World, prestart: str
) -> None:
    for n in range(3):
        distribute(world, ["account:rob"], heading=f"A{n}", due_time="05:00")
    distribute(world, ["account:uma"], heading="Z-last")
    with open_uow(world.db, readonly=True) as uow:
        page = my_forms(uow.conn(), UMA, TODAY, NOW, scope=SCOPE, limit=1)
        mine_all = my_forms(uow.conn(), ROB, TODAY, NOW, scope=SCOPE, limit=2)
        next_page = my_forms(uow.conn(), ROB, TODAY, NOW, scope=SCOPE, limit=2, offset=2)
        none = my_forms(uow.conn(), UMA, TODAY, NOW, scope="project:P999")
    assert (headings(page.rows), page.total) == (["Z-last"], 1)
    assert (len(mine_all.rows), mine_all.total) == (2, 3)
    assert (headings(next_page.rows), next_page.total) == (["A2"], 3)
    assert (none.rows, none.total) == ([], 0)


def test_the_audience_is_decided_before_the_cap_on_rows(
    world: World, prestart: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """More distributions that do not name the viewer than the cap, all earlier in due-time order:
    the one that names them is still listed, and a second one past the cap is not."""
    monkeypatch.setattr(my_forms_module, "_ROW_LIMIT", 2)
    monkeypatch.setattr(my_forms_module, "_BATCH", 2)
    for n in range(5):
        distribute(world, ["account:rob"], heading=f"A{n}", due_time="05:00")
    for n in range(3):
        distribute(world, ["account:uma"], heading=f"U{n}", due_time="06:00")
    assert headings(mine(world, UMA)) == ["U0", "U1"]  # the cap counts rows that name the viewer
    monkeypatch.setattr(my_forms_module, "_ROW_LIMIT", 1000)
    assert headings(mine(world, UMA)) == ["U0", "U1", "U2"]
    assert len(mine(world, ROB)) == 5


def test_the_account_list_is_read_once_per_request(
    world: World, prestart: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tl_core.auth import queries
    from tl_mod_forms import audience

    for n in range(4):
        distribute(world, ["role:user"], heading=f"D{n}")
    reads: list[int] = []
    real = queries.list_accounts

    def counting(conn: Any, **kw: Any) -> Any:
        reads.append(1)
        return real(conn, **kw)

    monkeypatch.setattr(my_forms_module, "list_accounts", counting)
    monkeypatch.setattr(audience, "list_accounts", counting)
    assert len(headings(mine(world, UMA))) == 4
    assert len(reads) == 1


def test_another_project_is_not_listed(world: World, prestart: str) -> None:
    distribute(world, ["account:uma"])
    with open_uow(world.db, readonly=True) as uow:
        other = my_forms(uow.conn(), UMA, TODAY, NOW, scope="project:P999")
    assert other.rows == []


# --- closed to agents ---------------------------------------------------------------------------


def test_a_viewer_who_is_not_a_person_is_shown_nothing(world: World, prestart: str) -> None:
    distribute(world, ["role:user"])
    world.save("uma", prestart)
    with open_uow(world.db, readonly=True) as uow:
        shown = my_forms(uow.conn(), BOT, TODAY, NOW, scope=SCOPE)
        system = my_forms(
            uow.conn(),
            cf.Viewer(actor="user:uma", level=1, account="", system=True),
            TODAY,
            NOW,
            scope=SCOPE,
        )
    assert (shown.rows, shown.total) == ([], 0)
    assert (system.rows, system.total) == ([], 0)


def test_my_forms_reads_no_clock() -> None:
    import inspect

    from tl_mod_forms import my_forms as module

    source = inspect.getsource(module)
    for banned in ("utcnow", "datetime.now", "date.today", "time.time"):
        assert banned not in source
