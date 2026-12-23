"""The review, the keyed confirm and the run of a fill (P2-SITEFORMS-S7; ADR-0037 d5, d8, d9, d14;
design 5.5 to 5.7): ``YES <code>`` and ``Send`` run the one typed command as the person, once."""

from __future__ import annotations

import json
import logging
import re
from datetime import UTC, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.auth.module_grants import GrantModuleRole, grant_module_role
from tl_core.channels.formfill import review, store
from tl_core.channels.formfill.catalog import Built
from tl_core.channels.notify.templates import (
    FORM_CHANGED,
    FORM_EXPIRED,
    FORM_HINT,
    FORM_NOFILL,
    FORM_REFUSED,
    FORM_SENT,
    HELP,
    render,
)
from tl_core.services.commands import Command
from tl_mod_forms import bound
from tl_mod_permits.handlers import common as common_handlers
from tl_mod_permits.handlers import permit as permit_handlers
from tl_testkit.channels.fill_world import (
    FillField,
    chat,
    clock,
    db,
    fill_field,
    sms,
)
from tl_testkit.forms import forms_world

__all__ = ["chat", "clock", "db", "fill_field", "sms"]
NOFILL = render(FORM_NOFILL)
HINT = render(FORM_HINT)
EXPIRED = render(FORM_EXPIRED)
MARKER = "zq-rail-7731"
RAISE = "ptw-hot-work-request"
CODE = re.compile(r"YES ([0-9]{4})")
ANSWERS = ("Bay 3", "weld support", "1", "Ana", "1")  # five questions of the hot work request


def ask(f: FillField, body: str, **kw: Any) -> list[str]:
    """Text ``body`` as uma (SMS); the lines it drew."""
    before = len(f.bodies(f.lab.sms))
    f.text(body, **kw)
    return f.bodies(f.lab.sms)[before:]


def chat_ask(f: FillField, body: str) -> list[str]:
    before = len(f.bodies(f.lab.chat))
    f.ctext(body)
    return f.bodies(f.lab.chat)[before:]


def threads(f: FillField) -> None:
    f.lab.set("threads.enabled", True)
    f.lab.set("threads.enabled_types", ["permits.Permit", "forms.Submission"])


def code_of(line: str) -> str:
    found = CODE.search(line)
    assert found is not None, line
    return found.group(1)


def to_review(f: FillField, area: str = "Bay 3", more: tuple[str, ...] = ANSWERS[1:]) -> str:
    """uma raises a hot work permit by text up to the review line (returned)."""
    f.permit()  # a record in the project she can read: where the request is meant
    assert "Question 1 of 5" in ask(f, f"FILL {RAISE}")[0]
    last: list[str] = []
    for answer in (area, *more):
        last = ask(f, answer)
    return last[-1]


def requested(f: FillField, who: str = "uma") -> list[Any]:
    return [
        e
        for e in f.events("Permit.Requested")
        if e.actor == f"user:{who}" and e.source.startswith("channel:")
    ]


def wrong(code: str) -> str:
    return f"{(int(code) + 1) % 10000:04d}"


def later(f: FillField, minutes: int) -> None:
    f.lab.clock.set(f.lab.clock.now + timedelta(minutes=minutes))


# --- the review ------------------------------------------------------------------------------


def test_a_finished_fill_gets_one_review_with_the_answers_and_a_code(fill_field: FillField) -> None:
    line = to_review(fill_field)
    assert line.startswith("Throughline: 1 Bay 3 2 weld support 3 this_shift 4 Ana 5 yes\n")
    assert line.endswith("to send, BACK to change, NO to drop.")
    plan = fill_field.form_plan("uma")
    assert plan is not None and fill_field.fill_row().fill_id == plan.fill
    assert '"phase":"review"' in fill_field.fill_row().state_json


def test_a_review_over_the_segment_limit_gives_the_count_and_no_answer(
    fill_field: FillField,
) -> None:
    fill_field.lab.set("forms.message.review_segments", 1)
    long = ("a" * 40, "1", "b" * 40, "1")
    line = to_review(fill_field, area=MARKER + " " + "x" * 30, more=long)
    assert line.startswith("Throughline: 5 answers ready. Reply YES ")
    assert MARKER not in line


def test_a_review_is_sent_to_the_binding_that_filled_it_and_to_no_other(
    fill_field: FillField,
) -> None:
    line = to_review(fill_field, area=MARKER)
    assert MARKER in line
    chat_ask(fill_field, "FORMS")  # rob asks for his own list
    assert not [b for b in fill_field.bodies(fill_field.lab.chat) if MARKER in b]
    assert fill_field.form_plan("rob") is None


def test_the_chat_review_carries_three_buttons_on_one_press_id(fill_field: FillField) -> None:
    fill_field.permit()
    chat_ask(fill_field, f"FILL {RAISE}")
    for answer in ANSWERS:
        chat_ask(fill_field, answer)
    actions = fill_field.lab.chat.outbox[-1].message.actions
    assert [a.label for a in actions] == ["Send", "Back", "Drop"]
    assert len({a.id.partition(":")[2] for a in actions}) == 1
    assert actions[0].id.startswith("fsend:") and len(actions[0].id.partition(":")[2]) == 16


def test_the_digest_follows_the_pin_the_command_and_the_answers() -> None:
    class Do(Command):
        what: str = "a"

    def built(what: str) -> Built:
        return Built(Do(actor="u", source="s", scope="company", what=what), None, "c", 1)

    one = review.digest_of({"v": 1}, built("a"))
    assert one == review.digest_of({"v": 1}, built("a")) and len(one) == 64
    assert one != review.digest_of({"v": 2}, built("a"))
    assert one != review.digest_of({"v": 1}, built("b"))
    other = Built(Do(actor="x", source="y", scope="company"), None, "d", 9)
    assert one == review.digest_of({"v": 1}, other)  # the envelope and the labels are not sent
    assert "secret" not in repr(built("secret"))


# --- the confirm runs once, as the person ----------------------------------------------------


def test_yes_with_the_code_raises_the_permit_as_the_person_and_posts_one_system_line(
    fill_field: FillField,
) -> None:
    threads(fill_field)
    code = code_of(to_review(fill_field, area=MARKER))
    (done,) = ask(fill_field, f"YES {code}")
    key = re.search(r"sent as (\S+)\.", done)
    assert key is not None and done == render(FORM_SENT, key=key.group(1), kind="record")
    (event,) = requested(fill_field)
    assert event.source == f"channel:{fill_field.binding('uma')}"
    assert event.correlation_id.startswith("channel:")
    assert fill_field.fill_row() is None and fill_field.form_plan("uma") is None
    posts = fill_field.lab.rows("SELECT body, kind FROM cur_thread_message")
    assert [(p.kind, p.body) for p in posts] == [
        ("system", f"Form {RAISE} v1 sent by user:uma via sms as {key.group(1)}")
    ]


def test_a_second_yes_after_the_first_is_expired_and_a_redelivery_writes_nothing(
    fill_field: FillField,
) -> None:
    code = code_of(to_review(fill_field))
    ask(fill_field, f"YES {code}", provider_message_id="m-1")
    assert len(requested(fill_field)) == 1
    assert ask(fill_field, f"YES {code}", provider_message_id="m-1") == []  # the replay row
    assert len(requested(fill_field)) == 1
    assert ask(fill_field, f"YES {code}") == [EXPIRED] and len(requested(fill_field)) == 1


def test_the_text_and_the_web_path_make_the_same_event_apart_from_the_source(
    fill_field: FillField,
) -> None:
    ask(fill_field, f"YES {code_of(to_review(fill_field))}")
    with open_uow(fill_field.lab.db, readonly=True) as uow:
        viewer = cf.viewer_for_actor(uow.conn(), "user:uma")
        scope, now = "project:P123", fill_field.lab.clock.now
        binding = bound.raise_binding_of(
            uow.conn(), "permits.Permit", "hot_work", scope=scope, now=now, viewer=viewer
        )
        assert binding is not None
        given = zip(("area", "work", "window", "fire_watch", "combustibles"), ANSWERS, strict=True)
        values = {"1": "this_shift"}
        answers = [{"q": q, "value": values.get(v, v), "note": None} for q, v in given]
        answers[-1]["value"] = "yes"
        command = bound.command_of(
            uow.conn(), binding, answers, actor="user:uma", scope=scope, source="web", viewer=viewer
        )
    (event,) = requested(fill_field)
    sent, mine = json.loads(event.payload), command.model_dump(mode="json")
    for k in ("area", "permit_kind", "needed_from", "needed_until"):
        assert sent[k] == mine[k], k
    assert sent["answers"] == mine["answers"] and sent["request_pin"] == mine["request_pin"]
    assert event.source != "web" and event.source.startswith("channel:")


def test_three_wrong_codes_void_the_review_and_the_right_one_then_confirms_nothing(
    fill_field: FillField,
) -> None:
    code = code_of(to_review(fill_field))
    for _ in range(3):
        ask(fill_field, f"YES {wrong(code)}")
    assert fill_field.form_plan("uma") is None
    assert ask(fill_field, f"YES {code}") == [EXPIRED] and requested(fill_field) == []


def test_a_bare_y_and_a_typed_code_without_yes_confirm_nothing(fill_field: FillField) -> None:
    code = code_of(to_review(fill_field))
    assert ask(fill_field, "Y") == [HINT] and ask(fill_field, code) == [HINT]
    assert requested(fill_field) == [] and fill_field.attempts("uma") == 0


def test_back_returns_to_the_last_question_and_the_old_code_confirms_nothing(
    fill_field: FillField,
) -> None:
    code = code_of(to_review(fill_field))
    (question,) = ask(fill_field, "BACK")
    assert "Question 5 of 5" in question and fill_field.form_plan("uma") is None
    assert ask(fill_field, f"YES {code}") == [EXPIRED] and requested(fill_field) == []
    review_line = ask(fill_field, "2")[-1]
    assert "5 no" in review_line
    ask(fill_field, f"YES {code_of(review_line)}")
    assert len(requested(fill_field)) == 1


def test_a_changed_target_answers_that_changed_and_the_new_review_has_a_new_code(
    fill_field: FillField,
) -> None:
    now = fill_field.lab.clock.now
    site = now.astimezone(ZoneInfo("America/Toronto")).replace(hour=5, minute=50)
    fill_field.lab.clock.set(site.astimezone(UTC))
    code = code_of(to_review(fill_field))
    later(fill_field, 15)  # past 06:00 on the site: this_shift is another day than the one shown
    changed, again = ask(fill_field, f"YES {code}")
    assert changed == render(FORM_CHANGED) and "Reply YES " in again
    assert requested(fill_field) == [] and code_of(again) != code
    assert "not right" in ask(fill_field, f"YES {code}")[0]  # the old code is a wrong try now
    ask(fill_field, f"YES {code_of(again)}")
    assert len(requested(fill_field)) == 1


def test_a_refused_command_sends_the_one_fixed_line_and_the_review_stays(
    fill_field: FillField, monkeypatch: pytest.MonkeyPatch
) -> None:
    code = code_of(to_review(fill_field))

    def refused(*a: Any, **k: Any) -> Any:
        raise RuntimeError(f"the reason {MARKER} stays on the server")

    monkeypatch.setattr(review, "act_form_command", refused)
    (line,) = ask(fill_field, f"YES {code}")
    assert line == render(FORM_REFUSED) and MARKER not in line
    assert fill_field.form_plan("uma") is not None and fill_field.fill_row() is not None


def test_a_source_naming_a_command_outside_the_message_set_is_refused_by_the_one_door(
    fill_field: FillField, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tl_mod_permits.commands import ApprovePermit

    permit = fill_field.permit()

    def build(
        self: Any, conn: Any, binding: Any, pin: Any, target: Any, answers: Any, now: Any
    ) -> Any:
        approve = ApprovePermit(
            actor="user:uma", source="form", scope="project:P123", permit=permit
        )
        return Built(approve, None, "c", 1)

    monkeypatch.setattr("tl_mod_forms.message_catalog.MessageCatalog.build", build)
    code = code_of(to_review(fill_field))
    (line,) = ask(fill_field, f"YES {code}")
    assert line == render(FORM_REFUSED)
    assert [e for e in fill_field.events("Permit.Approved") if e.actor == "user:uma"] == []


def test_the_buttons_send_back_and_drop_do_what_they_say(fill_field: FillField) -> None:
    fill_field.permit()

    def to_chat_review() -> tuple[str, str, str, str]:
        chat_ask(fill_field, f"FILL {RAISE}")
        for answer in ANSWERS:
            chat_ask(fill_field, answer)
        send, back, drop = (a.id for a in fill_field.lab.chat.outbox[-1].message.actions)
        return send, back, drop, fill_field.echo_ref()

    send, back, drop, ref = to_chat_review()
    fill_field.press(back, ref=ref)
    assert "Question 5 of 5" in fill_field.bodies(fill_field.lab.chat)[-1]
    assert fill_field.form_plan("rob") is None
    fill_field.press(send, ref=ref)  # the first review's press id confirms nothing now
    assert requested(fill_field, "rob") == []
    chat_ask(fill_field, "1")
    drop = [a.id for a in fill_field.lab.chat.outbox[-1].message.actions][2]
    fill_field.press(drop, ref=fill_field.echo_ref())
    assert fill_field.fill_row("rob") is None and fill_field.form_plan("rob") is None
    send, _, _, ref = to_chat_review()
    fill_field.press(send, ref=ref)
    assert len(requested(fill_field, "rob")) == 1
    assert "sent as" in fill_field.bodies(fill_field.lab.chat)[-1]


# --- stage forms ------------------------------------------------------------------------------


def test_a_sign_on_by_text_runs_signon_as_the_person_and_a_second_is_refused_at_open(
    fill_field: FillField, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = fill_field.key(fill_field.permit())
    for module in (permit_handlers, common_handlers):  # the permit's own clock is the lab's
        monkeypatch.setattr(module, "now", lambda: fill_field.lab.clock.now)
    assert "Question 1 of 1" in ask(fill_field, f"FILL ptw-sign-on {key}")[0]
    ask(fill_field, f"YES {code_of(ask(fill_field, 'on site')[-1])}")
    (signed,) = [e for e in fill_field.events("Permit.SignedOn") if e.actor == "user:uma"]
    assert signed.source == f"channel:{fill_field.binding('uma')}"
    assert ask(fill_field, f"FILL ptw-sign-on {key}") == [NOFILL]  # already signed on this shift
    assert fill_field.fill_row() is None


def test_a_hand_back_is_for_the_holder_only(fill_field: FillField) -> None:
    key = fill_field.key(fill_field.permit())
    assert ask(fill_field, f"FILL ptw-hand-back {key}") == [NOFILL]  # uma is not the holder
    assert fill_field.fill_row() is None


def test_a_permit_suspended_between_the_review_and_yes_answers_that_changed(
    fill_field: FillField,
) -> None:
    permit = fill_field.permit()
    key = fill_field.key(permit)
    ask(fill_field, f"FILL ptw-sign-on {key}")
    code = code_of(ask(fill_field, "on site")[-1])
    fill_field.lab.world.call("sue", "SuspendPermit", permit=permit, reason="wind")
    (line,) = ask(fill_field, f"YES {code}")
    assert line == render(FORM_CHANGED)  # the sign-on form is no longer available
    assert [e for e in fill_field.events("Permit.SignedOn") if e.actor == "user:uma"] == []
    assert fill_field.fill_row() is None and ask(fill_field, f"YES {code}") == [EXPIRED]


def test_hidden_missing_unavailable_and_unknown_forms_answer_the_same_one_line(
    fill_field: FillField,
) -> None:
    hidden = fill_field.key(fill_field.hidden_permit())
    permit = fill_field.key(fill_field.permit())
    bodies = {
        ask(fill_field, f"FILL ptw-sign-on {hidden}")[0],
        ask(fill_field, "FILL ptw-sign-on P123-PTW-9999")[0],
        ask(fill_field, f"FILL ptw-hand-back {permit}")[0],  # not the holder
        ask(fill_field, f"FILL ptw-nothing {permit}")[0],  # no source answers
        ask(fill_field, "FILL ptw-confined-space-request")[0],  # a form listed for the web only
        ask(fill_field, f"FILL ptw-hot-work-request {permit}")[0],  # a request form has no record
    }
    assert bodies == {NOFILL}
    assert fill_field.fill_row() is None
    assert fill_field.events("Submission.Submitted") == []


def test_an_issue_form_answers_the_web_link_and_nothing_runs(fill_field: FillField) -> None:
    key = fill_field.key(fill_field.permit())
    (line,) = ask(fill_field, f"FILL ptw-general-checks {key}")
    assert "web" in line and key in line
    assert fill_field.fill_row() is None


# --- the settings and the hard stop ----------------------------------------------------------


def test_with_the_setting_off_every_form_word_and_answer_gets_the_one_help_line(
    fill_field: FillField,
) -> None:
    code = code_of(to_review(fill_field))
    fill_field.lab.set("forms.message.enabled", False)
    for body in ("FORMS", "FILL 1", "BACK", "NO", "Y", "an answer", f"YES {code}"):
        assert ask(fill_field, body) == [render(HELP)], body
    assert requested(fill_field) == []


def test_the_idle_minutes_setting_decides_for_receive_and_for_the_handlers_alike(
    fill_field: FillField,
) -> None:
    fill_field.lab.set("forms.message.idle_minutes", 60)
    code = code_of(to_review(fill_field))
    later(fill_field, 45)  # the default of 30 would call this idle
    ask(fill_field, f"YES {code}")
    assert len(requested(fill_field)) == 1


def test_a_yes_after_the_idle_wait_is_refused(fill_field: FillField) -> None:
    code = code_of(to_review(fill_field))
    later(fill_field, 31)
    (line,) = ask(fill_field, f"YES {code}")
    assert "no longer open" in line and requested(fill_field) == []
    with open_uow(fill_field.lab.db, readonly=True) as uow:
        assert (
            store.state(uow.conn(), fill_field.binding("uma"), fill_field.lab.clock.now) == "none"
        )


def test_a_review_held_by_the_budget_does_not_move_the_fill(fill_field: FillField) -> None:
    fill_field.permit()
    ask(fill_field, f"FILL {RAISE}")
    for answer in ANSWERS[:-1]:
        ask(fill_field, answer)
    spent = int(fill_field.lab.rows("SELECT COALESCE(SUM(units), 0) AS n FROM ch_meter")[0].n)
    fill_field.lab.set("channel.volume.monthly_cap_units", spent)
    assert ask(fill_field, ANSWERS[-1]) == []  # the review is held: the last answer is not kept
    assert "combustibles" not in fill_field.answered() and fill_field.form_plan("uma") is None
    fill_field.lab.set("channel.volume.monthly_cap_units", spent + 100)
    assert "Reply YES " in ask(fill_field, ANSWERS[-1])[-1]


# --- nothing leaks ----------------------------------------------------------------------------


def test_no_answer_is_in_a_log_a_notice_a_session_or_a_thread(
    fill_field: FillField, caplog: pytest.LogCaptureFixture
) -> None:
    threads(fill_field)
    caplog.set_level(logging.DEBUG)
    ask(fill_field, f"YES {code_of(to_review(fill_field, area=MARKER))}")
    assert MARKER not in caplog.text
    for table in ("ch_notice", "ch_session", "ch_form_fill", "cur_thread_message", "ch_meter"):
        rows = fill_field.lab.rows(f"SELECT * FROM {table}")
        assert not [r for r in rows if MARKER in str(tuple(r))], table
    carrying = [
        e
        for e in fill_field.lab.rows("SELECT event_type, payload FROM events")
        if MARKER in str(e.payload)
    ]
    assert [e.event_type for e in carrying] == ["Permit.Requested"]  # the command she sent, only


# --- the standing at the confirm (Sec-13) ----------------------------------------------------


@pytest.mark.parametrize("how", ["opted_out", "notices_only", "ended", "agent"])
def test_an_opted_out_ended_notices_only_or_agent_binding_runs_nothing_at_the_confirm(
    fill_field: FillField, how: str
) -> None:
    from sqlalchemy import text
    from tl_core.channels.formfill import bind_confirm
    from tl_core.channels.grammar import Parsed
    from tl_mod_forms import message_catalog

    code = code_of(to_review(fill_field))
    binding = fill_field.binding("uma")
    if how == "opted_out":
        fill_field.lab.command("uma", "OptOut")
    else:
        column, value = ("account", "agent:uma") if how == "agent" else ("state", how)
        with open_uow(fill_field.lab.db) as uow:
            uow.conn().execute(
                text(f"UPDATE cur_channel_binding SET {column} = :v WHERE id = :b"),
                {"v": value, "b": binding},
            )
    if how == "agent":  # an agent's account is found by no sender: through receive, as in S5
        ask(fill_field, f"YES {code}")
    else:
        handlers = bind_confirm(message_catalog.catalog())
        sent = fill_field.direct(handlers.form_confirm, "uma", Parsed("yes", code))
        assert not sent.sent
    row = fill_field.plan_row(binding)
    assert requested(fill_field) == [] and (row is None or int(row.attempts) == 0)


def test_the_purge_still_runs_with_the_setting_off_and_reads_the_idle_setting(
    fill_field: FillField,
) -> None:
    from tl_mod_channel.handlers.purge import purge_due

    to_review(fill_field)
    fill_field.lab.set("forms.message.enabled", False)
    fill_field.lab.set("forms.message.idle_minutes", 60)
    later(fill_field, 45)
    with open_uow(fill_field.lab.db) as uow:
        purge_due(uow.conn(), fill_field.lab.clock.now)
    assert fill_field.fill_row() is not None  # 45 minutes is inside the 60 of the setting
    later(fill_field, 20)
    with open_uow(fill_field.lab.db) as uow:
        purge_due(uow.conn(), fill_field.lab.clock.now)
    assert fill_field.fill_row() is None


# --- a general (distributed) form is sent as the person, once -------------------------------


def test_a_distributed_form_is_sent_as_the_person_with_one_system_line_and_no_answer(
    fill_field: FillField,
) -> None:
    threads(fill_field)
    fill_field.template("one-note", fields=[forms_world.field("note", "text", text="Seen?")])
    fill_field.distribute("one-note")
    ask(fill_field, "FILL 1")
    code = code_of(ask(fill_field, MARKER)[-1])
    (done,) = ask(fill_field, f"YES {code}")
    (event,) = fill_field.events("Submission.Submitted")
    assert event.actor == "user:uma"
    assert event.source == f"channel:{fill_field.binding('uma')}"
    key = re.search(r"sent as (\S+)\.", done)
    assert key is not None and done == render(FORM_SENT, key=key.group(1), kind="record")
    posts = fill_field.lab.rows("SELECT body, kind FROM cur_thread_message")
    assert [p.kind for p in posts] == ["system"]
    assert posts[0].body == f"Form one-note v1 sent by user:uma via sms as {key.group(1)}"
    assert MARKER not in " ".join(p.body for p in posts)
    assert fill_field.fill_row() is None and fill_field.form_plan("uma") is None


# --- two projects: the request goes where the person can send it, or to the link ------------

OTHER = "project:P777"


def other_project(f: FillField) -> None:
    """A second project where uma can read a record (so a request may be meant for it)."""
    f.lab.world.record("awp.IWP", "IWP-B1", scope=OTHER)


def grant(f: FillField, who: str, project: str, role: str) -> None:
    """``who`` holds ``role`` of the permits module in ``project`` alone (it replaces the words
    the person's own role gives there)."""
    account = f.lab.rows("SELECT account_id FROM cur_account WHERE username = :u", u=who)[0]
    with open_uow(f.lab.db) as uow:
        grant_module_role(
            uow,
            GrantModuleRole(
                actor="user:ada",
                source="test",
                account_id=account.account_id,
                project=project,
                module="permits",
                role=role,
                reason="test",
            ),
        )


def test_a_writer_in_two_projects_gets_the_link_and_no_fill(fill_field: FillField) -> None:
    fill_field.permit()
    other_project(fill_field)
    (line,) = ask(fill_field, f"FILL {RAISE}")
    assert line.startswith("Throughline: fill that form on the web.") and "/web/forms/my" in line
    assert fill_field.fill_row() is None and requested(fill_field) == []


def test_a_person_who_reads_in_one_project_but_requests_only_in_another_gets_the_other(
    fill_field: FillField,
) -> None:
    fill_field.permit()  # P123: where she reads (first by name) ...
    other_project(fill_field)
    grant(fill_field, "uma", "project:P123", "viewer")  # ... and cannot send
    assert "Question 1 of 5" in ask(fill_field, f"FILL {RAISE}")[0]
    assert OTHER in fill_field.fill_row().template_pin_json
    code = code_of([*(ask(fill_field, a) for a in ANSWERS)][-1][-1])
    ask(fill_field, f"YES {code}")
    assert len(requested(fill_field)) == 1
    scopes = fill_field.lab.rows(
        "SELECT r.scope AS scope FROM events e JOIN cur_core_record r ON r.id = e.stream_id "
        "WHERE e.event_type = 'Permit.Requested' AND e.actor = 'user:uma'"
    )
    assert [r.scope for r in scopes] == [OTHER]


def test_a_person_who_can_send_nowhere_she_reads_gets_nofill_and_no_fill(
    fill_field: FillField,
) -> None:
    fill_field.permit()
    grant(fill_field, "uma", "project:P123", "viewer")
    assert ask(fill_field, f"FILL {RAISE}") == [NOFILL]
    assert fill_field.fill_row() is None and requested(fill_field) == []


def test_a_sign_on_by_a_person_without_the_word_in_that_project_is_nofill(
    fill_field: FillField,
) -> None:
    key = fill_field.key(fill_field.permit())
    grant(fill_field, "uma", "project:P123", "viewer")  # she reads the permit but cannot sign on
    assert ask(fill_field, f"FILL ptw-sign-on {key}") == [NOFILL]
    assert fill_field.fill_row() is None


def test_a_thread_line_that_cannot_be_posted_leaves_a_trace_without_the_answers(
    fill_field: FillField, caplog: pytest.LogCaptureFixture
) -> None:
    """Threads are off here: the send stands (S7 hand-over), and the failure is logged by its
    exception type only (S7b; it was swallowed with no trace)."""
    code = code_of(to_review(fill_field, area=MARKER))
    with caplog.at_level(logging.WARNING, logger="tl_core.channels.formfill.review"):
        ask(fill_field, f"YES {code}")
    assert len(requested(fill_field)) == 1
    assert "a form thread line was not posted: ThreadsDisabledError" in caplog.text
    assert MARKER not in caplog.text
