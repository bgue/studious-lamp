"""The one rule for typed record ids in events of a scanned stream (P2-READY S3b)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
from tl_core import confidentiality
from tl_core.services.errors import ServiceError
from tl_core.text import MSG_RECORD_ID
from tl_core.typed_ids import TypedIdError, refuse_typed_ids, walk_typed_ids
from tl_core.util import new_ulid

ID = new_ulid()


def refused(payload: dict[str, Any], field: str, event: str = "Item.Created",
            stream: str = "techreg.Item") -> None:  # fmt: skip
    with pytest.raises(TypedIdError) as caught:
        refuse_typed_ids(stream, event, payload)
    assert str(caught.value) == f"{field}: {MSG_RECORD_ID}"
    assert isinstance(caught.value, ValueError) and isinstance(caught.value, ServiceError)


def passes(payload: dict[str, Any], event: str = "Item.Created",
           stream: str = "techreg.Item") -> None:  # fmt: skip
    refuse_typed_ids(stream, event, payload)


@pytest.mark.parametrize(
    "payload",
    [
        {"record_id": ID, "parent_id": None},
        {"tag_ids": [ID, new_ulid()]},
        {"lines": [{"traveler_id": ID}]},
        {"changes": {"parent_id": [None, ID]}},
        {"record_refs": [ID]},
        {"source_ref": "0" * 26, "note": "no id here"},
    ],
)
def test_a_whole_value_of_a_reference_field_passes(payload: dict[str, Any]) -> None:
    passes(payload)


@pytest.mark.parametrize(
    ("payload", "field"),
    [
        ({"key": ID}, "key"),
        ({"local_no": f"K-1-{ID}"}, "local_no"),
        ({"record_id": f"{ID} x"}, "record_id"),
        ({"record_id": f" {ID}"}, "record_id"),
        ({"reason": f"see /records/{ID}"}, "reason"),
        ({"foreman": f"user:{ID}"}, "foreman"),
        ({"location_ref": ID}, "location_ref"),
        ({"activity_ref": ID}, "activity_ref"),
        ({"source_ref": ID}, "source_ref"),
        ({"psets": {"weld": {"welder_id": ID}}}, "welder_id"),
        ({"values": {"x_ids": [ID]}}, "x_ids"),
        ({"inputs": {"record_id": ID}}, "record_id"),
        ({"parameters": {"record_id": ID}}, "record_id"),
        ({"answers": [{"q": "a", "value": ID}]}, "value"),
        ({"changes": {"psets.weld.other_id": [None, ID]}}, "psets.weld.other_id"),
        ({"x_ids": {"typed": ID}}, "typed"),
        ({"post_id": ID}, "post_id"),
        ({"system": ID}, "system"),
        ({"items": [ID]}, "items"),
        ({"cause_ref": ID}, "cause_ref"),
    ],
)
def test_an_id_anywhere_else_is_refused(payload: dict[str, Any], field: str) -> None:
    refused(payload, field)


def test_a_dictionary_key_is_walked_and_never_echoed() -> None:
    refused({"extra": {ID: 1}}, "extra")
    refused({f"a {ID}": 1}, "payload")
    refused({"record_id": {ID: 1}}, "record_id")


def test_there_is_no_depth_limit() -> None:
    deep: Any = f"see {ID}"
    for _ in range(3000):
        deep = {"a": [deep]}
    refused(deep, "a")


@pytest.mark.parametrize(
    ("event", "payload"),
    [
        ("Step.Added", {"cause_ref": ID}),
        ("Item.SampleSelected", {"trigger": ID}),
        ("IWP.ReadinessEvaluated", {"checks": [{"resolve_via": [{"key": ID}]}]}),
        ("Traveler.Created", {"gate_inspections": {"check": ID}}),
        ("Traveler.Reconfigured", {"gate_inspections": {"visual": ID}}),
        ("Assignment.Offered", {"reassigned_from": ID}),
    ],
)
def test_a_reference_of_one_event_only(event: str, payload: dict[str, Any]) -> None:
    passes(payload, event)
    field = re.findall(r"'(\w+)':", str(payload))[-1]
    refused(payload, field, "Item.Created")


def test_the_failed_text_and_a_thread_result_of_a_proposal_pass() -> None:
    passes(
        {"error": f"ConcurrencyError: stream '{ID}': expected 1"},
        "Proposal.Failed",
        "core.Proposal",
    )
    passes({"result_stream_id": f"thread:{ID}"}, "Proposal.Accepted", "core.Proposal")
    refused({"result_stream_id": f"x:{ID}"}, "result_stream_id", "Proposal.Accepted",
            "core.Proposal")  # fmt: skip
    refused({"reason": ID}, "reason", "Proposal.Rejected", "core.Proposal")


def test_append_leaves_the_command_and_line_of_a_proposal_to_proposals() -> None:
    passes(
        {"command": {"title": ID}, "summary": f"Set on {ID}"}, "Proposal.Created", "core.Proposal"
    )
    refused({"tool": ID}, "tool", "Proposal.Created", "core.Proposal")
    refused({"summary": ID}, "summary", "Proposal.Rejected", "core.Proposal")


@pytest.mark.parametrize("stream", sorted(confidentiality.SCANNED_STREAM_TYPES))
def test_every_scanned_stream_is_checked_but_the_thread(stream: str) -> None:
    if stream == "core.Thread":
        passes({"body": f"see {ID}"}, "Message.Posted", stream)
        return
    refused({"reason": ID}, "reason", "Record.Voided", stream)


def test_a_stream_nothing_hides_is_not_checked() -> None:
    passes({"reason": ID}, "Record.Voided", "core.Record")


def test_the_walk_answers_the_ids_that_stand_as_references() -> None:
    one, two = new_ulid(), new_ulid()
    body = {"iwp": one, "answers": [{"q": "a", "value": two}]}
    found = walk_typed_ids("AddIwpScope", body, references=frozenset({"answers.0.value"}))
    assert found == {one, two}
    with pytest.raises(TypedIdError):
        walk_typed_ids("AddIwpScope", body)
    for bad in (f"x {two}", [two]):
        with pytest.raises(TypedIdError):
            walk_typed_ids(
                "SubmitForm",
                {"answers": [{"value": bad}]},
                references=frozenset({"answers.0.value"}),
            )


@pytest.mark.parametrize(
    ("command", "body"),
    [
        ("AssignMembers", {"system": ID}),
        ("AddIwpScope", {"iwp": ID, "items": [ID]}),
        ("InvokeAction", {"targets": [ID]}),
        ("OfferAssignment", {"reassigned_from": ID}),
        ("RaiseIssue", {"owner_ref": ID}),
        ("SetPsetValues", {"intent": {"next": [{"target": ID}], "toward": {"target": ID}}}),
    ],
)
def test_a_reference_of_one_command_only(command: str, body: dict[str, Any]) -> None:
    assert walk_typed_ids(command, body) == {ID}
    if "intent" not in body:
        with pytest.raises(TypedIdError):
            walk_typed_ids("RaisePunchItem", body)


def test_only_proposals_writes_the_proposal_stream() -> None:
    """Append does not walk a proposal's command, so no other file may append one."""
    root = Path(__file__).resolve().parents[3]
    writes = re.compile(r"stream_type\s*=\s*(PROPOSAL_STREAM_TYPE|[\"']core\.Proposal[\"'])")
    found = {
        str(path.relative_to(root))
        for path in root.glob("packages/**/src/**/*.py")
        if "tl-testkit" not in path.parts and writes.search(path.read_text(encoding="utf-8"))
    }
    assert found == {"packages/tl-core/src/tl_core/services/proposals.py"}
