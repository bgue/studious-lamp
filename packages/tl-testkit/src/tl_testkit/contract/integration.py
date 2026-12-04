"""Conformance checks for the P1-I7 integration contract (`tl_core.integration.contract`).

WS-A calls the ``check_*`` helpers from the tests of each action executor, of the mapping runtime
and of each enricher (``sys.path`` holds this directory, as for ``test_extractor_contract``). The
``test_*`` functions here pin the rules the contract models enforce themselves.
"""

from __future__ import annotations

import json
import time
from collections.abc import Iterable
from typing import Any

from tl_core.integration.contract import (
    ACTION_MAX_RESULT_BYTES,
    ENRICHER_NAME_RE,
    MAPPING_LANGUAGE,
    MAPPING_MAX_COMMANDS,
    MAPPING_MAX_EXPRESSION_CHARS,
    MAPPING_MAX_SECONDS,
    MAX_MESSAGE_CHARS,
    PHASE1_EXECUTORS,
    ActionExecutor,
    ActionOutcome,
    ActionRequest,
    Enricher,
    EnrichmentInput,
    EnrichmentResult,
    EnrichmentSubject,
    EnrichmentValue,
    MappedCommand,
    MappingRuntime,
    PlannedCommand,
    Problem,
    RecordRef,
)

# --------------------------------------------------------------------------------------------
# Shared helpers
# --------------------------------------------------------------------------------------------


def check_problem(problem: Problem) -> None:
    assert len(problem.message) <= MAX_MESSAGE_CHARS
    assert "Traceback" not in problem.message
    assert "/home/" not in problem.message and "/tmp/" not in problem.message


def check_planned_command(planned: PlannedCommand) -> None:
    """A planned command is permitted only when an access is declared and nothing refuses it."""
    if planned.access is None:
        assert not planned.permitted, "a command nobody declared an access for is never permitted"
    if planned.problem is not None:
        check_problem(planned.problem)
    assert "actor" not in planned.command, "the runner sets the actor"


# --------------------------------------------------------------------------------------------
# Action executors
# --------------------------------------------------------------------------------------------


def check_outcome_shape(outcome: ActionOutcome) -> None:
    if outcome.status == "failed":
        assert outcome.problems
    if outcome.result is not None:
        size = len(json.dumps(outcome.result, sort_keys=True, separators=(",", ":")).encode())
        assert size <= ACTION_MAX_RESULT_BYTES
    for problem in outcome.problems:
        check_problem(problem)


def check_executor_contract(executor: ActionExecutor, requests: Iterable[ActionRequest]) -> None:
    """Run each request; every answer is a well-formed outcome, never an exception."""
    assert isinstance(executor, ActionExecutor)
    assert executor.kind in PHASE1_EXECUTORS
    seen = 0
    for request in requests:
        outcome = executor.execute(request)
        check_outcome_shape(outcome)
        seen += 1
    assert seen, "give the check at least one request"


# --------------------------------------------------------------------------------------------
# Mapping runtime (FANOUT D5)
# --------------------------------------------------------------------------------------------

#: Expressions the restricted profile accepts.
MAPPING_ALLOWED = (
    '{"command": "PostToFeed", "args": {"body": $string(note)}}',
    'results.{"command": "SetPsetValues", "args": {"pset": "nde", "values": {"result": result}}}',
    '$count(items) > 0 ? {"command": "PostToFeed", "args": {"body": $join(items, ", ")}} : []',
    'items[status = "open"].{"command": "PostToFeed", "args": {"body": $uppercase(name)}}',
)

#: Expressions the restricted profile refuses, each for a different reason.
MAPPING_FORBIDDEN = (
    "function($x) { $x }",  # a function definition (and so recursion)
    '$eval("1 + 1")',
    "$now()",
    "$millis()",
    "$random()",
    "$match(name, /a+/)",  # a regular expression
    '$replace(name, /a/, "b")',
    "$map(items, function($v) { $v })",  # a higher-order function and a lambda
    "$sift(record, function($v) { true })",
    "$substring(?, 0, 1)",  # partial application
    "x" * (MAPPING_MAX_EXPRESSION_CHARS + 1),  # too long
    "results.{",  # does not parse
)

NDE_PAYLOAD: dict[str, Any] = {
    "contractor": "acme-nde",
    "results": [
        {"weld": "47-1234-W012", "method": "RT", "result": "accept"},
        {"weld": "47-1234-W013", "method": "RT", "result": "reject"},
    ],
}
NDE_MAPPING = (
    'results.{"command": "SetPsetValues", "args": {"stream_id": {"$key": weld}, '
    '"pset": "nde", "values": {"method": method, "result": result}}}'
)
NDE_EXPECTED = [
    MappedCommand(
        command="SetPsetValues",
        args={
            "stream_id": {"$key": "47-1234-W012"},
            "pset": "nde",
            "values": {"method": "RT", "result": "accept"},
        },
    ),
    MappedCommand(
        command="SetPsetValues",
        args={
            "stream_id": {"$key": "47-1234-W013"},
            "pset": "nde",
            "values": {"method": "RT", "result": "reject"},
        },
    ),
]
#: Allowed by the profile, but too expensive: the time or memory bound must stop it.
MAPPING_RUNAWAY = "$count([1..10000].([1..10000]))"


def check_mapping_runtime_contract(runtime: MappingRuntime) -> None:
    """The restricted profile, the output rules and the bounds (WS-A T04 runtime)."""
    assert isinstance(runtime, MappingRuntime)
    assert runtime.language == MAPPING_LANGUAGE
    for expression in MAPPING_ALLOWED:
        assert runtime.check(expression) == [], expression
    for expression in MAPPING_FORBIDDEN:
        problems = runtime.check(expression)
        assert problems, f"the profile must refuse {expression[:40]!r}"
        for problem in problems:
            check_problem(problem)

    outcome = runtime.evaluate(NDE_MAPPING, NDE_PAYLOAD)
    assert outcome.status == "ok", outcome.problems
    assert outcome.commands == NDE_EXPECTED

    single = runtime.evaluate(
        '{"command": "PostToFeed", "args": {"body": contractor}}', NDE_PAYLOAD
    )
    assert single.status == "ok"
    assert single.commands == [MappedCommand(command="PostToFeed", args={"body": "acme-nde"})]

    for bad_output in (
        '"just text"',
        '{"command": "VoidRecord", "args": {}}',  # outside the automation allow-list
        '{"command": "PostToFeed", "args": {"body": "x", "actor": "user:admin"}}',
        '{"command": "PostToFeed", "args": {"deep": {"source": "rule:x"}}}',
        '{"command": "PostToFeed", "args": {}, "extra": 1}',
    ):
        refused = runtime.evaluate(bad_output, NDE_PAYLOAD)
        assert refused.status == "invalid_output", bad_output
        assert refused.commands == []

    count = MAPPING_MAX_COMMANDS + 1
    many = f'[1..{count}].{{"command": "PostToFeed", "args": {{"body": $string($)}}}}'
    assert runtime.evaluate(many, {}).status in ("invalid_output", "limit")

    broken = runtime.evaluate("results.{", NDE_PAYLOAD)
    assert broken.status == "error"

    started = time.monotonic()
    runaway = runtime.evaluate(MAPPING_RUNAWAY, {})
    assert runaway.status == "limit"
    # The envelope's wall clock plus the start-up of a child process.
    assert time.monotonic() - started < MAPPING_MAX_SECONDS + 5.0


# --------------------------------------------------------------------------------------------
# Enrichers (FANOUT D6)
# --------------------------------------------------------------------------------------------


def check_enricher_contract(enricher: Enricher, subjects: Iterable[EnrichmentSubject]) -> None:
    """Every result is well formed, deterministic and namespaced; nothing raises."""
    assert isinstance(enricher, Enricher)
    assert ENRICHER_NAME_RE.fullmatch(enricher.name), enricher.name
    assert enricher.version
    assert enricher.model_ref is None, "Phase 1 enrichers make no model call (ADR-0008)"
    seen = 0
    for subject in subjects:
        if not enricher.accepts(subject):
            continue
        result = enricher.enrich(subject)
        check_enrichment_result(enricher, subject, result)
        assert enricher.enrich(subject) == result, "an enricher is deterministic"
        seen += 1
    assert seen, "give the check at least one subject the enricher accepts"
    bare = EnrichmentSubject(record=RecordRef(id="r-bare", record_type="core.Record"), title="")
    if enricher.accepts(bare):
        check_enrichment_result(enricher, bare, enricher.enrich(bare))


def check_enrichment_result(
    enricher: Enricher, subject: EnrichmentSubject, result: EnrichmentResult
) -> None:
    assert result.enricher == enricher.name
    assert result.enricher_version == enricher.version
    if result.status == "failed":
        assert result.problems
    for problem in result.problems:
        check_problem(problem)
    assert any("ADR-0008" in note for note in result.notes), "say that no model was used"
    for proposed in result.values:
        EnrichmentValue(
            value_id="v-check",
            target=subject.record,
            property_path=f"enrich.{enricher.name}.{proposed.property}",
            value=proposed.value,
            enricher=enricher.name,
            enricher_version=enricher.version,
            confidence=proposed.confidence,
            inputs=[EnrichmentInput(record=subject.record)],
            produced_at="2026-10-17T00:00:00Z",
            acceptance_state="proposed",
        )


# --------------------------------------------------------------------------------------------
# Rules the contract models enforce
# --------------------------------------------------------------------------------------------


def _endpoint(**changes: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "app": "acme-nde",
        "name": "results",
        "scope": "project:P123",
        "mapping": NDE_MAPPING,
        "allowed_commands": ["SetPsetValues"],
        "service_actor": "svc:inbound-acme-nde-results",
        "owner": "user:admin",
    }
    return {**base, **changes}
