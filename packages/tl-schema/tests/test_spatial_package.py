"""The ``tl.spatial@1.0.0`` package and its ``xref`` property set (P2-MOD2 S1)."""

from __future__ import annotations

from pathlib import Path

import pytest
from tl_schema.compose import compose
from tl_schema.generators.promoted import column_ddl, promoted_columns
from tl_schema.registry import PackageRegistry, load_package

FIXTURES = Path(__file__).resolve().parents[3] / "schema" / "fixtures"
FILE = FIXTURES / "tl.spatial@1.0.0.yaml"
SIX = {
    "requisitions.LaborRequisition",
    "requisitions.MaterialRequisition",
    "requisitions.GeneralRequisition",
    "quality.PunchItem",
    "correspondence.TechnicalItem",
    "quality.Inspection",
}
PROMOTED = {
    "pset__xref__kind": "string",
    "pset__xref__document_id": "string",
    "pset__xref__revision_id": "string",
    "pset__xref__scope_id": "string",
    "pset__xref__viewpoint_id": "string",
    "pset__xref__page": "integer",
}


def test_the_package_parses_and_its_file_name_matches() -> None:
    doc = load_package(FILE)
    assert (doc.package, doc.version, doc.kind) == ("tl.spatial", "1.0.0", "company")
    assert list(doc.psets) == ["xref"]
    assert list(doc.psets["xref"].properties) == [
        "kind", "document_id", "revision_id", "scope_id", "viewpoint_id", "page", "fragment",
        "location_text",
    ]  # fmt: skip


@pytest.mark.parametrize("scope", ["company", "project:P123", "project:P1"])
def test_xref_is_on_exactly_the_six_types_in_every_scope_by_default(scope: str) -> None:
    registry = PackageRegistry.from_directory(FIXTURES)
    schema = compose(registry.adopted(scope), scope)
    assert set(schema.psets["xref"].applies_to) == SIX
    assert {p.name for p in schema.psets_for("requisitions.WorkOrder")} & {"xref"} == set()
    assert {p.name for p in schema.psets_for("core.Record")} & {"xref"} == set()
    for record_type in SIX:
        assert "xref" in {p.name for p in schema.psets_for(record_type)}


def test_a_second_company_package_composes_beside_engineering_and_awp() -> None:
    registry = PackageRegistry.from_directory(FIXTURES)
    registry.add(load_package(FIXTURES / "packages" / "co.acme.awp@1.1.0.yaml"))
    registry.check()
    schema = compose(registry.adopted("company"), "company")
    assert {"xref", "valve_data", "provenance"} <= set(schema.psets)
    assert [d.package for d in registry.adopted("company")] == [
        "co.acme.awp", "co.acme.engineering", "tl.spatial",
    ]  # fmt: skip


def test_the_six_id_like_fields_are_promoted_and_the_two_texts_are_not() -> None:
    schema = compose(PackageRegistry.from_directory(FIXTURES).adopted("company"), "company")
    columns = {c.name: c.linkml_type for c in promoted_columns(schema) if c.pset == "xref"}
    assert columns == PROMOTED
    xref = schema.psets["xref"]
    assert not xref.properties["fragment"].materialize
    assert not xref.properties["location_text"].materialize
    for column in promoted_columns(schema):
        if column.pset == "xref":
            statements = column_ddl(column, "sqlite")
            assert statements[1].startswith("CREATE INDEX IF NOT EXISTS")  # an indexed read


def test_the_bounds_the_package_states() -> None:
    schema = compose(PackageRegistry.from_directory(FIXTURES).adopted("company"), "company")
    props = schema.psets["xref"].properties
    assert [v.code for v in props["kind"].enum_values or []] == ["model", "drawing"]
    assert props["kind"].value_list_policy == "closed"
    assert (props["page"].kind, props["page"].minimum, props["page"].maximum) == ("int", 1, 9999)
    assert props["fragment"].pattern == "^[\\s\\S]{0,6000}$"
    assert props["location_text"].pattern == "^[\\s\\S]{0,200}$"
