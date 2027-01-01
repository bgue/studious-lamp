"""GenerateItrs (P2-COMPLETIONS S3; ADR-0090 d2): one traveler for each member that is due."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest
from completions_world import CompletionsWorld
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.auth.errors import ForbiddenError
from tl_core.kit.errors import KitRuleError
from tl_core.schema_provider import get_provider
from tl_core.services.errors import NoChangesError, RecordNotFoundError
from tl_mod_completions import members as completions_members
from tl_mod_completions.handlers import members as handlers
from tl_mod_completions.members import plan_itrs
from tl_mod_route.errors import MSG_ROUTE_NOT_IN_FORCE, RouteRuleError
from tl_mod_route.handlers import create as route_create
from tl_mod_route.handlers.create import handle_create_traveler
from tl_mod_route.subject_reads import live_step_states

SCOPE = "project:P123"
PACKAGE = "co.acme.completions@1.0.0"
WAITING = "no tag of this subsystem is waiting for ITRs"


@pytest.fixture
def plant(world: CompletionsWorld) -> CompletionsWorld:
    world.editions()
    return world


def _subsystem(world: CompletionsWorld, *tags: tuple[str, str]) -> tuple[str, dict[str, str]]:
    one = world.subsystem(world.system())
    ids = {number: world.tag(number, class_code) for number, class_code in tags}
    if ids:
        world.call("uma", "AssignMembers", system=one, tags=",".join(ids))
    return one, ids


def _routes(world: CompletionsWorld, tag: str) -> list[str]:
    found = world.rows("SELECT route_id FROM cur_route_traveler WHERE subject_id = :s", s=tag)
    return [str(r["route_id"]) for r in found]


def _tag_of(world: CompletionsWorld, number: str) -> str:
    return str(world.scalar("SELECT id FROM cur_engineering_tag WHERE number = :n", n=number))


def _states(world: CompletionsWorld, system: str) -> dict[str, str]:
    with open_uow(world.db, readonly=True) as uow:
        return {p.member.number: p.state for p in plan_itrs(uow.conn(), SCOPE, system)}


def _refused(
    world: CompletionsWorld, error: type[Exception], words: str, system: str, who: str = "uma"
) -> None:
    before = (world.count("events"), world.count("cur_route_traveler"))
    with pytest.raises(error) as caught:
        world.call(who, "GenerateItrs", system=system)
    assert str(caught.value) == words
    assert (world.count("events"), world.count("cur_route_traveler")) == before


PLANT = (
    ("47-P-0001", "Pump"),
    ("47-P-0002", "Pump"),
    ("47-M-0001", "Motor"),
    ("47-HV-0001", "ManualValve"),
    ("47-V-0001", "Vessel"),
)


def test_each_due_member_gets_its_traveler_and_a_second_run_none(plant: CompletionsWorld) -> None:
    one, ids = _subsystem(plant, *PLANT)
    version = plant.version(one)
    made = plant.call("uma", "GenerateItrs", system=one, expected_version=version)
    assert (made.stream_id, made.key, made.version) == (one, "200-01", version)
    assert [e.event_type for e in made.events].count("Traveler.Created") == 4
    assert {number: _routes(plant, tag) for number, tag in ids.items()} == {
        "47-P-0001": ["itr-pump"],
        "47-P-0002": ["itr-pump"],
        "47-M-0001": ["itr-motor"],
        "47-HV-0001": ["itr-valve-manual"],
        "47-V-0001": [],
    }
    assert _states(plant, one) == {
        "47-V-0001": "no_route",
        "47-M-0001": "itrs",
        "47-P-0001": "itrs",
        "47-P-0002": "itrs",
        "47-HV-0001": "itrs",
    }
    _refused(plant, NoChangesError, WAITING, one)


def test_a_subsystem_with_no_tag_is_refused(plant: CompletionsWorld) -> None:
    one, _ = _subsystem(plant)
    _refused(plant, KitRuleError, "this subsystem has no tags", one)


def test_the_route_word_is_asked_before_anything_is_read(
    plant: CompletionsWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    one, _ = _subsystem(plant, *PLANT)

    def read(*args: Any) -> None:
        raise AssertionError("read before the word was asked")

    monkeypatch.setattr(handlers, "read_system", read)
    monkeypatch.setattr(handlers, "plan_itrs", read)
    events = plant.count("events")
    with pytest.raises(ForbiddenError, match="access word for route on"):
        plant.call("ann", "GenerateItrs", system=one)
    assert plant.count("events") == events


def test_an_ended_member_is_skipped(plant: CompletionsWorld) -> None:
    one, ids = _subsystem(plant, ("47-P-0001", "Pump"), ("47-P-0002", "Pump"))
    plant.rename(ids["47-P-0001"], "47-P-0009")
    assert _states(plant, one) == {"47-P-0001": "ended", "47-P-0002": "due"}
    plant.call("uma", "GenerateItrs", system=one)
    assert _routes(plant, ids["47-P-0001"]) == []
    assert _routes(plant, ids["47-P-0002"]) == ["itr-pump"]


def test_thirty_in_one_run_lowest_numbers_first(plant: CompletionsWorld) -> None:
    numbers = [f"47-P-{n:04d}" for n in range(1, 32)]
    one, ids = _subsystem(plant, *[(n, "Pump") for n in reversed(numbers)])
    plant.call("uma", "GenerateItrs", system=one)
    assert [n for n in numbers if _routes(plant, ids[n])] == numbers[:30]
    plant.call("uma", "GenerateItrs", system=one)
    assert _routes(plant, ids["47-P-0031"]) == ["itr-pump"]
    _refused(plant, NoChangesError, WAITING, one)


def test_a_traveler_on_another_route_is_other_route(
    plant: CompletionsWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A pump with a hand-made traveler on a route that is not its class's ITR route."""
    one, ids = _subsystem(plant, ("47-P-0001", "Pump"), ("47-P-0002", "Pump"))
    plant.call(
        "con",
        "CreateTraveler",
        subject_id=ids["47-P-0001"],
        route_package=PACKAGE.partition("@")[0],
        route_id="itr-pump",
        route_version=1,
    )
    real = completions_members.itr_routes
    assert _states(plant, one) == {"47-P-0001": "itrs", "47-P-0002": "due"}
    for other in ("another", None):

        def changed(scope: str, other: str | None = other) -> Any:
            found = dict(real(scope))
            [(package, route)] = found.pop("Pump")
            if other is not None:
                found["Pump"] = [(package, route.model_copy(update={"id": other}))]
            return found

        monkeypatch.setattr(completions_members, "itr_routes", changed)
        expected = "due" if other else "no_route"
        assert _states(plant, one) == {"47-P-0001": "other_route", "47-P-0002": expected}


def test_two_itr_routes_for_a_class_refuse_the_act(
    plant: CompletionsWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    one, _ = _subsystem(plant, ("47-M-0001", "Motor"), ("47-P-0001", "Pump"))
    real = completions_members.itr_routes

    def doubled(scope: str) -> Any:
        found = dict(real(scope))
        found["Pump"] = [*found["Pump"], ("co.other@1.0.0", found["Pump"][0][1])]
        return found

    monkeypatch.setattr(completions_members, "itr_routes", doubled)
    words = "more than one ITR route is in force for class Pump"
    _refused(plant, KitRuleError, words, one)


def test_a_filtered_member_is_neither_made_nor_named(
    plant: CompletionsWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    one, ids = _subsystem(plant, ("47-P-0001", "Pump"), ("47-P-0002", "Pump"))
    hidden = ids["47-P-0001"]
    real = cf.not_hidden_for

    def filtered(conn: Any, id_expr: str, *args: Any, **kwargs: Any) -> Any:
        if id_expr == "l.from_id":
            return "l.from_id <> :hidden_tag", {"hidden_tag": hidden}
        return real(conn, id_expr, *args, **kwargs)

    monkeypatch.setattr(cf, "not_hidden_for", filtered)
    assert _states(plant, one) == {"47-P-0002": "due"}
    plant.call("uma", "GenerateItrs", system=one)
    assert _routes(plant, hidden) == []
    _refused(plant, NoChangesError, WAITING, one)


def test_a_refusal_of_one_traveler_names_its_tag_and_undoes_the_act(
    plant: CompletionsWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    one, _ = _subsystem(plant, ("47-P-0001", "Pump"), ("47-P-0002", "Pump"))
    real = handle_create_traveler
    calls: list[str] = []
    error: list[type[Exception]] = [KitRuleError]

    def second_fails(uow: Any, cmd: Any, **more: Any) -> Any:
        calls.append(cmd.subject_id)
        if len(calls) % 2 == 0:
            raise error[0]("no")
        return real(uow, cmd, **more)

    monkeypatch.setattr(handlers, "handle_create_traveler", second_fails)
    _refused(plant, KitRuleError, "47-P-0002: no", one)
    # a live traveler the actor may not read names no tag
    error[0] = RecordNotFoundError
    _refused(plant, RecordNotFoundError, "no", one)


def test_the_route_of_a_class_is_its_own_highest_version(
    plant: CompletionsWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A later version for another class and a route for every tag are not its ITR route."""
    provider = get_provider()
    [ref] = [r for r in provider.effective(SCOPE).packages if r.name == "co.acme.completions"]
    doc = provider.registry().get(ref.name, ref.version)  # type: ignore[attr-defined]
    [pump] = [r for r in doc.routes if r.id == "itr-pump"]

    def version(number: int, subtype: str | None) -> Any:
        applies = pump.applies_to.model_copy(update={"subtype": subtype})
        return pump.model_copy(update={"version": number, "applies_to": applies})

    routes = [version(2, "Pump"), version(4, "Motor"), version(1, "Pump"), version(5, None)]

    class Provider:
        packages = [ref]

        def effective(self, scope: str) -> Any:
            return self

        def registry(self) -> Any:
            return self

        def get(self, name: str, found: str) -> Any:
            return doc.model_copy(update={"routes": routes})

    monkeypatch.setattr(completions_members, "get_provider", Provider)
    found = completions_members.itr_routes(SCOPE)
    assert {code: [(p, r.version) for p, r in of] for code, of in found.items()} == {
        "Pump": [(PACKAGE, 2)],
        "Motor": [(PACKAGE, 4)],
    }


def test_a_traveler_of_a_former_class_another_package_or_a_lost_route_is_other_route(
    plant: CompletionsWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The certificate counts ``itrs`` as the class's own inspections, so the id is not enough."""
    one, _ = _subsystem(plant, ("47-P-0001", "Pump"))
    plant.call("uma", "GenerateItrs", system=one)
    changed: dict[str, Any] = {}

    def read(conn: Any, ids: Any) -> Any:
        return {k: replace(t, **changed) for k, t in live_step_states(conn, ids).items()}

    monkeypatch.setattr(completions_members, "live_step_states", read)
    with open_uow(plant.db, readonly=True) as uow:
        [(_, traveler)] = read(uow.conn(), [_tag_of(plant, "47-P-0001")]).items()
    assert (traveler.package, _states(plant, one)) == (PACKAGE, {"47-P-0001": "itrs"})
    changed = {"package": "co.acme.completions@0.9.0"}  # an older version of the same package
    assert _states(plant, one) == {"47-P-0001": "itrs"}
    motor = traveler.route.applies_to.model_copy(update={"subtype": "Motor"})
    for wrong in (
        {"route": traveler.route.model_copy(update={"applies_to": motor})},
        {"package": "co.acme.completions-other@1.0.0"},
        {"route": None},
    ):
        changed = wrong
        assert _states(plant, one) == {"47-P-0001": "other_route"}, wrong


def test_a_version_adopted_during_the_act_makes_no_traveler_at_all(
    plant: CompletionsWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Another process adopts between the plan and the second traveler: all or nothing."""
    one, _ = _subsystem(plant, ("47-P-0001", "Pump"), ("47-P-0002", "Pump"))
    answers = iter([PACKAGE, "co.acme.completions@1.1.0"])
    monkeypatch.setattr(route_create, "adopted_package", lambda scope, name: next(answers))
    _refused(plant, RouteRuleError, f"47-P-0002: {MSG_ROUTE_NOT_IN_FORCE}", one)
