"""Two versions of one pack in one project (P2-REGISTER S6d): items made at ``@1.0.0``, then
``@1.1.0`` adopted, read through the adopted rules."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from tl_adapters.db import open_uow
from tl_mod_schemareg import analysis
from tl_mod_schemareg.handlers.adoption import AdoptSchemaPackage
from tl_mod_schemareg.handlers.packages import (
    AnalyseSchemaPackage,
    ApproveSchemaPackage,
    DraftSchemaPackage,
    PublishSchemaPackage,
    SubmitSchemaPackage,
)
from tl_mod_schemareg.testing import ADMIN, RegistryWorld
from tl_mod_techreg.rules import AdoptedPackRules, CreditRule, ItemTypeRule, NumberingRule
from tl_mod_techreg.testing import ItemWorld, use_rules
from tl_testkit.quality.punch_world import SCOPE

from .pack_data import NAME, pack, text_of

OLD = f"{NAME}@1.0.0"
NEW = f"{NAME}@1.1.0"
#: A pack name the project has nothing of.
GONE = "co.test.gone@1.0.0"
PROJECT = SCOPE.removeprefix("project:")


def _adopt(registry: RegistryWorld, data: dict[str, Any]) -> None:
    package_id = registry.do(DraftSchemaPackage, content=text_of(data)).stream_id
    registry.do(AnalyseSchemaPackage, package_id=package_id)
    registry.do(SubmitSchemaPackage, package_id=package_id)
    registry.do(ApproveSchemaPackage, ADMIN, package_id=package_id)
    registry.do(PublishSchemaPackage, ADMIN, package_id=package_id, auto_adopt=False)
    _take(registry, str(data["version"]))


def _take(registry: RegistryWorld, version: str) -> None:
    with open_uow(registry.db, readonly=True) as uow:
        report, _before, _after = analysis.project_impact(uow.conn(), PROJECT, NAME, version)
    registry.do(
        AdoptSchemaPackage, ADMIN, project=PROJECT, package=NAME, version=version,
        impact_sha256=report.digest,
    )  # fmt: skip


def _version(version: str, **change: str) -> dict[str, Any]:
    """The pack at ``version``, ``pack_weld`` with a length too. ``change`` replaces of the weld
    type: ``unit``, ``source`` (a property of ``pack_weld``; ``""`` for none) and ``numbering``
    (``external``)."""
    data = pack(version)
    data["psets"]["pack_weld"]["properties"]["len_m"] = {
        "label": "Length",
        "description": "Weld length.",
        "range": "decimal",
    }
    weld_type = data["techreg.item_types"][1]
    if "unit" in change:
        weld_type["credit"]["unit"] = change["unit"]
    if change.get("source") == "":
        del weld_type["credit"]["from"]
    elif "source" in change:
        weld_type["credit"]["from"] = f"psets.pack_weld.{change['source']}"
    if change.get("numbering") == "external":
        weld_type["numbering"] = {"rule": "external"}
    return data


@contextmanager
def adopted(world: ItemWorld, **first: str) -> Iterator[RegistryWorld]:
    """``@1.0.0`` published and adopted, the rules read from the adopted pack."""
    registry = RegistryWorld(world.db)
    with registry.installed(), use_rules(AdoptedPackRules()):
        _adopt(registry, _version("1.0.0", **first))
        yield registry


def upgrade(registry: RegistryWorld, *, drop: str | None = None, **change: str) -> None:
    """Adopt ``@1.1.0``: the same types (or without the type ``drop``), with ``change`` as
    ``_version`` takes it."""
    data = _version("1.1.0", **change)
    data["techreg.item_types"] = [t for t in data["techreg.item_types"] if t["key"] != drop]
    _adopt(registry, data)


def go_back(registry: RegistryWorld) -> None:
    """Adopt ``@1.0.0`` again."""
    _take(registry, "1.0.0")


def line(world: ItemWorld) -> str:
    made = world.create("uma", item_type="piping.line", pack=OLD, key="6-P-200")
    return str(made.stream_id)


def weld(world: ItemWorld, parent: str, pack_name: str = OLD) -> str:
    made = world.create(
        "uma", item_type="piping.weld", pack=pack_name, parent_id=parent,
        values={"pack_weld": {"size_in": 6}},
    )  # fmt: skip
    return str(made.stream_id)


_FIXED = (
    ItemTypeRule(
        "piping.weld",
        ("piping.line",),
        NumberingRule("composed", field="allocated"),
        credit=CreditRule("inch-dia", "psets.pack_weld.size_in"),
    ),
)


def weld_of_a_gone_pack(world: ItemWorld, parent: str) -> str:
    """A weld whose pack name is not in force (made under fixed rules that do not ask)."""
    with use_rules(_FIXED):
        return weld(world, parent, GONE)
