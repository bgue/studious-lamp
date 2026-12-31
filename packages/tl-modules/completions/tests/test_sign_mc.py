"""The ``mc`` step of the turnover traveler through the route commands (ADR-0090 d5)."""

from __future__ import annotations

from typing import Any

import pytest
from completions_world import CompletionsWorld
from tl_core.auth.errors import ForbiddenError
from tl_mod_route.errors import MSG_DOER, MSG_EVIDENCE, MSG_SIGN, RouteRuleError


@pytest.fixture
def traveler(world: CompletionsWorld) -> str:
    """The traveler of a subsystem whose tags are finished: nothing holds its signature."""
    return world.traveler_of(_ready(world, world.subsystem(world.system())))


def _ready(world: CompletionsWorld, subsystem: str, number: str = "47-P-0001") -> str:
    world.editions()
    tag = world.tag(number, "Pump")
    world.call("uma", "AssignMembers", system=subsystem, tags=number)
    world.call("uma", "GenerateItrs", system=subsystem)
    world.finish_itrs(tag)
    return subsystem


def _record(world: CompletionsWorld, traveler: str, who: str = "rob", **more: Any) -> None:
    evidence = {"submission_id": world.walkdown(traveler, who)}
    world.step(who, traveler, "mc", evidence=evidence, **more)


def _confirm(world: CompletionsWorld, traveler: str, who: str) -> None:
    world.call(
        who,
        "ConfirmStep",
        traveler_id=traveler,
        step_key="mc",
        attempt=1,
        seen_fact_event_ids=world.fact_ids(traveler, "mc"),
        attest_hash=world.code(traveler, who=who),
    )


def test_the_walkdown_form_is_the_evidence(world: CompletionsWorld, traveler: str) -> None:
    with pytest.raises(RouteRuleError, match=MSG_EVIDENCE):
        world.step("rob", traveler, "mc")
    _record(world, traveler)
    assert world.step_state(traveler, "mc") == "done"


def test_the_recorder_may_not_confirm(world: CompletionsWorld, traveler: str) -> None:
    _record(world, traveler, "con")
    events = world.count("events")
    with pytest.raises(ForbiddenError, match=MSG_DOER):
        _confirm(world, traveler, "con")
    assert world.count("events") == events


def test_a_confirmer_without_the_sign_word_is_refused(
    world: CompletionsWorld, traveler: str
) -> None:
    _record(world, traveler)
    events = world.count("events")
    with pytest.raises(ForbiddenError, match=MSG_SIGN):
        _confirm(world, traveler, "rco")
    assert world.count("events") == events


def test_both_words_confirm_and_the_traveler_is_complete(
    world: CompletionsWorld, traveler: str
) -> None:
    _record(world, traveler)
    _confirm(world, traveler, "con2")
    assert world.state_of(traveler, "Open") == "Complete"


def test_a_walkdown_of_another_subsystem_is_no_evidence(world: CompletionsWorld) -> None:
    system = world.system()
    first, second = (world.subsystem(system, key=k) for k in ("200-01", "200-02"))
    mine, other = world.traveler_of(_ready(world, second)), world.traveler_of(first)
    sheets = {about: world.walkdown(about) for about in (other, first, system, second)}
    events = world.count("events")
    for about in (other, first, system):
        with pytest.raises(RouteRuleError, match=MSG_EVIDENCE):
            world.step("rob", mine, "mc", evidence={"submission_id": sheets[about]})
    assert world.count("events") == events
    world.step("rob", mine, "mc", evidence={"submission_id": sheets[second]})
    assert world.step_state(mine, "mc") == "done"
