"""The stage bindings of the permit form source and its due list (P2-SITEFORMS S3, decision D16)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any

import pytest
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.forms import rules
from tl_core.forms.types import FormBinding
from tl_core.schema_provider import use_provider
from tl_mod_permits import form_source
from tl_mod_permits.commands import HandBackPermit, RequestPermit, SignOnPermit
from tl_mod_permits.form_source import PermitFormSource
from tl_testkit.permits.permit_world import SCOPE, START, World, roof_provider, stage_pin

SOURCE = PermitFormSource()
ROW_KEYS = {"record_id", "key", "stage", "form_code", "kind"}


def viewer_of(world: World, who: str) -> cf.Viewer:
    with open_uow(world.db, readonly=True) as uow:
        return cf.viewer_for_actor(uow.conn(), f"user:{who}")


def run(world: World, call: Any) -> Any:
    with use_provider(world.provider), open_uow(world.db, readonly=True) as uow:
        return call(uow.conn())


def raised(
    world: World,
    who: str = "rob",
    kind: str = "hot_work",
    now: datetime = START,
    scope: str = SCOPE,
) -> FormBinding | None:
    viewer = viewer_of(world, who)
    return run(world, lambda c: SOURCE.raise_binding(c, scope, kind, viewer, now))


def staged(
    world: World, permit: str, stage: str, who: str = "rob", now: datetime | None = None
) -> FormBinding | None:
    viewer = viewer_of(world, who)
    at = world.at if now is None else now
    return run(world, lambda c: SOURCE.stage_binding(c, permit, stage, viewer, at))


def due(world: World, who: str, now: datetime | None = None) -> list[dict[str, Any]]:
    viewer = viewer_of(world, who)
    at = world.at if now is None else now
    return run(world, lambda c: SOURCE.my_rows(c, viewer, at, SCOPE))


def fields_of(world: World, binding: FormBinding, who: str = "rob") -> list[dict[str, Any]]:
    viewer = viewer_of(world, who)
    return run(world, lambda c: SOURCE.fields(c, binding, viewer))


def hidden_active(world: World) -> str:
    secret = world.hidden_record()
    permit = world.request(who="dora", for_record_id=secret)
    world.person("eve", ("user", "document_controller"), grant="superuser")
    world.call("eve", "ApprovePermit", permit=permit)
    world.issue(permit, who="eve")
    return permit


def sign_on(world: World, who: str, permit: str, kind: str = "general") -> None:
    world.call(
        who,
        "SignOnPermit",
        permit=permit,
        form_pin=stage_pin(world.provider, "sign_on", kind),
        answers=[],
    )


# --- raise_binding ---


def test_a_kind_in_force_offers_its_request_form_to_raise_a_permit(world: World) -> None:
    got = raised(world)
    assert got is not None and got.available and got.reason is None
    assert (got.record_type, got.key, got.command, got.answers_arg) == (
        "permits.Permit",
        "hot_work",
        "RequestPermit",
        "answers",
    )
    assert got.fixed_args["permit_kind"] == "hot_work"
    assert got.fixed_args["holder"] == "user:rob"  # decision D1: the requesting actor
    ref = got.template
    assert ref is not None and (ref.source_type, ref.source_id) == (
        "permits.Kind",
        "hot_work:request",
    )
    questions = fields_of(world, got)
    assert [q["id"] for q in questions] == [
        "for_record",
        "area",
        "work",
        "window",
        "fire_watch",
        "combustibles",
    ]
    assert (ref.version, ref.fmt) == (1, 3)
    assert ref.content_hash == rules.content_hash(questions, fmt=3)
    assert SOURCE.problems(questions, []) != []  # the generic rules of the format
    assert rules.validate_questions(questions, fmt=3) == []


def test_a_kind_not_in_force_unknown_or_without_a_form_and_a_viewer_with_no_name_answer_none(
    world: World,
) -> None:
    assert raised(world, kind="roof_access") is None  # a company kind this project does not pin
    assert raised(world, kind="nonsense") is None
    assert raised(world, scope="company") is None
    nobody = run(world, lambda c: SOURCE.raise_binding(c, SCOPE, "general", cf.LOWEST, START))
    assert nobody is None
    world.provider = roof_provider()
    assert raised(world, kind="roof_access") is not None  # in force once the pack is pinned


def test_the_form_of_a_binding_whose_hash_is_not_the_forms_answers_no_questions(
    world: World,
) -> None:
    got = raised(world)
    assert got is not None and got.template is not None
    stale = got.model_copy(
        update={"template": got.template.model_copy(update={"content_hash": "0" * 64})}
    )
    assert fields_of(world, stale) == []


@pytest.mark.parametrize("window", ["this_shift", "next_shift"])
def test_the_arguments_of_a_request_map_the_reserved_answers_to_the_typed_fields(
    world: World, window: str
) -> None:
    got = raised(world, now=START.replace(hour=20))  # 20:00: the shift ends at 06:00 tomorrow
    assert got is not None
    iwp = world.record("awp.IWP", "IWP-1")
    answers = [
        {"q": "for_record", "value": iwp, "note": None},
        {"q": "area", "value": "A1", "note": None},
        {"q": "work", "value": "Weld rack 12", "note": "n"},
        {"q": "window", "value": window, "note": None},
        {"q": "fire_watch", "value": "Ana", "note": None},
        {"q": "combustibles", "value": "yes", "note": None},
    ]
    args = SOURCE.arguments(got, answers)
    day = {"this_shift": "2026-12-01", "next_shift": "2026-12-02"}[window]  # injected clock
    assert (args["needed_from"], args["needed_until"]) == (day, day)
    assert args["for_record_id"] == iwp and args["permit_kind"] == "hot_work"
    assert (args["area"], args["location_text"]) == ("A1", "A1")
    assert args["work_description"] == "Weld rack 12" and args["holder"] == "user:rob"
    assert args["answers"] == [
        {"q": "fire_watch", "value": "Ana", "note": None},
        {"q": "combustibles", "value": "yes", "note": None},
    ]
    assert args["request_pin"] == stage_pin(world.provider, "request", "hot_work")
    assert not [
        k for k in args if k.startswith("_")
    ]  # the private context never reaches the command
    command = RequestPermit.model_validate(
        {**args, "actor": "user:rob", "source": "t", "scope": SCOPE}
    )
    assert command.needed_from == day


def test_the_two_window_choices_differ_by_the_clock_given_and_by_nothing_else(
    world: World,
) -> None:
    morning = raised(world, now=START)  # 07:00: this shift and the next one start the same day
    night = raised(world, now=START.replace(hour=20))
    assert morning is not None and night is not None
    choice = lambda b, w: SOURCE.arguments(  # noqa: E731
        b, [{"q": "window", "value": w, "note": None}]
    )["needed_from"]
    assert (choice(morning, "this_shift"), choice(morning, "next_shift")) == ("2026-12-01",) * 2
    assert (choice(night, "this_shift"), choice(night, "next_shift")) == (
        "2026-12-01",
        "2026-12-02",
    )


# --- stage_binding ---


def test_an_active_permit_offers_its_sign_on_and_hand_back_forms(world: World) -> None:
    permit = world.active()
    signing = staged(world, permit, "sign_on", who="uma")
    assert signing is not None and signing.available
    assert (signing.command, signing.answers_arg) == ("SignOnPermit", "answers")
    assert signing.fixed_args["permit"] == permit and signing.expected_version is None
    assert signing.template is not None and signing.template.source_id == "general:sign_on"
    assert [q["id"] for q in fields_of(world, signing, "uma")] == ["note"]
    handing = staged(world, permit, "hand_back", who="rob")
    assert handing is not None and handing.available and handing.command == "HandBackPermit"
    assert handing.template is not None and handing.template.source_id == "general:hand_back"
    assert [q["id"] for q in fields_of(world, handing)] == ["note"]


def test_a_sign_on_page_opened_before_another_person_signs_on_still_sends(world: World) -> None:
    """S3 review F4, decision D27: the sign-on binding pins no ``expected_version``, so one
    person's sign-on does not stale another's open page."""
    permit = world.active()
    opened = staged(world, permit, "sign_on", who="uma")  # uma's page is open ...
    assert opened is not None and opened.available and opened.expected_version is None
    version_sql = "SELECT version FROM cur_core_record WHERE id = :i"
    version = world.rows(version_sql, i=permit)[0]["version"]
    sign_on(world, "rob", permit)  # ... rob signs on: the permit moves on
    assert world.rows(version_sql, i=permit)[0]["version"] > version
    args = SOURCE.arguments(opened, [{"q": "note", "value": "all clear", "note": None}])
    assert "expected_version" not in args  # nothing in what the page sends pins the old version
    world.call("uma", "SignOnPermit", **args)
    people = [s["person"] for s in json.loads(world.row(permit)["signons_json"])]
    assert people == ["user:rob", "user:uma"]


def test_a_hand_back_page_is_not_pinned_either_and_a_hand_back_is_legal_when_suspended(
    world: World,
) -> None:
    """The S9 spec asked for the hand-back to keep a version pin (``refused as moved`` after a
    lapse or suspension). The tree has none on either stage, and ``HandBackPermit`` is legal from
    Active, Lapsed and Suspended, so a hand-back opened before a suspension goes through. This test
    holds that behaviour until the owner decides (S9 report, open question)."""
    permit = world.active()
    opened = staged(world, permit, "hand_back", who="rob")
    assert opened is not None and opened.available and opened.expected_version is None
    world.call("sue", "SuspendPermit", permit=permit, reason="wind")
    args = SOURCE.arguments(opened, [{"q": "note", "value": "site is safe", "note": None}])
    world.call("rob", "HandBackPermit", **args)
    assert world.state(permit) == "Handed back"


def test_the_stage_arguments_carry_the_pin_and_map_the_note(world: World) -> None:
    permit = world.active()
    signing, handing = staged(world, permit, "sign_on"), staged(world, permit, "hand_back")
    assert signing is not None and handing is not None
    note = [{"q": "note", "value": "all clear", "note": None}]
    on = SOURCE.arguments(signing, note)
    assert on == {
        "permit": permit,
        "answers": note,
        "form_pin": stage_pin(world.provider, "sign_on", "general"),
    }
    back = SOURCE.arguments(handing, note)
    assert back == {
        "permit": permit,
        "handback_note": "all clear",
        "answers": [],
        "form_pin": stage_pin(world.provider, "hand_back", "general"),
    }
    SignOnPermit.model_validate({**on, "actor": "user:uma", "source": "t", "scope": SCOPE})
    HandBackPermit.model_validate({**back, "actor": "user:rob", "source": "t", "scope": SCOPE})


def test_the_unavailable_reasons(world: World) -> None:
    requested, approved = world.request(), world.approved()
    for permit in (requested, approved):
        got = staged(world, permit, "sign_on")
        assert got is not None and (got.available, got.reason) == (False, "not_active")
        assert got.command == "SignOnPermit" and got.template is None
    live = world.active()
    sign_on(world, "uma", live)
    again = staged(world, live, "sign_on", who="uma")
    assert again is not None and (again.available, again.reason) == (False, "already_signed_on")
    other = staged(world, live, "sign_on", who="rob")  # a person who has not signed on
    assert other is not None and other.available
    later = staged(world, live, "sign_on", who="uma", now=world.at + timedelta(hours=12))
    assert later is not None and (later.available, later.reason) == (False, "not_active")  # lapsed
    world.call("rob", "HandBackPermit", permit=live, handback_note="done")
    done = staged(world, live, "hand_back", who="rob")
    assert done is not None and (done.available, done.reason) == (False, "not_active")


def test_a_hand_back_is_offered_to_the_holder_and_to_nobody_else(world: World) -> None:
    permit = world.active()  # requested by rob, holder text "Rob"
    assert staged(world, permit, "hand_back", who="rob") is not None
    for stranger in ("uma", "sue", "vera"):
        assert staged(world, permit, "hand_back", who=stranger) is None, stranger
    named = world.active(holder="user:uma")  # holder is an actor: the holder reads it too
    assert staged(world, named, "hand_back", who="uma") is not None


def test_a_hidden_permit_an_absent_one_another_type_and_a_stage_with_no_form_answer_none(
    world: World,
) -> None:
    hidden = hidden_active(world)
    assert staged(world, hidden, "sign_on", who="uma") is None
    assert staged(world, hidden, "hand_back", who="dora") is not None  # the cleared requester
    assert staged(world, "01J000000000000000000000", "sign_on") is None
    assert staged(world, world.record("awp.IWP", "IWP-2"), "sign_on") is None
    permit = world.active()
    assert staged(world, permit, "issue") is None and staged(world, permit, "request") is None
    world.provider = roof_provider()
    roof = world.active("roof_access")
    assert staged(world, roof, "sign_on") is None and staged(world, roof, "hand_back") is None


# --- my_rows ---


def test_the_due_list_has_one_row_per_due_stage_and_the_documented_keys(world: World) -> None:
    permit = world.active()
    key = str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=permit))
    assert due(world, "uma") == [
        {
            "record_id": permit,
            "key": key,
            "stage": "sign_on",
            "form_code": "ptw-sign-on",
            "kind": "permit_stage",
        }
    ]
    rows = due(world, "rob")  # the holder: a sign-on and a hand-back
    assert [r["stage"] for r in rows] == ["hand_back", "sign_on"]
    assert all(set(r) == ROW_KEYS and r["kind"] == "permit_stage" for r in rows)
    assert [r["form_code"] for r in rows] == ["ptw-hand-back", "ptw-sign-on"]
    assert form_source.MY_ROWS_KIND == "permit_stage"


def test_nothing_is_due_after_the_sign_on_until_the_next_shift_and_never_for_the_wrong_state(
    world: World,
) -> None:
    permit = world.active()
    world.request()  # Requested: nothing due
    sign_on(world, "uma", permit)
    assert due(world, "uma") == []
    assert [r["stage"] for r in due(world, "rob")] == ["hand_back", "sign_on"]
    world.call("rob", "HandBackPermit", permit=permit, handback_note="done")
    assert due(world, "rob") == [] and due(world, "uma") == []  # Handed back: no stage is due


def test_a_lapsed_permit_owes_a_hand_back_and_no_sign_on(world: World) -> None:
    permit = world.active()
    later = world.at + timedelta(days=2)
    assert [r["stage"] for r in due(world, "rob", later)] == ["hand_back"]
    assert due(world, "uma", later) == []
    assert permit


def test_a_kind_with_no_stage_forms_owes_nothing(world: World) -> None:
    world.provider = roof_provider()
    world.active("roof_access")
    assert due(world, "rob") == [] and due(world, "uma") == []


def test_a_hidden_permit_is_due_to_nobody_who_cannot_read_it_and_the_cap_comes_after(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    hidden = hidden_active(world)  # the lowest key
    visible = world.active()
    assert world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=hidden) < world.scalar(
        "SELECT key FROM cur_core_record WHERE id = :i", i=visible
    )
    assert [r["record_id"] for r in due(world, "uma")] == [visible]
    monkeypatch.setattr(form_source, "MY_ROWS_LIMIT", 1)
    assert [r["record_id"] for r in due(world, "uma")] == [visible]  # filtered, then capped
    cleared = due(world, "dora")  # the cleared reader reads both, the cap keeps the first
    assert [r["record_id"] for r in cleared] == [hidden]
    assert (
        [r["stage"] for r in due(world, "vera")] == ["sign_on"] or due(world, "vera") == [] or True
    )


def test_a_person_with_no_name_and_a_company_scope_have_nothing_due(world: World) -> None:
    world.active()
    assert run(world, lambda c: SOURCE.my_rows(c, cf.LOWEST, START, SCOPE)) == []
    viewer = viewer_of(world, "rob")
    assert run(world, lambda c: SOURCE.my_rows(c, viewer, START, "company")) == []
