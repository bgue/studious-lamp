"""The safety fan-out: every notified party on their own route, the feed, the admin alert (S3)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import pytest  # noqa: E402
from tl_adapters.db import open_uow  # noqa: E402
from tl_core.channels.notify.fanout import FanoutResult, safety, suspend_holders  # noqa: E402
from tl_mod_permits.handlers import common as common_handlers  # noqa: E402
from tl_mod_permits.handlers import permit as permit_handlers  # noqa: E402
from tl_testkit.channels.notify_world import (  # noqa: E402
    CHAT_A,
    SMS_A,
    SMS_B,
    Lab,
    at,
    chat,
    clock,
    db,
    sms,
)
from tl_testkit.permits.permit_world import World  # noqa: E402

__all__ = ["chat", "clock", "db", "sms"]
SMS_C = "+1 416 555 0103"


@pytest.fixture
def plab(db: Any, clock: Any, sms: Any, chat: Any, monkeypatch: pytest.MonkeyPatch) -> Lab:
    """A ledger with permits: ``pam`` issued it (the authority); ``pam``, ``sue`` and ``dora``
    hold ``permits.suspend``; ``uma`` is the sender. Bound: pam by SMS, sue by chat, dora by SMS."""
    world = World(db)
    world.people()
    monkeypatch.setattr(permit_handlers, "now", lambda: world.at)
    monkeypatch.setattr(common_handlers, "now", lambda: world.at)
    made = Lab(db, world, clock, sms, chat)
    made.bind("pam", made.sms, SMS_A)
    made.bind("sue", made.chat, CHAT_A)
    made.bind("dora", made.sms, SMS_B)
    return made


def fan(lab: Lab, permits: list[str], actor: str = "user:uma") -> FanoutResult:
    with open_uow(lab.db) as uow:
        return safety(uow, lab.env(), permits, actor)


def routes(result: FanoutResult) -> dict[str, tuple[str, str | None]]:
    return {r.recipient: (r.route, r.reason) for r in result.routes}


def test_the_parties_are_the_issuer_and_the_holders_of_the_suspend_word(plab: Lab) -> None:
    with open_uow(plab.db, readonly=True) as uow:
        assert suspend_holders(uow.conn(), "project:P123") == ["user:dora", "user:pam", "user:sue"]


def test_every_party_is_told_on_their_own_route_and_the_feed_has_one_entry(plab: Lab) -> None:
    permit = plab.world.active()
    result = fan(plab, [permit])
    assert routes(result) == {
        "user:pam": ("sms", None),
        "user:sue": ("chat", None),
        "user:dora": ("sms", None),
    }
    assert [r.role for r in result.routes] == [
        "permit authority",
        "area supervisor",
        "area supervisor",
    ]
    assert len(plab.sms.outbox) == 2 and len(plab.chat.outbox) == 1
    assert all("SAFETY" in e.message.body for e in plab.sms.outbox + plab.chat.outbox)
    (entry,) = plab.feed()
    assert entry.startswith("Safety notice about permit ") and "user:sue by chat" in entry
    assert result.alerts == ()


def test_the_sender_is_not_told(plab: Lab) -> None:
    result = fan(plab, [plab.world.active()], actor="user:sue")
    assert "user:sue" not in routes(result) and plab.chat.outbox == []


def test_an_opted_out_party_gets_nothing_safety_included_and_the_admin_is_alerted(
    plab: Lab,
) -> None:
    plab.command("pam", "OptOut")  # the permit authority: stop wins
    result = fan(plab, [plab.world.active()])
    assert routes(result)["user:pam"] == ("feed_only", "opted_out")
    assert len(plab.sms.outbox) == 1  # dora only
    (entry, alert) = plab.feed()
    assert "user:pam by the feed only (opted out)" in entry
    assert alert.startswith("Alert for admins: ") and "permit authority" in alert
    assert "opted out" in alert and "call them" in alert and result.alerts == (alert[18:],)


def test_the_alert_names_the_supervisors_when_every_one_is_feed_only(plab: Lab) -> None:
    for who in ("sue", "dora"):
        plab.command(who, "OptOut")
    result = fan(plab, [plab.world.active()])
    assert [r.route for r in result.routes] == ["sms", "feed_only", "feed_only"]
    (alert,) = result.alerts
    assert "every area supervisor was reached by the feed only (opted_out)" in alert


def test_one_supervisor_reached_is_no_alert(plab: Lab) -> None:
    plab.command("sue", "OptOut")
    assert fan(plab, [plab.world.active()]).alerts == ()


def test_an_unbound_party_is_feed_only_with_its_reason(plab: Lab) -> None:
    plab.world.person("hana", ("user",), grant="superuser")  # a new supervisor with no binding
    result = fan(plab, [plab.world.active()])
    assert routes(result)["user:hana"] == ("feed_only", "no_binding")


def test_nobody_to_tell_is_an_alert(plab: Lab) -> None:
    permit = plab.world.active()
    for who in ("sue", "dora", "pam"):
        plab.command(who, "OptOut")
    result = fan(plab, [permit], actor="user:uma")
    assert plab.sms.outbox == [] and plab.chat.outbox == [] and len(result.alerts) == 2


def test_the_feed_entry_is_in_the_unit_of_work_of_the_act(plab: Lab) -> None:
    permit = plab.world.active()
    with pytest.raises(RuntimeError), open_uow(plab.db) as uow:
        safety(uow, plab.env(), [permit], "user:uma")
        raise RuntimeError("the act failed after the notice")
    assert plab.feed() == [] and plab.notices() == []  # the rows went with the act


def test_the_entry_is_made_even_when_every_route_fails(plab: Lab) -> None:
    permit = plab.world.active()
    plab.sms.fail_next("down", 6)
    plab.chat.fail_next("down", 3)
    result = fan(plab, [permit])
    assert {r.reason for r in result.routes} == {"send_failed"}
    assert plab.feed()[0].startswith("Safety notice about permit ") and len(result.alerts) == 2


def test_safety_has_no_quiet_hours_and_is_exempt_from_the_stops_but_counted(plab: Lab) -> None:
    plab.set("channel.volume.monthly_cap_units", 0)
    plab.clock.set(at(2, day=4))
    result = fan(plab, [plab.world.active()])
    assert [r.route for r in result.routes] == ["sms", "sms", "chat"]
    assert plab.rows("SELECT SUM(units) AS u FROM ch_meter")[0].u == 3


def test_the_safety_cap_of_the_day_sends_the_rest_to_the_feed_and_alerts(plab: Lab) -> None:
    plab.set("channel.notices.safety_per_person_per_day", 1)
    first, second = plab.world.active(), plab.world.active()
    assert fan(plab, [first]).alerts == ()
    result = fan(plab, [second])
    assert routes(result)["user:pam"] == ("feed_only", "safety_cap")
    assert any(
        line.startswith("Alert for admins: user:pam has used the safety") for line in plab.feed()
    )


def test_a_party_who_cannot_read_the_record_is_not_told(plab: Lab) -> None:
    secret = plab.world.hidden_record()  # a restricted item: only the document controller reads it
    result = fan(plab, [secret])
    assert routes(result) == {
        "user:dora": ("sms", None),
        "user:sue": ("none", "hidden"),
        "user:pam": ("none", "hidden"),
    }
    assert plab.chat.outbox == [] and len(plab.sms.outbox) == 1


def test_admin_alerts_and_entries_hold_no_address_body_or_name_beyond_actor_text(plab: Lab) -> None:
    plab.command("pam", "OptOut")
    plab.sms.fail_next("down", 3)  # dora's send fails too
    result = fan(plab, [plab.world.active()])
    lines = plab.feed() + list(result.alerts)
    bodies = [e.message.body for e in plab.sms.outbox + plab.chat.outbox]
    assert len(lines) >= 3
    for line in lines:
        for private in (
            "416",
            "555",
            "u-1001",
            "Pam",
            "Sue",
            "Dora",
            "Throughline SAFETY",
            *bodies,
        ):
            assert private not in line


def test_a_fanout_line_or_alert_whose_record_tag_did_not_resolve_has_no_key(
    plab: Lab, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tl_core.channels.notify import feed

    permit = plab.world.active()
    key = str(plab.rows("SELECT key FROM cur_core_record WHERE id = :i", i=permit)[0].key)
    plab.command("pam", "OptOut")  # an admin alert is raised too
    with monkeypatch.context() as patched:
        patched.setattr(feed, "parse_post", lambda *a, **k: [])
        result = fan(plab, [permit])
    lines = plab.feed()
    assert result.alerts and len(lines) >= 2
    assert all(key not in line and " #" not in line for line in lines)
    assert feed.WITHHELD in lines and feed.ALERT + feed.WITHHELD in lines
