"""The import maps and sample files a new user of the piping register starts from (T02b).

The files of ``dev/seed`` are read by the import's own reader and applied on a fresh ledger in
which project P200 adopts the piping pack 1.0.0 through the schema registry.
"""

from __future__ import annotations

import csv
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core import confidentiality as cf
from tl_core.kit.errors import KitRuleError
from tl_mod_schemareg.handlers.adoption import AdoptSchemaPackage
from tl_mod_schemareg.handlers.packages import (
    AnalyseSchemaPackage,
    ApproveSchemaPackage,
    DraftSchemaPackage,
    PublishSchemaPackage,
    SubmitSchemaPackage,
)
from tl_mod_schemareg.testing import ADMIN, RegistryWorld
from tl_mod_techreg import testing
from tl_mod_techreg.handlers.imports import make_plan
from tl_mod_techreg.imports.mapping import parse_mapping
from tl_mod_techreg.imports.plan import Plan
from tl_mod_techreg.imports.reading import read_file

REPO = Path(__file__).resolve().parents[4]
SEED = REPO / "dev" / "seed"
NAME = "co.acme.techreg.piping"
PACK = f"{NAME}@1.0.0"
P200 = "project:P200"

LINES = ("register-piping-lines", "p200-line-list")
ISOS = ("register-piping-isos", "p200-iso-list")
REV_C = ("register-piping-welds", "p200-weld-list-rev-c")
REV_D = ("register-piping-welds", "p200-weld-list-rev-d")


@pytest.fixture
def db(new_db: Callable[[], DbTarget]) -> DbTarget:
    target = new_db()
    create_schema(target)
    return target


@pytest.fixture
def people(db: DbTarget, monkeypatch: pytest.MonkeyPatch) -> Iterator[testing.ItemWorld]:
    """P200 of a fresh ledger with the pack adopted, and the people of the register tests."""
    monkeypatch.setattr(testing, "SCOPE", P200)
    registry = RegistryWorld(db)
    path = SEED / "demo_project" / "data" / f"{PACK}.yaml"
    with registry.installed():
        package_id = registry.do(DraftSchemaPackage, content=path.read_text("utf-8")).stream_id
        registry.do(AnalyseSchemaPackage, package_id=package_id)
        registry.do(SubmitSchemaPackage, package_id=package_id)
        registry.do(ApproveSchemaPackage, ADMIN, package_id=package_id)
        registry.do(PublishSchemaPackage, ADMIN, package_id=package_id, auto_adopt=False)
        registry.do(AdoptSchemaPackage, ADMIN, project="P200", package=NAME, version="1.0.0")
        world = testing.ItemWorld(db)
        world.people()
        yield world


def _map(name: str) -> dict[str, Any]:
    return dict(yaml.safe_load((SEED / "templates" / f"{name}.yaml").read_text("utf-8")))


def _rows(name: str) -> list[dict[str, Any]]:
    return read_file(SEED / "legacy" / f"{name}.csv")


def _plan(world: testing.ItemWorld, files: tuple[str, str]) -> Plan:
    with open_uow(world.db, readonly=True) as uow:
        with cf.use_viewer(cf.viewer_for_actor(uow.conn(), "user:con")):
            mapping = parse_mapping(_map(files[0]))
            return make_plan(uow.conn(), P200, PACK, mapping, _rows(files[1])).plan


def _apply(world: testing.ItemWorld, files: tuple[str, str], *, skip: bool = False) -> None:
    world.run(
        "con",
        "ApplyRegisterImport",
        pack=PACK,
        mapping=_map(files[0]),
        rows=_rows(files[1]),
        plan_digest=_plan(world, files).digest(),
        skip_invalid=skip,
        run=files[1],
    )


def _counts(new: int = 0, changed: int = 0, unchanged: int = 0, removed: int = 0,
            invalid: int = 0) -> dict[str, int]:  # fmt: skip
    return {
        "new": new,
        "changed": changed,
        "unchanged": unchanged,
        "removed": removed,
        "invalid": invalid,
    }


def test_lines_isos_and_welds_load_in_order_and_load_once(people: testing.ItemWorld) -> None:
    for files, size in ((LINES, 6), (ISOS, 15), (REV_C, 60)):
        plan = _plan(people, files)
        assert plan.counts() == _counts(new=size), plan.invalid
        # no key of the demo section, which the same project can hold
        assert not [row.key for row in plan.new if row.key.startswith("PL-")]
        _apply(people, files)
        assert _plan(people, files).counts() == _counts(unchanged=size)


def test_rev_d_after_rev_c_shows_what_changed(people: testing.ItemWorld) -> None:
    for files in (LINES, ISOS, REV_C):
        _apply(people, files)

    plan = _plan(people, REV_D)
    assert plan.counts() == _counts(new=2, changed=3, unchanged=56, removed=1, invalid=1)
    revised = {"revision": ["C", "D"]}
    assert {row.key: row.changes for row in plan.changed} == {
        "PG-7101-01-W02": {**revised, "psets.weld.size_in": [6, 8], "credit_qty": ["6", "8"]},
        "CW-7201-01-W01": {**revised, "psets.weld.schedule": ["40", "80"]},
        "ST-7301-02-W03": {**revised, "psets.weld.pwht_required": [False, True]},
    }
    assert [row.key for row in plan.new] == ["PG-7102-02-W05", "CW-7202-01-W05"]
    assert plan.removed == ("IA-7401-02-W04",)
    assert [row.problems for row in plan.invalid] == [("PWHT: not yes or no",)]

    with pytest.raises(KitRuleError, match="^the file has invalid rows; fix them or skip them$"):
        _apply(people, REV_D)
    _apply(people, REV_D, skip=True)
    after = _plan(people, REV_D)
    assert after.counts() == _counts(unchanged=61, removed=1, invalid=1)
    assert after.removed == plan.removed and after.invalid == plan.invalid


@pytest.mark.parametrize(("map_name", "sample"), [LINES, ISOS, REV_C, REV_D])
def test_every_column_of_a_sample_is_mapped_or_ignored(map_name: str, sample: str) -> None:
    mapping = parse_mapping(_map(map_name))
    with (SEED / "legacy" / f"{sample}.csv").open(encoding="utf-8", newline="") as handle:
        headers = next(csv.reader(handle))
    assert len(set(headers)) == len(headers)
    assert sorted(headers) == sorted([*(c.column for c in mapping.columns), *mapping.ignore])
