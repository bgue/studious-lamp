"""``bound.record(stage=...)`` and ``bound.raise_record``: the later stages of a permit and the
raising of one, through the real form-source registry (P2-SITEFORMS S3, decision D16).

The typed command runs as the actor with its own word first (a person without ``permits.signon``
or ``permits.request`` is refused with the permits module's text, never a forms one); answers that
fail the form's rules are listed by question id with no value echoed; a record type, kind or stage
that does not answer is the one unknown text; nothing is written on a refusal.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from datetime import timedelta
from typing import Any

import pytest
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core import confidentiality as cf
from tl_core.auth.errors import ForbiddenError
from tl_core.schema_provider import use_provider
from tl_core.services.commands import CommandResult
from tl_core.services.errors import RecordNotFoundError
from tl_core.settings.service import set_setting
from tl_mod_forms import bound
from tl_mod_forms.errors import MSG_UNKNOWN, FormAnswersError, FormStateError
from tl_mod_permits.handlers import common as common_handlers
from tl_mod_permits.handlers import permit as permit_handlers
from tl_testkit.permits.permit_world import SCOPE, World, shared_provider

PERMIT = "permits.Permit"


@pytest.fixture
def pw(new_db: Callable[[], DbTarget], monkeypatch: pytest.MonkeyPatch) -> Iterator[World]:
    """A permits ledger with the people and a fixed clock, the shipped pack in force."""
    target = new_db()
    create_schema(target)
    w = World(target)
    w.people()
    with open_uow(target) as uow:  # the site on UTC: a moment written here is the wall clock
        set_setting(
            uow, key="project.time_zone", layer="company", value="UTC",
            actor="user:sue", source="test", reason="test",
        )  # fmt: skip
    monkeypatch.setattr(permit_handlers, "now", lambda: w.at)
    monkeypatch.setattr(common_handlers, "now", lambda: w.at)
    with use_provider(shared_provider()):
        yield w


def send(pw: World, who: str, record_id: str, answers: list[dict[str, Any]], **more: Any) -> Any:
    """``bound.record`` as ``who`` in one unit of work (the caller's block, rolled back on a
    refusal)."""
    with open_uow(pw.db) as uow:
        viewer = cf.viewer_for_actor(uow.conn(), f"user:{who}")
        return bound.record(
            uow,
            record_id=record_id,
            answers=answers,
            actor=f"user:{who}",
            scope=SCOPE,
            source="test",
            now=pw.at,
            viewer=viewer,
            **more,
        )


def raise_as(pw: World, who: str, kind: str, answers: list[dict[str, Any]], **more: Any) -> Any:
    with open_uow(pw.db) as uow:
        viewer = cf.viewer_for_actor(uow.conn(), f"user:{who}")
        args: dict[str, Any] = {
            "record_type": PERMIT,
            "kind": kind,
            "answers": answers,
            "actor": f"user:{who}",
            "scope": SCOPE,
            "source": "test",
            "now": pw.at,
            "viewer": viewer,
            **more,
        }
        return bound.raise_record(uow, **args)


def events(pw: World, permit: str, kind: str) -> list[dict[str, Any]]:
    rows = pw.rows(
        "SELECT payload FROM events WHERE stream_id = :i AND event_type = :t ORDER BY seq",
        i=permit,
        t=kind,
    )
    return [json.loads(r["payload"]) for r in rows]


def hidden_active(pw: World) -> str:
    secret = pw.hidden_record()
    permit = pw.request(who="dora", for_record_id=secret)
    pw.person("eve", ("user", "document_controller"), grant="superuser")
    pw.call("eve", "ApprovePermit", permit=permit)
    pw.issue(permit, who="eve")
    return permit


NOTE = [{"q": "note", "value": "all clear", "note": None}]


def refusal(error: type[BaseException], call: Callable[[], Any]) -> str:
    with pytest.raises(error) as caught:
        call()
    return str(caught.value)


# --- record(stage=) ---


def test_a_sign_on_through_the_registry_runs_the_typed_command_as_the_actor(pw: World) -> None:
    permit = pw.active()
    result = send(pw, "uma", permit, NOTE, stage="sign_on")
    assert isinstance(result, CommandResult) and result.stream_id == permit
    [event] = events(pw, permit, "Permit.SignedOn")
    assert event["person"] == "user:uma" and event["answers"] == NOTE
    assert event["form_pin"]["form_code"] == "ptw-sign-on"
    assert json.loads(pw.row(permit)["signons_json"])[0]["person"] == "user:uma"
    # the second one is the form's own unavailable reason, not a typed refusal
    message = refusal(FormStateError, lambda: send(pw, "uma", permit, NOTE, stage="sign_on"))
    assert message == f"{bound.MSG_NOT_AVAILABLE} (already_signed_on)"


def test_a_hand_back_through_the_registry_maps_the_note_and_keeps_the_pin(pw: World) -> None:
    permit = pw.active()
    send(pw, "rob", permit, NOTE, stage="hand_back")
    assert pw.state(permit) == "Handed back" and pw.row(permit)["handback_note"] == "all clear"
    [event] = events(pw, permit, "Permit.HandedBack")
    assert event["form_pin"]["form_code"] == "ptw-hand-back" and event["answers"] == []


def test_a_person_without_the_word_gets_the_modules_refusal_first(pw: World) -> None:
    requested, active = pw.request(), pw.active()
    typed = refusal(ForbiddenError, lambda: pw.call("vera", "SignOnPermit", permit=active))
    # vera reads permits but holds no `permits.signon`: the typed command's own text, even for a
    # permit that takes no sign-on yet and for answers that would not pass
    for permit in (active, requested):
        message = refusal(ForbiddenError, lambda p=permit: send(pw, "vera", p, [], stage="sign_on"))
        assert message == typed
    bad = [{"q": "note", "value": 5, "note": None}]
    assert refusal(ForbiddenError, lambda: send(pw, "vera", active, bad, stage="sign_on")) == typed
    assert events(pw, active, "Permit.SignedOn") == []


def test_answers_that_fail_the_form_are_listed_by_question_without_the_value(pw: World) -> None:
    permit = pw.active()
    before = pw.count()
    with pytest.raises(FormAnswersError) as caught:
        send(pw, "uma", permit, [{"q": "note", "value": 987654321, "note": None}], stage="sign_on")
    problems = caught.value.problems
    assert problems == ("note: must be text",) and "987654321" not in str(caught.value)
    with pytest.raises(FormAnswersError) as caught:  # a hand-back needs its note
        send(pw, "rob", permit, [], stage="hand_back")
    assert caught.value.problems == ("note: answer required",)
    with pytest.raises(FormAnswersError) as caught:  # an id that names no question
        send(
            pw, "uma", permit, [{"q": "secret-id-77", "value": "x", "note": None}], stage="sign_on"
        )
    assert caught.value.problems == ("an answer: no such question",)
    assert "secret-id-77" not in str(caught.value)
    assert pw.count() == before and pw.state(permit) == "Active"


def test_a_permit_that_takes_no_form_now_is_the_forms_unavailable_text(pw: World) -> None:
    requested = pw.request()
    message = refusal(FormStateError, lambda: send(pw, "uma", requested, NOTE, stage="sign_on"))
    assert message == f"{bound.MSG_NOT_AVAILABLE} (not_active)"
    assert events(pw, requested, "Permit.SignedOn") == []


def test_hidden_absent_wrong_scope_wrong_type_and_wrong_stage_are_one_unknown_text(
    pw: World,
) -> None:
    hidden, permit = hidden_active(pw), pw.active()
    iwp = pw.record("awp.IWP", "IWP-3")
    before = pw.count()
    texts = {
        refusal(RecordNotFoundError, lambda i=i, s=s: send(pw, "uma", i, NOTE, stage=s))
        for i, s in (
            (hidden, "sign_on"),
            ("01J000000000000000000000", "sign_on"),
            (iwp, "sign_on"),
            (permit, "issue"),
            (permit, "request"),
            (permit, "nonsense"),
            (permit, "hand_back"),  # a stranger sees nothing of the hand-back
        )
    }
    assert texts == {MSG_UNKNOWN}
    with open_uow(pw.db) as uow:  # the right permit, the wrong project
        viewer = cf.viewer_for_actor(uow.conn(), "user:uma")
        with pytest.raises(RecordNotFoundError, match=MSG_UNKNOWN):
            bound.record(
                uow,
                record_id=permit,
                answers=NOTE,
                actor="user:uma",
                scope="project:P999",
                source="test",
                now=pw.at,
                viewer=viewer,
                stage="sign_on",
            )
    assert pw.count() == before


# --- raise_record ---


def request_answers(pw: World, window: str = "this_shift") -> list[dict[str, Any]]:
    return [
        {"q": "for_record", "value": pw.record("awp.IWP", f"IWP-{window}"), "note": None},
        {"q": "area", "value": "A7", "note": None},
        {"q": "work", "value": "Grind the weld at rack 12", "note": None},
        {"q": "window", "value": window, "note": None},
        {"q": "fire_watch", "value": "Ana", "note": None},
        {"q": "combustibles", "value": "yes", "note": "yard"},
    ]


def test_a_permit_raised_through_its_form_is_a_typed_request_of_the_actor(pw: World) -> None:
    pw.at += timedelta(hours=13)  # 20:00: the next shift starts the next day
    answers = request_answers(pw, "next_shift")
    result = raise_as(pw, "uma", "hot_work", answers)
    permit = result.stream_id
    row = pw.row(permit)
    assert pw.state(permit) == "Requested" and result.key.endswith("-PTW-0001")
    assert row["requested_by"] == "user:uma" and row["holder"] == "user:uma"  # decision D1
    assert (row["area"], row["location_text"]) == ("A7", "A7")
    assert (row["needed_from"], row["needed_until"]) == ("2026-12-02", "2026-12-02")
    assert row["permit_kind"] == "hot_work" and row["for_record_id"] == answers[0]["value"]
    assert pw.scalar("SELECT description FROM cur_core_record WHERE id = :i", i=permit) == (
        "Grind the weld at rack 12"
    )
    [event] = events(pw, permit, "Permit.Requested")
    assert event["answers"] == answers[4:] and event["request_pin"]["form_code"] == (
        "ptw-hot-work-request"
    )


def test_raising_needs_the_request_word_and_the_forms_rules_and_writes_nothing_otherwise(
    pw: World,
) -> None:
    good = request_answers(pw)
    typed = refusal(
        ForbiddenError,
        lambda: pw.call(
            "vera",
            "RequestPermit",
            permit_kind="general",
            area="A",
            location_text="B",
            work_description="C",
            holder="D",
            needed_from="2026-12-01",
            needed_until="2026-12-01",
        ),
    )
    before = pw.count()
    assert refusal(ForbiddenError, lambda: raise_as(pw, "vera", "hot_work", good)) == typed
    assert refusal(ForbiddenError, lambda: raise_as(pw, "vera", "hot_work", [])) == typed
    with pytest.raises(FormAnswersError) as caught:
        raise_as(pw, "uma", "hot_work", [a for a in good if a["q"] != "fire_watch"])
    assert caught.value.problems == ("fire_watch: answer required",)
    with pytest.raises(FormAnswersError) as caught:
        raise_as(
            pw, "uma", "hot_work", [*good[:3], {"q": "window", "value": "tomorrow"}, *good[4:]]
        )
    assert caught.value.problems == ("window: must be one of the choices",)
    assert "tomorrow" not in str(caught.value)
    assert pw.count() == before


def test_a_kind_or_record_type_that_does_not_answer_is_the_one_unknown_text(pw: World) -> None:
    good = request_answers(pw)
    before = pw.count()
    texts = {
        refusal(RecordNotFoundError, lambda: raise_as(pw, "uma", "roof_access", good)),
        refusal(RecordNotFoundError, lambda: raise_as(pw, "uma", "no_such_kind", good)),
        refusal(
            RecordNotFoundError,
            lambda: raise_as(pw, "uma", "hot_work", good, record_type="forms.Template"),
        ),
        refusal(
            RecordNotFoundError,
            lambda: raise_as(pw, "uma", "hot_work", good, record_type="nonsense"),
        ),
        refusal(
            RecordNotFoundError, lambda: raise_as(pw, "uma", "hot_work", good, scope="company")
        ),
    }
    assert texts == {MSG_UNKNOWN}
    assert pw.count() == before
