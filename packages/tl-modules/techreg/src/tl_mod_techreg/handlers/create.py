"""CreateItem: one register item, numbered, classed and linked in one unit of work.

In order: the project check, the parent read as the viewer (hidden equals missing), the rules of the
item type through ``rules.current_rules()``, the parent type, the key (given, composed or
allocated), whether any record already holds the key (one text for every reason), the scope item
read as the viewer, the record and ``Item.Created`` in one append (the class is the parent's,
``child_class``), the property set values, and the ``belongs_to`` link to the scope item. The word
``techreg.item.create`` is the command row's (``module.py``); the dispatcher checks it before this
handler runs.

The key of an ``allocated`` item is ``{parent.key}-FW{seq:02}``. The allocator numbers by the
letters and digits of a field value, and a key holds hyphens, so the counter is keyed by a digest of
the parent's id (one counter for each parent, gap-free, and no id in the counter's stream) and the
parent's key is put in front of the sequence afterwards. The allocation names the new record, so its
event is hidden with it.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from typing import Any

from sqlalchemy import Connection
from tl_core.kit.errors import KitStateError
from tl_core.ledger import NewEvent
from tl_core.numbering.allocator import allocate_key, segment_values
from tl_core.numbering.config import numbering_for
from tl_core.services.commands import Command, CommandResult
from tl_core.services.errors import (
    DuplicateKeyError,
    KeyRequiredError,
    NoNumberingPatternError,
    NumberingValueError,
    PsetValidationError,
    RecordNotFoundError,
    ReservedKeyError,
    UnsupportedRecordTypeError,
)
from tl_core.services.links import AddLink, handle_add_link
from tl_core.services.psets import SetPsetValues, handle_set_pset_values
from tl_core.services.records import RESERVED_KEY_CHARS
from tl_core.uow import UnitOfWork
from tl_core.util import new_ulid
from tl_mod_awp.progress.sources import MSG_TAKEN

from tl_mod_techreg import credit_source
from tl_mod_techreg.classes import child_class, normal
from tl_mod_techreg.commands import CreateItem
from tl_mod_techreg.errors import (
    MSG_CREDIT,
    MSG_ITEM_TYPE,
    MSG_KEY,
    MSG_KEY_ALLOCATED,
    MSG_KEY_COMPOSED,
    MSG_KEY_NEEDED,
    MSG_KEY_RESERVED,
    MSG_PARENT,
    MSG_PARENT_NEEDED,
    MSG_PARENT_TYPE,
    MSG_PSETS,
    MSG_SCOPE_ITEM,
)
from tl_mod_techreg.handlers.common import (
    ItemRef,
    correlated,
    key_taken,
    load_active_item,
    load_by_key,
    require_project,
    silent,
)
from tl_mod_techreg.names import (
    FW_PATTERN,
    ITEM,
    ITEM_CREATED,
    ORIGIN_CREATED,
    ORIGIN_IMPORT,
    SCOPE_ITEM,
    SCOPE_ITEM_RELATION,
)
from tl_mod_techreg.rules import ItemTypeRule, Layer, NumberingKind, current_rules
from tl_mod_techreg.values import checked_quantity


def _counter_value(scope: str, parent_id: str) -> str:
    """The value of the pattern's one field: a digest of the parent, letters and digits only."""
    return hashlib.sha256(f"{scope}:{parent_id}".encode()).hexdigest()[:24]


def credit_of(rule: ItemTypeRule, cmd: CreateItem) -> tuple[str | None, str | None]:
    """``(credit_qty, credit_unit)``: the unit is the type's; a quantity is given, read from a
    value of the item (``psets.<pset>.<property>``), or 1 for a count."""
    unit = rule.credit.unit
    if cmd.credit_unit is not None and cmd.credit_unit != unit:
        raise PsetValidationError(MSG_CREDIT, [])
    qty: str | None = cmd.credit_qty
    if qty is None and rule.credit.source is not None:
        parts = rule.credit.source.split(".")
        found: Any = cmd.values
        if parts[0] == "psets":
            for part in parts[1:]:
                found = found.get(part) if isinstance(found, dict) else None  # pyright: ignore[reportUnknownMemberType]
            qty = None if found is None else str(found)  # pyright: ignore[reportUnknownArgumentType]
    if qty is None and unit == "count":
        qty = "1"
    return checked_quantity(qty), unit


def write_values(
    uow: UnitOfWork,
    cmd: Command,
    record_id: str,
    version: int,
    pset: str,
    layer: Layer,
    values: Mapping[str, Any],
) -> CommandResult:
    """``SetPsetValues`` as part of a register command."""
    return handle_set_pset_values(
        uow,
        SetPsetValues(
            actor=cmd.actor,
            source=cmd.source,
            scope=cmd.scope,
            correlation_id=cmd.correlation_id,
            causation_id=cmd.causation_id,
            stream_id=record_id,
            expected_version=version,
            pset=pset,
            layer=layer,
            values=dict(values),
        ),
    )


def link_from(
    uow: UnitOfWork, cmd: Command, from_id: str, to_id: str, relation: str
) -> CommandResult:
    """A link a register command makes (source ``rule``)."""
    return handle_add_link(
        uow,
        AddLink(
            actor=cmd.actor,
            source=cmd.source,
            scope=cmd.scope,
            correlation_id=cmd.correlation_id,
            causation_id=cmd.causation_id,
            from_id=from_id,
            to_id=to_id,
            relation=relation,
            link_source="rule",
        ),
        by_module=True,
    )


def _parent(conn: Connection, cmd: CreateItem) -> ItemRef | None:
    if cmd.parent_id is None:
        return None
    return load_active_item(conn, cmd.scope, cmd.parent_id, MSG_PARENT)


def _check_parent(rule: ItemTypeRule, parent: ItemRef | None) -> None:
    if parent is None:
        if rule.parents:
            raise RecordNotFoundError(MSG_PARENT_NEEDED)
        return
    if parent.item_type not in rule.parents:
        raise UnsupportedRecordTypeError(MSG_PARENT_TYPE)


def _key(
    uow: UnitOfWork,
    cmd: CreateItem,
    kind: NumberingKind,
    parent: ItemRef | None,
    record_id: str,
) -> tuple[str, str | None]:
    """``(key, local_no)`` by the numbering ``kind`` of the door; the key is not yet checked
    against the project's keys unless it was allocated (the allocator skips a taken number)."""
    conn = uow.conn()
    if kind == "allocated":
        if cmd.key is not None:
            raise NumberingValueError(MSG_KEY_ALLOCATED)
        if parent is None:
            raise RecordNotFoundError(MSG_PARENT_NEEDED)
        pattern = numbering_for(conn).get(FW_PATTERN)
        if pattern is None:
            raise NoNumberingPatternError(f"no numbering pattern {FW_PATTERN!r}")
        digest = _counter_value(cmd.scope, parent.id)
        made = allocate_key(
            uow,
            pattern=pattern,
            scope=cmd.scope,
            values=segment_values(pattern, cmd.scope, {"parent": digest}),
            record_id=record_id,
            record_type=ITEM,
            actor=cmd.actor,
            source=cmd.source,
            correlation_id=cmd.correlation_id,
            causation_id=cmd.causation_id,
            is_taken=lambda candidate: key_taken(
                conn, cmd.scope, parent.key + candidate[len(digest) :]
            ),
        )
        local = made.key[len(digest) + 1 :]
        return f"{parent.key}-{local}", local
    if cmd.key is None:
        raise KeyRequiredError(MSG_KEY_NEEDED)
    if kind == "composed":
        if parent is None:
            raise RecordNotFoundError(MSG_PARENT_NEEDED)
        if cmd.local_no is not None and cmd.key != f"{parent.key}-{cmd.local_no}":
            raise NumberingValueError(MSG_KEY_COMPOSED)
    if RESERVED_KEY_CHARS & set(cmd.key):
        raise ReservedKeyError(MSG_KEY_RESERVED)
    return cmd.key, cmd.local_no


def _require_one_credit_path(conn: Connection, scope_item_ids: Sequence[str], of: str) -> None:
    """``KitStateError`` with one text, whatever takes the credit and whoever may read it. A
    supersede and an import pass their own scope items: one copies links as they are, the other
    refuses the row in its plan."""
    if any(credit_source.path_taken(conn, scope_item, of) for scope_item in scope_item_ids):
        raise KitStateError(MSG_TAKEN)


def handle_create_item(uow: UnitOfWork, cmd: CreateItem) -> CommandResult:
    """Create one item (state Active) with its ``Item.Created`` event, its values and its link;
    the package of its scope item is recorded again."""
    cmd = correlated(cmd)
    made = create_item(uow, cmd)
    fed = credit_source.scope_items_of(uow.conn(), made.stream_id)
    events = [*made.events, *credit_source.recompute(uow, cmd, fed)]
    return made.model_copy(update={"events": events})


def create_item(
    uow: UnitOfWork,
    cmd: CreateItem,
    *,
    origin: str = ORIGIN_CREATED,
    item_class: str | None = None,
    scope_item_ids: Sequence[str] | None = None,
    layered: Sequence[tuple[str, Layer, Mapping[str, Any]]] = (),
    key_status: str = "ok",
    pattern_code: str | None = None,
    no_credit: bool = False,
) -> CommandResult:
    """The create path, for every command that makes an item. ``item_class`` can only raise the
    class (a supersede of a restricted item): without it the class is the parent's.
    ``scope_item_ids`` replaces the lookup of ``cmd.scope_item``; the caller has read them as the
    viewer. ``layered`` are ``(pset, layer, values)`` outside the standard layer. An item of
    ``origin`` ``import`` is numbered by the type's import rule, not its field rule. ``no_credit``
    (a successor under an upgraded pack) leaves the quantity empty: nothing is derived, no 1."""
    require_project(cmd)
    cmd = correlated(cmd)
    conn = uow.conn()
    parent = _parent(conn, cmd)
    rule = current_rules().rule(conn, cmd.scope, cmd.pack, cmd.item_type)
    if rule is None:
        raise RecordNotFoundError(MSG_ITEM_TYPE)
    _check_parent(rule, parent)
    present = {*cmd.values, *(name for name, _, _ in layered)}
    if any(name not in present for name in rule.required_psets):
        raise PsetValidationError(MSG_PSETS, [f"psets.{n}: required" for n in rule.required_psets])
    qty, unit = credit_of(rule, cmd)
    if no_credit:
        qty = None
    record_id = new_ulid()
    numbering = rule.numbering
    kind = numbering.rule if origin == ORIGIN_IMPORT else numbering.for_create
    key, local_no = _key(uow, cmd, kind, parent, record_id)
    if key_taken(conn, cmd.scope, key):  # any record: hidden or not, voided or not, any type
        raise DuplicateKeyError(MSG_KEY)
    if scope_item_ids is None:
        scope_item_ids = (
            []
            if cmd.scope_item is None
            else [load_by_key(conn, cmd.scope, cmd.scope_item, SCOPE_ITEM, MSG_SCOPE_ITEM)]
        )
        # after the scope item is read as the viewer: a hidden or unknown one answers as before
        _require_one_credit_path(conn, scope_item_ids, cmd.item_type)
    inherited = None if parent is None else child_class(conn, parent.id)
    made = uow.append(
        stream_id=record_id,
        stream_type=ITEM,
        scope=cmd.scope,
        expected_version=0,
        events=[
            NewEvent(
                event_type="Record.Created",
                payload={
                    "record_type": ITEM,
                    "key": key,
                    "title": key,
                    "description": None,
                    "psets": {},
                },
            ),
            NewEvent(
                event_type=ITEM_CREATED,
                payload=silent(
                    {
                        "record_id": record_id,
                        "item_type": cmd.item_type,
                        "pack": cmd.pack,
                        "key": key,
                        "local_no": local_no,
                        "parent_id": None if parent is None else parent.id,
                        "tag_id": None,
                        "scope_item_id": next(iter(scope_item_ids), None),
                        "revision": cmd.revision,
                        "source_ref": cmd.source_ref,
                        "credit_qty": qty,
                        "credit_unit": unit,
                        "values": cmd.values or None,
                        "origin": origin,
                        "key_status": key_status,
                        "pattern_code": pattern_code,
                        # the parent's class, copied at create (a restricted parent has restricted
                        # children); the projector writes it, a rebuild reads it from this event
                        "class": normal(item_class) or inherited,
                    }
                ),
            ),
        ],
        actor=cmd.actor,
        source=cmd.source,
        correlation_id=cmd.correlation_id or new_ulid(),
        causation_id=cmd.causation_id,
    )
    events = list(made.events)
    version = made.new_version
    written_values: list[tuple[str, Layer, Mapping[str, Any]]] = [
        (pset, "standard", values) for pset, values in sorted(cmd.values.items())
    ]
    for pset, layer, values in (*written_values, *layered):
        written = write_values(uow, cmd, record_id, version, pset, layer, values)
        events.extend(written.events)
        version = written.version
    for scope_item_id in scope_item_ids:
        linked = link_from(uow, cmd, record_id, scope_item_id, SCOPE_ITEM_RELATION)
        events.extend(linked.events)
    return CommandResult(stream_id=record_id, key=key, version=version, events=events)
