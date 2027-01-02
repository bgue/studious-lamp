"""The one rule for typed record ids in events of a scanned stream (P2-READY S3b)."""

from __future__ import annotations

import re
import typing
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Annotated, Any

import pytest
from pydantic import BaseModel
from tl_core import confidentiality
from tl_core.services import proposals
from tl_core.services.errors import ServiceError
from tl_core.text import MSG_RECORD_ID, holds_record_id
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
        ("IWP.ReadinessEvaluated", {"checks": [{"resolve_via": [ID]}]}),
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


def test_the_proposal_the_server_names_in_a_recorded_step_passes() -> None:
    body = {"record_id": ID, "proposal": {"id": new_ulid(), "proposer": "agent:triage"}}
    passes(body, "Step.Recorded", "route.Traveler")
    refused({"proposal": {"id": ID}}, "id")
    refused({"proposal": {"proposer": ID}}, "proposer", "Step.Recorded", "route.Traveler")


DOC, REV, SCOPE_ID = new_ulid(), new_ulid(), new_ulid()
FRAGMENT = f"tlf:1/m/{DOC}@{REV}?s={SCOPE_ID}&e={'0' * 22}"


def test_a_canonical_fragment_carries_the_ids_it_names() -> None:
    body = {"fragment": FRAGMENT}
    assert walk_typed_ids("CreateFromFragment", body) == {DOC, REV, SCOPE_ID}
    assert walk_typed_ids("CreateFromFragment", {"fragment": f"tlf:1/d/{DOC}@~?p=2"}) == {DOC}


@pytest.mark.parametrize(
    ("command", "body"),
    [
        ("CreateFromFragment", {"fragment": f"{FRAGMENT}&x={ID}"}),
        ("CreateFromFragment", {"fragment": f"{FRAGMENT} {ID}"}),
        ("CreateFromFragment", {"fragment": f"see {FRAGMENT}"}),
        ("CreateFromFragment", {"fragment": ID}),
        ("CreateFromFragment", {"note": FRAGMENT}),
        ("CreateFromFragment", {"target_args": {"fragment": FRAGMENT}}),
        ("AttachView", {"fragment": FRAGMENT}),
    ],
)
def test_a_fragment_anywhere_else_or_with_free_text_is_refused(
    command: str, body: dict[str, Any]
) -> None:
    with pytest.raises(TypedIdError):
        walk_typed_ids(command, body)


def test_a_goal_ref_is_no_reference() -> None:
    with pytest.raises(TypedIdError):
        walk_typed_ids("SetPsetValues", {"intent": {"goal_ref": ID}})


def _open_fields(
    annotation: Any, path: tuple[str, ...], seen: tuple[type, ...]
) -> Iterator[tuple[str, ...]]:
    """The field paths of ``annotation`` that hold an open dictionary (or anything at all)."""
    origin = typing.get_origin(annotation)
    if isinstance(annotation, typing.TypeAliasType):
        yield from _open_fields(annotation.__value__, path, seen)
    elif annotation is Any or annotation is object or annotation is dict:
        yield path
    elif origin is Annotated:
        yield from _open_fields(typing.get_args(annotation)[0], path, seen)
    elif isinstance(origin, type) and issubclass(origin, Mapping):
        yield path
    elif isinstance(annotation, type) and issubclass(annotation, BaseModel):
        if annotation not in seen:
            for name, field in annotation.model_fields.items():
                yield from _open_fields(field.annotation, (*path, name), (*seen, annotation))
    elif origin is not typing.Literal:
        for inner in typing.get_args(annotation):
            yield from _open_fields(inner, path, seen)


def test_nothing_in_an_open_dictionary_of_a_command_is_a_reference_by_its_name() -> None:
    """A new proposable command with an open field must join ``_TYPED`` or ``_OPEN_IN``."""
    found: set[tuple[str, tuple[str, ...]]] = set()
    for name, (model, _) in proposals.command_table().items():
        for field_name, field in model.model_fields.items():
            if field_name != "intent":  # a fixed model
                for path in _open_fields(field.annotation, (field_name,), ()):
                    found.add((name, path))
    assert {"CreateRecord", "StartExtraction", "ChangeSetting"} <= {name for name, _ in found}
    loose: list[str] = []
    for name, path in sorted(found):
        body: Any = {"x_id": ID}
        for part in reversed(path):
            body = {part: body}
        try:
            walk_typed_ids(name, body)
        except TypedIdError:
            continue
        loose.append(f"{name}.{'.'.join(path)}")
    assert loose == []


def test_an_id_the_server_made_that_names_no_record_passes_in_a_text() -> None:
    event = new_ulid()
    body = {"body": f"HSE notified of {event}"}
    assert walk_typed_ids("PostToFeed", body, server_ids=frozenset({event})) == set()
    with pytest.raises(TypedIdError):
        walk_typed_ids("PostToFeed", body)
    with pytest.raises(TypedIdError):
        walk_typed_ids("PostToFeed", {"body": f"{event} {ID}"}, server_ids=frozenset({event}))


@pytest.mark.parametrize("target", [["RaisePunchItem"], {"RaisePunchItem": 1}, 3, None])
def test_a_target_command_that_is_no_name_gives_no_reference(target: Any) -> None:
    body = {"target_command": target, "target_args": {"subject_id": ID}}
    with pytest.raises(TypedIdError):
        walk_typed_ids("CreateFromFragment", body)


def test_a_text_is_read_as_it_is_at_any_depth() -> None:
    for before in ("", " ", "\n", "\t", "\u2013", "\u00a0", "\u201c"):
        assert holds_record_id(f"see{before or ' '}{ID}") and holds_record_id([{"a": before + ID}])
    assert holds_record_id({ID: 1})
    assert not holds_record_id([None, 3, "x" + ID, {"a": "see"}])


def test_a_value_from_before_the_rule_can_be_corrected_and_not_written_again() -> None:
    old, name = f"see {ID}", "psets.weld.welder"
    for new in ("W1", None):
        passes({"changes": {name: [old, new]}}, event="Item.Revised")
    refused({"changes": {name: ["W1", old]}}, name, event="Item.Revised")
    refused({"changes": {name: [old, f"and {ID}"]}}, name, event="Item.Revised")
    refused({"changes": {name: [old]}}, name, event="Item.Revised")
    refused({"changes": {name: [None, [old, "W1"]]}}, name, event="Item.Revised")
    refused({"values": {name: [old, "W1"]}}, name, event="Item.Revised")
    refused({"changes": {name: [old, "W1"]}}, name, event="Item.Created")
