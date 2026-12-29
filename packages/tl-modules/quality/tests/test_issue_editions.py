"""The editions of the shipped quality routes are published one over another (P2-QUAL SR2b, F1)."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml
from test_calibration_block import calibrate, fail, instrument
from test_issue_commands import raise_issue, row, schema_dir, traveler_of
from test_issue_hold import FIXTURES, make_world
from test_issue_step_acts import Site
from tl_adapters.db import DbTarget, open_uow, rebuild_projections
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_mod_assign.testing import RtWorld
from tl_mod_forms.errors import FormTemplateError
from tl_mod_quality.testing import PACKAGE
from tl_mod_schemareg.handlers.adoption import AdoptSchemaPackage
from tl_mod_schemareg.handlers.packages import (
    AnalyseSchemaPackage,
    ApproveSchemaPackage,
    DraftSchemaPackage,
    PublishSchemaPackage,
    SubmitSchemaPackage,
)
from tl_mod_schemareg.source import LedgerRegistrySource
from tl_mod_schemareg.testing import ADMIN, RegistryWorld
from tl_testkit.quality.punch_world import SCOPE

__all__ = ["schema_dir"]

ROUTES = "co.acme.quality-routes"
PROJECT = SCOPE.removeprefix("project:")
TEMPLATES = (
    "SELECT t.id, t.form_code, t.template_version, t.package_version, r.status "
    "FROM cur_forms_template t JOIN cur_core_record r ON r.id = t.id "
    "WHERE t.package_id = 'co.acme.quality-routes' ORDER BY t.form_code, t.template_version"
)


def edition(version: str) -> Path:
    return FIXTURES / "packages" / f"{ROUTES}@{version}.yaml"


@pytest.fixture
def ledger(
    new_db: Callable[[], DbTarget], schema_dir: Path
) -> Iterator[tuple[RtWorld, RegistryWorld]]:
    """The route world, with the registry of its ledger in the schema provider."""
    (schema_dir / f"{PACKAGE}.yaml").unlink()
    provider = DirectorySchemaProvider(schema_dir)
    world = make_world(new_db())
    provider.attach_registry(
        LedgerRegistrySource(lambda readonly=False: open_uow(world.db, readonly=readonly), ttl=0)
    )
    with use_provider(provider):
        yield world, RegistryWorld(world.db)


def publish(registry: RegistryWorld, content: str) -> None:
    package_id = registry.do(DraftSchemaPackage, content=content).stream_id
    registry.do(AnalyseSchemaPackage, package_id=package_id)
    registry.do(SubmitSchemaPackage, package_id=package_id)
    registry.do(ApproveSchemaPackage, ADMIN, package_id=package_id)
    registry.do(PublishSchemaPackage, ADMIN, package_id=package_id)


def adopt(registry: RegistryWorld, version: str) -> None:
    publish(registry, edition(version).read_text("utf-8"))
    registry.do(AdoptSchemaPackage, ADMIN, project=PROJECT, package=ROUTES, version=version)


class PublishedSite(Site):
    """A ``Site`` whose forms are the templates the publications wrote."""

    def __init__(self, world: RtWorld, tmp: Path, version: str) -> None:
        super().__init__(world, tmp, edition(version))

    def template(self, code: str, **more: Any) -> str:
        found = [r for r in self.world.rows(TEMPLATES) if r["form_code"] == code]
        return str(found[-1]["id"]) if found else ""


NCR_KEYS = ("disposition", "client-concurrence", "correct", "verify", "close")


@pytest.mark.parametrize("editions", [("1.0.0", "1.1.0", "1.2.0"), ("1.0.0", "1.2.0")])
def test_each_edition_is_published_and_adopted_over_the_one_before(
    ledger: tuple[RtWorld, RegistryWorld], tmp_path: Path, editions: tuple[str, ...]
) -> None:
    world, registry = ledger
    adopt(registry, editions[0])
    before = {r["form_code"]: r["id"] for r in world.rows(TEMPLATES)}
    ncr = raise_issue(world, "ncr")
    route = traveler_of(world, ncr)
    site = PublishedSite(world, tmp_path, editions[0])
    site.pass_step(ncr, "disposition")

    for version in editions[1:]:
        adopt(registry, version)

    rows = world.rows(TEMPLATES)
    # one Published template for each code, and the ones of the first edition are untouched
    assert len(rows) == len({r["form_code"] for r in rows})
    assert {r["status"] for r in rows} == {"Published"}
    assert {r["form_code"]: r["id"] for r in rows if r["form_code"] in before} == before
    assert {r["package_version"] for r in rows if r["form_code"] in before} == {"1.0.0"}

    site = PublishedSite(world, tmp_path, editions[-1])
    for key in NCR_KEYS[1:]:
        if key in world.views(route, "con") and site.state(ncr, key) == "ready":
            site.pass_step(ncr, key)
    assert traveler_of(world, ncr) == route
    assert row(world, ncr)["issue_status"] == "Closed"

    deficiency = raise_issue(world, "deficiency")
    assert traveler_of(world, deficiency)
    item = instrument(world)
    calibrate(world, item, -30)
    fail(world, item)
    found = world.rows("SELECT id FROM cur_quality_issue WHERE issue_type = 'calibration'")
    assert len(found) == 1 and traveler_of(world, found[0]["id"])

    tables = ("cur_core_record", "cur_forms_template", "cur_quality_issue", "cur_route_traveler")

    def snapshot() -> dict[str, list[str]]:
        return {
            t: sorted(
                json.dumps(r, sort_keys=True, default=str) for r in world.rows(f"SELECT * FROM {t}")
            )
            for t in tables
        }

    live = snapshot()
    rebuild_projections(world.db)
    assert snapshot() == live


def test_a_changed_form_at_the_same_version_is_refused(
    ledger: tuple[RtWorld, RegistryWorld],
) -> None:
    world, registry = ledger
    adopt(registry, "1.0.0")
    data: dict[str, Any] = yaml.safe_load(edition("1.1.0").read_text("utf-8"))
    data["forms"][0]["fields"][0]["text"] = "Decision taken"
    events = registry.scalar("SELECT COUNT(*) FROM events")
    with pytest.raises(FormTemplateError) as caught:
        publish(registry, yaml.safe_dump(data, sort_keys=False))
    code = data["forms"][0]["form_code"]
    assert f"form {code}: version 1 does not follow the version held" in str(caught.value)
    assert len(world.rows(TEMPLATES)) == 7
    # the draft, analysis, submission and approval stand; the publication wrote nothing
    assert int(registry.scalar("SELECT COUNT(*) FROM events")) > int(events)
