"""A route package by its name (ticket S8, ADR-0070 d6): ``adopted_package`` answers the version a
scope has in force, and ``CreateTraveler`` takes the name, refuses ``name@version`` and stores the
version it resolved. A running traveler keeps its version, adopted or not."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from sqlalchemy import text
from test_reconfigure import act, confirm, result_on_gate
from test_traveler_subjects import (
    _thing as make_thing,  # pyright: ignore[reportPrivateUsage]
)
from test_traveler_subjects import demo  # noqa: F401  # pyright: ignore[reportUnusedImport]
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core.auth import accounts
from tl_core.services import proposals
from tl_mod_assign import testing as rt
from tl_mod_route import errors as e
from tl_mod_route.commands import CreateTraveler
from tl_mod_route.route_source import adopted_package
from tl_mod_schemareg.handlers.adoption import AdoptSchemaPackage
from tl_mod_schemareg.handlers.packages import (
    AnalyseSchemaPackage,
    ApproveSchemaPackage,
    DraftSchemaPackage,
    PublishSchemaPackage,
    SubmitSchemaPackage,
)
from tl_mod_schemareg.testing import ADMIN, RegistryWorld
from tl_testkit.quality.punch_world import SCOPE

NAME = "co.acme.routes"
FIRST = f"{NAME}@1.0.0"
PROJECT = SCOPE.removeprefix("project:")
OTHER = "P999"
assert OTHER != PROJECT


def publish(registry: RegistryWorld, version: str) -> None:
    """``co.acme.routes`` 1.0.0 under the number ``version``, through the registry."""
    content = (rt.FIXTURES / "packages" / f"{FIRST}.yaml").read_text("utf-8")
    content = content.replace("\nversion: 1.0.0\n", f"\nversion: {version}\n")
    package_id = registry.do(DraftSchemaPackage, content=content).stream_id
    registry.do(AnalyseSchemaPackage, package_id=package_id)
    registry.do(SubmitSchemaPackage, package_id=package_id)
    registry.do(ApproveSchemaPackage, ADMIN, package_id=package_id)
    registry.do(PublishSchemaPackage, ADMIN, package_id=package_id, auto_adopt=False)


def adopt(registry: RegistryWorld, project: str, version: str) -> None:
    registry.do(AdoptSchemaPackage, ADMIN, project=project, package=NAME, version=version)


@pytest.fixture
def registry(new_db: Callable[[], DbTarget]) -> Iterator[RegistryWorld]:
    target = new_db()
    create_schema(target)
    made = RegistryWorld(target)
    with made.installed():
        publish(made, "1.0.0")
        yield made


def refused(scope: str) -> None:
    with pytest.raises(e.RouteRuleError) as seen:
        adopted_package(scope, NAME)
    assert str(seen.value) == e.MSG_ROUTE_NOT_IN_FORCE


def test_a_published_package_answers_once_the_project_adopts_it(registry: RegistryWorld) -> None:
    refused(SCOPE)
    adopt(registry, PROJECT, "1.0.0")
    assert adopted_package(SCOPE, NAME) == FIRST


def test_another_projects_adoption_does_not_count(registry: RegistryWorld) -> None:
    adopt(registry, OTHER, "1.0.0")
    refused(SCOPE)
    assert adopted_package(f"project:{OTHER}", NAME) == FIRST


def test_a_newer_version_that_is_only_published_is_not_the_answer(registry: RegistryWorld) -> None:
    adopt(registry, PROJECT, "1.0.0")
    publish(registry, "1.1.0")
    assert adopted_package(SCOPE, NAME) == FIRST


def test_a_package_of_the_schema_directory_is_in_force_without_an_adoption(tmp_path: Path) -> None:
    """The route and assign test worlds: their package is a file of the schema directory."""
    with rt.provider(tmp_path):
        assert adopted_package(SCOPE, NAME) == rt.PACKAGE


# --- CreateTraveler (S8b) ------------------------------------------------------------------------

SECOND = f"{NAME}@1.1.0"


@pytest.fixture
def world(registry: RegistryWorld) -> rt.RtWorld:
    """The route people on the registry's ledger: the package comes from the registry only, and no
    project has adopted it."""
    made = rt.RtWorld(registry.db)
    made.people()
    made.editions()
    return made


def stored(world: rt.RtWorld, traveler: str) -> str:
    return str(world.traveler_row(traveler)["route_package"])


def no_traveler(world: rt.RtWorld, words: str, item: str, package: str) -> None:
    events = world.count("events")
    with pytest.raises(e.RouteRuleError) as seen:
        world.traveler(item=item, route_package=package)
    assert str(seen.value) == words
    assert world.count("events") == events


def publish_second(registry: RegistryWorld) -> None:
    """The fixture's 1.1.0 edition (route versions 1 and 2), published, not adopted."""
    content = (rt.FIXTURES / "packages" / f"{SECOND}.yaml").read_text("utf-8")
    package_id = registry.do(DraftSchemaPackage, content=content).stream_id
    registry.do(AnalyseSchemaPackage, package_id=package_id)
    registry.do(SubmitSchemaPackage, package_id=package_id)
    registry.do(ApproveSchemaPackage, ADMIN, package_id=package_id)
    registry.do(PublishSchemaPackage, ADMIN, package_id=package_id, auto_adopt=False)


def test_the_name_creates_on_the_adopted_version_and_the_event_keeps_it(
    registry: RegistryWorld, world: rt.RtWorld
) -> None:
    adopt(registry, PROJECT, "1.0.0")
    publish(registry, "1.1.0")  # newer, not adopted
    traveler = world.traveler(route_package=NAME)
    assert stored(world, traveler) == FIRST
    said = world.scalar(
        "SELECT payload FROM events WHERE stream_id = :i AND event_type = 'Traveler.Created'",
        i=traveler,
    )
    payload = json.loads(said) if isinstance(said, str) else said
    assert payload["route_package"] == FIRST


@pytest.mark.parametrize("package", [FIRST, SECOND, f"{NAME}@", "co.other@9.9.9"])
def test_a_name_with_a_version_is_refused(
    registry: RegistryWorld, world: rt.RtWorld, package: str
) -> None:
    adopt(registry, PROJECT, "1.0.0")
    no_traveler(world, e.MSG_PACKAGE_VERSION, world.scope_item(), package)


def test_an_unadopted_package_is_refused_for_a_scope_item(
    registry: RegistryWorld, world: rt.RtWorld
) -> None:
    item = world.scope_item()
    no_traveler(world, e.MSG_ROUTE_NOT_IN_FORCE, item, NAME)
    adopt(registry, OTHER, "1.0.0")
    no_traveler(world, e.MSG_ROUTE_NOT_IN_FORCE, item, NAME)
    adopt(registry, PROJECT, "1.0.0")
    assert world.traveler(item=item, route_package=NAME)


def test_an_unadopted_package_is_refused_for_a_modules_subject(
    registry: RegistryWorld,
    demo: rt.RtWorld,  # noqa: F811
) -> None:
    thing = make_thing(demo)
    no_traveler(demo, e.MSG_ROUTE_NOT_IN_FORCE, thing, NAME)
    adopt(registry, PROJECT, "1.0.0")
    no_traveler(demo, e.MSG_NOT_FOR_SUBJECT, thing, NAME)  # past the adoption check


def test_a_pending_proposal_of_the_old_form_fails_on_accept(
    registry: RegistryWorld, world: rt.RtWorld
) -> None:
    """One filed before the flip: ``propose`` stores it as the old dry run did."""
    adopt(registry, PROJECT, "1.0.0")
    item = world.scope_item()
    with open_uow(world.db) as uow:
        accounts.create_account(
            uow,
            username="planner",
            display_name="Planner",
            kind="agent",
            roles=["user"],
            password=None,
            by="svc:test",
        )
    world.grant("planner", "route", "user")
    command = CreateTraveler(
        actor="agent:planner",
        source="mcp:planner",
        scope=SCOPE,
        subject_id=item,
        route_package=FIRST,
        route_id="concrete-pour",
        route_version=1,
    )
    with open_uow(world.db) as uow:
        filed = proposals.propose(
            uow, tool="propose_traveler", agent="agent:planner", command=command, summary="pour"
        )
    done = proposals.accept_or_fail(
        lambda readonly=False: open_uow(world.db, readonly=readonly),
        proposal_id=filed.proposal_id,
        by="user:uma",
    )
    # a module's text is not stored on the proposal (ADR-0016): the class and a fixed sentence
    assert done.status == "failed"
    assert done.reason == "RouteRuleError: the module refused the command"
    assert world.count("cur_route_traveler") == 0


@pytest.mark.parametrize("held", ["older", "unadopted"])
def test_a_running_traveler_keeps_its_version_and_still_runs(
    registry: RegistryWorld, world: rt.RtWorld, held: str
) -> None:
    adopt(registry, PROJECT, "1.0.0")
    traveler = world.traveler(route_package=NAME)
    publish_second(registry)
    if held == "older":
        adopt(registry, PROJECT, "1.1.0")
        assert adopted_package(SCOPE, NAME) == SECOND
    else:  # a traveler made before the flip on a package its project never adopted
        with open_uow(world.db) as uow:
            uow.conn().execute(text("DELETE FROM cur_schemareg_adoption"))
        refused(SCOPE)
    world.step("rob", traveler, "formwork")
    confirm(world, "con", traveler, "formwork")
    world.call(
        "con", "WaiveStep", traveler_id=traveler, step_key="embeds", attempt=1, reason="none here"
    )
    assert stored(world, traveler) == FIRST
    # Q24: with nothing adopted a reconfigure stays on the pinned package
    older = held == "older"
    act(world, traveler, target=2 if older else 1)
    assert stored(world, traveler) == (SECOND if older else FIRST)
    result_on_gate(world, traveler)  # the hold step is done by its inspection
    world.call("con", "VerifyInspection", inspection=world.gate_inspection(traveler))
    for key in ("rebar", "pour", "cure", "slump"):
        if key in {k for k, _ in world.step_rows(traveler)}:
            world.call(
                "con", "WaiveStep", traveler_id=traveler, step_key=key, attempt=1, reason="done"
            )
    assert world.state_of(traveler, "Open") == "Complete"
