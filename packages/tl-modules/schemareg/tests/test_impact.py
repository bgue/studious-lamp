"""The impact report of a change of the effective schema (brief 27.4, 27.7; P1-I8-T03)."""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_core.modules import load_modules, use_modules
from tl_mod_assign.walk_world import WalkWorld
from tl_mod_schemareg import impact as impact_module
from tl_mod_schemareg.impact import impact_report
from tl_mod_schemareg.impact_types import (
    MAX_ENTRIES,
    ImpactFacts,
    ImpactReport,
    Reference,
)
from tl_mod_schemareg.testing import RegistryWorld, fixture_text, next_version
from tl_schema.compose import compose
from tl_schema.effective import EffectiveSchema
from tl_schema.registry import parse_package

# the route packages and travelers are shared with test_adoption
sys.path.insert(0, str(Path(__file__).parent))
from route_travelers import (  # noqa: E402  # pyright: ignore[reportMissingImports]
    ITEM_ROUTE,
    add_version,
    adopt,
    impact,
    publish,
    replace_version,
    reword,
    routes_of,
    started,
    tag_traveler,
)

Edit = Callable[[dict[str, Any]], None]
SIZE = "psets.valve_data.size_in"
TAG = "psets.valve_data.tag_no"


def schema_of(text: str, scope: str = "company") -> EffectiveSchema:
    return compose([parse_package(text, source="test")], scope)


def old_new(edit: Edit, scope: str = "company") -> tuple[EffectiveSchema, EffectiveSchema]:
    old = schema_of(fixture_text("co.acme.engineering"), scope)
    return old, schema_of(next_version("co.acme.engineering", "3.3.0", edit), scope)


def props(data: dict[str, Any]) -> dict[str, Any]:
    return data["psets"]["valve_data"]["properties"]


def report(edit: Edit, facts: ImpactFacts | None = None, scope: str = "company") -> ImpactReport:
    old, new = old_new(edit, scope)
    return impact_report(old, new, facts or ImpactFacts())


def entries(r: ImpactReport, section: str) -> list[tuple[str, str]]:
    return [(e.target, e.change) for e in r.entries if e.section == section]


def add_plain(data: dict[str, Any]) -> None:
    props(data)["seat_leak_class"] = {"description": "Seat leakage class.", "range": "string"}


def test_nothing_changed_touches_nothing() -> None:
    old = schema_of(fixture_text("co.acme.engineering"))
    r = impact_report(old, old, ImpactFacts(value_counts={SIZE: 40}))
    assert r.entries == () and r.changed_paths == () and r.counts == {} and not r.truncated
    assert (r.old_hash, r.new_hash, r.scope) == (old.hash, old.hash, "company")


def test_a_label_or_description_alone_is_not_a_change() -> None:
    def reword(data: dict[str, Any]) -> None:
        props(data)["tag_no"]["label"] = "Tag"
        props(data)["tag_no"]["description"] = "The instrument tag, reworded."

    r = report(reword, ImpactFacts(value_counts={TAG: 9}))
    assert r.changed_paths == () and r.entries == ()


def test_an_added_property_has_no_records_but_changes_the_views_and_the_tool_schema() -> None:
    r = report(add_plain, ImpactFacts(value_counts={"psets.valve_data.seat_leak_class": 5}))
    assert r.changed_paths == ("psets.valve_data.seat_leak_class",)
    assert entries(r, "records") == []
    assert entries(r, "views") == [("project views of company", "views_regenerated")]
    assert entries(r, "mcp_schemas") == [("core.Record tool input schema", "schema_regenerated")]
    (tool,) = [e for e in r.entries if e.section == "mcp_schemas"]
    assert tool.detail == "the input schema for core.Record changes (1 property)"
    assert r.counts == {"views": 1, "mcp_schemas": 1}


def test_a_removed_property_lists_the_records_that_hold_values() -> None:
    def remove(data: dict[str, Any]) -> None:
        del props(data)["tag_no"]

    r = report(remove, ImpactFacts(value_counts={TAG: 12}))
    assert entries(r, "records") == [(TAG, "property_removed")]
    (entry,) = [e for e in r.entries if e.section == "records"]
    assert entry.count == 12 and "12 record(s)" in entry.detail and "history" in entry.detail
    assert entries(r, "views") == [("project views of company", "views_regenerated")]


def test_a_removed_property_nobody_holds_a_value_for_lists_no_records() -> None:
    def remove(data: dict[str, Any]) -> None:
        del props(data)["tag_no"]

    assert entries(report(remove, ImpactFacts(value_counts={TAG: 0})), "records") == []
    assert entries(report(remove), "records") == []


def _retype(data: dict[str, Any]) -> None:
    props(data)["size_in"]["range"] = "int"


def _reunit(data: dict[str, Any]) -> None:
    props(data)["size_in"]["unit"] = "mm"


def _more_values(data: dict[str, Any]) -> None:
    data["code_lists"]["MaterialCode"]["values"].append({"code": "TI", "label": "Titanium"})


def _require(data: dict[str, Any]) -> None:
    props(data)["size_in"]["required_in_states"] = ["Design"]


def _floor(data: dict[str, Any]) -> None:
    props(data)["size_in"]["minimum"] = 1


def _pattern(data: dict[str, Any]) -> None:
    props(data)["tag_no"]["pattern"] = "^[A-Z]{1,3}-[0-9]{4}$"


def _default(data: dict[str, Any]) -> None:
    props(data)["manufacturer"]["default"] = "Acme"


def _more_mappings(data: dict[str, Any]) -> None:
    props(data)["size_in"]["exact_mappings"] = ["cfihos:CFIHOS-40000123", "ifc:Size"]


MANUFACTURER = "psets.valve_data.manufacturer"
BODY = "psets.valve_data.body_material"


@pytest.mark.parametrize(
    "edit, path, code",
    [
        (_retype, SIZE, "type_changed"),
        (_reunit, SIZE, "type_changed"),
        (_more_values, BODY, "values_changed"),
        (_require, SIZE, "rule_changed"),
        (_floor, SIZE, "rule_changed"),
        (_pattern, TAG, "rule_changed"),
        (_default, MANUFACTURER, "definition_changed"),
        (_more_mappings, SIZE, "definition_changed"),
    ],
)
def test_a_modified_property_gets_the_code_of_the_field_that_changed(
    edit: Edit, path: str, code: str
) -> None:
    r = report(edit, ImpactFacts(value_counts={path: 7}))
    assert r.changed_paths == (path,)
    assert entries(r, "records") == [(path, code)]
    (entry,) = [e for e in r.entries if e.section == "records"]
    assert entry.count == 7 and "checked again" in entry.detail
    assert entries(r, "views") == []  # a modified property adds nothing to the views


def test_a_custom_section_property_is_addressed_with_x() -> None:
    company = parse_package(fixture_text("co.acme.engineering"), source="company")
    old = compose([company, parse_package(fixture_text("x.P123"), source="ext")], "project:P123")
    changed = fixture_text("x.P123").replace(
        "      fat_witness_by:\n        label: FAT witness\n"
        "        description: Client witness for the factory acceptance test.\n"
        "        range: string",
        "      fat_witness_by:\n        label: FAT witness\n"
        "        description: Client witness for the factory acceptance test.\n"
        "        range: int",
    )
    assert changed != fixture_text("x.P123")
    new = compose([company, parse_package(changed, source="ext")], "project:P123")
    path = "psets.valve_data.x.fat_witness_by"
    r = impact_report(old, new, ImpactFacts(value_counts={path: 6}))
    assert r.changed_paths == (path,)
    assert entries(r, "records") == [(path, "type_changed")]


def test_the_strongest_group_wins_when_several_fields_change() -> None:
    def edit(data: dict[str, Any]) -> None:
        props(data)["size_in"]["range"] = "int"  # type
        props(data)["size_in"]["minimum"] = 2  # rule

    r = report(edit, ImpactFacts(value_counts={SIZE: 3}))
    assert entries(r, "records") == [(SIZE, "type_changed")]


def test_a_property_that_becomes_materialized_gets_a_column() -> None:
    def edit(data: dict[str, Any]) -> None:
        props(data)["tag_no"]["materialize"] = True

    r = report(edit)
    assert entries(r, "columns") == [("pset__valve_data__tag_no", "column_added")]
    assert entries(r, "views") == [("project views of company", "views_regenerated")]


def test_a_property_that_stops_being_materialized_keeps_its_column() -> None:
    def edit(data: dict[str, Any]) -> None:
        props(data)["size_in"]["materialize"] = False

    r = report(edit)
    assert entries(r, "columns") == [("pset__valve_data__size_in", "column_dropped")]
    (entry,) = [e for e in r.entries if e.section == "columns"]
    assert "stays" in entry.detail


def test_a_column_that_changes_type_is_reported() -> None:
    def edit(data: dict[str, Any]) -> None:
        props(data)["size_in"]["range"] = "string"
        del props(data)["size_in"]["unit"]
        del props(data)["size_in"]["minimum"]
        del props(data)["size_in"]["maximum"]

    r = report(edit)
    assert entries(r, "columns") == [("pset__valve_data__size_in", "column_type_changed")]


def test_a_new_pset_adds_views_columns_and_tool_schemas_for_its_types() -> None:
    def edit(data: dict[str, Any]) -> None:
        data["psets"]["pump_data"] = {
            "description": "Pump data for rotating equipment.",
            "applies_to": ["engineering.Tag"],
            "properties": {
                "flow": {"description": "Rated flow.", "range": "decimal", "materialize": True}
            },
        }

    r = report(edit)
    assert "psets.pump_data.flow" in r.changed_paths
    assert entries(r, "columns") == [("pset__pump_data__flow", "column_added")]
    assert ("engineering.Tag tool input schema", "schema_regenerated") in entries(r, "mcp_schemas")


def test_a_mapping_that_names_a_removed_or_modified_path_is_listed() -> None:
    def edit(data: dict[str, Any]) -> None:
        del props(data)["tag_no"]
        props(data)["size_in"]["minimum"] = 1

    facts = ImpactFacts(
        references=[
            Reference("mapping", "instrument-index", TAG),
            Reference("rule", "size-check", SIZE),
            Reference("endpoint", "ep-1", "psets.valve_data.manufacturer"),  # unchanged
            Reference("enricher", "e-1", "psets.valve_data.seat_leak_class"),  # unknown
        ]
    )
    r = report(edit, facts)
    assert entries(r, "mappings") == [
        ("mapping instrument-index", "property_removed"),
        ("rule size-check", "rule_changed"),
    ]
    (removed,) = [e for e in r.entries if e.target == "mapping instrument-index"]
    assert removed.detail == f"mapping instrument-index names {TAG}, which is removed"
    (changed,) = [e for e in r.entries if e.target == "rule size-check"]
    assert changed.detail == f"rule size-check names {SIZE}, which has changed"


def test_a_reference_to_an_added_path_is_not_an_impact() -> None:
    facts = ImpactFacts(references=[Reference("mapping", "m", "psets.valve_data.seat_leak_class")])
    assert entries(report(add_plain, facts), "mappings") == []


def test_reports_are_a_section_of_their_own() -> None:
    def edit(data: dict[str, Any]) -> None:
        del props(data)["tag_no"]

    facts = ImpactFacts(references=[Reference("report", "tag conformance report", TAG)])
    r = report(edit, facts)
    assert entries(r, "reports") == [("report tag conformance report", "property_removed")]
    assert entries(r, "mappings") == []


def test_a_first_schema_has_every_path_added_and_every_column_new() -> None:
    new = schema_of(fixture_text("co.acme.engineering"))
    r = impact_report(None, new, ImpactFacts(value_counts={SIZE: 4}))
    assert r.old_hash is None and r.new_hash == new.hash
    assert SIZE in r.changed_paths and entries(r, "records") == []
    assert ("pset__valve_data__size_in", "column_added") in entries(r, "columns")
    assert entries(r, "views") == [("project views of company", "views_regenerated")]


def test_the_scope_names_the_view_entry() -> None:
    r = report(add_plain, scope="project:P123")
    assert r.scope == "project:P123"
    assert entries(r, "views") == [("project views of project:P123", "views_regenerated")]


def test_entries_are_ordered_by_section_then_target_and_counts_follow_the_section_order() -> None:
    def edit(data: dict[str, Any]) -> None:
        del props(data)["tag_no"]
        props(data)["size_in"]["minimum"] = 1
        props(data)["body_material"]["materialize"] = False
        for name in ("p1", "p2", "p3", "p4"):
            props(data)[name] = {"description": "A new property.", "range": "string"}

    facts = ImpactFacts(value_counts={TAG: 2, SIZE: 3})
    r = report(edit, facts)
    order = [e.section for e in r.entries]
    sections = ["records", "columns", "views", "mappings", "reports", "mcp_schemas"]
    assert order == sorted(order, key=sections.index)
    assert [e.target for e in r.entries if e.section == "records"] == sorted([TAG, SIZE])
    assert list(r.counts) == [s for s in sections if s in r.counts]
    assert sum(r.counts.values()) == len(r.entries)
    assert list(r.changed_paths) == sorted(r.changed_paths)


def test_the_report_is_deterministic_and_its_digest_follows_its_content() -> None:
    facts = ImpactFacts(value_counts={TAG: 2})

    def remove(data: dict[str, Any]) -> None:
        del props(data)["tag_no"]

    first, second = report(remove, facts), report(remove, facts)
    assert first == second and first.digest == second.digest and len(first.digest) == 64
    assert report(remove, ImpactFacts(value_counts={TAG: 3})).digest != first.digest


def test_a_long_report_is_cut_at_the_limit_and_says_so(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(impact_module, "MAX_ENTRIES", 2)

    def edit(data: dict[str, Any]) -> None:
        del props(data)["tag_no"]
        props(data)["size_in"]["minimum"] = 1
        props(data)["manufacturer"]["default"] = "Acme"

    r = report(
        edit, ImpactFacts(value_counts={TAG: 1, SIZE: 1, "psets.valve_data.manufacturer": 1})
    )
    assert len(r.entries) == 2 and r.truncated
    assert r.counts == {"records": 2}
    assert MAX_ENTRIES == 500
    assert not report(edit).truncated


def test_a_report_with_exactly_the_limit_is_not_truncated(monkeypatch: pytest.MonkeyPatch) -> None:
    def edit(data: dict[str, Any]) -> None:
        del props(data)["tag_no"]
        props(data)["size_in"]["minimum"] = 1

    facts = ImpactFacts(value_counts={TAG: 1, SIZE: 1})
    full = report(edit, facts)
    assert len(full.entries) > 2
    monkeypatch.setattr(impact_module, "MAX_ENTRIES", len(full.entries))
    exact = report(edit, facts)
    assert exact.entries == full.entries and not exact.truncated


def test_a_property_of_a_dotted_pset_name_reaches_the_tool_schema() -> None:
    company = parse_package(fixture_text("co.acme.engineering"), source="test")
    old_project = parse_package(fixture_text("prj.P123"), source="test")
    grown = yaml.safe_load(fixture_text("prj.P123"))
    grown["version"] = "1.1.0"
    grown["psets"]["shutdown_tie_in"]["properties"]["crew"] = {
        "description": "The crew that does the tie-in.",
        "range": "string",
    }
    new_project = parse_package(yaml.safe_dump(grown, sort_keys=False), source="test")
    old = compose([company, old_project], "project:P123")
    new = compose([company, new_project], "project:P123")
    assert any("." in name for name in new.psets)  # the project pset is named prj.<name>
    r = impact_report(old, new, ImpactFacts())
    assert r.changed_paths == ("psets.prj.shutdown_tie_in.crew",)
    assert entries(r, "mcp_schemas") == [("core.Record tool input schema", "schema_regenerated")]


# --- the travelers of a changed or added route (P2-READY S5) -------------------------------------

V1, V2 = f"routes.{ITEM_ROUTE}.v1", f"routes.{ITEM_ROUTE}.v2"


def sql(world: RegistryWorld | Any, statement: str, **params: Any) -> None:
    with open_uow(world.db) as uow:
        uow.conn().execute(text(statement), params)


def test_a_new_version_work_follows_counts_the_travelers_on_the_ones_below(
    world: RegistryWorld,
) -> None:
    travelers = started(world, tag=True)
    tag_traveler(travelers, 1)
    second = tag_traveler(travelers, 2)
    travelers.step("rob", second, "formwork")  # In progress counts as Open does
    publish(world, "1.1.0", add_version, tag=True)
    r = impact(world, "1.1.0")
    assert routes_of(r) == [(V2, "route_version_added", 2)]
    (entry,) = [e for e in r.entries if e.target == V2]
    assert entry.section == "records" and r.counts["records"] == 1
    assert entry.detail == (
        "2 open traveler(s) are on an earlier version of this route and become due for this one"
    )


def test_a_changed_version_counts_the_travelers_on_it(world: RegistryWorld) -> None:
    travelers = started(world, tag=False)
    travelers.traveler()
    publish(world, "1.1.0", reword, tag=False)
    r = impact(world, "1.1.0")
    assert routes_of(r) == [(V1, "route_changed", 1)]
    (entry,) = [e for e in r.entries if e.target == V1]
    assert entry.detail == (
        "1 open traveler(s) are on this version of the route, which the package changes"
    )


def test_a_removed_version_counts_the_travelers_on_it(world: RegistryWorld) -> None:
    travelers = started(world, tag=True)
    tag_traveler(travelers, 1)
    publish(world, "1.1.0", replace_version, tag=True)
    r = impact(world, "1.1.0")
    assert routes_of(r) == [(V1, "route_removed", 1), (V2, "route_version_added", 1)]
    (entry,) = [e for e in r.entries if e.target == V1]
    assert entry.detail == (
        "1 open traveler(s) are on this version of the route, which the package no longer carries"
    )


def test_unchanged_routes_and_a_version_that_is_named_add_no_entry(world: RegistryWorld) -> None:
    travelers = started(world, tag=False)
    travelers.traveler()
    publish(world, "1.1.0", tag=False)
    assert routes_of(impact(world, "1.1.0")) == []
    publish(world, "1.2.0", add_version, tag=False)  # a scope item names its version
    assert routes_of(impact(world, "1.2.0")) == []


def test_a_change_nobody_is_reached_by_adds_no_entry(world: RegistryWorld) -> None:
    started(world, tag=False)
    publish(world, "1.1.0", reword, tag=False)
    assert routes_of(impact(world, "1.1.0")) == []


def test_only_the_open_travelers_of_the_scope_that_a_reconfigure_takes_are_counted(
    world: RegistryWorld,
) -> None:
    travelers = started(world, tag=False)
    kept, void, flagged, complete, closed, owned, system, long, away, other = (
        travelers.traveler() for _ in range(10)
    )
    travelers.call("con", "VoidTraveler", traveler_id=void, reason="wrong")
    sql(world, "UPDATE cur_core_record SET voided = :v WHERE id = :i", v=True, i=flagged)
    status = "UPDATE cur_core_record SET status = :s WHERE id = :i"
    sql(world, status, s="Complete", i=complete)
    sql(world, status, s="Closed", i=closed)
    subject = "UPDATE cur_route_traveler SET subject_type = :s WHERE id = :i"
    sql(world, subject, s="quality.Issue", i=owned)
    sql(world, subject, s="completions.System", i=system)
    sql(
        world,
        "UPDATE cur_core_subject SET subject_id = :o WHERE id = "
        "(SELECT subject_id FROM cur_route_traveler WHERE id = :i)",
        o=travelers.scope_item(),
        i=long,
    )
    sql(world, "UPDATE cur_core_record SET scope = 'project:P999' WHERE id = :i", i=away)
    sql(
        world,
        "UPDATE cur_route_traveler SET route_package = 'co.other.routes@1.0.0' WHERE id = :i",
        i=other,
    )
    assert kept
    publish(world, "1.1.0", reword, tag=False)
    assert routes_of(impact(world, "1.1.0")) == [(V1, "route_changed", 1)]


def test_a_downgrade_does_not_count_the_travelers_already_on_that_edition(
    world: RegistryWorld,
) -> None:
    travelers = started(world, tag=True)
    tag_traveler(travelers, 1)  # on 1.0.0
    publish(world, "1.1.0", add_version, tag=True)
    adopt(world, "1.1.0", impact_sha256=impact(world, "1.1.0").digest)
    tag_traveler(travelers, 2, route_version=2)
    assert routes_of(impact(world, "1.0.0")) == [(V2, "route_removed", 1)]


def test_a_move_back_does_not_count_a_traveler_that_holds_the_target_definition(
    world: RegistryWorld,
) -> None:
    travelers = started(world, tag=False)
    travelers.traveler()  # on 1.0.0
    publish(world, "1.1.0", reword, tag=False)
    adopt(world, "1.1.0", impact_sha256=impact(world, "1.1.0").digest)
    travelers.traveler()
    assert routes_of(impact(world, "1.0.0")) == [(V1, "route_changed", 1)]


def test_a_version_added_again_does_not_count_the_travelers_already_on_it(
    world: RegistryWorld,
) -> None:
    travelers = started(world, tag=True)
    tag_traveler(travelers, 1)
    publish(world, "1.1.0", add_version, tag=True)
    adopt(world, "1.1.0", impact_sha256=impact(world, "1.1.0").digest)
    tag_traveler(travelers, 2, route_version=2)
    adopt(world, "1.0.0", impact_sha256=impact(world, "1.0.0").digest)
    publish(world, "1.2.0", add_version, tag=True)
    assert routes_of(impact(world, "1.2.0")) == [(V2, "route_version_added", 1)]


def test_a_restricted_traveler_is_not_counted(
    world: RegistryWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    publish(world, "1.0.0", tag=False)
    adopt(world, "1.0.0")
    walk = WalkWorld(world.db)
    walk.people()
    walk.editions()
    walk.traveler()
    walk.secret_item = walk.scope_item()
    walk.traveler(item=walk.secret_item)
    publish(world, "1.1.0", reword, tag=False)
    assert routes_of(impact(world, "1.1.0")) == [(V1, "route_changed", 2)]
    walk.classify(monkeypatch)
    assert routes_of(impact(world, "1.1.0")) == [(V1, "route_changed", 1)]


def test_without_the_route_module_no_travelers_are_counted(world: RegistryWorld) -> None:
    travelers = started(world, tag=False)
    travelers.traveler()
    publish(world, "1.1.0", reword, tag=False)
    with use_modules([spec for spec in load_modules() if spec.name != "route"]):
        assert routes_of(impact(world, "1.1.0")) == []
    assert routes_of(impact(world, "1.1.0")) == [(V1, "route_changed", 1)]
