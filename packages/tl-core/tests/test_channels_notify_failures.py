"""A send that fails, is slowed down or is refused: what the feed and the binding say (S3)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from tl_core.channels.types import Address  # noqa: E402
from tl_testkit.channels.notify_world import (  # noqa: E402
    Lab,
    chat,
    clock,
    db,
    key_of,
    lab,
    notify,
    sms,
)

__all__ = ["chat", "clock", "db", "lab", "sms"]


def events(lab: Lab, event_type: str) -> int:
    return len(lab.rows("SELECT 1 FROM events WHERE event_type = :t", t=event_type))


def test_a_send_that_fails_after_its_budget_goes_to_the_feed(lab: Lab) -> None:
    lab.bind("rgarcia", lab.sms)
    lab.sms.fail_next("provider_down", 3)
    item = lab.punch("user:rgarcia")
    lab.run()
    assert lab.sms.outbox == [] and [n.state for n in lab.notices()] == ["failed"]
    assert lab.waits == [1.0, 2.0]  # three tries, a back-off between them, on the injected wait
    assert lab.feed() == [
        f"Blocking notice about punch item #{key_of(lab, item)} for user:rgarcia "
        "was not sent: the send failed."
    ]
    assert events(lab, "Channel.MessageSent") == 1  # the proof code only: a failure writes none
    assert (
        lab.rows("SELECT 1 FROM ch_meter WHERE units <> 0 OR usd_micro <> 0") == []
    )  # costs nothing


def test_a_send_that_fails_once_is_retried_and_not_duplicated(lab: Lab) -> None:
    lab.bind("rgarcia", lab.sms)
    lab.sms.fail_next("provider_down")
    lab.punch("user:rgarcia")
    lab.run()
    assert len(lab.sms.outbox) == 1 and [n.state for n in lab.notices()] == ["sent"]
    assert lab.waits == [1.0]


def test_a_rate_limit_waits_on_the_injected_clock_and_then_sends(lab: Lab) -> None:
    lab.bind("rgarcia", lab.sms)
    lab.sms.rate_limit(30)
    started = lab.clock.now
    lab.punch("user:rgarcia")
    lab.run()
    assert lab.waits == [30.0] and (lab.clock.now - started).total_seconds() == 30
    assert len(lab.sms.outbox) == 1 and lab.feed()[0].endswith("sent to user:rgarcia by sms.")
    assert [n.state for n in lab.notices()] == ["sent"]  # not a failure


def test_a_rate_limit_that_outlasts_the_budget_is_a_failure(lab: Lab) -> None:
    lab.bind("rgarcia", lab.sms)
    lab.sms.rate_limit(5, 3)
    lab.punch("user:rgarcia")
    lab.run()
    assert lab.waits == [5.0, 5.0] and lab.sms.outbox == []
    assert "the send failed" in lab.feed()[0]


def test_blocked_is_an_opt_out_and_not_a_retry(lab: Lab) -> None:
    binding = lab.bind("rgarcia", lab.sms)
    lab.sms.block(Address(kind="phone_e164", value="+14165550101"))
    first = lab.punch("user:rgarcia")
    lab.run()
    assert lab.waits == [] and lab.sms.outbox == []  # one try
    row = lab.rows(
        "SELECT consent, opt_out_reason FROM cur_channel_binding WHERE id = :i", i=binding
    )
    assert (row[0].consent, row[0].opt_out_reason) == ("opted_out", "blocked")
    assert f"punch item #{key_of(lab, first)}" in lab.feed()[0]
    assert "the address blocked messages" in lab.feed()[0]
    lab.punch("user:rgarcia")
    lab.run()
    assert "opted out" in lab.feed()[-1] and events(lab, "Binding.OptedOut") == 1


def test_a_failed_safety_send_is_a_route_with_its_reason(lab: Lab) -> None:
    lab.bind("rgarcia", lab.sms)
    lab.sms.fail_next("provider_down", 3)
    item = lab.punch("user:rgarcia")
    route = notify(lab, item, "user:rgarcia", "safety")
    assert (route.route, route.reason) == ("feed_only", "send_failed")
