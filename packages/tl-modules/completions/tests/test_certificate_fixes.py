"""A check sheet belongs to its traveler and stands when it is confirmed; which certificate step a
waiver takes; a turnover route needs a signed step (P2-COMPLETIONS-S6)."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import completions_world
import pytest
from completions_world import CompletionsWorld
from test_holds import Plant, planted
from tl_core.auth.errors import ForbiddenError
from tl_core.kit.errors import KitRuleError
from tl_mod_completions.errors import MSG_NO_SIGN
from tl_mod_route.errors import (
    MSG_EVIDENCE,
    MSG_EVIDENCE_HIDDEN,
    MSG_SHEET_ENDED,
    RouteRuleError,
    RouteStateError,
)
from tl_testkit.forms.forms_world import World as Forms
from tl_testkit.forms.forms_world import answer

SIGN_LINE = "        sign: completions.cert.sign\n"
#: A signed step that a subsystem's traveler never has.
LEFT_OUT = (
    "      - key: whole\n        name: Whole system\n        instruction: 'Look.'\n"
    "        when: {q: kind, is: system}\n" + SIGN_LINE
)
ENDED: list[tuple[str, dict[str, str]]] = [
    ("ReturnFormSubmission", {"note": "redo"}),
    ("VoidFormSubmission", {"reason": "wrong"}),
]


@pytest.fixture
def plant(world: CompletionsWorld) -> Plant:
    return planted(world)


def _package(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, old: str, new: str) -> None:
    """The package that ``publish`` reads, with one passage changed."""
    content = completions_world.PACKAGE_FILE.read_text(encoding="utf-8")
    assert content.count(old) == 1
    changed = tmp_path / "package.yaml"
    changed.write_text(content.replace(old, new), encoding="utf-8")
    monkeypatch.setattr(completions_world, "PACKAGE_FILE", changed)


def _unchanged(
    world: CompletionsWorld, error: type[Exception], words: str, act: Callable[[], Any]
) -> None:
    events = world.count("events")
    with pytest.raises(error) as caught:
        act()
    assert str(caught.value) == words
    assert world.count("events") == events


# --- a turnover route has a signed step ----------------------------------------------------------


@pytest.mark.parametrize("signed", ["", LEFT_OUT], ids=["none", "left out"])
def test_a_turnover_route_without_a_signed_step_makes_no_subsystem(
    bare: CompletionsWorld, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, signed: str
) -> None:
    _package(monkeypatch, tmp_path, SIGN_LINE, signed)
    bare.publish()
    system = bare.system()
    _unchanged(bare, KitRuleError, MSG_NO_SIGN, lambda: bare.subsystem(system))


def test_a_step_without_a_sign_word_is_waived_unrecorded(
    bare: CompletionsWorld, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    second = "      - key: client\n        name: Client look\n        instruction: 'Look.'\n"
    _package(monkeypatch, tmp_path, SIGN_LINE, SIGN_LINE + second)
    bare.publish()
    plant = planted(bare)
    bare.call("con", "WaiveStep", traveler_id=plant.mc, step_key="client", attempt=1, reason="n/a")
    assert bare.step_state(plant.mc, "client") == "waived"


# --- the sheet of a tag's step -------------------------------------------------------------------


def _second_pump(plant: Plant) -> tuple[str, str]:
    """A second pump with ITRs generated and nothing recorded: the tag and its traveler."""
    tag = plant.add("47-P-0002")
    plant.generate()
    return tag, plant.world.traveler_of(tag)


def _sheet(
    world: CompletionsWorld, about: str, who: str = "rob", form: str = "itr-pump-a01"
) -> str:
    """A published pump sheet, submitted about ``about``."""
    found = world.rows("SELECT * FROM cur_forms_template WHERE form_code = :c", c=form)[0]
    fields = found["form_fields_json"]
    questions = json.loads(fields) if isinstance(fields, str) else fields
    made = Forms(world.db).call(
        who,
        "SubmitForm",
        template_id=str(found["id"]),
        subject_id=about,
        answers=[answer(q["id"], "yes") for q in questions],
    )
    return str(made.stream_id)


def _record(world: CompletionsWorld, traveler: str, sheet: str, who: str = "rob") -> None:
    world.step(who, traveler, "a-install", evidence={"submission_id": sheet})


def _confirm(world: CompletionsWorld, traveler: str, who: str = "con") -> None:
    world.call(
        who,
        "ConfirmStep",
        traveler_id=traveler,
        step_key="a-install",
        attempt=1,
        seen_fact_event_ids=world.fact_ids(traveler, "a-install"),
    )


def _end(world: CompletionsWorld, sheet: str, command: str, words: dict[str, str]) -> None:
    Forms(world.db).call("ada", command, submission_id=sheet, **words)


def test_a_sheet_of_another_tag_is_no_evidence(plant: Plant) -> None:
    world = plant.world
    _, traveler = _second_pump(plant)
    for about in (world.traveler_of(plant.pump), plant.pump):
        sheet = _sheet(world, about)
        _unchanged(world, RouteRuleError, MSG_EVIDENCE, lambda s=sheet: _record(world, traveler, s))


@pytest.mark.parametrize("about", ["traveler", "tag"])
def test_a_sheet_about_the_traveler_or_its_tag_is_evidence(plant: Plant, about: str) -> None:
    tag, traveler = _second_pump(plant)
    _record(plant.world, traveler, _sheet(plant.world, traveler if about == "traveler" else tag))
    assert plant.world.step_state(traveler, "a-install") == "done"


@pytest.mark.parametrize(("command", "words"), ENDED)
def test_a_step_with_an_ended_sheet_is_refused_and_not_confirmed(
    plant: Plant, command: str, words: dict[str, str]
) -> None:
    world = plant.world
    _, traveler = _second_pump(plant)
    sheet = _sheet(world, traveler)
    _record(world, traveler, sheet)
    _end(world, sheet, command, words)
    _unchanged(world, RouteStateError, MSG_SHEET_ENDED, lambda: _confirm(world, traveler))
    world.call(
        "con", "RefuseStep", traveler_id=traveler, step_key="a-install", attempt=1, reason="again"
    )


@pytest.mark.parametrize("about", ["the other pump", "the same"])
def test_a_sheet_sent_again_after_the_record_is_not_confirmed(plant: Plant, about: str) -> None:
    world = plant.world
    _, traveler = _second_pump(plant)
    sheet = _sheet(world, traveler)
    _record(world, traveler, sheet)
    _end(world, sheet, "ReturnFormSubmission", {"note": "redo"})
    row = world.rows("SELECT answers_json FROM cur_forms_submission WHERE id = :i", i=sheet)[0]
    given = row["answers_json"]
    answers = json.loads(given) if isinstance(given, str) else given
    Forms(world.db).call(
        "rob",
        "SubmitForm",
        draft_id=sheet,
        subject_id=traveler if about == "the same" else world.traveler_of(plant.pump),
        answers=[answer(a["q"], "no", note="bad") for a in answers],
    )
    assert world.scalar("SELECT status FROM cur_core_record WHERE id = :i", i=sheet) == "Submitted"
    _unchanged(world, RouteStateError, MSG_SHEET_ENDED, lambda: _confirm(world, traveler))


def test_an_accepted_sheet_is_confirmed_and_a_waiver_asks_no_sheet(plant: Plant) -> None:
    world = plant.world
    _, traveler = _second_pump(plant)
    sheet = _sheet(world, traveler)
    _record(world, traveler, sheet)
    Forms(world.db).call("ada", "AcceptFormSubmission", submission_id=sheet, note="Fine")
    _confirm(world, traveler)
    second = _sheet(world, traveler, form="itr-pump-a02")
    world.step("rob", traveler, "a-align", evidence={"submission_id": second})
    _end(world, second, "VoidFormSubmission", {"reason": "wrong"})
    world.call(
        "con", "WaiveStep", traveler_id=traveler, step_key="a-align", attempt=1, reason="n/a"
    )
    assert world.step_state(traveler, "a-align") == "waived"


@pytest.mark.parametrize("ended", [0, 1])
def test_the_sheet_of_the_newest_fact_is_the_one_that_stands(plant: Plant, ended: int) -> None:
    world = plant.world
    _, traveler = _second_pump(plant)
    sheets = []
    for who in ("rob", "uma"):
        sheets.append(_sheet(world, traveler, who))
        _record(world, traveler, sheets[-1], who)
    _end(world, sheets[ended], "VoidFormSubmission", {"reason": "wrong"})
    if ended == 0:
        _confirm(world, traveler)
        assert world.step_state(traveler, "a-install") == "confirmed"
    else:
        _unchanged(world, RouteStateError, MSG_SHEET_ENDED, lambda: _confirm(world, traveler))


def test_a_confirmer_who_may_not_read_the_sheet_is_not_told_it_ended(plant: Plant) -> None:
    world = plant.world
    _, traveler = _second_pump(plant)
    sheet = _sheet(world, traveler)
    _record(world, traveler, sheet)
    _end(world, sheet, "VoidFormSubmission", {"reason": "wrong"})
    plant.sql("UPDATE cur_forms_submission SET answer_class = 'restricted' WHERE id = :i", i=sheet)
    _unchanged(world, ForbiddenError, MSG_EVIDENCE_HIDDEN, lambda: _confirm(world, traveler))


def test_the_assignment_confirm_asks_the_sheet_too(plant: Plant) -> None:
    world = plant.world
    _, traveler = _second_pump(plant)
    world.grant("con", "assign", "superuser")
    line = {"kind": "step", "traveler_id": traveler, "step_key": "a-install"}
    made = world.call(
        "uma",
        "OfferAssignment",
        assignee_id="user:rob",
        window_start="2026-12-02",
        window_end="2027-01-30",
        lines=[line],
    )
    assignment = str(made.stream_id)
    world.call("rob", "AcceptAssignment", assignment_id=assignment)
    sheet = _sheet(world, traveler, "uma")
    world.step(
        "rob", traveler, "a-install", assignment_id=assignment, evidence={"submission_id": sheet}
    )
    world.call("rob", "MarkAssignmentDone", assignment_id=assignment)
    seen = [
        {
            "traveler_id": traveler,
            "step_key": "a-install",
            "attempt": 1,
            "seen_fact_event_ids": world.fact_ids(traveler, "a-install"),
        }
    ]
    _end(world, sheet, "VoidFormSubmission", {"reason": "wrong"})
    _unchanged(
        world,
        RouteStateError,
        MSG_SHEET_ENDED,
        lambda: world.call("con", "ConfirmAssignment", assignment_id=assignment, seen=seen),
    )
