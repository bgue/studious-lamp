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
import re
from typing import Any

from sqlalchemy import Connection
from tl_core.ledger import NewEvent
from tl_core.numbering.allocator import allocate_key, segment_values
from tl_core.numbering.config import numbering_for
from tl_core.services.commands import CommandResult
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
from tl_core.uow import UnitOfWork
from tl_core.util import new_ulid

from tl_mod_techreg.classes import child_class
from tl_mod_techreg.commands import QUANTITY_PATTERN, CreateItem
from tl_mod_techreg.errors import (
    MSG_CREDIT,
    MSG_ITEM_TYPE,
    MSG_KEY,
    MSG_KEY_ALLOCATED,
    MSG_KEY_COMPOSED,
    MSG_KEY_NEEDED,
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
    SCOPE_ITEM,
    SCOPE_ITEM_RELATION,
)
from tl_mod_techreg.rules import ItemTypeRule, current_rules

RESERVED_KEY_CHARS = frozenset("@")
_QUANTITY = re.compile(QUANTITY_PATTERN)


def _counter_value(scope: str, parent_id: str) -> str:
    """The value of the pattern's one field: a digest of the parent, letters and digits only."""
    return hashlib.sha256(f"{scope}:{parent_id}".encode()).hexdigest()[:24]


def _credit(rule: ItemTypeRule, cmd: CreateItem) -> tuple[str | None, str | None]:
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
    if qty is not None and _QUANTITY.fullmatch(qty) is None:
        raise PsetValidationError(MSG_CREDIT, [])
    return qty, unit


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
    uow: UnitOfWork, cmd: CreateItem, rule: ItemTypeRule, parent: ItemRef | None, record_id: str
) -> tuple[str, str | None]:
    """``(key, local_no)`` by the numbering rule the field door takes; the key is not yet checked
    against the project's keys unless it was allocated (the allocator skips a taken number)."""
    conn = uow.conn()
    kind = rule.numbering.for_create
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
        raise ReservedKeyError("a key may not hold '@'")
    return cmd.key, cmd.local_no


def handle_create_item(uow: UnitOfWork, cmd: CreateItem) -> CommandResult:
    """Create one item (state Active) with its ``Item.Created`` event, its values and its link."""
    require_project(cmd)
    cmd = correlated(cmd)
    conn = uow.conn()
    parent = _parent(conn, cmd)
    rule = current_rules().rule(conn, cmd.scope, cmd.pack, cmd.item_type)
    if rule is None:
        raise RecordNotFoundError(MSG_ITEM_TYPE)
    _check_parent(rule, parent)
    if any(name not in cmd.values for name in rule.required_psets):
        raise PsetValidationError(MSG_PSETS, [f"psets.{n}: required" for n in rule.required_psets])
    qty, unit = _credit(rule, cmd)
    record_id = new_ulid()
    key, local_no = _key(uow, cmd, rule, parent, record_id)
    if key_taken(conn, cmd.scope, key):  # any record: hidden or not, voided or not, any type
        raise DuplicateKeyError(MSG_KEY)
    scope_item_id = (
        None
        if cmd.scope_item is None
        else load_by_key(conn, cmd.scope, cmd.scope_item, SCOPE_ITEM, MSG_SCOPE_ITEM)
    )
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
                        "scope_item_id": scope_item_id,
                        "revision": cmd.revision,
                        "source_ref": cmd.source_ref,
                        "credit_qty": qty,
                        "credit_unit": unit,
                        "values": cmd.values or None,
                        "origin": ORIGIN_CREATED,
                        "key_status": "ok",
                        "pattern_code": None,
                        # the parent's class, copied at create (a restricted parent has restricted
                        # children); the projector writes it, a rebuild reads it from this event
                        "class": None if parent is None else child_class(conn, parent.id),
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
    for pset, values in sorted(cmd.values.items()):
        written = handle_set_pset_values(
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
                layer="standard",
                values=values,
            ),
        )
        events.extend(written.events)
        version = written.version
    if scope_item_id is not None:
        linked = handle_add_link(
            uow,
            AddLink(
                actor=cmd.actor,
                source=cmd.source,
                scope=cmd.scope,
                correlation_id=cmd.correlation_id,
                causation_id=cmd.causation_id,
                from_id=record_id,
                to_id=scope_item_id,
                relation=SCOPE_ITEM_RELATION,
                link_source="rule",
            ),
            by_module=True,
        )
        events.extend(linked.events)
    return CommandResult(stream_id=record_id, key=key, version=version, events=events)
