"""The "form due" text (P2-SITEFORMS-S7b; design 5.7): one fixed ``blocking`` notice per person per
period, at or after the due time, to the audience who still owe the form and hold a live message
binding; never twice, never past the day cap, the budget, the kill switch or an opt-out."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from tl_adapters.db import open_uow
from tl_core.channels.notify.send import NoticeEnv
from tl_mod_forms import due_notice
from tl_mod_forms import my_forms as my_forms_module
from tl_mod_forms.distribution_views import DistributionRow
from tl_testkit.channels.fill_world import FillField, chat, clock, db, fill_field, sms
from tl_testkit.channels.notify_world import at

__all__ = ["chat", "clock", "db", "fill_field", "sms"]
HEADING = "Daily pre-start"
UMA_SMS = "+1 416 555 0101"


def run(f: FillField, moment: datetime | None = None) -> due_notice.DueStats:
    """Run the due job at ``moment`` (default: the lab's clock) with the lab's notice env."""
    if moment is not None:
        f.lab.clock.set(moment)
    env: NoticeEnv = f.lab.env()
    return due_notice.run_due(lambda **kw: open_uow(f.lab.db, **kw), env, f.lab.clock())


def texts(f: FillField) -> list[str]:
    return [*f.bodies(f.lab.sms), *f.bodies(f.lab.chat)]


def notices(f: FillField) -> list[Any]:
    return [n for n in f.lab.notices() if n.template_id == "notice.form_due"]


def due(f: FillField, **more: Any) -> str:
    """A message distribution of a message template to uma and rob, due 06:30; its key."""
    f.template("daily-prestart")
    return f.distribute(due_time="06:30", heading=HEADING, **more)


def quiet(f: FillField) -> None:
    f.lab.sms.outbox.clear()
    f.lab.chat.outbox.clear()


def test_the_notice_is_one_fixed_text_to_each_person_asked_at_the_due_time(
    fill_field: FillField,
) -> None:
    key = due(fill_field)
    quiet(fill_field)
    stats = run(fill_field, at(7, 0, day=2))  # 07:00 Toronto, due since 06:30
    assert stats.reached == 2
    (sms,) = fill_field.bodies(fill_field.lab.sms)
    (chat,) = fill_field.bodies(fill_field.lab.chat)
    assert (
        sms
        == chat
        == f"Throughline: form {key} is due. Reply FORMS to see it. https://tl.example/web/p/P123/records/{key}"
    )
    assert HEADING not in sms and "daily-prestart" not in sms  # the key only, no heading or code
    assert sorted(n.binding_id for n in notices(fill_field)) == sorted(
        [fill_field.binding("uma"), fill_field.binding("rob")]
    )
    assert {n._mapping["class"] for n in notices(fill_field)} == {"blocking"}


def test_nothing_is_sent_before_the_due_time(fill_field: FillField) -> None:
    due(fill_field)
    quiet(fill_field)
    assert run(fill_field, at(6, 0, day=2)).reached == 0
    assert texts(fill_field) == []
    assert run(fill_field, at(6, 30, day=2)).reached == 2  # at the due time itself


def test_a_second_run_in_the_period_sends_nothing_and_the_next_day_sends_again(
    fill_field: FillField,
) -> None:
    due(fill_field)
    quiet(fill_field)
    run(fill_field, at(8, 0, day=2))
    assert len(texts(fill_field)) == 2
    assert run(fill_field, at(9, 0, day=2)).reached == 0  # the same notice id: nothing twice
    assert len(texts(fill_field)) == 2 and len(notices(fill_field)) == 2
    assert run(fill_field, at(8, 0, day=3)).reached == 2  # a new day is a new period
    assert len(texts(fill_field)) == 4


def test_a_person_who_already_submitted_in_the_period_gets_none(fill_field: FillField) -> None:
    due(fill_field)
    found = fill_field.lab.rows(
        "SELECT t.id FROM cur_forms_template t WHERE t.form_code = 'daily-prestart'"
    )
    fill_field.forms().call(
        "rob", "SubmitForm", template_id=str(found[0].id), answers=_answers(fill_field)
    )
    quiet(fill_field)
    # a submission is stamped by the real clock, so the run is at 10:00 of the real local day
    run(fill_field, datetime.now(ZoneInfo("America/Toronto")).replace(hour=10, minute=0))
    assert fill_field.bodies(fill_field.lab.chat) == []  # rob submitted today
    assert len(fill_field.bodies(fill_field.lab.sms)) == 1  # uma did not


def _answers(f: FillField) -> list[dict[str, Any]]:
    return [
        {"q": "ok", "value": "yes", "note": None},
        {"q": "count", "value": 4, "note": None},
        {"q": "colour", "value": "Red", "note": None},
        {"q": "tools", "value": ["Saw"], "note": None},
        {"q": "day", "value": "2026-03-02", "note": None},
        {"q": "at", "value": "07:00", "note": None},
    ]


def test_people_who_were_not_asked_get_none_though_bound(fill_field: FillField) -> None:
    due(fill_field)  # pam, sue and dora hold bindings too
    quiet(fill_field)
    run(fill_field, at(8, 0, day=2))
    assert {n.binding_id for n in notices(fill_field)} == {
        fill_field.binding("uma"),
        fill_field.binding("rob"),
    }


def test_a_distribution_that_is_web_only_withdrawn_or_has_no_due_time_sends_nothing(
    fill_field: FillField,
) -> None:
    fill_field.template("daily-prestart")
    fill_field.distribute(due_time="06:30", surfaces=["web"])  # not by message
    fill_field.distribute(heading="No time")  # no due time
    gone = fill_field.forms().call(
        "ada",
        "DistributeForm",
        form_code="daily-prestart",
        audience=["account:uma", "account:rob"],
        cadence="daily",
        active_from="2026-03-01",
        heading="Gone",
        surfaces=["web", "message"],
        due_time="06:30",
    )
    fill_field.forms().call("ada", "WithdrawDistribution", distribution_id=gone.stream_id)
    quiet(fill_field)
    assert run(fill_field, at(8, 0, day=2)).reached == 0
    assert texts(fill_field) == [] and notices(fill_field) == []


def spent(f: FillField) -> int:
    return int(f.lab.rows("SELECT COALESCE(SUM(units), 0) AS n FROM ch_meter")[0].n)


def test_an_opt_out_stops_the_text_and_the_other_person_still_gets_theirs(
    fill_field: FillField,
) -> None:
    due(fill_field)
    fill_field.text("STOP")  # uma opts out
    quiet(fill_field)
    run(fill_field, at(8, 0, day=2))
    assert fill_field.bodies(fill_field.lab.sms) == []
    assert len(fill_field.bodies(fill_field.lab.chat)) == 1  # rob


def test_the_kill_switch_stops_the_text(fill_field: FillField) -> None:
    due(fill_field)
    quiet(fill_field)
    fill_field.lab.set("channel.kill_switch", True)
    run(fill_field, at(8, 0, day=2))
    assert texts(fill_field) == []


def test_a_spent_budget_stops_the_text(fill_field: FillField) -> None:
    due(fill_field)
    quiet(fill_field)
    fill_field.lab.set("channel.volume.monthly_cap_units", spent(fill_field))
    run(fill_field, at(8, 0, day=2))
    assert texts(fill_field) == []
    assert all(n.state == "feed_only" for n in notices(fill_field))  # judged and recorded


def test_the_day_cap_keeps_the_text_from_a_person_who_has_had_their_share(
    fill_field: FillField,
) -> None:
    due(fill_field)
    fill_field.lab.set("channel.notices.per_person_per_day", 1)
    fill_field.text("FORMS")  # one line to uma today: her day is spent
    quiet(fill_field)
    run(fill_field, at(8, 0, day=2))
    assert fill_field.bodies(fill_field.lab.sms) == []
    assert len(fill_field.bodies(fill_field.lab.chat)) == 1  # rob, not capped


def test_a_run_reaches_at_most_the_cap_and_the_rest_wait_for_the_next(
    fill_field: FillField, monkeypatch: pytest.MonkeyPatch
) -> None:
    due(fill_field)
    quiet(fill_field)
    monkeypatch.setattr(due_notice, "MAX_RECIPIENTS", 1)
    first = run(fill_field, at(8, 0, day=2))
    assert (first.reached, first.left) == (1, 1) and len(texts(fill_field)) == 1
    second = run(fill_field, at(8, 5, day=2))
    assert second.reached == 1 and len(texts(fill_field)) == 2  # the other one, not the first again
    assert run(fill_field, at(8, 10, day=2)).reached == 0


def test_an_agent_account_or_a_person_with_no_binding_is_never_texted(
    fill_field: FillField,
) -> None:
    fill_field.template("daily-prestart")
    fill_field.distribute(due_time="06:30", audience=["account:ada"])  # ada has no binding
    quiet(fill_field)
    assert run(fill_field, at(8, 0, day=2)).reached == 0
    assert texts(fill_field) == []


def row(cadence: str, due_time: str | None, active_from: str = "2026-03-01") -> DistributionRow:
    return DistributionRow(
        "id", "P1-FDS-0001", "daily-prestart", "latest", [], cadence, due_time, ["message"],
        active_from, None, "h", None, "Active",
    )  # fmt: skip


def zone_time(hour: int, minute: int, day: int = 2) -> datetime:
    return at(hour, minute, day=day).astimezone(ZoneInfo("America/Toronto"))


def test_the_period_and_the_due_moment_follow_the_cadence() -> None:
    now = zone_time(10, 0)
    daily = due_notice.period_key(row("daily", "06:30"), now, "06:00", 12)
    assert daily is not None
    assert daily[0] == zone_time(0, 0).isoformat() and daily[1] == zone_time(6, 30)
    shift = due_notice.period_key(row("each_shift", "06:30"), now, "06:00", 12)
    assert shift is not None and shift == (zone_time(6, 0).isoformat(), zone_time(6, 30))
    once = due_notice.period_key(row("once", "06:30"), now, "06:00", 12)
    assert once is not None and once[0] == "once" and once[1] == zone_time(6, 30, day=1)
    assert due_notice.period_key(row("daily", None), now, "06:00", 12) is None


def test_a_shift_that_starts_after_the_due_time_is_due_when_it_starts() -> None:
    got = due_notice.period_key(row("each_shift", "06:30"), zone_time(15, 0), "06:00", 8)
    assert got is not None and got[1] == zone_time(14, 0)  # shifts 06:00, 14:00, 22:00


def test_with_the_message_switch_off_nothing_is_sent_or_recorded(fill_field: FillField) -> None:
    due(fill_field)
    quiet(fill_field)
    fill_field.lab.set("forms.message.enabled", False)
    assert run(fill_field, at(8, 0, day=2)) == due_notice.DueStats()
    assert texts(fill_field) == [] and notices(fill_field) == []
    assert (
        fill_field.lab.rows("SELECT 1 FROM ch_notice WHERE template_id = 'notice.form_due'") == []
    )
    fill_field.lab.set("forms.message.enabled", True)  # on again: the same run now sends
    assert run(fill_field, at(8, 5, day=2)).reached == 2


def test_the_cap_stops_the_reading_of_the_audience(
    fill_field: FillField, monkeypatch: pytest.MonkeyPatch
) -> None:
    due(fill_field)
    quiet(fill_field)
    monkeypatch.setattr(due_notice, "MAX_RECIPIENTS", 1)
    reads: list[str] = []
    real = my_forms_module.my_forms

    def counted(*args: Any, **kw: Any) -> Any:
        reads.append("read")
        return real(*args, **kw)

    monkeypatch.setattr(due_notice, "my_forms", counted)  # pyright: ignore[reportPrivateImportUsage]
    run(fill_field, at(8, 0, day=2))
    assert len(reads) == 1  # one person read and sent; the second is not read at all
