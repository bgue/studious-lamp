"""The reply path: the one way a reply is sent (P2-FIELD-S4; README D24)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from tl_testkit.channels.inbound_world import (  # noqa: E402, I001
    PHONE_A,
    Inbox,
    bound_chat,
    bound_sms,
    chat,
    clock,
    db,
    inbox,
    lab,
    sms,
    state_of,
)
from tl_adapters.db import open_uow  # noqa: E402
from tl_core.channels.notify.reply import reply  # noqa: E402
from tl_core.channels.notify.send import binding  # noqa: E402
from tl_core.channels.notify.templates import HELP, OPTOUT_CONFIRM, UNKNOWN_KEY, render  # noqa: E402
from tl_core.channels.types import Address, ChannelAction  # noqa: E402

__all__ = ["chat", "clock", "db", "inbox", "lab", "sms"]

SENDER = Address(kind="phone_e164", value=PHONE_A)


def send(inbox: Inbox, binding_id: str | None, template: str, **more: object) -> object:
    with open_uow(inbox.lab.db) as uow:
        to = None if binding_id is None else binding(uow.conn(), binding_id)
        return reply(
            uow,
            inbox.lab.env(),
            to,
            SENDER,
            template,
            adapter="fake-sms",
            scope="company",
            **more,  # type: ignore[arg-type]
        )


def meter(inbox: Inbox) -> list[tuple[str, str, str, int]]:
    return [
        (r.project, r.month, r.kind, r.units)
        for r in inbox.lab.rows("SELECT project, month, kind, units FROM ch_meter")
    ]


def test_a_reply_to_a_bound_person_is_metered_counted_and_recorded(inbox: Inbox) -> None:
    binding_id = bound_sms(inbox)
    done = send(inbox, binding_id, HELP)
    assert done.sent and done.units == 1 and done.ref is not None  # type: ignore[attr-defined]
    assert meter(inbox) == [("company", "2026-03", "sms", 1)]
    (row,) = inbox.lab.rows("SELECT * FROM ch_notice")
    assert (row.state, row._mapping["class"], row.units) == ("sent", "blocking", 1)
    assert (row.record_id, row.record_key, row.template_id, row.kind) == ("", "", HELP, "sms")
    ours = [e for e in inbox.events("Channel.MessageSent") if HELP in e.payload]
    (event,) = ours
    payload = json.loads(event.payload)
    assert payload["template_id"] == HELP and payload["relay"] is False
    assert "notice_id" not in payload and len(payload["body_mac"]) == 64
    assert render(HELP) not in event.payload and PHONE_A not in event.payload


def test_the_ref_is_the_provider_message_ref(inbox: Inbox) -> None:
    binding_id = bound_sms(inbox)
    done = send(inbox, binding_id, HELP)
    assert done.ref == inbox.lab.sms.outbox[-1].receipt.provider_message_id  # type: ignore[attr-defined]


def test_a_reply_to_a_sender_with_no_binding_is_metered_under_the_company_only(
    inbox: Inbox,
) -> None:
    before = inbox.count("events")
    done = send(inbox, None, UNKNOWN_KEY)
    assert done.sent  # type: ignore[attr-defined]
    assert meter(inbox) == [("company", "2026-03", "sms", 1)]
    assert inbox.count("ch_notice") == 0 and inbox.count("events") == before


def test_a_long_reply_counts_its_segments(inbox: Inbox) -> None:
    binding_id = bound_sms(inbox)
    done = send(inbox, binding_id, HELP, body="x" * 400)
    assert done.units == 3 and meter(inbox)[0][3] == 3  # type: ignore[attr-defined]


def test_the_kill_switch_sends_nothing(inbox: Inbox) -> None:
    binding_id = bound_sms(inbox)
    inbox.lab.set("channel.kill_switch", True)
    done = send(inbox, binding_id, OPTOUT_CONFIRM, essential=True)
    assert (done.sent, done.reason) == (False, "kill_switch")  # type: ignore[attr-defined]
    assert inbox.lines() == [] and meter(inbox) == []


def test_the_budget_stops_a_reply_but_not_an_essential_one(inbox: Inbox) -> None:
    binding_id = bound_sms(inbox)
    inbox.lab.set("channel.volume.monthly_cap_units", 1)
    assert send(inbox, binding_id, HELP).sent  # type: ignore[attr-defined]
    stopped = send(inbox, binding_id, HELP)
    assert (stopped.sent, stopped.reason) == (False, "budget")  # type: ignore[attr-defined]
    assert send(inbox, binding_id, OPTOUT_CONFIRM, essential=True).sent  # type: ignore[attr-defined]
    assert meter(inbox)[0][3] == 2  # counted though over the cap


def test_the_day_cap_holds_a_reply_unless_the_caller_leaves_only_that_cap_out(
    inbox: Inbox,
) -> None:
    binding_id = bound_sms(inbox)
    inbox.lab.set("channel.notices.per_person_per_day", 1)
    assert send(inbox, binding_id, HELP).sent  # type: ignore[attr-defined]
    held = send(inbox, binding_id, HELP)  # the default: every existing caller meets the cap
    assert (held.sent, held.reason) == (False, "day_cap")  # type: ignore[attr-defined]
    explicit = send(inbox, binding_id, HELP, day_cap=True)
    assert (explicit.sent, explicit.reason) == (False, "day_cap")  # type: ignore[attr-defined]
    assert send(inbox, binding_id, HELP, day_cap=False).sent  # type: ignore[attr-defined]


def test_leaving_the_day_cap_out_keeps_the_budget_and_the_kill_switch(inbox: Inbox) -> None:
    binding_id = bound_sms(inbox)
    inbox.lab.set("channel.notices.per_person_per_day", 1)
    inbox.lab.set("channel.volume.monthly_cap_units", 2)
    assert send(inbox, binding_id, HELP).sent  # type: ignore[attr-defined]
    assert send(inbox, binding_id, HELP, day_cap=False).sent  # type: ignore[attr-defined]
    stopped = send(inbox, binding_id, HELP, day_cap=False)  # over the monthly cap
    assert (stopped.sent, stopped.reason) == (False, "budget")  # type: ignore[attr-defined]
    inbox.lab.set("channel.volume.monthly_cap_units", 1000)
    inbox.lab.set("channel.kill_switch", True)
    killed = send(inbox, binding_id, HELP, day_cap=False)
    assert (killed.sent, killed.reason) == (False, "kill_switch")  # type: ignore[attr-defined]


def test_buttons_go_with_the_message(inbox: Inbox) -> None:
    binding_id = bound_chat(inbox)
    with open_uow(inbox.lab.db) as uow:
        to = binding(uow.conn(), binding_id)
        done = reply(
            uow,
            inbox.lab.env(),
            to,
            Address(kind="chat_user_id", value="u-1001"),
            HELP,
            adapter="fake-chat",
            scope="company",
            actions=(
                ChannelAction(id="confirm", label="Suspend"),
                ChannelAction(id="decline", label="Cancel"),
            ),
        )
    assert done.sent
    assert [a.id for a in inbox.lab.chat.outbox[-1].message.actions] == ["confirm", "decline"]


def test_a_reply_that_is_blocked_is_an_opt_out(inbox: Inbox) -> None:
    binding_id = bound_sms(inbox)
    inbox.lab.sms.block(SENDER)
    done = send(inbox, binding_id, HELP)
    assert (done.sent, done.reason) == (False, "blocked")  # type: ignore[attr-defined]
    assert state_of(inbox, binding_id) == ("active", "opted_out")
    assert meter(inbox) == []


def test_a_failed_send_is_not_counted(inbox: Inbox) -> None:
    binding_id = bound_sms(inbox)
    inbox.lab.sms.fail_next("down", count=3)
    done = send(inbox, binding_id, HELP)
    assert (done.sent, done.reason) == (False, "send_failed")  # type: ignore[attr-defined]
    assert meter(inbox) == [] and inbox.count("ch_notice") == 0


def test_an_unknown_adapter_is_not_sent(inbox: Inbox) -> None:
    with open_uow(inbox.lab.db) as uow:
        done = reply(uow, inbox.lab.env(), None, SENDER, HELP, adapter="nope", scope="company")
    assert (done.sent, done.reason) == (False, "no_adapter")
