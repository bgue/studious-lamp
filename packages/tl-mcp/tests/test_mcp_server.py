"""The MCP server skeleton: tool surface, identity, authorisation hook and error mapping."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from mcp.server.mcpserver.exceptions import ResourceError, ToolError
from tl_api.auth import Forbidden
from tl_lake import LakeConfig, LakeQueryService
from tl_mcp.context import McpContext
from tl_mcp.errors import guarded, resource_name
from tl_mcp.main import main, parse_args
from tl_mcp.server import build_server
from tl_testkit.mcp.mcp_harness import ACTOR, McpHarness

READ_TOOLS = {
    "search_records",
    "get_record",
    "get_addable_properties",  # P1-UX3 round 4
    "get_links",
    "trace",
    "get_settings",
    "lake_query",
}
PROPOSE_TOOLS = {
    "create_record",
    "update_psets",
    "link_records",
    "transition_workflow",
    "propose_setting_change",
}
TYPE_TOOLS = {"list_record_types", "get_record_type", "get_record_body"}
ENGINEERING_TOOLS = {"list_code_values", "list_tag_classes", "get_tag"}
DOCUMENT_TOOLS = {
    "list_documents",
    "get_document",
    "get_document_diff",
    "list_stale_links",
    "list_overdue_reviews",
    "list_project_people",
    "list_transmittals",
    "get_transmittal",
}
DERIVATION_READ_TOOLS = {
    "list_derived_documents",
    "get_derived_document",
    "validate_against_schema",
}
DERIVATION_PROPOSE_TOOLS = {"start_extraction", "propose_import"}
CORRESPONDENCE_TOOLS = {  # P1-I5: five reads and one proposal (an agent only proposes a triage)
    "list_correspondence",
    "get_correspondence",
    "list_response_clocks",
    "list_parties",
    "suggest_triage",
    # P1-I6: the two domains and the evidence trail (reads; an agent reads internal items only)
    "list_rfis",
    "get_rfi",
    "list_commercial_items",
    "get_commercial_item",
    "get_evidence_trail",
}
CORRESPONDENCE_PROPOSE_TOOLS = {"propose_triage"}
SCHEDULE_PROPOSE_TOOLS = {"propose_publish_schedule_snapshot"}
AWP_READ_TOOLS = {"list_cwps", "get_cwp", "wbs_tree", "path_of_construction"}  # T06
AWP_PROPOSE_TOOLS = {"propose_cwp"}  # T06
MATERIALS_READ_TOOLS = {  # P2-I3: nine reads
    "list_material_stock",
    "get_material_lot",
    "list_material_movements",
    "list_material_receipts",
    "get_material_receipt",
    "list_material_locations",
    "list_po_lines",
    "list_mto_lines",
    "list_material_items",
}
MATERIALS_PROPOSE_TOOLS = {"propose_reservation"}  # P2-I3: one proposal
SCHEDULE_READ_TOOLS = {
    "list_schedules",
    "get_schedule",
    "list_schedule_activities",
    "get_schedule_activity",
    "compare_schedule_snapshots",
    "get_look_ahead",
    "resolve_schedule_activity",
    "get_activity_float_trend",
    "list_orphaned_links",
    "get_record_activity_links",
    "list_cost_codes",
    "get_cost_code",
    "list_cost_snapshots",
}
THREAD_READ = {"read_thread"}  # P1-I7 WS-B
READING = (
    READ_TOOLS
    | TYPE_TOOLS
    | ENGINEERING_TOOLS
    | DOCUMENT_TOOLS
    | DERIVATION_READ_TOOLS
    | THREAD_READ
    | CORRESPONDENCE_TOOLS
    | SCHEDULE_READ_TOOLS
    | AWP_READ_TOOLS
    | MATERIALS_READ_TOOLS
    | {"list_iwps", "get_iwp", "list_iwp_scope", "get_iwp_readiness"}  # T09b
    | {"list_punch_items", "get_punch_item"}  # P2-PUNCH-T05
    | {
        "list_weekly_plans",
        "get_weekly_plan",
        "get_iwp_progress",
        "get_progress_rollup",
        "list_kpis",
    }  # T11c
    | {"list_requisitions", "get_requisition", "list_work_orders", "get_work_order"}  # T08b
    | {"list_permits", "get_permit", "permit_board"}  # PTW-T08: permit reads
    | {"list_isolations", "list_gas_tests"}  # PTW-T08b: isolation and gas test reads
    | {"list_inspections", "get_inspection", "list_checklists", "get_checklist"}  # P2-INSP-T07
    | {"list_form_templates", "get_form", "list_form_submissions", "get_form_submission"}  # V3-F2
    | {
        "list_certified_schedules",
        "get_certified_schedule",
        "list_certified_activities",
        "list_certified_relationships",
    }  # P2-SCH2-T05: four certified-schedule reads
    | {"get_locations", "list_models", "get_model"}  # P2-MOD2 S5: locations and the Models reads
    | {"list_register", "get_register_record"}  # P2-KIT-S6: the registers agents may read
    | {"list_travelers", "get_traveler", "list_assignments", "get_assignment"}  # P2-RT2A S7a
)
TOOLS = (
    READING
    | PROPOSE_TOOLS
    | DERIVATION_PROPOSE_TOOLS
    | CORRESPONDENCE_PROPOSE_TOOLS
    | SCHEDULE_PROPOSE_TOOLS
    | AWP_PROPOSE_TOOLS
    | MATERIALS_PROPOSE_TOOLS
    | {"list_iwps", "get_iwp", "list_iwp_scope", "get_iwp_readiness", "propose_iwp_scope"}  # T09b
    | {"propose_punch_item"}  # P2-PUNCH-T05
    | {"propose_progress", "propose_week_commitment"}  # P2-I5-T12a
    | {
        "list_weekly_plans",
        "get_weekly_plan",
        "get_iwp_progress",
        "get_progress_rollup",
        "list_kpis",
    }  # T11c
    | {"propose_requisition"}  # T08b
    | {"propose_create_from_fragment"}  # P2-MOD3 T6
    | {"propose_permit"}  # PTW-T08: permit proposal
    | {"propose_form_submission"}  # V3-F2: form submission proposal
    | {"propose_inspection"}  # P2-INSP-T07: planning proposal
    | {"propose_issue"}  # P2-QUAL-Q3a: the issue proposal
    | {
        "propose_traveler",
        "propose_step_record",
        "propose_traveler_location",
        "propose_assignment_offer",
    }  # P2-RT2A S7b
    | {"propose_system", "propose_members"}  # P2-COMPLETIONS-S5
    | {"post_feed", "post_thread_message", "propose_dispatch"}
)


def test_the_phase_0_surface_is_read_tools_proposing_tools_and_post_feed(
    env: McpHarness,
) -> None:
    tools = asyncio.run(env.server.list_tools())
    assert {t.name for t in tools} == TOOLS
    for tool in tools:
        assert tool.annotations is not None
        assert tool.annotations.destructive_hint is False
        assert (tool.annotations.read_only_hint is True) == (tool.name in READING)
        assert tool.description
    by_name = {t.name: t for t in tools}
    search = by_name["search_records"].input_schema
    assert search["required"] == ["scope"]
    assert set(search["properties"]) == {"scope", "q", "limit", "offset", "order_by"}
    assert search["properties"]["limit"]["maximum"] == 500
    assert "linked:NCR" in (by_name["search_records"].description or "")
    assert by_name["trace"].input_schema["properties"]["direction"]["enum"] == ["out", "in", "both"]


def test_the_tools_that_show_documents_say_confidentiality_is_enforced(
    env: McpHarness,
) -> None:
    by_name = {t.name: t for t in asyncio.run(env.server.list_tools())}
    for name in ("list_documents", "get_document", "get_transmittal"):
        text = " ".join((by_name[name].description or "").split())
        assert "is enforced" in text and "ADR-0016" in text, name


def test_the_resources_are_registered(env: McpHarness) -> None:
    templates = {t.uri_template for t in asyncio.run(env.server.list_resource_templates())}
    assert templates == {
        "tl://record/{scope}/{key}",
        "tl://schema/{scope}/{record_type}",
        "tl://types/{type_ref}",
    }
    assert {str(r.uri) for r in asyncio.run(env.server.list_resources())} == {
        "tl://relations",
        "tl://lake/schema",
        "tl://types",
    }


def test_the_actor_must_be_a_user_or_an_agent(env: McpHarness) -> None:
    for bad in ("triage", "svc:scanner", "agent:", "admin:root"):
        with pytest.raises(ValueError):
            build_server(env.factory, actor=bad)


def test_every_tool_and_resource_calls_the_hook_before_doing_anything(tmp_path: Path) -> None:
    seen: list[tuple[str, str, str]] = []

    def deny(actor: str, action: str, resource: str) -> None:
        seen.append((actor, action, resource))
        raise Forbidden("nobody may")

    env = McpHarness.build(tmp_path, authorize_hook=deny)
    try:
        calls = {
            "search_records": {"scope": "project:P123"},
            "get_record": {"record": "K-1", "scope": "project:P123"},
            "get_links": {"record": "K-1", "scope": "project:P123"},
            "trace": {"record": "K-1", "scope": "project:P123"},
            "lake_query": {"sql": "SELECT 1"},
        }
        for tool, args in calls.items():
            with pytest.raises(ToolError, match="not allowed: nobody may"):
                env.call(tool, **args)
        for uri in (
            "tl://record/project:P123/K-1",
            "tl://schema/project:P123/core.Record",
            "tl://relations",
            "tl://lake/schema",
        ):
            with pytest.raises(ResourceError, match="not allowed"):
                env.read(uri)
    finally:
        env.close()
    assert {action for _, action, _ in seen} == {
        "mcp.search_records",
        "mcp.get_record",
        "mcp.get_links",
        "mcp.trace",
        "mcp.lake_query",
        "mcp.resource.record",
        "mcp.resource.schema",
        "mcp.resource.relations",
        "mcp.resource.lake_schema",
    }
    assert {actor for actor, _, _ in seen} == {ACTOR}


def test_argument_validation_comes_from_the_schema(env: McpHarness) -> None:
    for args in ({"scope": "project:P123", "limit": 0}, {"scope": "project:P123", "limit": 501}):
        with pytest.raises(ToolError):
            env.call("search_records", **args)
    with pytest.raises(ToolError):
        env.call("trace", record="x", direction="sideways")


def test_the_entry_point_checks_its_arguments(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TL_AGENT_TOKEN", "tla_" + "a" * 43)
    assert parse_args(["--db", "/x/y.db"]).db == Path("/x/y.db")
    assert main(["--db", str(tmp_path / "missing.db")]) == 2
    assert "tl init" in capsys.readouterr().err


def recording_env(tmp_path: Path) -> tuple[McpHarness, list[tuple[str, str, str]]]:
    """A server whose hook records each call and then refuses, so nothing after it ever runs."""
    seen: list[tuple[str, str, str]] = []

    def record_and_deny(actor: str, action: str, resource: str) -> None:
        seen.append((actor, action, resource))
        raise Forbidden("stop here")

    return McpHarness.build(tmp_path, authorize_hook=record_and_deny), seen


def test_oversized_input_is_rejected_before_the_hook_runs(tmp_path: Path) -> None:
    env, seen = recording_env(tmp_path)
    try:
        too_big = {
            "search_records": [
                {"scope": "project:P123", "q": "x" * 2001},
                {"scope": "s" * 129},
                {"scope": "project:P123", "order_by": "o" * 257},
                {"scope": ""},
            ],
            "get_record": [
                {"record": "r" * 129},
                {"record": ""},
                {"record": "K", "scope": "s" * 129},
            ],
            "get_links": [{"record": "r" * 129}],
            "trace": [{"record": "r" * 129}],
            "lake_query": [{"sql": ""}, {"sql": "x" * 20_001}, {"sql": "SELECT 1", "limit": 1001}],
        }
        for tool, variants in too_big.items():
            for args in variants:
                with pytest.raises(ToolError):
                    env.call(tool, **args)
        assert seen == []  # the schema stopped every one of them first
        # the same arguments at the limit get as far as the hook (which then refuses)
        for tool, args in {
            "search_records": {"scope": "s" * 128, "q": "x" * 2000, "order_by": "o" * 256},
            "get_record": {"record": "r" * 128, "scope": "s" * 128},
        }.items():
            with pytest.raises(ToolError, match="not allowed"):
                env.call(tool, **args)
        assert len(seen) == 2
    finally:
        env.close()


def test_resource_parts_are_checked_before_the_hook_and_quoted_for_it(tmp_path: Path) -> None:
    env, seen = recording_env(tmp_path)
    try:
        lake = LakeQueryService(LakeConfig.at(tmp_path / "lake"))
        ctx = McpContext(env.factory, ACTOR, lambda *a: seen.append(a), lake)
        for parts in (
            [("scope", ""), ("key", "K")],
            [("scope", "s"), ("key", " ")],
            [("key", "k" * 129)],
        ):
            with (
                pytest.raises(ResourceError),
                guarded(ctx, "t", "r", error=ResourceError, parts=parts),
            ):
                pytest.fail("the body must not run")
        assert seen == []
        with guarded(ctx, "t", "r", parts=[("scope", "project:P1"), ("key", "K-1")]):
            pass
        assert seen == [(ACTOR, "mcp.t", "r")]
    finally:
        env.close()
    assert resource_name("record", "project:P1", "K-1") == "record:project%3AP1/K-1"
    assert resource_name("record", "project:P1", "a/b") == "record:project%3AP1/a%2Fb"
    assert resource_name("schema", "company", "core.Record") == "schema:company/core.Record"
    # a key that contains the separator cannot be confused with a different scope and key
    assert resource_name("record", "a", "b/c") != resource_name("record", "a/b", "c")
