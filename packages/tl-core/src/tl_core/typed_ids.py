"""One rule for record ids in what an event can be hidden by (P2-READY S3b, ADR-0016).

An event of a scanned stream (``confidentiality.SCANNED_STREAM_TYPES``) is hidden from whoever may
not read a record whose id it holds. A typed id would therefore tell whether it is such a record.
So an id is refused everywhere in the event, dictionary keys included and at any depth, unless it
is the WHOLE value of a field that names a record by design: a name ending ``_id`` or ``_ids``, or
one of the short lists below. Nothing a person or a file types is on a list, whatever its name.

``BaseUnitOfWork.append`` calls :func:`refuse_typed_ids`. ``services.proposals`` calls
:func:`walk_typed_ids` on the command an agent, a rule or a person proposes, before any lookup:
it is the only writer of ``core.Proposal``, so append does not walk that command again.

The error names the field, never the value, and reads the payload only: a hidden id and a
never-made one answer alike. Core threads are left out (a message tags records by design).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Final, cast

from tl_core.confidentiality import SCANNED_STREAM_TYPES
from tl_core.services.errors import ServiceError
from tl_core.text import MSG_RECORD_ID, record_ids_in

_CHECKED: Final = SCANNED_STREAM_TYPES - {"core.Thread"}
_PROPOSAL: Final = "core.Proposal"

#: Nothing below these is a reference: the names there are a schema's or a person's.
_TYPED: Final = frozenset({"psets", "values", "inputs", "parameters", "answers"})

#: Reference fields not ending ``_id``/``_ids``, wherever they stand.
_ALWAYS: Final = frozenset({("record_refs",)})
#: The same for the intent of a proposed command.
_INTENT: Final = frozenset(
    {("intent", "next", "target"), ("intent", "toward", "target"), ("intent", "goal_ref")}
)
#: And for one event type or command type: the path of dictionary keys, ``*`` for any one.
_OF: Final[Mapping[str, frozenset[tuple[str, ...]]]] = {
    # events
    "Step.Added": frozenset({("cause_ref",)}),
    "Item.SampleSelected": frozenset({("trigger",)}),
    "IWP.ReadinessEvaluated": frozenset({("checks", "resolve_via", "key")}),
    "Traveler.Created": frozenset({("gate_inspections", "*")}),
    "Traveler.Reconfigured": frozenset({("gate_inspections", "*")}),
    "Assignment.Offered": frozenset({("reassigned_from",)}),
    # commands
    "AssignMembers": frozenset({("system",)}),
    "AddIwpScope": frozenset({("iwp",), ("items",)}),
    "InvokeAction": frozenset({("targets",)}),
    "OfferAssignment": frozenset({("reassigned_from",)}),
    "RaiseIssue": frozenset({("owner_ref",)}),  # a person's account or a party, both looked up
}
#: A ``_id`` name no handler looks up: the caller chooses it.
_NOT_REFERENCES: Final = frozenset({"post_id"})

Path = tuple[str | int, ...]


class TypedIdError(ServiceError, ValueError):
    """A record id where only text belongs (422, ``record_id_in_text``)."""


def _refuse(names: list[str]) -> TypedIdError:
    clean = [n for n in names if not record_ids_in(n)]
    return TypedIdError(f"{clean[-1] if clean else 'payload'}: {MSG_RECORD_ID}")


def _is_reference(kind: str, names: list[str]) -> bool:
    if any(n.startswith("psets.") for n in names) or not _TYPED.isdisjoint(names[:-1]):
        return False
    name = names[-1]
    if name in _NOT_REFERENCES:
        return False
    if name.endswith(("_id", "_ids")):
        return True
    for pattern in (*_ALWAYS, *_INTENT, *_OF.get(kind, ())):
        if len(pattern) == len(names) and all(
            p in ("*", n) for p, n in zip(pattern, names, strict=True)
        ):
            return True
    return False


def walk_typed_ids(
    kind: str, value: Mapping[str, Any], *, references: frozenset[str] = frozenset()
) -> set[str]:
    """The ids of ``value`` (the payload of the event type, or the body of the command type,
    ``kind``) that stand as references; ``TypedIdError`` for any other. ``references`` are dotted
    paths (``answers.3.value``) a module says are references in this one command."""
    found: set[str] = set()
    todo: list[tuple[Any, Path]] = [(value, ())]
    while todo:
        item, path = todo.pop()
        names = [p for p in path if isinstance(p, str)]
        if isinstance(item, Mapping):
            for key, inner in cast("Mapping[Any, Any]", item).items():
                if record_ids_in(str(key)):
                    raise _refuse(names)
                todo.append((inner, (*path, str(key))))
        elif isinstance(item, (list, tuple, set, frozenset)):
            todo.extend((inner, (*path, n)) for n, inner in enumerate(cast("list[Any]", item)))
        elif item is not None and not isinstance(item, (bool, int, float)):
            text = str(item)
            ids = record_ids_in(text)
            if not ids:
                continue
            if kind == "Proposal.Failed" and names == ["error"]:
                continue  # the program's own text
            if kind == "Proposal.Accepted" and names == ["result_stream_id"]:
                text = text.removeprefix("thread:")
            whole = ids == [text]
            dotted = ".".join(str(p) for p in path)
            if not whole or not (dotted in references or _is_reference(kind, names)):
                raise _refuse(names)
            found.add(text)
    return found


def refuse_typed_ids(stream_type: str, event_type: str, payload: Mapping[str, Any]) -> None:
    """``TypedIdError`` when an event about to be written holds an id outside a reference field."""
    if stream_type not in _CHECKED:
        return
    if stream_type == _PROPOSAL:
        # ``proposals`` walked the command and the line built from it
        walked_there = ("command",)
        if event_type == "Proposal.Created":
            walked_there = ("command", "summary")
        payload = {k: v for k, v in payload.items() if k not in walked_there}
    walk_typed_ids(event_type, payload)
