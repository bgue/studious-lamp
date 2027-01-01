"""Route packages published through the registry and travelers on them, for the impact tests
(P2-READY S5). ``co.acme.routes`` 1.0.0 is adopted by the project; a later edition is published and
not adopted, so ``project_impact`` reads what adopting it would do."""

from __future__ import annotations

import copy
from collections.abc import Callable
from typing import Any

import yaml
from tl_adapters.db import open_uow
from tl_mod_assign import testing as rt
from tl_mod_engineering.handlers.tags import CreateTag, handle_create_tag
from tl_mod_schemareg import analysis
from tl_mod_schemareg.handlers.adoption import AdoptSchemaPackage
from tl_mod_schemareg.handlers.packages import (
    AnalyseSchemaPackage,
    ApproveSchemaPackage,
    DraftSchemaPackage,
    PublishSchemaPackage,
    SubmitSchemaPackage,
)
from tl_mod_schemareg.impact_types import ImpactReport
from tl_mod_schemareg.testing import ADMIN, RegistryWorld
from tl_testkit.quality.punch_world import SCOPE

NAME = "co.acme.routes"
PROJECT = SCOPE.removeprefix("project:")
ITEM_ROUTE = "concrete-pour"

Edit = Callable[[list[dict[str, Any]]], None]


def publish(registry: RegistryWorld, version: str, edit: Edit | None = None, *, tag: bool) -> None:
    """``co.acme.routes`` 1.0.0 under ``version``, its route list changed by ``edit``. With ``tag``
    the route applies to tags, so work follows its highest version; else to scope items."""
    path = rt.FIXTURES / "packages" / f"{NAME}@1.0.0.yaml"
    data: dict[str, Any] = yaml.safe_load(path.read_text("utf-8"))
    data["version"] = version
    if tag:
        data["routes"][0]["applies_to"] = {"record_type": "engineering.Tag"}
    if edit is not None:
        edit(data["routes"])
    content = yaml.safe_dump(data, sort_keys=False)
    package_id = registry.do(DraftSchemaPackage, content=content).stream_id
    registry.do(AnalyseSchemaPackage, package_id=package_id)
    registry.do(SubmitSchemaPackage, package_id=package_id)
    registry.do(ApproveSchemaPackage, ADMIN, package_id=package_id)
    registry.do(PublishSchemaPackage, ADMIN, package_id=package_id, auto_adopt=False)


def add_version(routes: list[dict[str, Any]]) -> None:
    second = copy.deepcopy(routes[0])
    second["version"] = 2
    routes.append(second)


def reword(routes: list[dict[str, Any]]) -> None:
    routes[0]["steps"][0]["instruction"] = "Do it the new way."


def replace_version(routes: list[dict[str, Any]]) -> None:
    """Version 2 in the place of version 1."""
    routes[0]["version"] = 2


def adopt(registry: RegistryWorld, version: str, **more: Any) -> None:
    registry.do(AdoptSchemaPackage, ADMIN, project=PROJECT, package=NAME, version=version, **more)


def started(registry: RegistryWorld, *, tag: bool) -> rt.RtWorld:
    """The route people, with 1.0.0 published and adopted."""
    publish(registry, "1.0.0", tag=tag)
    adopt(registry, "1.0.0")
    world = rt.RtWorld(registry.db)
    world.people()
    world.editions()
    return world


def tag_traveler(world: rt.RtWorld, number: int, **more: Any) -> str:
    cmd = CreateTag(
        actor="user:uma",
        source="test",
        scope=SCOPE,
        number=f"47-P-{number:04d}",
        class_code="Pump",
    )
    with open_uow(world.db) as uow:
        tag = str(handle_create_tag(uow, cmd).stream_id)
    return world.traveler(item=tag, **more)


def impact(registry: RegistryWorld, version: str) -> ImpactReport:
    with open_uow(registry.db, readonly=True) as uow:
        report, _before, _after = analysis.project_impact(uow.conn(), PROJECT, NAME, version)
    return report


def routes_of(report: ImpactReport) -> list[tuple[str, str, int | None]]:
    return [(e.target, e.change, e.count) for e in report.entries if e.target.startswith("routes.")]
