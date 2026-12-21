"""The answers of a stage form on ``RequestPermit`` and ``HandBackPermit`` (P2-SITEFORMS S3)."""

from __future__ import annotations

import inspect
import json
from typing import Any

import pytest
from pydantic import ValidationError
from tl_core.auth.errors import ForbiddenError
from tl_mod_permits.commands import HandBackPermit, RequestPermit
from tl_mod_permits.errors import PermitRuleError
from tl_mod_permits.handlers.permit import MSG_NOT_PARTY
from tl_mod_permits.module import PROPOSABLE
from tl_mod_permits.stage_pin import MSG_NOT_A_QUESTION, MSG_PIN, MSG_RESERVED, MSG_TWICE
from tl_mod_permits.tools import propose_permit_impl
from tl_testkit.permits.permit_world import SCOPE, World, roof_provider, stage_pin

HOT = {
    "permit_kind": "hot_work",
    "area": "A1",
    "location_text": "Pump room",
    "work_description": "Weld repair, rack 12",
    "holder": "user:rob",
    "needed_from": "2026-12-01",
    "needed_until": "2026-12-01",
}
EXTRA = [
    {"q": "fire_watch", "value": "Ana, 30 minutes after", "note": None},
    {"q": "combustibles", "value": "yes", "note": "moved to the yard"},
]


def pin(world: World, stage: str, kind: str = "hot_work") -> dict[str, Any]:
    return stage_pin(world.provider, stage, kind)


def request(world: World, who: str = "rob", **more: Any) -> Any:
    return world.call(who, "RequestPermit", **{**HOT, **more})


def refusal(world: World, **more: Any) -> str:
    with pytest.raises(PermitRuleError) as caught:
        request(world, **more)
    return str(caught.value)


def event(world: World, permit: str, kind: str) -> dict[str, Any]:
    row = world.rows(
        "SELECT payload FROM events WHERE stream_id = :i AND event_type = :t ORDER BY seq DESC",
        i=permit,
        t=kind,
    )[0]
    return json.loads(row["payload"])


# --- request ---


def test_a_request_with_a_pin_and_answers_stores_both_on_the_event(world: World) -> None:
    made = request(world, request_pin=pin(world, "request"), answers=EXTRA)
    payload = event(world, made.stream_id, "Permit.Requested")
    assert payload["request_pin"] == pin(world, "request")
    assert payload["answers"] == EXTRA
    # the typed fields are the ones sent: the row is built from them, never from the answers
    row = world.row(made.stream_id)
    assert (row["area"], row["location_text"], row["holder"]) == ("A1", "Pump room", "user:rob")
    assert (row["needed_from"], row["needed_until"]) == ("2026-12-01", "2026-12-01")
    assert world.state(made.stream_id) == "Requested"


def test_a_request_with_no_pin_is_the_typed_command_it_always_was(world: World) -> None:
    made = request(world, holder="Rob")
    payload = event(world, made.stream_id, "Permit.Requested")
    assert "request_pin" not in payload and "answers" not in payload
    assert world.row(made.stream_id)["holder"] == "Rob"


def test_answers_without_a_pin_and_a_pin_without_answers_are_a_validation_error(
    world: World,
) -> None:
    base = {"actor": "user:rob", "source": "t", "scope": SCOPE, **HOT}
    with pytest.raises(ValidationError, match="sent together"):
        RequestPermit.model_validate({**base, "answers": EXTRA})
    with pytest.raises(ValidationError, match="sent together"):
        RequestPermit.model_validate({**base, "request_pin": pin(world, "request")})
    with pytest.raises(ValidationError):  # at most 20 answers
        RequestPermit.model_validate(
            {**base, "request_pin": pin(world, "request"), "answers": EXTRA * 11}
        )


def test_the_refusals_of_a_request_write_nothing(world: World) -> None:
    good = pin(world, "request")
    before = world.count()
    wrong_form = pin(world, "request", "general")  # another kind's request form
    assert refusal(world, request_pin=wrong_form, answers=EXTRA) == MSG_PIN
    assert refusal(world, request_pin=pin(world, "issue"), answers=EXTRA) == MSG_PIN
    assert refusal(world, request_pin={**good, "version": 9}, answers=EXTRA) == MSG_PIN
    stranger = [*EXTRA, {"q": "nonsense", "value": "x", "note": None}]
    assert refusal(world, request_pin=good, answers=stranger) == MSG_NOT_A_QUESTION
    for reserved in ("area", "work", "window", "for_record"):
        taken = [*EXTRA, {"q": reserved, "value": "x", "note": None}]
        assert refusal(world, request_pin=good, answers=taken) == MSG_RESERVED, reserved
    missing = refusal(world, request_pin=good, answers=EXTRA[:1])
    assert "combustibles: answer required" in missing
    wrong = refusal(
        world, request_pin=good, answers=[EXTRA[0], {"q": "combustibles", "value": "maybe"}]
    )
    assert "combustibles: must be yes, no or na" in wrong and "maybe" not in wrong
    assert refusal(world, request_pin=good, answers=[*EXTRA, EXTRA[0]]) == MSG_TWICE
    assert world.count() == before


def test_a_kind_that_names_no_request_form_for_a_stage_refuses_its_pin(world: World) -> None:
    world.provider = roof_provider()
    request(world, permit_kind="roof_access")  # the typed command, no pin
    sign_on_pin = pin(world, "sign_on", "general")
    assert refusal(world, permit_kind="roof_access", request_pin=sign_on_pin, answers=[]) == MSG_PIN


def test_propose_permit_is_unchanged() -> None:
    """The agent's proposal is still a ``RequestPermit`` with the typed fields only: its tool
    takes no pin and no answers."""
    assert [p.model for p in PROPOSABLE] == [RequestPermit]
    names = set(inspect.signature(propose_permit_impl).parameters)
    assert "request_pin" not in names and "answers" not in names


# --- hand back ---


def test_a_hand_back_with_a_pin_stores_the_pin_and_the_answers_beside_the_note(
    world: World,
) -> None:
    permit = world.active()
    form = pin(world, "hand_back", "general")
    world.call(
        "rob",
        "HandBackPermit",
        permit=permit,
        handback_note="Site clear",
        form_pin=form,
        answers=[],
    )
    payload = event(world, permit, "Permit.HandedBack")
    assert payload["note"] == "Site clear" and payload["form_pin"] == form
    assert payload["answers"] == []
    assert world.row(permit)["handback_note"] == "Site clear"
    assert world.state(permit) == "Handed back"


def test_a_hand_back_with_no_pin_is_unchanged(world: World) -> None:
    permit = world.active()
    world.call("rob", "HandBackPermit", permit=permit, handback_note="Site clear")
    payload = event(world, permit, "Permit.HandedBack")
    assert "form_pin" not in payload and "answers" not in payload


def test_a_hand_back_refuses_a_wrong_pin_and_a_reserved_answer_and_writes_nothing(
    world: World,
) -> None:
    permit = world.active()
    good = pin(world, "hand_back", "general")
    before = world.count()
    for bad, answers, message in (
        (pin(world, "sign_on", "general"), [], MSG_PIN),
        ({**good, "template_hash": "f" * 64}, [], MSG_PIN),
        (good, [{"q": "note", "value": "dup", "note": None}], MSG_RESERVED),
        (good, [{"q": "other", "value": "x", "note": None}], MSG_NOT_A_QUESTION),
    ):
        with pytest.raises(PermitRuleError) as caught:
            world.call(
                "rob",
                "HandBackPermit",
                permit=permit,
                handback_note="ok",
                form_pin=bad,
                answers=answers,
            )
        assert str(caught.value) == message
    assert world.count() == before and world.state(permit) == "Active"


def test_a_hand_back_by_a_non_party_is_refused_as_before(world: World) -> None:
    permit = world.active()
    form = pin(world, "hand_back", "general")
    with pytest.raises(ForbiddenError) as caught:
        world.call(
            "uma", "HandBackPermit", permit=permit, handback_note="x", form_pin=form, answers=[]
        )
    assert str(caught.value) == MSG_NOT_PARTY
    with pytest.raises(ValidationError):
        HandBackPermit.model_validate(
            {
                "actor": "user:rob",
                "source": "t",
                "scope": SCOPE,
                "permit": permit,
                "handback_note": "x",
                "answers": [],
            }
        )
