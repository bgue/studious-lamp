"""``adopted_package`` (ticket S8a, ADR-0070 d6): the version of a route package a scope has in
force, answered through the registry."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from tl_adapters.db import DbTarget, create_schema
from tl_mod_assign import testing as rt
from tl_mod_route import errors as e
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
