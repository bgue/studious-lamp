"""Who a notice goes to, by which route, and what the feed says when it goes to none (S3)."""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import pytest  # noqa: E402
from tl_core.channels.notify.sources import SOURCES  # noqa: E402
from tl_testkit.channels.notify_world import (  # noqa: E402
    CHAT_A,
    SMS_A,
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


def test_a_person_bound_on_both_kinds_gets_the_preferred_kind_only(lab: Lab) -> None:
    lab.bind("rgarcia", lab.sms, SMS_A)
    lab.bind("rgarcia", lab.chat, CHAT_A)
    lab.punch("user:rgarcia")
    lab.run()
    assert len(lab.chat.outbox) == 1 and lab.sms.outbox == []  # chat direct first, then SMS
    assert [n.kind for n in lab.notices()] == ["chat_direct"]


def test_two_people_each_get_their_own_kind(lab: Lab) -> None:
    lab.bind("rgarcia", lab.sms, SMS_A)
    lab.bind("pnair", lab.chat, CHAT_A)
    lab.punch("user:rgarcia")
    lab.punch("user:pnair")
    assert lab.run().raised == 2
    assert len(lab.sms.outbox) == 1 and len(lab.chat.outbox) == 1


def test_an_opt_out_sends_nothing_says_so_in_the_feed_and_start_reverses_it(lab: Lab) -> None:
    lab.bind("rgarcia", lab.sms)
    lab.command("rgarcia", "OptOut")
    first = lab.punch("user:rgarcia")
    lab.run()
    assert lab.sms.outbox == [] and lab.notices() == []
    assert lab.feed() == [
        f"Blocking notice about punch item #{key_of(lab, first)} for user:rgarcia "
        "was not sent: opted out."
    ]
    lab.command("rgarcia", "OptIn")
    lab.punch("user:rgarcia")
    lab.run()
    assert len(lab.sms.outbox) == 1


def test_an_unbound_assignee_is_feed_only(lab: Lab) -> None:
    item = lab.punch("user:rgarcia")
    lab.run()
    assert lab.sms.outbox == [] and lab.chat.outbox == [] and lab.notices() == []
    assert lab.feed() == [
        f"Blocking notice about punch item #{key_of(lab, item)} for user:rgarcia "
        "was not sent: no bound address."
    ]


@pytest.mark.parametrize("given", ["Nobody Here", "agent:scout", "rgarci", "R"])
def test_an_assignee_the_resolver_does_not_match_is_feed_only(lab: Lab, given: str) -> None:
    lab.bind("rgarcia", lab.sms)
    lab.punch(given)
    lab.run()
    assert lab.sms.outbox == []
    (line,) = lab.feed()
    assert line.endswith("was not sent: the assignee did not match one account.")


def test_a_punch_item_with_no_assignee_raises_no_notice_and_no_line(lab: Lab) -> None:
    lab.punch(None)
    assert lab.run().raised == 0
    assert lab.feed() == [] and lab.notices() == []


def test_a_recipient_who_cannot_read_the_record_gets_nothing_and_no_feed_card(lab: Lab) -> None:
    lab.bind("rgarcia", lab.sms)
    secret = lab.world.hidden_record()
    lab.world.call(
        "dora", "RaisePunchItem", subject="Hidden", assignee="user:rgarcia", from_record_id=secret
    )
    lab.run()
    assert lab.sms.outbox == [] and lab.feed() == [] and lab.notices() == []


def test_the_class_fyi_is_feed_only(lab: Lab) -> None:
    lab.bind("rgarcia", lab.sms)
    only_feed = {"PunchItem.Raised": replace(SOURCES["PunchItem.Raised"], klass="fyi")}
    lab.punch("user:rgarcia")
    lab.worker(sources=only_feed).run_once()
    assert lab.sms.outbox == []
    assert "web feed is this notice's only channel" in lab.feed()[0]


def test_the_kill_switch_is_read_on_every_batch(lab: Lab) -> None:
    lab.bind("rgarcia", lab.sms)
    worker = lab.worker()
    lab.set("channel.kill_switch", True)
    lab.punch("user:rgarcia")
    worker.run_once()
    assert lab.sms.outbox == [] and "kill switch" in lab.feed()[0]  # the feed still carries it
    lab.set("channel.kill_switch", False)
    lab.punch("user:rgarcia")
    worker.run_once()  # the same worker: the switch is read again, not once at start
    assert len(lab.sms.outbox) == 1
    worker.run_once()
    assert len(lab.sms.outbox) == 1  # the killed notice is not replayed


def test_a_project_kill_switch_stops_that_project(lab: Lab) -> None:
    lab.bind("rgarcia", lab.sms)
    lab.set("channel.kill_switch", True, layer="project:P123")
    lab.punch("user:rgarcia")
    lab.run()
    assert lab.sms.outbox == []


def test_the_integration_kill_switch_stops_it_too(lab: Lab) -> None:
    lab.bind("rgarcia", lab.sms)
    lab.set("integration.kill_switch", True)
    lab.punch("user:rgarcia")
    lab.run()
    assert lab.sms.outbox == []


def test_a_second_run_finds_nothing_new(lab: Lab) -> None:
    lab.bind("rgarcia", lab.sms)
    lab.punch("user:rgarcia")
    assert lab.run().raised == 1
    again = (
        lab.run()
    )  # it reads its own two events (the message and the feed line) and ignores them
    assert (again.read, again.raised) == (2, 0) and len(lab.sms.outbox) == 1
    assert lab.run().read == 0


def test_the_purge_hook_runs_with_the_injected_clock_and_the_kill_switch_does_not_stop_it(
    lab: Lab, clock: Clock
) -> None:
    seen: list[object] = []

    def purge(conn: object, now: object) -> int:
        seen.append(now)
        return 3

    worker = lab.worker(purge=purge)  # type: ignore[arg-type]
    assert worker.run_once().purged == 3 and seen == [clock.now]
    lab.set("channel.kill_switch", True)
    assert worker.run_once().purged == 3 and len(seen) == 2  # retention is not a send (F7)


def test_a_notice_runs_for_the_clock_it_is_given(lab: Lab, clock: Clock) -> None:
    lab.bind("rgarcia", lab.sms)
    item = lab.punch("user:rgarcia")
    clock.set(at(22))  # the worker's own clock is moved after the event; run_once(clock) wins
    lab.worker().run_once(clock=lambda: at(11))
    assert len(lab.sms.outbox) == 1 and item
    assert notify(lab, item, "user:nobody").route == "feed_only"
