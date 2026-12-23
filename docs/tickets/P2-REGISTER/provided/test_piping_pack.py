"""The piping pack 1.0.0 is the data of the ticket, and it works (P2-REGISTER T02a).

It publishes through the schema registry, project P200 adopts it, and ``CreateItem`` makes a line,
an isometric, a spool and field welds from it.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from tl_adapters.db import DbTarget, create_schema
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
from tl_schema.lint import lint_documents
from tl_schema.packages import PackageDoc

REPO = Path(__file__).resolve().parents[4]
NAME = "co.acme.techreg.piping"
PACK = f"{NAME}@1.0.0"
PATH = REPO / "dev" / "seed" / "demo_project" / "data" / f"{PACK}.yaml"
P200 = "project:P200"

EXPECTED: dict[str, Any] = yaml.safe_load("""
package: co.acme.techreg.piping
version: 1.0.0
kind: company
title: Acme piping pack
description: Item types and property sets for lines, isometrics, spools and welds.

code_lists:
  WeldType:
    description: How the two parts of a weld joint are joined.
    value_list_policy: closed
    values:
      - {code: BW, label: Butt weld}
      - {code: SW, label: Socket weld}
      - {code: FILLET, label: Fillet weld}
      - {code: BRANCH, label: Branch weld}
  WeldLocation:
    description: Where a weld is made, in the fabrication shop or on site.
    value_list_policy: closed
    values:
      - {code: shop, label: Shop}
      - {code: field, label: Field}

psets:
  piping_line:
    label: Line data
    description: Design data of a piping line.
    applies_to: [techreg.Item]
    enforcement: required
    adoption: mandatory
    custom_section: {allowed: false}
    properties:
      class:
        label: Piping class
        description: Piping material class of the line, as the line list names it.
        range: string
      size:
        label: Line size
        description: Nominal pipe size of the line in inches.
        range: decimal
        unit: {ucum: "[in_i]"}
        minimum: 0.25
        maximum: 144
      service:
        label: Service
        description: What the line carries or does in the process.
        range: string
      fluid_code:
        label: Fluid code
        description: Short code of the fluid in the line, as used in the line number.
        range: string
  weld:
    label: Weld data
    description: Design data of one weld joint.
    applies_to: [techreg.Item]
    enforcement: required
    adoption: mandatory
    custom_section: {allowed: false}
    properties:
      size_in:
        label: Weld size
        description: Nominal pipe size at the weld in inches.
        range: decimal
        unit: {ucum: "[in_i]"}
        minimum: 0.25
        maximum: 144
      schedule:
        label: Pipe schedule
        description: Wall thickness schedule of the pipe at the weld.
        range: string
      weld_type:
        label: Weld type
        description: How the two parts of the joint are joined.
        range: WeldType
      shop_or_field:
        label: Shop or field
        description: Whether the weld is made in the shop or on site.
        range: WeldLocation
      pwht_required:
        label: Heat treatment required
        description: Whether the weld needs heat treatment after welding.
        range: bool

techreg.item_types:
  - key: piping.line
    label: Line
    parents: []
    numbering: {rule: external, pattern: line-number}
    required_psets: [piping_line]
    credit: {unit: count}
  - key: piping.iso
    label: Isometric
    parents: [piping.line]
    numbering: {rule: external}
    credit: {unit: count}
  - key: piping.spool
    label: Spool
    parents: [piping.iso]
    numbering: {rule: composed, local: spool_no}
    credit: {unit: count}
  - key: piping.weld
    label: Weld
    parents: [piping.iso, piping.spool]
    numbering: {rule: composed, local: weld_no, field: allocated}
    required_psets: [weld]
    credit: {unit: inch-dia, from: psets.weld.size_in}
    model_map: {property: Pset_Throughline.WeldNumber}
""")


def _data() -> dict[str, Any]:
    return dict(yaml.safe_load(PATH.read_text("utf-8")))


@pytest.fixture
def db(new_db: Callable[[], DbTarget]) -> DbTarget:
    target = new_db()
    create_schema(target)
    return target


def test_the_file_is_the_ticket_content() -> None:
    assert _data() == EXPECTED


def test_the_pack_has_no_route_no_optional_set_and_no_lint_issue() -> None:
    data = _data()
    assert "routes" not in data
    assert all("route" not in item for item in data["techreg.item_types"])
    for item in data["techreg.item_types"]:
        for name in item.get("required_psets", []):
            assert data["psets"][name]["adoption"] != "optional"
            assert "techreg.Item" in data["psets"][name]["applies_to"]
    for pset in data["psets"].values():
        assert "techreg.Item" in pset["applies_to"]
        for prop in pset["properties"].values():
            assert not prop.get("required") and not prop.get("required_in_states")
    assert lint_documents([PackageDoc.model_validate(data)]) == []


def test_the_pack_is_not_a_schema_fixture() -> None:
    assert list((REPO / "schema" / "fixtures").rglob("*techreg.piping*")) == []


def test_p200_adopts_the_pack_and_creates_items_from_it(
    db: DbTarget, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(testing, "SCOPE", P200)
    registry = RegistryWorld(db)
    with registry.installed():
        package_id = registry.do(DraftSchemaPackage, content=PATH.read_text("utf-8")).stream_id
        registry.do(AnalyseSchemaPackage, package_id=package_id)
        registry.do(SubmitSchemaPackage, package_id=package_id)
        registry.do(ApproveSchemaPackage, ADMIN, package_id=package_id)
        registry.do(PublishSchemaPackage, ADMIN, package_id=package_id, auto_adopt=False)
        registry.do(AdoptSchemaPackage, ADMIN, project="P200", package=NAME, version="1.0.0")

        people = testing.ItemWorld(db)
        people.people()

        def make(item_type: str, **fields: Any) -> Any:
            return people.create("uma", item_type=item_type, pack=PACK, **fields)

        line_values = {"class": "A1A", "size": 6, "service": "Crude feed", "fluid_code": "P"}
        line = make("piping.line", key='6"-P-200-1045-A1A', values={"piping_line": line_values})
        iso = make("piping.iso", key="200-1045-01", parent_id=line.stream_id)
        spool = make(
            "piping.spool",
            key="200-1045-01-S01",
            local_no="S01",
            parent_id=iso.stream_id,
        )
        weld_values = {
            "size_in": 6,
            "schedule": "40",
            "weld_type": "BW",
            "shop_or_field": "field",
            "pwht_required": False,
        }
        first = make("piping.weld", parent_id=iso.stream_id, values={"weld": weld_values})
        second = make("piping.weld", parent_id=spool.stream_id, values={"weld": weld_values})

        assert first.key == "200-1045-01-FW01"
        assert second.key == "200-1045-01-S01-FW01"
        row = people.item_row(first.stream_id)
        assert (row["credit_qty"], row["credit_unit"]) == ("6", "inch-dia")
        assert people.item_row(line.stream_id)["credit_unit"] == "count"
        written = people.rows(
            "SELECT payload FROM events WHERE stream_id IN (:a, :b) "
            "AND event_type = 'Pset.ValuesSet'",
            a=line.stream_id,
            b=first.stream_id,
        )
        assert len(written) == 2
        for event in written:
            raw = event["payload"]
            payload = json.loads(raw) if isinstance(raw, str) else raw
            assert payload["conformance"] == "ok"
