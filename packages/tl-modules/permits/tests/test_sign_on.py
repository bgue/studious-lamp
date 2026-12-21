"""``SignOnPermit``: a person signs on to an Active permit for a shift (P2-SITEFORMS S3, OQ3)."""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

import pytest
from pydantic import ValidationError
from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.auth.errors import ForbiddenError
from tl_core.services.errors import RecordNotFoundError
from tl_mod_permits import guards, views
from tl_mod_permits.commands import SignOnPermit
from tl_mod_permits.errors import PermitBlockedError, PermitRuleError, PermitStateError
from tl_mod_permits.guards import issue_guards
from tl_mod_permits.handlers import permit as permit_handlers
from tl_mod_permits.handlers.permit import MSG_ALREADY_SIGNED_ON, MSG_SIGN_ON_FORM
from tl_mod_permits.stage_pin import MSG_PIN
from tl_testkit.permits.permit_world import SCOPE, World, roof_provider, stage_pin

SHIFT_ONE = "2026-12-01T06:00:00"


def pin(world: World, stage: str = "sign_on", kind: str = "general") -> dict[str, Any]:
    return stage_pin(world.provider, stage, kind)


def sign_on(world: World, who: str, permit: str, note: str | None = "ready", **more: Any) -> Any:
    answers = [] if note is None else [{"q": "note", "value": note, "note": None}]
    fields = {"form_pin": pin(world), "answers": answers, **more}
    return world.call(who, "SignOnPermit", permit=permit, **fields)


def refused(error: type[BaseException], world: World, who: str, permit: str, **more: Any) -> str:
    with pytest.raises(error) as caught:
        sign_on(world, who, permit, **more)
    return str(caught.value)


def events(world: World, permit: str, kind: str) -> list[dict[str, Any]]:
    rows = world.rows(
        "SELECT payload, actor FROM events WHERE stream_id = :i AND event_type = :t ORDER BY seq",
        i=permit,
        t=kind,
    )
    return [{**json.loads(r["payload"]), "_actor": r["actor"]} for r in rows]


def detail(world: World, permit: str, viewer: cf.Viewer = cf.LOWEST) -> views.PermitDetail | None:
    key = world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=permit)
    with open_uow(world.db, readonly=True) as uow:
        return views.permit_detail(uow.conn(), SCOPE, str(key), now=world.at, viewer=viewer)


def hidden_active(world: World) -> str:
    """An Active permit for a restricted record: only a cleared reader sees it."""
    secret = world.hidden_record()
    permit = world.request(who="dora", for_record_id=secret)
    world.person("eve", ("user", "document_controller"), grant="superuser")
    world.call("eve", "ApprovePermit", permit=permit)
    world.issue(permit, who="eve")
    return permit


# --- the act ---


def test_an_active_permit_takes_a_sign_on_by_anyone_who_reads_it(world: World) -> None:
    permit = world.active()
    made = sign_on(world, "uma", permit)  # not the requester, not the holder, not a controller
    assert made.stream_id == permit
    [event] = events(world, permit, "Permit.SignedOn")
    assert event["person"] == "user:uma" and event["_actor"] == "user:uma"
    assert event["shift"].startswith(SHIFT_ONE)
    assert event["at"].startswith("2026-12-01T07:00")
    assert event["form_pin"] == pin(world)
    assert event["answers"] == [{"q": "note", "value": "ready", "note": None}]
    assert event["feed_policy"] == "none"
    # the requester, the holder and a controller may too: no party check
    for who in ("rob", "sue"):
        sign_on(world, who, permit)
    assert [s.person for s in (detail(world, permit) or _no()).signons] == [
        "user:uma",
        "user:rob",
        "user:sue",
    ]


def _no() -> Any:
    raise AssertionError("no detail")


def test_the_row_and_the_detail_list_who_signed_on_and_never_the_answers(world: World) -> None:
    permit = world.active()
    sign_on(world, "uma", permit, note="secret words")
    stored = json.loads(world.row(permit)["signons_json"])
    assert len(stored) == 1 and set(stored[0]) == {"person", "shift", "at"}
    assert stored[0]["person"] == "user:uma" and stored[0]["shift"].startswith(SHIFT_ONE)
    shown = detail(world, permit)
    assert shown is not None and len(shown.signons) == 1
    assert shown.signons[0].person == "user:uma"
    assert shown.signons[0].shift.isoformat().startswith(SHIFT_ONE)
    assert "secret words" not in json.dumps(world.row(permit), default=str)
    assert "secret words" not in repr(shown)


def test_the_person_is_the_actor_and_never_a_field() -> None:
    with pytest.raises(ValidationError, match="person"):
        SignOnPermit.model_validate(
            {
                "actor": "user:uma",
                "source": "t",
                "scope": SCOPE,
                "permit": "x",
                "person": "user:rob",
            }
        )


def test_a_second_sign_on_in_the_same_shift_is_refused_and_the_next_shift_takes_it(
    world: World,
) -> None:
    permit = world.active()
    sign_on(world, "uma", permit)
    world.at += timedelta(hours=2)  # still the first shift
    assert refused(PermitRuleError, world, "uma", permit) == MSG_ALREADY_SIGNED_ON
    assert MSG_ALREADY_SIGNED_ON == "you have already signed on this shift"
    sign_on(world, "rob", permit)  # another person, the same shift
    assert len(events(world, permit, "Permit.SignedOn")) == 2
    world.at += timedelta(hours=11)  # 19:00: the second shift; revalidate so the permit is live
    world.call("rob", "RevalidatePermit", permit=permit)
    sign_on(world, "uma", permit)
    second = events(world, permit, "Permit.SignedOn")[-1]
    assert second["shift"].startswith("2026-12-01T18:00") and second["_actor"] == "user:uma"
    assert len(json.loads(world.row(permit)["signons_json"])) == 3


@pytest.mark.parametrize(
    "state", ["Requested", "Approved", "Suspended", "Handed back", "Closed", "Lapsed", "Cancelled"]
)
def test_a_permit_that_is_not_active_takes_no_sign_on(world: World, state: str) -> None:
    permit = {
        "Requested": world.request,
        "Approved": world.approved,
        "Cancelled": lambda: _cancelled(world),
    }.get(state, world.active)()
    if state == "Suspended":
        world.call("sue", "SuspendPermit", permit=permit, reason="wind")
    if state in ("Handed back", "Closed"):
        world.call("rob", "HandBackPermit", permit=permit, handback_note="clear")
    if state == "Closed":
        world.call("sue", "ClosePermit", permit=permit)
    if state == "Lapsed":
        world.at += timedelta(days=2)
    assert world.state(permit) == ("Active" if state == "Lapsed" else state)
    before = world.count()
    message = refused(PermitStateError, world, "uma", permit)
    assert message.startswith(f"a permit that is {state} does not take SignOnPermit")
    assert message.endswith("it needs Active")
    assert world.count() == before


def _cancelled(world: World) -> str:
    permit = world.request()
    world.call("sue", "CancelPermit", permit=permit, reason="no")
    return permit


def test_a_person_without_the_word_is_refused_before_anything_else(world: World) -> None:
    permit = world.active()
    with pytest.raises(ForbiddenError):
        sign_on(world, "vera", permit)  # a viewer holds no `permits.signon`
    assert events(world, permit, "Permit.SignedOn") == []


# --- hidden equals missing ---


def test_a_hidden_permit_and_an_absent_id_answer_alike(world: World) -> None:
    permit = hidden_active(world)
    hidden = refused(RecordNotFoundError, world, "uma", permit)
    absent = refused(RecordNotFoundError, world, "uma", "01J000000000000000000000")
    elsewhere = refused(RecordNotFoundError, world, "uma", world.record("awp.IWP", "IWP-9"))
    assert hidden == absent == elsewhere
    assert events(world, permit, "Permit.SignedOn") == []
    # a cleared reader reads it and may sign on
    sign_on(world, "dora", permit)
    assert len(events(world, permit, "Permit.SignedOn")) == 1
    assert detail(world, permit) is None  # the lowest viewer's detail is the 404 as before
    shown = detail(world, permit, cf.Viewer(actor="user:dora", level=1, account="user:dora"))
    assert shown is not None and [s.person for s in shown.signons] == ["user:dora"]


# --- the kind's form ---


def test_a_kind_with_a_sign_on_form_wants_the_pin_and_the_form_wants_its_answers(
    world: World,
) -> None:
    permit = world.active()
    with pytest.raises(PermitRuleError) as caught:
        world.call("uma", "SignOnPermit", permit=permit)
    assert str(caught.value) == MSG_SIGN_ON_FORM
    # the form's one question is text: a number is refused naming the question, never the value
    with pytest.raises(PermitRuleError) as caught:
        sign_on(world, "uma", permit, note=None, answers=[{"q": "note", "value": 12345}])
    assert "note: must be text" in str(caught.value) and "12345" not in str(caught.value)
    assert events(world, permit, "Permit.SignedOn") == []
    sign_on(world, "uma", permit, note=None)  # the one question is optional
    assert events(world, permit, "Permit.SignedOn")[0]["answers"] == []


def test_a_kind_with_no_sign_on_form_takes_an_attendance_sign_on_and_refuses_a_pin(
    world: World,
) -> None:
    world.provider = roof_provider()
    permit = world.active("roof_access")
    assert refused(PermitRuleError, world, "uma", permit) == MSG_PIN  # the pin of another kind
    made = world.call("uma", "SignOnPermit", permit=permit)
    assert made.stream_id == permit
    [event] = events(world, permit, "Permit.SignedOn")
    assert "form_pin" not in event and "answers" not in event and event["person"] == "user:uma"
    with pytest.raises(PermitRuleError) as caught:
        world.call("uma", "SignOnPermit", permit=permit)
    assert str(caught.value) == MSG_ALREADY_SIGNED_ON


def test_a_pin_of_another_form_version_or_hash_is_refused(world: World) -> None:
    permit = world.active()
    good = pin(world)
    other_form = pin(world, "hand_back")
    wrong_version = {**good, "version": good["version"] + 1}
    wrong_hash = {**good, "template_hash": "0" * 64}
    flipped = {
        **good,
        "template_hash": good["template_hash"][:-1]
        + ("0" if good["template_hash"][-1] != "0" else "1"),
    }
    extra_key = {**good, "note": "x"}
    for bad in (
        other_form,
        wrong_version,
        wrong_hash,
        flipped,
        extra_key,
        {},
        {**good, "version": True},
    ):
        assert refused(PermitRuleError, world, "uma", permit, form_pin=bad) == MSG_PIN, bad
    assert events(world, permit, "Permit.SignedOn") == []
    # the issue form of the kind is a form of the kind, but not the sign-on form
    issue = stage_pin(world.provider, "issue", "general")
    assert refused(PermitRuleError, world, "uma", permit, form_pin=issue) == MSG_PIN


def test_answers_without_a_pin_and_a_pin_without_answers_are_a_validation_error(
    world: World,
) -> None:
    permit = world.active()
    base = {"actor": "user:uma", "source": "t", "scope": SCOPE, "permit": permit}
    with pytest.raises(ValidationError):
        SignOnPermit.model_validate({**base, "answers": []})
    with pytest.raises(ValidationError):
        SignOnPermit.model_validate({**base, "form_pin": pin(world)})
    assert SignOnPermit.model_validate({**base, "form_pin": pin(world), "answers": []})


# --- the cap ---


def test_a_201st_sign_on_is_refused(world: World) -> None:
    permit = world.active()
    kept = [
        {"person": f"user:p{i}", "shift": "2026-11-30T06:00:00Z", "at": "2026-11-30T06:00:00Z"}
        for i in range(200)
    ]
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_permits_permit SET signons_json = :j WHERE id = :i"),
            {"j": json.dumps(kept), "i": permit},
        )
    assert refused(PermitRuleError, world, "uma", permit) == permit_handlers.MSG_SIGNONS_FULL
    assert events(world, permit, "Permit.SignedOn") == []
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_permits_permit SET signons_json = :j WHERE id = :i"),
            {"j": json.dumps(kept[:199]), "i": permit},
        )
    sign_on(world, "uma", permit)  # the 200th is taken


# --- counts toward no guard (OQ3) ---


def guards_of(world: World, permit: str) -> list[str]:
    with open_uow(world.db, readonly=True) as uow:
        return issue_guards(uow.conn(), world.row(permit), world.at)


def live_hot_work(world: World) -> str:
    permit = world.approved("hot_work")
    world.gas_test(permit)
    world.issue(permit)
    return permit


def test_a_sign_on_changes_no_guard_and_no_other_command(world: World) -> None:
    """Two permits go through the same steps, one with sign-ons: the same guard output, the same
    validity and states after suspend, resume and revalidate (OQ3: recorded and shown only)."""
    plain, signed = live_hot_work(world), live_hot_work(world)
    sign_on(world, "uma", signed)
    sign_on(world, "rob", signed)
    assert guards_of(world, signed) == guards_of(world, plain) == []
    assert world.row(signed)["valid_until"] == world.row(plain)["valid_until"]
    for permit in (plain, signed):
        world.call("sue", "SuspendPermit", permit=permit, reason="wind")
        world.call("sue", "ResumePermit", permit=permit)
    assert world.state(signed) == world.state(plain) == "Active"
    world.at += timedelta(hours=14)  # both lapse, and need a fresh gas test to revalidate
    for permit in (plain, signed):
        with pytest.raises(PermitBlockedError, match="gas_test_stale"):
            world.call("rob", "RevalidatePermit", permit=permit)
    assert guards_of(world, signed) == guards_of(world, plain) == ["gas_test_stale"]
    for permit in (plain, signed):
        world.gas_test(permit)
        world.call("rob", "RevalidatePermit", permit=permit)
    assert world.row(signed)["valid_until"] == world.row(plain)["valid_until"]
    assert world.row(signed)["revalidation_count"] == world.row(plain)["revalidation_count"] == 1


def test_no_guard_and_no_command_reads_the_sign_ons() -> None:
    """The one reader of ``signons_json`` among the handlers is the sign-on itself (once per
    person and shift, at most 200); guards, rules and the other handlers never name it."""
    import inspect

    from tl_mod_permits import rules as permit_rules

    for module in (guards, permit_rules):
        assert "signons" not in inspect.getsource(module).lower()
    readers = {
        name
        for name, function in inspect.getmembers(permit_handlers, inspect.isfunction)
        if function.__module__ == permit_handlers.__name__
        and (
            "_signons(" in inspect.getsource(function)
            or "signons_json" in inspect.getsource(function)
        )
    }
    assert readers == {"handle_sign_on_permit", "_signons"}
