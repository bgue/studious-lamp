"""Caps, the record window, quiet hours, the two json settings and the meters (S3)."""

from __future__ import annotations

import logging
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import pytest  # noqa: E402
from tl_core.channels.limits import segments  # noqa: E402
from tl_core.channels.types import OutboundMessage, SendReceipt  # noqa: E402
from tl_testkit.channels.fake_sms import FakeSms  # noqa: E402
from tl_testkit.channels.notify_world import (  # noqa: E402
    Clock,
    Lab,
    at,
    chat,
    clock,
    db,
    key_of,
    lab,
    notify,
    sms,
)

__all__ = ["chat", "clock", "db", "lab", "sms"]


def meter(lab: Lab) -> list[tuple[str, str, int, int]]:
    return [
        (r.month, r.kind, int(r.units), int(r.usd_micro))
        for r in lab.rows("SELECT month, kind, units, usd_micro FROM ch_meter ORDER BY month, kind")
    ]


# --- per person per day, the record window ------------------------------------------------------


def test_the_seventh_notice_of_a_day_goes_to_the_feed(lab: Lab) -> None:
    lab.bind("rgarcia", lab.sms)
    for _ in range(7):
        lab.punch("user:rgarcia")
    lab.run()
    assert len(lab.sms.outbox) == 6
    assert sorted(n.state for n in lab.notices()) == ["feed_only"] + ["sent"] * 6
    assert "the cap of the day is used" in lab.feed()[-1]
    lab.clock.advance(days=1)  # 10:00 the next local day: the count starts again
    lab.punch("user:rgarcia")
    lab.run()
    assert len(lab.sms.outbox) == 7


def test_a_second_blocking_notice_about_one_record_inside_the_window_goes_to_the_feed(
    lab: Lab,
) -> None:
    lab.bind("rgarcia", lab.sms)
    item = lab.punch("user:rgarcia")
    assert notify(lab, item, "user:rgarcia").route == "sms"
    lab.clock.advance(minutes=59)
    second = notify(lab, item, "user:rgarcia")
    assert (second.route, second.reason) == ("feed_only", "record_window")
    lab.clock.advance(minutes=1)  # the window is 60 minutes: it is open again at 60
    assert notify(lab, item, "user:rgarcia").route == "sms"
    assert len(lab.sms.outbox) == 2


def test_caps_are_counted_per_kind(lab: Lab) -> None:
    lab.bind("rgarcia", lab.sms)
    lab.bind("rgarcia", lab.chat)
    lab.set("channel.notices.per_person_per_day", 1)
    first, second = lab.punch("user:rgarcia"), lab.punch("user:rgarcia")
    assert notify(lab, first, "user:rgarcia").route == "chat"
    assert notify(lab, second, "user:rgarcia").route == "feed_only"  # chat's day is used
    assert lab.sms.outbox == []  # a notice does not spill to the other kind


# --- quiet hours ---------------------------------------------------------------------------------


def test_a_blocking_notice_at_22_is_held_and_sent_at_06(lab: Lab) -> None:
    lab.bind("rgarcia", lab.sms)
    lab.clock.set(at(22))
    item = lab.punch("user:rgarcia")
    assert lab.run().raised == 1
    assert lab.sms.outbox == [] and [n.state for n in lab.notices()] == ["held"]
    assert "held for quiet hours" in lab.feed()[0]
    lab.clock.set(at(5, 59, day=4))
    assert lab.run().released == 0 and lab.sms.outbox == []
    lab.clock.set(at(6, 0, day=4))
    assert lab.run().released == 1
    assert len(lab.sms.outbox) == 1 and key_of(lab, item) in lab.sms.outbox[0].message.body
    assert [n.state for n in lab.notices()] == ["sent"]
    assert lab.run().released == 0 and len(lab.sms.outbox) == 1  # sent once
    assert lab.feed()[-1].endswith("sent to user:rgarcia by sms.")


def test_a_held_notice_goes_out_within_the_cap(lab: Lab) -> None:
    lab.bind("rgarcia", lab.sms)
    lab.set("channel.notices.per_person_per_day", 1)
    lab.clock.set(at(22))
    lab.punch("user:rgarcia")
    lab.run()
    lab.clock.set(at(7, day=4))
    first = lab.punch("user:rgarcia")
    lab.run()  # the held one goes first (it is the day's one), then this event is over the cap
    assert len(lab.sms.outbox) == 1 and first
    assert "the cap of the day is used" in lab.feed()[-1]


def test_a_safety_notice_at_02_is_sent(lab: Lab) -> None:
    lab.bind("rgarcia", lab.sms)
    item = lab.punch("user:rgarcia")
    lab.clock.set(at(2, day=4))
    assert notify(lab, item, "user:rgarcia", "safety").route == "sms"
    assert "SAFETY" in lab.sms.outbox[0].message.body


@pytest.mark.parametrize(
    ("raised", "early", "due"),
    [
        # 23:00 EST on 7 March: quiet ends at 06:00 EDT on the 8th, six real hours on.
        (
            datetime(2026, 3, 8, 4, 0, tzinfo=UTC),
            datetime(2026, 3, 8, 9, 59, tzinfo=UTC),
            datetime(2026, 3, 8, 10, 0, tzinfo=UTC),
        ),
        # 23:00 EDT on 31 October: it ends at 06:00 EST on 1 November, eight real hours on.
        (
            datetime(2026, 11, 1, 3, 0, tzinfo=UTC),
            datetime(2026, 11, 1, 10, 59, tzinfo=UTC),
            datetime(2026, 11, 1, 11, 0, tzinfo=UTC),
        ),
    ],
)
def test_quiet_hours_end_at_the_local_06_across_a_dst_change(
    lab: Lab, raised: datetime, early: datetime, due: datetime
) -> None:
    lab.bind("rgarcia", lab.sms)
    lab.clock.set(raised)
    lab.punch("user:rgarcia")
    lab.run()
    lab.clock.set(early)
    lab.run()
    assert lab.sms.outbox == []
    lab.clock.set(due)
    lab.run()
    assert len(lab.sms.outbox) == 1


def test_a_project_can_set_its_own_quiet_hours(lab: Lab) -> None:
    lab.bind("rgarcia", lab.sms)
    lab.set("channel.quiet_hours", {"sms": {"start": "09:00", "end": "11:00"}}, "project:P123")
    lab.punch("user:rgarcia")  # 10:00 local: inside the project's window
    lab.run()
    assert lab.sms.outbox == []
    lab.clock.advance(hours=1)
    lab.run()
    assert len(lab.sms.outbox) == 1


# --- F2: json settings read on every batch -------------------------------------------------------

BAD_QUIET: list[Any] = [
    [],
    "19:00-06:00",
    {"sms": {"start": "25:00", "end": "06:00"}},
    {"sms": {"start": "19:00", "end": "06:00", "zone": "UTC"}},
]
BAD_PRICE: list[Any] = [[], "free", {"fake-sms": -1}, {"fake-sms": "1"}, {"fake-sms": 1000}]


@pytest.mark.parametrize("bad", BAD_QUIET)
def test_a_bad_quiet_hours_setting_holds_a_blocking_notice_at_22(
    lab: Lab, bad: Any, caplog: pytest.LogCaptureFixture
) -> None:
    lab.bind("rgarcia", lab.sms)
    lab.set("channel.quiet_hours", bad)
    lab.clock.set(at(22))
    lab.punch("user:rgarcia")
    lab.punch("user:rgarcia")
    with caplog.at_level(logging.WARNING):
        lab.run()
    assert lab.sms.outbox == [] and [n.state for n in lab.notices()] == ["held", "held"]
    admin = [line for line in lab.feed() if line.startswith("Alert for admins")]
    assert len(admin) == 1 and "channel.quiet_hours" in admin[0]  # one a day, not one a notice
    assert any("channel.quiet_hours" in r.getMessage() for r in caplog.records)
    assert all(str(bad) not in r.getMessage() for r in caplog.records)  # the key, never the value
    lab.clock.set(at(6, day=4))
    lab.run()
    assert len(lab.sms.outbox) == 2  # the batch never stopped, and the fallback is the default


@pytest.mark.parametrize("bad", BAD_PRICE)
def test_a_bad_price_setting_meters_the_send_at_price_zero(lab: Lab, bad: Any) -> None:
    lab.bind("rgarcia", lab.sms)
    lab.set("channel.spend.price_per_unit", bad)
    lab.punch("user:rgarcia")
    lab.run()
    assert len(lab.sms.outbox) == 1
    assert meter(lab) == [("2026-03", "sms", 1, 0)]
    assert any("channel.spend.price_per_unit" in line for line in lab.feed())


def test_a_good_setting_after_a_bad_one_is_read_on_the_next_batch(lab: Lab) -> None:
    lab.bind("rgarcia", lab.sms)
    lab.set("channel.spend.price_per_unit", [])
    lab.punch("user:rgarcia")
    lab.run()
    lab.set("channel.spend.price_per_unit", {"fake-sms": 0.5})
    lab.punch("user:rgarcia")
    lab.run()
    assert meter(lab) == [("2026-03", "sms", 2, 500_000)]


# --- meters ---------------------------------------------------------------------------------------


class Greedy(FakeSms):
    """An adapter whose receipt counts nine units, as an adapter that counts on its own may."""

    def send(self, message: OutboundMessage) -> SendReceipt:
        receipt = super().send(message).model_copy(update={"units": 9})
        self.outbox[-1].receipt = receipt
        return receipt


def test_units_are_counted_by_the_core_and_not_by_the_receipt(lab: Lab) -> None:
    lab.sms = Greedy(clock=lab.clock)
    lab.bind("rgarcia", lab.sms)
    lab.punch("user:rgarcia")
    lab.run()
    body = lab.sms.outbox[0].message.body
    assert meter(lab) == [("2026-03", "sms", segments(body, "sms"), 0)]
    assert lab.notices()[0].units == segments(body, "sms") == 1 != lab.sms.outbox[0].receipt.units
    # a letter of the basic SMS alphabet: the core counts 1, the fake counts it as non-ASCII
    accented = OutboundMessage(to=lab.sms.outbox[0].message.to, body="é" * 100)
    assert segments(accented.body, "sms") == 1
    assert FakeSms(clock=lab.clock).send(accented).units == 2  # why the core's count is the meter's
    assert segments("ъ" * 100, "sms") == 2 and segments("ъ" * 100, "chat_direct") == 1


def test_chat_is_one_unit_per_message(lab: Lab) -> None:
    lab.bind("pnair", lab.chat)
    lab.punch("user:pnair")
    lab.run()
    assert meter(lab) == [("2026-03", "chat_direct", 1, 0)]


def test_a_price_makes_a_cost_in_millionths(lab: Lab) -> None:
    lab.bind("rgarcia", lab.sms)
    lab.set("channel.spend.price_per_unit", {"fake-sms": 0.0075})
    lab.punch("user:rgarcia")
    lab.run()
    assert meter(lab) == [("2026-03", "sms", 1, 7500)]


def test_the_alert_at_80_percent_comes_once_and_the_hard_stop_spares_safety(lab: Lab) -> None:
    lab.bind("rgarcia", lab.sms)
    lab.set("channel.volume.monthly_cap_units", 10)
    lab.set("channel.notices.per_person_per_day", 100)
    for _ in range(12):
        lab.punch("user:rgarcia")
    lab.run()
    assert len(lab.sms.outbox) == 10  # the cap is reached: the eleventh and twelfth stop
    alerts = [line for line in lab.feed() if line.startswith("Alert for admins")]
    assert len(alerts) == 1 and "volume" in alerts[0] and "80 percent" in alerts[0]
    assert sum("monthly spend or volume cap" in line for line in lab.feed()) == 2
    item = lab.punch("user:rgarcia")
    assert notify(lab, item, "user:rgarcia", "safety").route == "sms"  # exempt, and counted
    assert meter(lab) == [("2026-03", "sms", 11, 0)]


def test_the_spend_cap_stops_blocking_notices(lab: Lab) -> None:
    lab.bind("rgarcia", lab.sms)
    lab.set("channel.spend.price_per_unit", {"fake-sms": 25})
    lab.set("channel.spend.monthly_cap_usd", 60)
    for _ in range(3):
        lab.punch("user:rgarcia")
    lab.run()
    assert len(lab.sms.outbox) == 2 and meter(lab) == [("2026-03", "sms", 2, 50_000_000)]
    assert any("alert" in line.lower() or "Alert" in line for line in lab.feed())


def test_the_meter_counts_a_new_month_from_zero(lab: Lab) -> None:
    lab.bind("rgarcia", lab.sms)
    lab.punch("user:rgarcia")
    lab.run()
    lab.clock.set(datetime(2026, 4, 2, 15, 0, tzinfo=UTC))
    lab.punch("user:rgarcia")
    lab.run()
    assert meter(lab) == [("2026-03", "sms", 1, 0), ("2026-04", "sms", 1, 0)]


def test_the_clock_is_never_read_from_the_wall(lab: Lab) -> None:
    import ast

    import tl_core.channels.notify as package
    import tl_core.channels.service as service_module

    files = [Path(service_module.__file__), *Path(package.__file__).parent.glob("*.py")]
    banned = {"now", "utcnow", "today", "time", "monotonic"}
    for path in files:
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                owner = node.func.value
                name = owner.id if isinstance(owner, ast.Name) else ""
                assert not (node.func.attr in banned and name in {"datetime", "date", "time"}), path
    with pytest.raises(TypeError):
        from tl_core.channels.service import NoticeEnv

        NoticeEnv(adapters={})  # type: ignore[call-arg]  # no clock, no notifier


_ = Clock
