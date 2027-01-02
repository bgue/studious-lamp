"""The certificate asks every check sheet cited in an attempt (P2-READY S13): the holds, the
walkdown and the sign code, not the newest fact's sheet alone."""

from __future__ import annotations

import json
from dataclasses import replace
from typing import Any

import pytest
from completions_world import CompletionsWorld
from test_attest import CHANGED, ROWS, SAME, _hide, certificate, now
from test_holds import Plant, _statements, planted
from tl_adapters.db import open_uow
from tl_core.modules import ModuleHookError
from tl_mod_completions import holds
from tl_mod_route.errors import MSG_ATTEST_CHANGED, RouteStateError
from tl_mod_route.handlers import confirm
from tl_mod_route.handlers.common import facts_of
from tl_testkit.forms.forms_world import World as Forms
from tl_testkit.forms.forms_world import answer

ENDED: list[tuple[str, dict[str, str]]] = [
    ("ReturnFormSubmission", {"note": "redo"}),
    ("VoidFormSubmission", {"reason": "wrong"}),
]
RETURN, VOID = ENDED
NUMBER = "47-P-0002"


@pytest.fixture
def plant(world: CompletionsWorld) -> Plant:
    return planted(world)


def _end(plant: Plant, sheet: str, command: str, words: dict[str, str]) -> None:
    Forms(plant.world.db).call("ada", command, submission_id=sheet, **words)


def _send_again(plant: Plant, sheet: str, subject: str, answers: list[Any]) -> None:
    Forms(plant.world.db).call(
        "rob", "SubmitForm", draft_id=sheet, subject_id=subject, answers=answers
    )


def _pump(plant: Plant, number: str = NUMBER) -> str:
    """A further pump with ITRs generated and nothing recorded: its traveler."""
    tag = plant.add(number)
    plant.generate()
    return plant.world.traveler_of(tag)


def _rest(plant: Plant, traveler: str) -> None:
    for key in plant.world.itr_keys(traveler)[1:]:
        plant.world.itr_step(traveler, key)


def _two(plant: Plant) -> tuple[str, str, str]:
    """A second pump, every step confirmed; ``a-install`` recorded by rob, then by uma."""
    traveler = _pump(plant)
    first = plant.world.itr_step(traveler, "a-install", confirm=False)
    second = plant.world.itr_step(traveler, "a-install", by="uma")
    _rest(plant, traveler)
    return traveler, first, second


def _walked(plant: Plant, *who: str, values: tuple[str, ...] = ()) -> list[str]:
    """The walkdown recorded once by each of ``who``, each with a sheet of their own."""
    sheets = []
    for n, one in enumerate(who):
        value = values[n] if values else "yes"
        sheets.append(plant.world.walkdown(plant.mc, one, value))
        plant.world.step(one, plant.mc, "mc", evidence={"submission_id": sheets[-1]})
    return sheets


def _refused(plant: Plant, code: str | None, words: str | None = None) -> None:
    events = plant.world.count("events")
    with pytest.raises(RouteStateError) as caught:
        plant.world.call(
            "con2",
            "ConfirmStep",
            traveler_id=plant.mc,
            step_key="mc",
            attempt=1,
            seen_fact_event_ids=plant.world.fact_ids(plant.mc, "mc"),
            attest_hash=code,
        )
    assert words is None or str(caught.value) == words
    assert plant.world.count("events") == events


def _sheets_hold(plant: Plant) -> None:
    assert plant.failing() == {"sheets"}
    assert plant.checks()["sheets"].items == (NUMBER,)
    assert plant.blockers() == {plant.sub: {"mc"}}
    plant.held(plant.confirm)


# --- the check sheets of the tags' steps ---------------------------------------------------------


@pytest.mark.parametrize(("command", "words"), ENDED)
def test_an_ended_first_sheet_holds_and_names_the_tag(
    plant: Plant, command: str, words: dict[str, str]
) -> None:
    _, first, _ = _two(plant)
    _walked(plant, "rob")
    assert plant.failing() == set()
    _end(plant, first, command, words)
    _sheets_hold(plant)


def test_an_ended_second_sheet_holds_as_before(plant: Plant) -> None:
    _, _, second = _two(plant)
    _walked(plant, "rob")
    _end(plant, second, *RETURN)
    _sheets_hold(plant)


def test_one_recorder_is_as_before(plant: Plant) -> None:
    traveler = _pump(plant)
    sheet = plant.world.itr_step(traveler, "a-install")
    _rest(plant, traveler)
    _walked(plant, "rob")
    assert plant.failing() == set()
    _end(plant, sheet, *RETURN)
    _sheets_hold(plant)


def test_a_sheet_sent_again_and_cited_by_a_later_fact_does_not_hold(plant: Plant) -> None:
    world = plant.world
    traveler = _pump(plant)
    first = world.itr_step(traveler, "a-install", confirm=False)
    world.itr_step(traveler, "a-install", confirm=False, by="uma")
    _end(plant, first, *RETURN)
    _send_again(plant, first, traveler, _answers(plant, first))
    world.itr_step(traveler, "a-install", sheet=first, by="con2")
    _rest(plant, traveler)
    assert plant.failing() == set() and plant.blockers() == {}
    _walked(plant, "rob")
    plant.confirm()


def _answers(plant: Plant, sheet: str) -> list[Any]:
    given = plant.world.scalar(
        "SELECT answers_json FROM cur_forms_submission WHERE id = :i", i=sheet
    )
    found = json.loads(given) if isinstance(given, str) else given
    return [answer(a["q"], a["value"]) for a in found]


def test_a_first_sheet_the_lowest_viewer_does_not_read_tells_nothing(plant: Plant) -> None:
    _, first, _ = _two(plant)
    _end(plant, first, *VOID)
    plant.sql("UPDATE cur_forms_submission SET answer_class = 'restricted' WHERE id = :i", i=first)
    checks = plant.checks()
    assert not checks["readable"].ok
    assert all(c.done is None and c.total is None and c.items == () for c in checks.values())
    assert checks["sheets"].ok
    assert plant.blockers() == {plant.sub: {"mc"}}


def test_a_dead_sheet_of_a_refused_attempt_does_not_hold(plant: Plant) -> None:
    world = plant.world
    traveler = _pump(plant)
    first = world.itr_step(traveler, "a-install", confirm=False)
    world.call(
        "con", "RefuseStep", traveler_id=traveler, step_key="a-install", attempt=1, reason="again"
    )
    _end(plant, first, *VOID)
    fresh = _fresh(plant, traveler)
    world.step("uma", traveler, "a-install", evidence={"submission_id": fresh})
    world.call(
        "con",
        "ConfirmStep",
        traveler_id=traveler,
        step_key="a-install",
        attempt=2,
        seen_fact_event_ids=world.fact_ids(traveler, "a-install", 2),
    )
    _rest(plant, traveler)
    assert plant.failing() == set() and plant.blockers() == {}


def _fresh(plant: Plant, traveler: str) -> str:
    """A new pump sheet about ``traveler``, sent and recorded by nobody yet."""
    found = plant.world.rows(
        "SELECT * FROM cur_forms_template WHERE form_code = :c", c="itr-pump-a01"
    )[0]
    fields = found["form_fields_json"]
    questions = json.loads(fields) if isinstance(fields, str) else fields
    made = Forms(plant.world.db).call(
        "uma",
        "SubmitForm",
        template_id=str(found["id"]),
        subject_id=traveler,
        answers=[answer(q["id"], "yes") for q in questions],
    )
    return str(made.stream_id)


# --- the walkdown --------------------------------------------------------------------------------


@pytest.mark.parametrize(("command", "words"), ENDED)
def test_a_walkdown_with_an_ended_first_sheet_has_failed(
    plant: Plant, command: str, words: dict[str, str]
) -> None:
    first, _ = _walked(plant, "rob", "uma")
    assert plant.failing() == set()
    _end(plant, first, command, words)
    assert plant.failing() == {"walkdown"}
    plant.held(plant.confirm)


def test_a_walkdown_sheet_sent_again_and_cited_again_stands(plant: Plant) -> None:
    first, _ = _walked(plant, "rob", "uma")
    _end(plant, first, *RETURN)
    _send_again(plant, first, plant.mc, [answer("boundary_checked", "yes")])
    assert plant.failing() == {"walkdown"}
    plant.world.step("con", plant.mc, "mc", evidence={"submission_id": first})
    assert plant.failing() == set()
    plant.confirm()


def test_a_first_walkdown_sheet_the_lowest_viewer_does_not_read_has_failed(plant: Plant) -> None:
    first, _ = _walked(plant, "rob", "uma")
    plant.sql("UPDATE cur_forms_submission SET answer_class = 'restricted' WHERE id = :i", i=first)
    assert "walkdown" in plant.failing()


@pytest.mark.parametrize(
    ("values", "failed"), [(("no", "yes"), set()), (("yes", "no"), {"walkdown"})]
)
def test_the_answers_are_those_of_the_newest_sheet(
    plant: Plant, values: tuple[str, str], failed: set[str]
) -> None:
    _walked(plant, "rob", "uma", values=values)
    assert plant.failing() == failed


def test_a_walkdown_whose_newest_record_has_no_sheet_has_failed(plant: Plant) -> None:
    """The route asks for the sheet of every record; one that came without it proves nothing."""
    _walked(plant, "rob", "uma")
    with open_uow(plant.world.db, readonly=True) as uow:
        first, second = facts_of(uow.conn(), plant.mc)
        assert not holds._failed(uow.conn(), [first, second])
        assert holds._failed(uow.conn(), [first, replace(second, submission_id=None)])
        assert not holds._failed(uow.conn(), [replace(first, submission_id=None), second])


def test_a_dead_walkdown_sheet_of_a_refused_attempt_does_not_hold(plant: Plant) -> None:
    (first,) = _walked(plant, "rob")
    plant.refuse()
    _end(plant, first, *VOID)
    _walked(plant, "uma")
    assert plant.failing() == set()
    plant.confirm(attempt=2)


# --- the sign code -------------------------------------------------------------------------------


@pytest.mark.parametrize("which", ["a tag's step", "the walkdown"])
def test_a_first_sheet_returned_after_the_preview_refuses_the_code(
    plant: Plant, monkeypatch: pytest.MonkeyPatch, which: str
) -> None:
    _, of_tag, _ = _two(plant)
    of_walkdown, _ = _walked(plant, "rob", "uma")
    code = plant.world.code(plant.mc, who="con2")
    assert code is not None
    _end(plant, of_tag if which == "a tag's step" else of_walkdown, *RETURN)
    assert now(plant)["hash"] != code
    _refused(plant, code)
    # the code refuses by itself, without the holds and the route's own ask of the sheets
    monkeypatch.setattr(confirm, "require_sheet_stands", lambda c, facts: None)
    monkeypatch.setattr(holds, "_sheets", lambda c, counted: holds._Sheets(set(), set()))
    monkeypatch.setattr(holds, "_failed", lambda c, facts: False)
    _refused(plant, code, MSG_ATTEST_CHANGED)


def _old_form(monkeypatch: pytest.MonkeyPatch) -> None:
    """The records as they were read before: each attempt cites its newest fact's sheet only."""
    real = holds.newest_records

    def newest(conn: Any, travelers: Any) -> Any:
        return {
            at: r._replace(cited={} if r.sheet is None else {r.sheet: r.seq})
            for at, r in real(conn, travelers).items()
        }

    monkeypatch.setattr(holds, "newest_records", newest)


def test_a_signature_in_the_old_form_reads_unchanged(
    plant: Plant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The code over records whose sheets all stand is the one worked out before."""
    _, first, _ = _two(plant)
    with monkeypatch.context() as before:
        _old_form(before)
        _walked(plant, "rob", "uma")
        stored = now(plant)
        plant.confirm()
    assert now(plant) == stored
    assert certificate(plant)["Records covered"] == SAME
    _end(plant, first, *RETURN)
    assert certificate(plant)["Records covered"] == CHANGED


def test_a_first_walkdown_sheet_hidden_after_signing_shows_no_count_and_gives_no_code(
    plant: Plant, monkeypatch: pytest.MonkeyPatch
) -> None:
    first, _ = _walked(plant, "rob", "uma")
    plant.confirm()
    with monkeypatch.context() as patch:
        _hide(patch, first)
        shown = certificate(plant)
        assert [shown[row] for row in ROWS] == ["n/a"] * 4
        with pytest.raises(ModuleHookError):
            now(plant)
    assert certificate(plant)["Records covered"] == SAME


def test_a_first_sheet_ended_after_signing_says_changed(plant: Plant) -> None:
    _, first, _ = _two(plant)
    _walked(plant, "rob")
    plant.confirm()
    assert certificate(plant)["Records covered"] == SAME
    _end(plant, first, *VOID)
    assert certificate(plant)["Records covered"] == CHANGED


# --- cost ----------------------------------------------------------------------------------------


def test_the_statements_do_not_grow_with_the_sheets(plant: Plant) -> None:
    world = plant.world
    one = _pump(plant)
    world.itr_step(one, "a-install")
    _rest(plant, one)
    _walked(plant, "rob")
    few = _statements(plant, plant.sub)
    three = _pump(plant, "47-P-0003")
    for who in ("rob", "uma"):
        world.itr_step(three, "a-install", confirm=False, by=who)
    world.itr_step(three, "a-install", by="con2")
    _rest(plant, three)
    _walked(plant, "uma", "con")
    assert _statements(plant, plant.sub) == few
