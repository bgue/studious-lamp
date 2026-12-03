"""Tests of the integration contract checks, which live in `tl_testkit.contract.integration`."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError
from tl_core.integration.contract import (
    ACCESS_RANK,
    AUTOMATION_COMMANDS,
    RESERVED_CORRELATION_PREFIXES,
    RESERVED_LINK_SOURCES,
    RESERVED_SOURCE_PREFIXES,
    SERVER_SET_FIELDS,
    SERVICE_ACTOR_RE,
    ActionDefinition,
    ActionOutcome,
    EnrichmentInput,
    EnrichmentValue,
    InboundEndpoint,
    MappedCommand,
    MappingOutcome,
    Problem,
    RecordRef,
    Rule,
    RuleStep,
    access_covers,
)
from tl_testkit.contract.integration import _endpoint


def test_access_ranks_and_an_undeclared_access_covers_nothing() -> None:
    assert ACCESS_RANK == {"user": 0, "controller": 1, "admin": 2}
    assert access_covers("controller", "user")
    assert access_covers("admin", "controller")
    assert not access_covers("user", "controller")
    assert not access_covers("admin", None)
    assert not access_covers("root", "user")


def test_every_service_actor_kind_has_a_reserved_source_and_none_is_an_admin() -> None:
    for kind in ("rule", "inbound", "enricher", "action"):
        assert f"{kind}:" in RESERVED_SOURCE_PREFIXES
        assert SERVICE_ACTOR_RE.fullmatch(f"svc:{kind}-demo")
    assert SERVICE_ACTOR_RE.fullmatch("svc:admin") is None
    assert "thread_dispatch" in RESERVED_LINK_SOURCES
    assert "dispatch:" in RESERVED_CORRELATION_PREFIXES
    assert {"actor", "source", "scope", "correlation_id", "by_module"} <= SERVER_SET_FIELDS


def test_automation_never_names_a_destructive_or_admin_command() -> None:
    for name in ("VoidRecord", "ChangeSetting", "RetractLink", "AdminRetractLink", "RecordTag"):
        assert name not in AUTOMATION_COMMANDS


def test_a_mapped_command_refuses_server_fields_at_any_depth_and_unknown_commands() -> None:
    MappedCommand(command="SetPsetValues", args={"stream_id": {"$key": "W-1"}})
    for args in ({"actor": "user:x"}, {"values": {"source": "api"}}, {"a": [{"by_module": True}]}):
        with pytest.raises(ValidationError):
            MappedCommand(command="SetPsetValues", args=args)
    with pytest.raises(ValidationError):
        MappedCommand(command="VoidRecord")
    with pytest.raises(ValidationError):
        MappedCommand.model_validate({"command": "PostToFeed", "args": {}, "extra": 1})


def test_an_outcome_that_is_not_ok_says_why_and_carries_nothing() -> None:
    with pytest.raises(ValidationError):
        MappingOutcome(status="limit")
    with pytest.raises(ValidationError):
        MappingOutcome(
            status="error",
            commands=[MappedCommand(command="PostToFeed")],
            problems=[Problem(code="x", message="x")],
        )
    with pytest.raises(ValidationError):
        ActionOutcome(status="failed")


def test_an_endpoint_allows_only_automation_commands_and_starts_disabled_in_dry_run() -> None:
    endpoint = InboundEndpoint.model_validate(_endpoint())
    assert endpoint.dry_run and not endpoint.enabled
    assert endpoint.auth == "hmac_sha256"
    for bad in (
        {"allowed_commands": ["VoidRecord"]},
        {"service_actor": "svc:rule-x"},
        {"access": "admin"},
        {"max_body_bytes": 2 * 1024 * 1024},
        {"auth": "none"},
    ):
        with pytest.raises(ValidationError):
            InboundEndpoint.model_validate(_endpoint(**bad))


def test_a_rule_runs_only_allowed_commands_as_a_rule_actor_and_starts_disabled() -> None:
    rule = Rule(
        key="hse-notify",
        title="Notify HSE on #safety",
        scope="project:P123",
        when={"event_types": ["Feed.Posted"], "hashtags": ["safety"]},
        then=[RuleStep(command="PostToFeed", args={"body": "HSE notified of ${subject_key}"})],
        service_actor="svc:rule-hse-notify",
        owner="user:admin",
    )
    assert rule.mode == "propose" and not rule.enabled and rule.access == "user"
    with pytest.raises(ValidationError):
        RuleStep(command="ChangeSetting")
    with pytest.raises(ValidationError):
        RuleStep(command="PostToFeed", args={"correlation_id": "rule:x"})
    with pytest.raises(ValidationError):
        Rule.model_validate({**rule.model_dump(), "service_actor": "svc:inbound-x"})
    with pytest.raises(ValidationError):
        Rule.model_validate({**rule.model_dump(), "access": "admin"})


def test_phase1_action_executors_are_job_and_webhook_only() -> None:
    base: dict[str, Any] = {
        "name": "send_to_nde",
        "label": "Send to NDE contractor",
        "scope": "project:P123",
        "side_effect_class": "external",
        "owner": "user:admin",
    }
    hook = {"kind": "webhook", "url": "https://nde.example/in"}
    ActionDefinition.model_validate({**base, "executor": "webhook", "executor_config": hook})
    ActionDefinition.model_validate(
        {**base, "executor": "job", "executor_config": {"kind": "job", "job": "export.json"}}
    )
    with pytest.raises(ValidationError):
        ActionDefinition.model_validate(
            {**base, "executor": "mcp_tool", "executor_config": {"kind": "job", "job": "x"}}
        )
    with pytest.raises(ValidationError):
        ActionDefinition.model_validate(
            {**base, "executor": "job", "executor_config": {"kind": "webhook", "url": "https://x"}}
        )


def test_an_enrichment_value_stays_in_its_enrichers_layer() -> None:
    target = RecordRef(id="r1", key="ISD-001", record_type="documents.Document", version=3)
    good: dict[str, Any] = {
        "value_id": "v1",
        "target": target,
        "property_path": "enrich.doc_classifier.doc_type",
        "value": "IDX",
        "enricher": "doc_classifier",
        "enricher_version": "1",
        "confidence": 0.8,
        "inputs": [EnrichmentInput(record=target, file_sha256="0" * 64)],
        "produced_at": "2026-10-17T00:00:00Z",
        "acceptance_state": "proposed",
    }
    EnrichmentValue.model_validate(good)
    for path in (
        "valve_data.size_in",
        "enrich.other.doc_type",
        "enrich.doc_classifier.",
        "enrich.doc_classifier.a.b",
    ):
        with pytest.raises(ValidationError):
            EnrichmentValue.model_validate({**good, "property_path": path})
    with pytest.raises(ValidationError):
        EnrichmentValue.model_validate({**good, "confidence": 1.5})
    with pytest.raises(ValidationError):
        EnrichmentValue.model_validate({**good, "inputs": []})
