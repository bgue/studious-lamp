"""One rule for record ids in what an event can be hidden by (P2-READY S3b, ADR-0016).

An event of a scanned stream (``confidentiality.SCANNED_STREAM_TYPES``) is hidden from whoever may
not read a record whose id it holds. A typed id would therefore tell whether it is such a record.
So an id is refused everywhere in the event, dictionary keys included and at any depth, unless it
is the WHOLE value of a field that names a record by design: a name ending ``_id`` or ``_ids``, or
one of the short lists below. Nothing a person or a file types is on a list, whatever its name.
The one value that is more than an id is the canonical locator of ``CreateFromFragment``.

``BaseUnitOfWork.append`` calls :func:`refuse_typed_ids`. ``services.proposals`` calls
:func:`walk_typed_ids` on the command an agent, a rule or a person proposes, before any lookup:
it is the only writer of ``core.Proposal``, so append does not walk that command again.

The error names the field, never the value, and reads the payload only: a hidden id and a
never-made one answer alike. Core threads are left out here (a message tags records by design, in
``record_refs``); the handlers of typed message text and of a dispatch call :func:`refuse_id_in`.
A message that arrives from outside (SMS, chat bridge) is stored as it came: it is never refused
or lost.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Final, cast

from tl_core.confidentiality import SCANNED_STREAM_TYPES
from tl_core.locators.fragment import FragmentError, ModelFragment, parse_fragment
from tl_core.modules import module_proposables
from tl_core.services.errors import ServiceError
from tl_core.text import MSG_RECORD_ID, record_ids_in

_CHECKED: Final = SCANNED_STREAM_TYPES - {"core.Thread"}
_PROPOSAL: Final = "core.Proposal"

#: Nothing below these is a reference: the names there are a schema's or a person's.
_TYPED: Final = frozenset(
    {"psets", "values", "inputs", "parameters", "answers", "numbering", "options"}
)
#: The same for an open dictionary of one command whose name is an ordinary one elsewhere.
_OPEN_IN: Final[Mapping[str, frozenset[str]]] = {
    "ChangeSetting": frozenset({"value"}),
    "RequestPermit": frozenset({"request_pin"}),
    "UpdateRecord": frozenset({"changes"}),
}

#: Reference fields not ending ``_id``/``_ids``, wherever they stand.
_ALWAYS: Final = frozenset({("record_refs",)})
#: The same for the intent of a proposed command.
_INTENT: Final = frozenset({("intent", "next", "target"), ("intent", "toward", "target")})
#: And for one event type or command type: the path of dictionary keys, ``*`` for any one.
_OF: Final[Mapping[str, frozenset[tuple[str, ...]]]] = {
    # events
    "Step.Added": frozenset({("cause_ref",)}),
    "Step.Recorded": frozenset({("proposal", "id")}),  # stamped by ``accept_proposal``
    "Item.SampleSelected": frozenset({("trigger",)}),
    # the program's list of what blocks a check: references (``intent.PAYLOAD_REFS`` hides them)
    "IWP.ReadinessEvaluated": frozenset(
        {("checks", "resolve_via"), ("checks", "resolve_via", "key")}
    ),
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
#: Events whose ``changes`` hold ``[before, after]`` per field. The handler copies the value before
#: from the record, where an earlier event of the same stream put it, so only the value after is
#: new: an id written before this rule was there can be corrected or cleared.
_PAIRS: Final = frozenset({"Item.Revised"})
#: A ``_id`` name no handler looks up: the caller chooses it.
_NOT_REFERENCES: Final = frozenset({"post_id"})

Path = tuple[str | int, ...]


class TypedIdError(ServiceError, ValueError):
    """A record id where only text belongs (422, ``record_id_in_text``)."""


def _refuse(names: list[str]) -> TypedIdError:
    clean = [n for n in names if not record_ids_in(n)]
    return TypedIdError(f"{clean[-1] if clean else 'payload'}: {MSG_RECORD_ID}")


def refuse_id_in(field: str, text: str) -> None:
    """``TypedIdError`` when ``text``, typed into ``field``, holds a record id (a handler's check
    of a text that is copied into a checked stream, or that no stream rule covers)."""
    if record_ids_in(text):
        raise _refuse([field])


def _fragment_ids(text: str) -> set[str]:
    """The ids a canonical locator names: its document, revision and model scope. Empty for any
    other text, so free text beside or inside a locator is refused like any typed id."""
    try:
        found = parse_fragment(text)
    except FragmentError:
        return set()
    ids = {found.doc, found.rev}
    if isinstance(found, ModelFragment) and found.scope is not None:
        ids.add(found.scope)
    return ids


def _is_reference(kind: str, names: list[str]) -> bool:
    typed = _TYPED | _OPEN_IN.get(kind, frozenset())
    if any(n.startswith("psets.") for n in names) or not typed.isdisjoint(names[:-1]):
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


def _read_as(kind: str, value: Mapping[str, Any], names: list[str]) -> tuple[str, list[str]] | None:
    """The command whose rows judge the field ``names``, and its path there. ``target_args`` of
    ``CreateFromFragment`` is the body of the command ``target_command`` names; ``None``, no name
    is a reference, when it is no mapping or no module proposes that command."""
    if kind != "CreateFromFragment" or names[:1] != ["target_args"]:
        return kind, names
    target = value.get("target_command")
    known = {row.model.__name__ for row in module_proposables().values()} - {kind}
    if len(names) < 2 or not isinstance(value.get("target_args"), Mapping):
        return None
    return (target, names[1:]) if isinstance(target, str) and target in known else None


def walk_typed_ids(
    kind: str,
    value: Mapping[str, Any],
    *,
    references: frozenset[str] = frozenset(),
    server_ids: frozenset[str] = frozenset(),
) -> set[str]:
    """The ids of ``value`` (the payload of the event type, or the body of the command type,
    ``kind``) that stand as references; ``TypedIdError`` for any other. ``references`` are dotted
    paths (``answers.3.value``) a module says are references in this one command.
    ``server_ids`` are ids the program made that name no record (the event a rule answers): they
    may stand in a text."""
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
            parts = list(enumerate(cast("list[Any]", item)))
            if kind in _PAIRS and path[:1] == ("changes",) and len(path) == 2 and len(parts) == 2:
                parts = parts[1:]
            todo.extend((inner, (*path, n)) for n, inner in parts)
        elif item is not None and not isinstance(item, (bool, int, float)):
            text = str(item)
            ids = [i for i in record_ids_in(text) if i not in server_ids]
            if not ids:
                continue
            if kind == "Proposal.Failed" and names == ["error"]:
                continue  # the program's own text
            if kind == "Proposal.Accepted" and names == ["result_stream_id"]:
                text = text.removeprefix("thread:")
            if kind == "CreateFromFragment" and path == ("fragment",):
                if set(ids) <= _fragment_ids(text):
                    found.update(ids)
                    continue
            whole = ids == [text]
            dotted = ".".join(str(p) for p in path)
            read = _read_as(kind, value, names) if whole else None
            if not whole or not (
                dotted in references or (read is not None and _is_reference(*read))
            ):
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
