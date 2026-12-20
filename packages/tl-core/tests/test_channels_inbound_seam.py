"""The handler seam, presses, who a sender is, and the two key ids (P2-FIELD-S4)."""

from __future__ import annotations

import ast
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import pytest  # noqa: E402
from sqlalchemy import text  # noqa: E402
from tl_adapters.db import open_uow  # noqa: E402
from tl_core.channels.inbound import (  # noqa: E402
    ACTION_CONFIRM,
    ACTION_DECLINE,
    ACTION_STOP,
    Received,
)
from tl_core.channels.inbound import sender as sender_module  # noqa: E402
from tl_core.channels.notify.templates import (  # noqa: E402
    HELP,
    OPTOUT_CONFIRM,
    UNKNOWN_KEY,
    render,
)
from tl_core.integration.secrets import issue_secret  # noqa: E402
from tl_mod_channel.handlers import hashing  # noqa: E402
from tl_mod_channel.handlers.common import use_services  # noqa: E402
from tl_testkit.channels.inbound_world import (  # noqa: E402, I001
    CHAT_A,
    PHONE_A,
    PHONE_B,
    SMS_A,
    Calls,
    Inbox,
    bound_chat,
    bound_sms,
    chat,
    clock,
    db,
    inbox,
    lab,
    punch_with_key,
    sms,
    state_of,
)

__all__ = ["chat", "clock", "db", "inbox", "lab", "sms"]

INBOUND = Path(sender_module.__file__).parent


def test_a_recording_handler_gets_the_context_and_the_parse(inbox: Inbox) -> None:
    binding = bound_sms(inbox)
    record, key = punch_with_key(inbox)
    inbox.sms(key)
    calls = Calls()
    inbox.sms("HALT crane zone B", provider_message_id="h-1", handlers={"halt": calls})
    ((ctx, parsed),) = calls.seen
    assert (parsed.kind, parsed.target) == ("halt", "CRANE ZONE B")
    assert ctx.binding.id == binding and ctx.account == "user:rgarcia"
    assert (ctx.message_id, ctx.replay_id) == ("h-1", "fake-sms:h-1")
    assert ctx.focus == record and ctx.interaction is None
    assert (ctx.by.actor, ctx.by.source, ctx.by.correlation_id) == (
        "user:rgarcia",
        f"channel:{binding}",
        "channel:h-1",
    )
    assert ctx.address.value == PHONE_A and ctx.at == inbox.lab.clock.now
    assert ctx.env.runner is not None
    assert "HALT" not in repr(ctx)  # no field holds the message body


def test_a_handler_left_none_answers_the_one_help_line(inbox: Inbox) -> None:
    bound_sms(inbox)
    for word in ("HALT crane zone B", "Y", "NO"):
        assert inbox.sms(word) is Received.HELPED
    assert inbox.lines() == [render(HELP)] * 3


def test_a_handler_that_raises_takes_its_writes_with_it_and_says_the_fixed_line(
    inbox: Inbox,
) -> None:
    bound_sms(inbox)

    def broken(uow: Any, ctx: Any, parsed: Any) -> Any:
        uow.conn().execute(
            text("INSERT INTO ch_session (binding_id, expires_at) VALUES ('x', '2030-01-01')")
        )
        raise RuntimeError("the permit is Active and the reason is secret")

    assert inbox.sms("HALT zone", handlers={"halt": broken}) is Received.REFUSED
    assert inbox.lines() == [render(UNKNOWN_KEY)]
    assert inbox.count("ch_session") == 0


def test_a_button_press_reaches_the_handler_with_the_press(inbox: Inbox) -> None:
    bound_chat(inbox)
    calls = Calls()
    assert inbox.press(ACTION_CONFIRM, "m-7", confirm=calls) is Received.HANDLED
    ((ctx, parsed),) = calls.seen
    assert parsed.kind == "confirm" and ctx.interaction is not None
    assert (ctx.interaction.action_id, ctx.interaction.message_ref) == (ACTION_CONFIRM, "m-7")
    decline = Calls()
    assert inbox.press(ACTION_DECLINE, "m-7", decline=decline) is Received.HANDLED
    assert [p.kind for _, p in decline.seen] == ["decline"]
    assert inbox.press("something-else", "m-7", confirm=calls) is Received.IGNORED
    assert len(calls.seen) == 1


def test_the_stop_press_is_an_opt_out_with_one_confirmation(inbox: Inbox) -> None:
    binding = bound_chat(inbox)
    assert inbox.press(ACTION_STOP) is Received.OPTED_OUT
    assert inbox.lines() == [render(OPTOUT_CONFIRM)]
    assert state_of(inbox, binding) == ("active", "opted_out")
    (event,) = inbox.events("Binding.OptedOut")
    assert json.loads(event.payload)["reason"] == "press"
    assert inbox.press(ACTION_STOP) is Received.DROPPED  # a redelivered press says nothing
    assert len(inbox.lines()) == 1


def test_a_reaction_and_a_leave_never_opt_out_a_direct_binding(inbox: Inbox) -> None:
    from tl_core.channels.types import Address

    binding = bound_chat(inbox)
    address = Address(kind="chat_user_id", value=CHAT_A)
    reaction = inbox.lab.chat.request_for_reaction(address, "m-1", "emoji-1")
    assert inbox.deliver(reaction, "fake-chat") is Received.IGNORED
    leave = inbox.lab.chat.request_for_leave(address, "room-1")
    assert inbox.deliver(leave, "fake-chat") in (Received.IGNORED, Received.ROOM)
    assert state_of(inbox, binding) == ("active", "opted_in") and inbox.lines() == []


def test_a_press_from_an_unbound_user_or_an_opted_out_binding_runs_nothing(inbox: Inbox) -> None:
    bound_chat(inbox)
    calls = Calls()
    assert inbox.press(ACTION_CONFIRM, sender="u-4040", confirm=calls) is Received.UNKNOWN_SENDER
    assert inbox.lines() == []
    inbox.chat("LEAVE")
    inbox.lab.chat.outbox.clear()
    assert inbox.press(ACTION_CONFIRM, confirm=calls) is Received.DROPPED
    assert calls.seen == [] and inbox.lines() == []


def test_a_shared_phone_acts_as_the_active_binding_not_the_notices_only_one(inbox: Inbox) -> None:
    bound_sms(inbox, "rgarcia", SMS_A)
    second = inbox.lab.bind("pnair", inbox.lab.sms, SMS_A)  # the same phone, a second account
    assert state_of(inbox, second)[0] == "notices_only"
    _, key = punch_with_key(inbox)
    assert inbox.sms(f"{key} from the shared phone") is Received.POSTED
    assert inbox.posts()[0].author == "user:rgarcia"


def test_two_active_bindings_on_one_address_are_nobody(inbox: Inbox) -> None:
    first = bound_sms(inbox, "rgarcia", SMS_A)
    second = inbox.lab.bind("pnair", inbox.lab.sms, SMS_A)
    with open_uow(inbox.lab.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_channel_binding SET state = 'active' WHERE id = :i"), {"i": second}
        )
    _, key = punch_with_key(inbox)
    assert inbox.sms(f"{key} who am I") is Received.UNKNOWN_SENDER
    assert inbox.posts() == [] and first != second


def test_a_binding_hashed_under_another_key_id_still_matches(inbox: Inbox) -> None:
    first = bound_sms(inbox, "rgarcia", SMS_A)  # key id 1
    with open_uow(inbox.lab.db) as uow:
        issue_secret(uow.conn(), "action", f"{2:026d}", now=inbox.lab.clock.now)
    with use_services(key_id=2):
        second = inbox.lab.bind("pnair", inbox.lab.sms, "+1 416 555 0102")  # key id 2
    ids = {
        r.id: r.hash_key_id
        for r in inbox.lab.rows("SELECT id, hash_key_id FROM cur_channel_binding")
    }
    assert (ids[first], ids[second]) == (1, 2)
    _, key = punch_with_key(inbox)
    assert inbox.sms(f"{key} from key one", sender=PHONE_A) is Received.POSTED
    assert inbox.sms(f"{key} from key two", sender=PHONE_B) is Received.POSTED
    assert sorted(p.author for p in inbox.posts()) == ["user:pnair", "user:rgarcia"]


def test_a_key_id_with_no_secret_is_skipped_not_fatal(inbox: Inbox) -> None:
    bound_sms(inbox)
    with open_uow(inbox.lab.db) as uow:
        uow.conn().execute(text("UPDATE cur_channel_binding SET hash_key_id = 7 WHERE 1 = 1"))
    assert inbox.sms("HELP") is Received.UNKNOWN_SENDER  # key 7 is gone: nobody matches
    assert inbox.lines() == [render(UNKNOWN_KEY)]


def test_the_address_label_is_the_modules(inbox: Inbox) -> None:
    assert sender_module.LABEL_ADDRESS == hashing.LABEL_ADDRESS


def _imports(path: Path) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            found |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
    return found


@pytest.mark.parametrize(
    "path", sorted(INBOUND.glob("*.py")) + [INBOUND.parent / "notify" / "reply.py"]
)
def test_core_imports_no_module_and_no_entry_point(path: Path) -> None:
    for name in _imports(path):
        assert not name.startswith(("tl_mod_", "tl_api", "tl_web", "tl_mcp", "tl_cli", "tl_tui"))
        assert not name.startswith(("tl_adapters", "tl_testkit")), name
