"""``Y``, the press, ``NO`` and ``Cancel``: one plan, once, as the sender (S6b; Sec-6, Sec-16)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import pytest  # noqa: E402
from sqlalchemy import text  # noqa: E402
from tl_adapters.db import open_uow  # noqa: E402
from tl_core.channels.act import act_as_person  # noqa: E402
from tl_core.channels.grammar import Parsed  # noqa: E402
from tl_core.channels.inbound import Received  # noqa: E402
from tl_core.channels.notify import fanout  # noqa: E402
from tl_core.channels.notify.templates import (  # noqa: E402
    HALT_CANCELLED,
    HALT_NOTHING,
    HALT_REFUSED,
    UNKNOWN_KEY,
    render,
)
from tl_core.channels.stopwork import confirm as confirm_module  # noqa: E402
from tl_testkit.channels.stopwork_world import (  # noqa: E402, I001
    ACTION_CONFIRM,
    ACTION_DECLINE,
    AREA,
    CHAT_A,
    HANDLERS,
    Field,
    chat,
    clock,
    db,
    field,
    sms,
)
from tl_testkit.subjects import fill_subjects  # noqa: E402

__all__ = ["chat", "clock", "db", "field", "sms"]
NOTHING = render(HALT_NOTHING)


class Boom:
    """The real runner, except that the ``fail_on``-th command raises (earlier ones have run)."""

    def __init__(self, fail_on: int) -> None:
        self.inner = HANDLERS["runner"]
        self.fail_on = fail_on
        self.runs = 0

    def model_of(self, name: str) -> Any:
        return self.inner.model_of(name)

    def access_of(self, name: str) -> Any:
        return self.inner.access_of(name)

    def run(self, uow: Any, command: Any) -> Any:
        self.runs += 1
        if self.runs == self.fail_on:
            raise RuntimeError("the command broke after an earlier one wrote")
        return self.inner.run(uow, command)


def planned(field: Field, n: int = 2) -> list[str]:
    ids = [field.permit() for _ in range(n)]
    field.text(f"HALT {AREA}")
    field.clear()
    return ids


def test_one_y_suspends_every_permit_as_the_sender_with_the_channel_source(field: Field) -> None:
    ids = planned(field)
    assert field.text("Y", provider_message_id="y-1") is Received.HANDLED
    assert {field.state(i) for i in ids} == {"Suspended"}
    events = field.suspended()
    assert len(events) == 2
    binding = field.binding("uma")
    for e in events:
        assert (e.actor, e.source, e.correlation_id) == (
            "user:uma",
            f"channel:{binding}",
            "channel:y-1",
        )
        body = json.loads(e.payload) if isinstance(e.payload, str) else e.payload
        assert body["reason"] == "Stop work by text"
    (line,) = field.bodies(field.lab.sms)
    assert line.startswith("Throughline: suspended ") and AREA not in line
    assert field.plan_row(binding).used


def test_one_press_of_suspend_on_the_echo_suspends_them_as_the_sender(field: Field) -> None:
    ids = [field.permit(), field.permit()]
    field.ctext(f"HALT {AREA}")
    ref = field.echo_ref()
    field.clear()
    assert field.press(ACTION_CONFIRM, ref) is Received.HANDLED
    assert {field.state(i) for i in ids} == {"Suspended"}
    assert {e.actor for e in field.suspended()} == {"user:rob"}
    assert {e.source for e in field.suspended()} == {f"channel:{field.binding('rob')}"}


def test_nothing_else_confirms_a_second_y_is_nothing(field: Field) -> None:
    ids = planned(field)
    field.text("Y")
    field.clear()
    field.text("Y")
    assert field.bodies(field.lab.sms) == [NOTHING] and len(field.suspended()) == len(ids)


def test_a_y_after_ten_minutes_of_the_injected_clock_suspends_nothing(field: Field) -> None:
    ids = planned(field)
    field.lab.clock.advance(minutes=10, seconds=1)
    field.text("Y")
    assert field.suspended() == [] and field.state(ids[0]) == "Active"
    assert field.bodies(field.lab.sms) in ([NOTHING], [])  # the row is pruned: no plan, one line


def test_the_handler_itself_reads_the_expiry_when_the_row_is_still_there(field: Field) -> None:
    ids = planned(field)
    field.lab.clock.advance(minutes=10)  # exactly at expiry: not live
    sent = field.call("confirm", "uma", Parsed("confirm"))
    assert sent.sent and field.bodies(field.lab.sms) == [NOTHING]
    assert field.suspended() == [] and field.state(ids[0]) == "Active"


def test_a_y_one_minute_before_expiry_still_confirms(field: Field) -> None:
    ids = planned(field)
    field.lab.clock.advance(minutes=9, seconds=59)
    field.text("Y")
    assert field.state(ids[0]) == "Suspended"


def test_a_y_after_an_opt_out_between_echo_and_y_changes_nothing(field: Field) -> None:
    ids = planned(field)
    field.lab.command("uma", "OptOut")
    assert field.text("Y") is Received.DROPPED  # an opted-out binding runs nothing
    assert field.suspended() == [] and field.state(ids[0]) == "Active"
    assert field.sent() == []  # no reply to a person who opted out


def test_the_handler_itself_sees_an_opt_out_and_keeps_the_plan_unused(field: Field) -> None:
    planned(field)
    field.lab.command("uma", "OptOut")
    sent = field.call("confirm", "uma", Parsed("confirm"))
    assert not sent.sent and field.suspended() == [] and field.sent() == []
    assert not field.plan_row(field.binding("uma")).used


def test_a_redelivered_y_is_a_duplicate_and_acts_once(field: Field) -> None:
    ids = planned(field)
    assert field.text("Y", provider_message_id="y-7") is Received.HANDLED
    assert field.text("Y", provider_message_id="y-7") is Received.DUPLICATE
    assert len(field.suspended()) == len(ids)


def test_a_redelivered_y_with_the_replay_row_absent_acts_once(field: Field) -> None:
    ids = planned(field)
    field.text("Y", provider_message_id="y-8")
    with open_uow(field.lab.db) as uow:
        uow.conn().execute(text("DELETE FROM int_replay"))
    field.clear()
    assert field.text("Y", provider_message_id="y-8") is Received.HANDLED
    assert field.bodies(field.lab.sms) == [NOTHING] and len(field.suspended()) == len(ids)


def test_a_redelivered_y_does_not_confirm_a_later_plan(field: Field) -> None:
    """The message id is the dedupe, not only the plan row: a new plan is not this message's."""
    planned(field)
    field.text("Y", provider_message_id="y-9")
    new = field.permit()  # another active permit, a new plan
    field.text(f"HALT {AREA}")
    with open_uow(field.lab.db) as uow:
        uow.conn().execute(text("DELETE FROM int_replay"))
    field.clear()
    field.text("Y", provider_message_id="y-9")  # the redelivery of the first confirm
    assert field.state(new) == "Active" and field.bodies(field.lab.sms) == [NOTHING]
    assert field.plan("uma") is not None  # the new plan is untouched, still waiting


def test_a_y_from_another_binding_of_the_same_person_changes_nothing(field: Field) -> None:
    ids = planned(field)
    field.lab.bind("uma", field.lab.chat, "u-2001")  # a second binding of uma
    assert field.ctext("Y", sender="u-2001") is Received.HANDLED
    assert field.bodies(field.lab.chat) == [NOTHING]
    assert field.suspended() == [] and field.state(ids[0]) == "Active"
    assert field.plan("uma") is not None  # the first binding's plan is still waiting


def test_a_press_on_another_message_ref_confirms_nothing(field: Field) -> None:
    ids = [field.permit()]
    field.ctext(f"HALT {AREA}")
    field.clear()
    field.press(ACTION_CONFIRM, "some-other-message")
    assert field.suspended() == [] and field.bodies(field.lab.chat) == [NOTHING]
    assert field.state(ids[0]) == "Active" and field.plan("rob") is not None


def test_a_press_from_another_user_id_confirms_nothing(field: Field) -> None:
    ids = [field.permit()]
    field.ctext(f"HALT {AREA}")
    ref = field.echo_ref()
    field.clear()
    field.press(ACTION_CONFIRM, ref, sender=CHAT_A)  # sue, bound, on rob's echo
    assert field.suspended() == [] and field.bodies(field.lab.chat) == [NOTHING]
    assert field.press(ACTION_CONFIRM, ref, sender="u-9999") is Received.UNKNOWN_SENDER
    assert field.state(ids[0]) == "Active" and field.plan("rob") is not None


def test_a_press_confirms_once(field: Field) -> None:
    ids = [field.permit()]
    field.ctext(f"HALT {AREA}")
    ref = field.echo_ref()
    field.press(ACTION_CONFIRM, ref)
    field.clear()
    field.press(ACTION_CONFIRM, ref)
    assert field.bodies(field.lab.chat) == [NOTHING] and len(field.suspended()) == len(ids)


def test_a_session_of_another_kind_is_never_confirmed(field: Field) -> None:
    (permit,) = [field.permit()]
    binding = field.binding("uma")
    plan = json.dumps({"kind": "relay", "permits": [permit], "echo_ref": None})
    with open_uow(field.lab.db) as uow:
        uow.conn().execute(
            text(
                "INSERT INTO ch_session (binding_id, plan_json, nonce, attempts, used, expires_at) "
                "VALUES (:b, :p, 'n1', 0, :no, '2999-01-01T00:00:00Z')"
            ),
            {"b": binding, "p": plan, "no": False},
        )
    field.text("Y")
    assert field.suspended() == [] and field.bodies(field.lab.sms) == [NOTHING]
    assert field.state(permit) == "Active"
    assert not field.plan_row(binding).used  # not even marked


def test_a_focus_only_row_and_no_row_are_nothing(field: Field) -> None:
    field.permit()
    field.text("Y")
    assert field.bodies(field.lab.sms) == [NOTHING] and field.suspended() == []


def test_a_command_that_raises_rolls_the_whole_unit_back_and_leaves_the_plan_unused(
    field: Field,
) -> None:
    ids = planned(field)
    boom = Boom(fail_on=2)  # the first permit is suspended, the second raises
    assert field.text("Y", with_={"runner": boom}) is Received.HANDLED
    assert boom.runs == 2
    assert field.suspended() == [] and {field.state(i) for i in ids} == {"Active"}
    assert field.bodies(field.lab.sms) == [render(HALT_REFUSED)]  # no reason in the line
    assert not field.plan_row(field.binding("uma")).used
    field.clear()
    field.text("Y")  # the plan still stands: a retry works
    assert {field.state(i) for i in ids} == {"Suspended"}


class Refuses(Boom):
    """The real runner, except that the command's own access check refuses."""

    def run(self, uow: Any, command: Any) -> Any:
        from tl_core.integration.errors import CommandAccessError

        self.runs += 1
        raise CommandAccessError("the secret word permits.suspend is missing")


def test_a_refusal_by_the_command_gives_the_one_fixed_line_and_no_reason(field: Field) -> None:
    ids = planned(field)
    refuse = Refuses(fail_on=0)
    field.text("Y", with_={"runner": refuse})
    assert refuse.runs == 1 and field.suspended() == []
    assert {field.state(i) for i in ids} == {"Active"}
    assert field.bodies(field.lab.sms) == [render(HALT_REFUSED)]
    assert "permits" not in field.bodies(field.lab.sms)[0]
    assert not field.plan_row(field.binding("uma")).used


def test_no_and_a_cancel_press_use_the_plan_up_and_say_nothing_was_suspended(field: Field) -> None:
    ids = planned(field)
    field.text("NO")
    assert field.bodies(field.lab.sms) == [render(HALT_CANCELLED)]
    field.clear()
    field.text("Y")
    assert field.bodies(field.lab.sms) == [NOTHING] and field.suspended() == []
    # chat: the Cancel press
    field.ctext(f"HALT {AREA}")
    ref = field.echo_ref()
    field.clear()
    field.press(ACTION_DECLINE, ref)
    assert field.bodies(field.lab.chat) == [render(HALT_CANCELLED)]
    field.clear()
    field.press(ACTION_CONFIRM, ref)
    assert field.bodies(field.lab.chat) == [NOTHING]
    assert field.state(ids[0]) == "Active"


def test_a_no_with_no_plan_is_the_one_nothing_line(field: Field) -> None:
    field.text("NO")
    assert field.bodies(field.lab.sms) == [NOTHING]


def test_a_permit_no_longer_suspendable_is_skipped_and_named(field: Field) -> None:
    first, second = planned(field)
    field.lab.world.call("sue", "SuspendPermit", permit=first, reason="someone else")
    field.text("Y")
    (line,) = field.bodies(field.lab.sms)
    assert field.key(second) in line and field.key(first) in line and "no longer active" in line
    assert field.state(second) == "Suspended"
    assert [e.actor for e in field.suspended()].count("user:uma") == 1


def test_a_permit_the_sender_can_no_longer_read_is_neither_run_nor_named(field: Field) -> None:
    first, second = planned(field)
    world = field.lab.world
    secret = world.hidden_record()
    # the permit becomes hidden: its subject is set to a restricted record through the ledger
    _hide(field, second, secret)
    field.text("Y")
    (line,) = field.bodies(field.lab.sms)
    assert field.key(first) in line and field.key(second) not in line
    assert field.state(first) == "Suspended" and field.state(second) == "Active"


def _hide(field: Field, permit: str, secret: str) -> None:
    from tl_core import confidentiality as cf

    with open_uow(field.lab.db, readonly=True) as uow:
        assert not cf.is_hidden(uow.conn(), permit, cf.viewer_for_actor(uow.conn(), "user:uma"))
    with open_uow(field.lab.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_permits_permit SET for_record_id = :s WHERE id = :p"),
            {"s": secret, "p": permit},
        )
        fill_subjects(uow.conn(), [permit])
    with open_uow(field.lab.db, readonly=True) as uow:
        assert cf.is_hidden(uow.conn(), permit, cf.viewer_for_actor(uow.conn(), "user:uma"))


def test_the_command_runs_at_tier_a_with_that_one_command_allowed(
    field: Field, monkeypatch: pytest.MonkeyPatch
) -> None:
    planned(field, 1)
    seen: list[dict[str, Any]] = []

    def spy(*args: Any, **kwargs: Any) -> Any:
        seen.append(kwargs)
        return act_as_person(*args, **kwargs)

    monkeypatch.setattr("tl_core.channels.stopwork.confirm.act_as_person", spy)
    field.text("Y")
    (call,) = seen
    assert call["tier"] == "A" and [t.__name__ for t in call["allowed"]] == ["SuspendPermit"]
    assert call["message_id"] and "cooloff_ends" not in call


def test_the_replies_are_essential_so_the_day_cap_never_stops_them(field: Field) -> None:
    field.lab.set("channel.notices.per_person_per_day", 1)  # the echo itself uses the one
    ids = [field.permit()]
    field.text(f"HALT {AREA}")
    assert [b for b in field.bodies(field.lab.sms) if "Reply Y" in b]
    field.clear()
    field.text("Y")
    assert field.state(ids[0]) == "Suspended" and field.bodies(field.lab.sms)


def test_the_kill_switch_between_echo_and_y_acts_on_nothing_and_keeps_the_plan(
    field: Field,
) -> None:
    ids = planned(field)
    field.lab.set("channel.kill_switch", True)
    assert field.text("Y") is Received.KILLED
    sent = field.call("confirm", "uma", Parsed("confirm"))
    assert not sent.sent and sent.reason == "kill_switch"
    assert field.suspended() == [] and field.state(ids[0]) == "Active"
    field.lab.set("channel.kill_switch", False)
    field.text("Y")
    assert field.state(ids[0]) == "Suspended"


def test_a_handler_that_raises_answers_the_fixed_line_and_leaves_no_plan(
    field: Field, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("the fan-out broke")

    monkeypatch.setattr(fanout, "safety", boom)
    field.permit()
    assert field.text(f"HALT {AREA}") is Received.REFUSED
    assert field.bodies(field.lab.sms) == [render(UNKNOWN_KEY)]
    assert field.plan_row(field.binding("uma")) is None


def test_a_sms_y_works_on_the_fake_sms_and_a_press_on_the_fake_chat(field: Field) -> None:
    sms_permit = field.permit(area="yard 1")
    chat_permit = field.permit(area="yard 2")
    field.text("HALT yard 1")
    field.ctext("HALT yard 2")
    ref = field.echo_ref()
    field.text("Y")
    field.press(ACTION_CONFIRM, ref)
    assert (field.state(sms_permit), field.state(chat_permit)) == ("Suspended", "Suspended")
    assert {e.actor for e in field.suspended()} == {"user:uma", "user:rob"}


def test_the_confirm_word_ids_and_names_the_module_uses_are_the_modules(field: Field) -> None:
    from tl_core.channels.stopwork import plan as plan_module
    from tl_mod_permits import names

    assert confirm_module.SUSPENDED_EVENT == names.PERMIT_SUSPENDED
    assert (
        plan_module.PERMIT_TYPE == names.PERMIT and plan_module.PERMIT_TABLE == names.PERMIT_TABLE
    )
    assert plan_module.SUSPENDABLE == names.ACTIVE and plan_module.VIEW_WORD == names.VIEW
    assert plan_module.SUSPEND_WORD == names.SUSPEND
    assert plan_module.PERMITS_MODULE == "permits" and confirm_module.COMMAND == "SuspendPermit"
    with open_uow(field.lab.db, readonly=True) as uow:  # the columns the reads name exist
        uow.conn().execute(text(f"SELECT id, area, issued_by FROM {names.PERMIT_TABLE}")).all()


def test_typing_a_key_after_a_halt_never_lengthens_the_plan(field: Field) -> None:
    permit = field.permit()
    field.text(f"HALT {AREA}")
    before = field.plan_row(field.binding("uma")).expires_at
    field.lab.clock.advance(minutes=4)
    field.text(field.key(permit))  # asks the stop question again: no focus, the same expiry
    row = field.plan_row(field.binding("uma"))
    assert row.expires_at == before and row.record_id is None and not row.used
    assert field.bodies(field.lab.sms)[-1].startswith("Throughline: stop work on ")
    field.lab.clock.advance(minutes=7)  # 11 minutes after the HALT
    field.text("Y")
    assert field.state(permit) == "Active" and field.suspended() == []
