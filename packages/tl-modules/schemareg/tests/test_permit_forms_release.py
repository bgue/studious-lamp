"""A pack release with one precaution fewer is not adopted by itself (P2-SITEFORMS-S15): the
project keeps the old forms until an administrator reads the impact report, and a permit already
requested keeps the old precaution list after that too (it is pinned to its package version)."""

from __future__ import annotations

import copy
from datetime import timedelta
from typing import Any

import pytest
import yaml
from tl_adapters.db import DbTarget, open_uow
from tl_mod_permits.errors import PermitBlockedError, PermitRuleError
from tl_mod_permits.guards import row_rule
from tl_mod_permits.handlers import common as common_handlers
from tl_mod_permits.handlers import permit as permit_handlers
from tl_mod_permits.handlers.permit import MSG_UNKNOWN_PRECAUTION
from tl_mod_schemareg import analysis
from tl_mod_schemareg.errors import ImpactReviewRequiredError
from tl_mod_schemareg.handlers.adoption import AdoptSchemaPackage
from tl_mod_schemareg.handlers.packages import (
    AnalyseSchemaPackage,
    ApproveSchemaPackage,
    DraftSchemaPackage,
    PublishSchemaPackage,
    SubmitSchemaPackage,
)
from tl_mod_schemareg.testing import ADMIN, RegistryWorld
from tl_testkit.permits.permit_world import ALL_TICKS, PACKAGE, SHIPPED, World, pack_text

CHECKS = "ptw-hot-work-checks"
DROPPED = "fire_watch"


def _publish(world: RegistryWorld, content: str, *, auto_adopt: bool = False) -> None:
    package_id = world.do(DraftSchemaPackage, content=content).stream_id
    world.do(AnalyseSchemaPackage, package_id=package_id)
    world.do(SubmitSchemaPackage, package_id=package_id)
    world.do(ApproveSchemaPackage, ADMIN, package_id=package_id)
    world.do(PublishSchemaPackage, ADMIN, package_id=package_id, auto_adopt=auto_adopt)


def _one_precaution_fewer() -> str:
    data: dict[str, Any] = copy.deepcopy(yaml.safe_load(pack_text(SHIPPED)))
    data["version"] = "1.1.0"
    for form in data["forms"]:
        form["version"] = 2
    checks = next(f for f in data["forms"] if f["form_code"] == CHECKS)
    checks["fields"] = [f for f in checks["fields"] if f["id"] != DROPPED]
    return yaml.safe_dump(data, sort_keys=False)


def _adopted_version(world: RegistryWorld) -> str:
    row = world.adoption("P123", PACKAGE)
    assert row is not None
    return row.version


def _precautions(permits: World, permit: str) -> list[str]:
    """The precaution ids the permit offers at issue."""
    return [p.id for p in row_rule(permits.row(permit)).precautions]


@pytest.fixture
def permits(db: DbTarget, world: RegistryWorld, monkeypatch: pytest.MonkeyPatch) -> World:
    """The permit people on the registry's ledger, reading its provider, with a fixed clock."""
    made = World(db, provider=world.provider)
    made.people()
    monkeypatch.setattr(permit_handlers, "now", lambda: made.at)
    monkeypatch.setattr(common_handlers, "now", lambda: made.at)
    return made


def test_a_release_with_a_dropped_precaution_waits_for_the_administrator(
    world: RegistryWorld, permits: World
) -> None:
    old_ticks = ALL_TICKS["hot_work"]
    new_ticks = [t for t in old_ticks if t != DROPPED]
    _publish(world, pack_text(SHIPPED))
    world.do(AdoptSchemaPackage, ADMIN, project="P123", package=PACKAGE, version="1.0.0")
    first = permits.approved("hot_work")

    _publish(world, _one_precaution_fewer(), auto_adopt=True)
    assert _adopted_version(world) == "1.0.0"
    with pytest.raises(ImpactReviewRequiredError):
        world.do(AdoptSchemaPackage, ADMIN, project="P123", package=PACKAGE, version="1.1.0")
    assert _adopted_version(world) == "1.0.0"
    with open_uow(world.db, readonly=True) as uow:
        report, _before, _after = analysis.project_impact(uow.conn(), "P123", PACKAGE, "1.1.0")
    world.do(
        AdoptSchemaPackage,
        ADMIN,
        project="P123",
        package=PACKAGE,
        version="1.1.0",
        impact_sha256=report.digest,
    )
    assert _adopted_version(world) == "1.1.0"

    # the permit requested before keeps the old list, at the offer and at issue
    assert _precautions(permits, first) == old_ticks
    permits.at += timedelta(minutes=1)
    permits.gas_test(first)
    with pytest.raises(PermitBlockedError, match=f"precaution_unticked:{DROPPED}"):
        permits.issue(first, precautions=new_ticks)
    permits.issue(first, precautions=old_ticks)
    assert permits.state(first) == "Active"

    second = permits.approved("hot_work")
    assert _precautions(permits, second) == new_ticks
    permits.gas_test(second)
    with pytest.raises(PermitRuleError, match=MSG_UNKNOWN_PRECAUTION):
        permits.issue(second, precautions=old_ticks)
    permits.issue(second, precautions=new_ticks)
    assert permits.state(second) == "Active"
