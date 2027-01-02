"""A text from a bound person lands in the record's thread, as that person (P2-FIELD-S4; d17)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import pytest  # noqa: E402
from sqlalchemy import text  # noqa: E402
from tl_adapters.db import open_uow  # noqa: E402
from tl_core.auth import accounts  # noqa: E402
from tl_core.auth.queries import find_account  # noqa: E402
from tl_core.channels.inbound import Received  # noqa: E402
from tl_core.channels.inbound import lines as line_set  # noqa: E402
from tl_core.channels.notify.templates import HELP, UNKNOWN_KEY, render  # noqa: E402
from tl_core.util import new_ulid  # noqa: E402
from tl_testkit.channels.inbound_world import (  # noqa: E402, I001
    CHAT_A,
    PHONE_A,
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
)

__all__ = ["chat", "clock", "db", "inbox", "lab", "sms"]


def everything(inbox: Inbox) -> str:
    """Every event payload, thread row and feed row as one text, to scan for an address."""
    rows = inbox.lab.rows("SELECT payload FROM events")
    rows += inbox.lab.rows("SELECT body AS payload FROM cur_thread_message")
    rows += inbox.lab.rows("SELECT summary AS payload FROM cur_feed_items")
    return "\n".join(str(r.payload) for r in rows)


def test_a_keyed_text_posts_as_the_person_with_via_and_the_binding(inbox: Inbox) -> None:
    binding = bound_sms(inbox)
    record, key = punch_with_key(inbox)
    assert inbox.sms(f"{key} handrail fixed", provider_message_id="p-1") is Received.POSTED
    (post,) = inbox.posts()
    assert (post.record_id, post.author, post.kind) == (record, "user:rgarcia", "message")
    assert (post.via, post.binding_id, post.body) == ("sms", binding, f"{key} handrail fixed")
    (event,) = inbox.events("Thread.MessagePosted")
    assert (event.actor, event.source, event.correlation_id) == (
        "user:rgarcia",
        f"channel:{binding}",
        "channel:p-1",
    )
    payload = json.loads(event.payload)
    assert payload["via"] == "sms" and payload["binding_id"] == binding
    assert inbox.lines() == []  # a post is answered by the thread, not by a text


def test_an_id_in_a_text_from_outside_is_stored_as_it_came(inbox: Inbox) -> None:
    """P2-READY S3b F4: a message from outside is never refused or lost."""
    bound_sms(inbox)
    _, key = punch_with_key(inbox)
    body = f"{key} see {new_ulid()}"
    assert inbox.sms(body, provider_message_id="p-1") is Received.POSTED
    (post,) = inbox.posts()
    assert post.body == body


def test_no_address_reaches_the_thread_the_events_or_the_feed(inbox: Inbox) -> None:
    bound_sms(inbox)
    bound_chat(inbox)
    _, key = punch_with_key(inbox)
    inbox.sms(f"{key} handrail fixed")
    inbox.chat(f"{key} and the cap")
    inbox.sms("ZZ-1 nothing", sender="+14165550199")
    text_of_all = everything(inbox)
    for needle in ("4165550101", "416 555", PHONE_A, CHAT_A, "u-1001"):
        assert needle not in text_of_all
    assert len(inbox.posts()) == 2


def test_a_chat_post_says_chat(inbox: Inbox) -> None:
    bound_chat(inbox)
    _, key = punch_with_key(inbox)
    assert inbox.chat(f"{key} slab is poured") is Received.POSTED
    assert [p.via for p in inbox.posts()] == ["chat"]
    assert inbox.posts()[0].author == "user:pnair"


def test_a_key_in_the_middle_of_the_text_addresses_the_record(inbox: Inbox) -> None:
    bound_sms(inbox)
    record, key = punch_with_key(inbox)
    assert inbox.sms(f"fixed the guard on {key}, thanks.") is Received.POSTED
    assert inbox.posts()[0].record_id == record


def test_a_reply_to_a_notice_is_addressed_by_the_record_in_focus(inbox: Inbox) -> None:
    bound_sms(inbox)
    inbox.enable_threads()
    record = inbox.lab.punch("user:rgarcia")
    inbox.lab.run()
    assert len(inbox.lab.sms.outbox) == 1  # the notice
    assert inbox.sms("done, painted") is Received.POSTED
    (post,) = inbox.posts()
    assert (post.record_id, post.body, post.via) == (record, "done, painted", "sms")


def test_a_typed_key_becomes_the_focus_of_the_next_bare_reply(inbox: Inbox) -> None:
    bound_sms(inbox)
    record, key = punch_with_key(inbox)
    assert inbox.sms(key) is Received.FOCUSED  # a bare key posts nothing
    assert inbox.posts() == []
    assert inbox.sms("it is done") is Received.POSTED
    assert inbox.posts()[0].record_id == record
    assert inbox.count("ch_session") == 1


def test_a_bare_reply_with_no_focus_and_no_key_gets_the_help_line(inbox: Inbox) -> None:
    bound_sms(inbox)
    punch_with_key(inbox)
    assert inbox.sms("it is done") is Received.HELPED
    assert inbox.lines() == [render(HELP)]
    assert inbox.posts() == []


def test_a_reply_older_than_the_window_gets_one_refusal_line(inbox: Inbox) -> None:
    bound_sms(inbox)
    inbox.enable_threads()
    record = inbox.lab.punch("user:rgarcia")
    inbox.lab.run()
    inbox.lab.sms.outbox.clear()
    inbox.lab.clock.advance(hours=23)
    assert inbox.sms("still there at 23 hours") is Received.POSTED
    inbox.lab.clock.advance(hours=2)  # 25 hours after the notice: past channel.reply_max_hours
    assert inbox.sms("a late reply") is Received.STALE
    assert inbox.lines() == [line_set.text_of(line_set.REPLY_STALE)]
    assert len(inbox.posts()) == 1
    _, key = inbox.lab.rows("SELECT id, key FROM cur_core_record WHERE id = :i", i=record)[0]
    assert inbox.sms(f"{key} a key always addresses") is Received.POSTED
    assert len(inbox.posts()) == 2


@pytest.mark.parametrize("word", ["YES", "yes", "EDIT it", "CLEAR PI-1"])
def test_the_control_words_not_built_are_never_posted(inbox: Inbox, word: str) -> None:
    bound_sms(inbox)
    _, key = punch_with_key(inbox)
    inbox.sms(key)
    assert inbox.sms(word) is Received.HELPED
    assert inbox.posts() == [] and inbox.lines() == [render(HELP)]


def test_grammar_words_are_control_and_leave_one_system_line(inbox: Inbox) -> None:
    binding = bound_sms(inbox)
    record, key = punch_with_key(inbox)
    inbox.sms(key)
    calls = Calls()
    seam = {"halt": calls, "confirm": calls, "decline": calls}
    for word in ("HALT crane zone B", "Y", "NO"):
        assert inbox.sms(word, handlers=seam) is Received.HANDLED
    assert [p.kind for _, p in calls.seen] == ["halt", "confirm", "decline"]
    rows = inbox.posts()
    assert [r.kind for r in rows] == ["system", "system", "system"]
    assert [r.body for r in rows] == [
        line_set.SYSTEM_HALT,
        line_set.SYSTEM_CONFIRM,
        line_set.SYSTEM_DECLINE,
    ]
    assert {r.record_id for r in rows} == {record}
    assert {r.binding_id for r in rows} == {binding} and {r.via for r in rows} == {"sms"}
    assert all("crane" not in r.body for r in rows)  # what was typed is not echoed to the thread
    assert not any(r.body in ("Y", "NO") or r.body.startswith("HALT") for r in rows)
    # a service line: its actor and source are the thread service's, the binding is in the payload
    for event in inbox.events("Thread.MessagePosted")[-3:]:
        assert (event.actor, event.source) == ("svc:threads", "svc:threads")
        assert json.loads(event.payload)["binding_id"] == binding


def test_a_grammar_word_with_no_focus_posts_no_system_line(inbox: Inbox) -> None:
    bound_sms(inbox)
    calls = Calls()
    assert inbox.sms("HALT crane zone B", handlers={"halt": calls}) is Received.HANDLED
    assert inbox.posts() == [] and len(calls.seen) == 1


def test_a_hidden_record_is_not_posted_to_and_not_named_in_the_system_line(inbox: Inbox) -> None:
    bound_sms(inbox)
    inbox.enable_threads()
    hidden = inbox.lab.world.hidden_record()
    hidden_key = inbox.lab.rows("SELECT key FROM cur_core_record WHERE id = :i", i=hidden)[0].key
    assert inbox.sms(f"{hidden_key} hello") is Received.REFUSED
    assert inbox.posts() == [] and inbox.lines() == [render(UNKNOWN_KEY)]


def refusal_view(inbox: Inbox) -> tuple[int, list[str], list[int], int, int]:
    """Everything a sender or a counter could tell apart: lines, lengths, counts, writes."""
    lines = inbox.lines()
    meter = inbox.lab.rows("SELECT SUM(units) AS u FROM ch_meter")[0].u
    return (
        len(lines),
        lines,
        [len(x) for x in lines],
        int(meter or 0),
        len(inbox.posts()),
    )


def test_a_hidden_key_a_missing_key_and_an_unknown_number_answer_alike(inbox: Inbox) -> None:
    bound_sms(inbox)
    inbox.enable_threads()
    hidden = inbox.lab.world.hidden_record()
    hidden_key = inbox.lab.rows("SELECT key FROM cur_core_record WHERE id = :i", i=hidden)[0].key
    views = []
    for sender, typed in (
        (PHONE_A, f"{hidden_key} please"),
        (PHONE_A, "ZZ-999 please"),
        ("+14165550188", f"{hidden_key} please"),
        ("+14165550188", "ZZ-999 please"),
    ):
        inbox.lab.sms.outbox.clear()
        before = inbox.lab.rows("SELECT SUM(units) AS u FROM ch_meter")[0].u or 0
        inbox.sms(typed, sender=sender)
        after = inbox.lab.rows("SELECT SUM(units) AS u FROM ch_meter")[0].u or 0
        views.append(([m.message.body for m in inbox.lab.sms.outbox], int(after - before)))
    assert len({json.dumps(v) for v in views}) == 1
    assert views[0][0] == [render(UNKNOWN_KEY)]
    assert inbox.posts() == []


def test_a_hidden_key_writes_the_same_as_a_missing_key(inbox: Inbox) -> None:
    bound_sms(inbox)
    inbox.enable_threads()
    hidden = inbox.lab.world.hidden_record()
    hidden_key = inbox.lab.rows("SELECT key FROM cur_core_record WHERE id = :i", i=hidden)[0].key
    counts = []
    for typed in (f"{hidden_key} please", "ZZ-999 please"):
        before = {
            t: inbox.count(t) for t in ("events", "ch_notice", "ch_session", "cur_thread_message")
        }
        inbox.sms(typed)
        after = {t: inbox.count(t) for t in before}
        counts.append({t: after[t] - before[t] for t in before})
    assert counts[0] == counts[1]
    assert counts[0]["cur_thread_message"] == 0 and counts[0]["ch_session"] == 0


@pytest.mark.parametrize(
    "reason",
    ["binding_state", "opted_out", "account_disabled", "account_kind", "cooloff", "not_allowed"],
)
def test_every_act_as_person_refusal_answers_the_same_line(
    inbox: Inbox, monkeypatch: pytest.MonkeyPatch, reason: str
) -> None:
    from tl_core.channels.act import ActAsPersonRefused
    from tl_core.channels.inbound import post as post_module

    bound_sms(inbox)
    _, key = punch_with_key(inbox)

    def refuse(*args: object, **kwargs: object) -> None:
        raise ActAsPersonRefused(reason)  # type: ignore[arg-type]

    monkeypatch.setattr(post_module, "act_as_person", refuse)
    assert inbox.sms(f"{key} please") is Received.REFUSED
    assert inbox.lines() == [render(UNKNOWN_KEY)]
    assert reason not in inbox.lines()[0] and inbox.posts() == []


def test_a_disabled_account_is_answered_as_a_missing_key(inbox: Inbox) -> None:
    bound_sms(inbox)
    _, key = punch_with_key(inbox)
    with open_uow(inbox.lab.db) as uow:
        found = find_account(uow.conn(), username="rgarcia")
        assert found is not None
        accounts.disable(uow, account_id=found.account_id, by="svc:test", reason="test")
    assert inbox.sms(f"{key} please") is Received.REFUSED
    assert inbox.lines() == [render(UNKNOWN_KEY)] and inbox.posts() == []


def test_threads_that_are_off_answer_as_a_missing_key(inbox: Inbox) -> None:
    bound_sms(inbox)
    record = inbox.lab.punch(None)
    key = inbox.lab.rows("SELECT key FROM cur_core_record WHERE id = :i", i=record)[0].key
    assert inbox.sms(f"{key} please") is Received.REFUSED
    assert inbox.lines() == [render(UNKNOWN_KEY)] and inbox.posts() == []


def test_a_key_that_two_readable_records_share_is_answered_as_missing(inbox: Inbox) -> None:
    bound_sms(inbox)
    _, key = punch_with_key(inbox)
    other = inbox.lab.punch(None)
    with open_uow(inbox.lab.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_core_record SET key = :k, scope = 'project:P456' WHERE id = :i"),
            {"k": key, "i": other},
        )
    assert inbox.sms(f"{key} please") is Received.REFUSED
    assert inbox.posts() == []


def test_the_post_is_made_as_the_person_not_as_a_service(inbox: Inbox) -> None:
    bound_sms(inbox)
    _, key = punch_with_key(inbox)
    inbox.sms(f"{key} as me")
    (row,) = inbox.lab.rows("SELECT actor FROM events WHERE event_type = 'Thread.MessagePosted'")
    assert row.actor == "user:rgarcia" and not row.actor.startswith("svc:")


def test_control_characters_are_not_posted(inbox: Inbox) -> None:
    bound_sms(inbox)
    _, key = punch_with_key(inbox)
    inbox.sms(f"{key} bell\x07 and nul\x00 here\x7f")
    assert inbox.posts()[0].body == f"{key} bell and nul here"


@pytest.mark.parametrize(
    "bad",
    [
        "\u202e",
        "\u202a",
        "\u2066",
        "\u2069",
        "\u009b",
        "\u0085",
        "\u2028",
        "\u2029",
    ],
)
def test_bidi_c1_separators_and_lone_surrogates_never_reach_the_thread(
    inbox: Inbox, bad: str
) -> None:
    bound_sms(inbox)
    _, key = punch_with_key(inbox)
    assert inbox.sms(f"{key} pay{bad}ment due", provider_message_id="bad-1") is Received.POSTED
    assert inbox.posts()[0].body == f"{key} payment due"
    assert inbox.count("int_replay") == 1


def surrogate_adapter(inbox: Inbox, monkeypatch: pytest.MonkeyPatch, text: str) -> None:
    """The fake refuses a lone surrogate; one let through by an adapter must not break core."""
    real = inbox.lab.sms.parse_inbound

    def parse(request: Any) -> Any:
        found = real(request)
        return None if found is None else found.model_copy(update={"text": text})

    monkeypatch.setattr(inbox.lab.sms, "parse_inbound", parse)


@pytest.mark.parametrize("bad", ["\ud800", "\udfff", "a\udc80b"])
def test_a_lone_surrogate_from_an_adapter_is_cleaned_before_any_database_use(
    inbox: Inbox, monkeypatch: pytest.MonkeyPatch, bad: str
) -> None:
    bound_sms(inbox)
    _, key = punch_with_key(inbox)
    surrogate_adapter(inbox, monkeypatch, f"{key} pay{bad}ment due")
    assert inbox.sms("x", provider_message_id="sur-1") is Received.POSTED
    assert inbox.posts()[0].body.encode("utf-8")  # encodable: no surrogate was stored
    assert inbox.count("int_replay") == 1
    surrogate_adapter(inbox, monkeypatch, f"ZZ-9 {bad}")
    assert inbox.sms("x", provider_message_id="sur-2") is Received.REFUSED
    surrogate_adapter(inbox, monkeypatch, f"\udc80 STOP {bad}")
    assert inbox.sms("x", provider_message_id="sur-3") is Received.OPTED_OUT
    assert inbox.count("int_replay") == 3


def test_a_text_of_nothing_but_bad_characters_is_one_refusal_and_the_replay_row_stays(
    inbox: Inbox,
) -> None:
    bound_sms(inbox)
    _, key = punch_with_key(inbox)
    inbox.sms(key)  # focus
    assert inbox.sms("\u202e\u009b", provider_message_id="bad-2") is Received.HELPED
    assert inbox.lines() == [render(HELP)] and inbox.posts() == []
    assert inbox.sms("\u202e\u009b", provider_message_id="bad-2") is Received.DUPLICATE


def test_bad_text_does_not_raise_before_the_opt_out_or_a_refused_key(inbox: Inbox) -> None:
    bound_sms(inbox)
    assert inbox.sms("ZZ-1 \u202e") is Received.REFUSED
    assert inbox.sms("ST\u200bOP\u202e") is Received.OPTED_OUT  # zero width is folded away


def test_zero_width_text_is_posted_as_typed_and_does_not_raise(inbox: Inbox) -> None:
    bound_sms(inbox)
    _, key = punch_with_key(inbox)
    assert inbox.sms(f"{key} zero\u200bwidth\u200d join") is Received.POSTED
    assert "\u200b" in inbox.posts()[0].body


def test_a_message_of_only_blanks_after_cleaning_posts_nothing(inbox: Inbox) -> None:
    bound_sms(inbox)
    punch_with_key(inbox)
    assert inbox.sms("\x07\x07") is Received.HELPED
    assert inbox.posts() == []


def test_post_message_leaves_via_and_the_binding_out_unless_it_is_given(inbox: Inbox) -> None:
    from tl_core.threads.messages import post_message
    from tl_core.threads.visibility import readable_record

    record, _ = punch_with_key(inbox)
    for via, binding_id in ((None, None), ("chat", "B" * 26)):
        with open_uow(inbox.lab.db) as uow:
            post_message(
                uow,
                record=readable_record(uow, record, actor="user:rgarcia"),
                actor="user:rgarcia",
                source="test",
                body="plain",
                via=via,
                binding_id=binding_id,
            )
        payload = json.loads(inbox.events("Thread.MessagePosted")[-1].payload)
        assert (payload.get("via"), payload.get("binding_id")) == (via, binding_id)
        assert ("via" in payload) == (via is not None)


def test_a_handler_that_sends_then_raises_shows_its_line_then_the_fixed_one(inbox: Inbox) -> None:
    """Documented (``handlers.py``): the send is not taken back, the rest of the handler is."""
    from tl_core.channels.notify.reply import reply

    binding = bound_sms(inbox)
    meter_before = inbox.count("ch_meter")

    def sends_then_raises(uow: Any, ctx: Any, parsed: Any) -> Any:
        reply(
            uow, ctx.env.notice, ctx.binding, ctx.address, HELP, adapter="fake-sms", scope="company"
        )
        raise RuntimeError("secret reason")

    assert inbox.sms("HALT zone", handlers={"halt": sends_then_raises}) is Received.REFUSED
    assert inbox.lines() == [render(HELP), render(UNKNOWN_KEY)]
    (row,) = inbox.lab.rows("SELECT SUM(units) AS u FROM ch_meter")
    assert row.u == 1  # only the fixed line is counted: the first reply's count rolled back
    assert inbox.count("ch_meter") >= meter_before
    assert [e for e in inbox.events("Channel.MessageSent") if HELP in e.payload] == []
    assert state_of_binding(inbox, binding) == "active"


def state_of_binding(inbox: Inbox, binding_id: str) -> str:
    return str(
        inbox.lab.rows("SELECT state FROM cur_channel_binding WHERE id = :i", i=binding_id)[0].state
    )


def test_a_focus_that_became_hidden_answers_as_a_missing_key(inbox: Inbox) -> None:
    binding = bound_sms(inbox)
    inbox.enable_threads("correspondence.Correspondence", "quality.PunchItem")
    hidden = inbox.lab.world.hidden_record()
    with open_uow(inbox.lab.db) as uow:
        uow.conn().execute(
            text(
                "INSERT INTO ch_session (binding_id, record_id, expires_at) "
                "VALUES (:b, :r, '2999-01-01T00:00:00Z')"
            ),
            {"b": binding, "r": hidden},
        )
    seen = []
    for typed in ("done, painted", "ZZ-999 done, painted"):
        inbox.lab.sms.outbox.clear()
        before = inbox.lab.rows("SELECT SUM(units) AS u FROM ch_meter")[0].u or 0
        inbox.sms(typed)
        after = inbox.lab.rows("SELECT SUM(units) AS u FROM ch_meter")[0].u or 0
        seen.append(([m.message.body for m in inbox.lab.sms.outbox], int(after - before)))
    assert seen[0] == seen[1] and seen[0][0] == [render(UNKNOWN_KEY)]
    assert inbox.posts() == []
