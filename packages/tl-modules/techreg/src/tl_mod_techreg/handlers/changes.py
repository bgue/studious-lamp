"""ReviseRegisterItem and SupersedeItem: an Active item is revised, or replaced by a new one (S6a).

Both read their target as the viewer (hidden, absent and another project's item answer alike), then
its state (only Active passes), then the version. ``VoidItem`` is declared in ``kit.yaml`` and has
no code here. ``revise_item`` and ``create.create_item`` are what the import calls (S6b).
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Connection, Row, bindparam, text
from tl_core import confidentiality
from tl_core.kit.common import version_of
from tl_core.kit.errors import MSG_STALE, KitStaleError, KitStateError
from tl_core.ledger import Event, NewEvent
from tl_core.projection.pset import flatten
from tl_core.services.commands import Command, CommandResult
from tl_core.services.errors import NoChangesError, RecordNotFoundError
from tl_core.services.workflow import TransitionWorkflow, handle_transition_workflow
from tl_core.uow import UnitOfWork
from tl_core.util import new_ulid

from tl_mod_techreg import reconfig
from tl_mod_techreg.classes import child_class, normal
from tl_mod_techreg.commands import CreateItem, ReviseRegisterItem, SupersedeItem
from tl_mod_techreg.errors import (
    MSG_ITEM,
    MSG_NOT_ACTIVE,
    MSG_NOTHING,
)
from tl_mod_techreg.handlers.common import correlated, require_project, silent
from tl_mod_techreg.handlers.create import (
    Layer,
    checked_quantity,
    create_item,
    link_from,
    write_values,
)
from tl_mod_techreg.names import (
    ACTIVE,
    ITEM,
    ITEM_CLASS_SET,
    ITEM_REVISED,
    ITEM_SUPERSEDED,
    ITEM_TABLE,
    ORIGIN_SUPERSEDE,
    RESTRICTED,
    SCOPE_ITEM,
    SCOPE_ITEM_RELATION,
    SUPERSEDED_REASON,
    SUPERSEDES_RELATION,
    T_SUPERSEDE,
)
from tl_mod_techreg.rules import ItemTypeRule, current_rules

KEY_STATUSES = ("ok", "violation")
_PSETS = "psets."
#: Layers no command writes: nothing copies them.
_READ_ONLY = ("enrich", "src")

_ITEM_SQL = text(
    "SELECT t.*, t.class AS item_class, r.scope AS record_scope, r.voided, r.status, "
    "r.psets_json AS record_psets "
    f"FROM {ITEM_TABLE} t JOIN cur_core_record r ON r.id = t.id WHERE t.id = :id"
)
_SCOPE_ITEMS_SQL = text(
    "SELECT r.id FROM cur_links l JOIN cur_core_record r ON r.id = l.to_id "
    "WHERE l.from_id = :id AND l.relation = :relation AND l.status = 'active' "
    "AND r.type = :type AND r.voided = :voided AND r.scope IN :scopes ORDER BY l.last_seq"
).bindparams(bindparam("scopes", expanding=True))


@dataclass(frozen=True)
class _Value:
    """One property value of an input or of a record, with the layer ``SetPsetValues`` writes."""

    path: tuple[str, ...]  # below ``psets``
    pset: str
    layer: Layer
    key: str
    value: Any


def _placed(path: list[str], value: Any) -> _Value:
    if path[0] == "prj":
        return _Value(tuple(path), ".".join(path[:2]), "project", ".".join(path[2:]), value)
    key = ".".join(path[1:])
    layer: Layer = "custom" if path[1] == "x" else "standard"
    return _Value(tuple(path), path[0], layer, key, value)


def _given(values: Mapping[str, Mapping[str, Any]] | None) -> list[_Value]:
    return [
        _placed([*pset.split("."), *key.split(".")], value)
        for pset, props in sorted((values or {}).items())
        for key, value in sorted(props.items())
    ]


def _at(psets: Mapping[str, Any], path: tuple[str, ...]) -> Any:
    found: Any = psets
    for part in path:
        if not isinstance(found, dict):
            return None
        found = found.get(part)  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    return found  # pyright: ignore[reportUnknownVariableType]


def _grouped(values: list[_Value]) -> list[tuple[str, Layer, dict[str, Any]]]:
    found: dict[tuple[str, Layer], dict[str, Any]] = {}
    for v in values:
        found.setdefault((v.pset, v.layer), {})[v.key] = v.value
    return [(pset, layer, props) for (pset, layer), props in found.items()]


def _source_path(rule: ItemTypeRule | None) -> tuple[str, ...] | None:
    """The path below ``psets`` the type reads its quantity from, if it reads one."""
    source = None if rule is None else rule.credit.source
    if source is None or not source.startswith(_PSETS):
        return None
    return tuple(source.removeprefix(_PSETS).split("."))


def _psets_of(row: Row[Any]) -> dict[str, Any]:
    raw = row.record_psets
    return json.loads(raw) if isinstance(raw, str) else dict(raw or {})


def _read(conn: Connection, scope: str, item_id: str) -> Row[Any]:
    """The item in ``scope`` the viewer may read, if it is Active."""
    if confidentiality.is_hidden(conn, item_id):
        raise RecordNotFoundError(MSG_ITEM)
    row = conn.execute(_ITEM_SQL, {"id": item_id}).first()
    if row is None or row.record_scope != scope or bool(row.voided):
        raise RecordNotFoundError(MSG_ITEM)
    if (row.status or ACTIVE) != ACTIVE:
        raise KitStateError(MSG_NOT_ACTIVE)
    return row


def _require_version(conn: Connection, item_id: str, expected: int | None) -> None:
    if expected is not None and version_of(conn, item_id) != expected:
        raise KitStaleError(MSG_STALE)


def _append(
    uow: UnitOfWork, cmd: Command, item_id: str, event_type: str, payload: dict[str, object]
) -> list[Event]:
    done = uow.append(
        stream_id=item_id,
        stream_type=ITEM,
        scope=cmd.scope,
        expected_version=version_of(uow.conn(), item_id),
        events=[NewEvent(event_type=event_type, payload=silent({"record_id": item_id, **payload}))],
        actor=cmd.actor,
        source=cmd.source,
        correlation_id=cmd.correlation_id or new_ulid(),
        causation_id=cmd.causation_id,
    )
    return list(done.events)


def handle_revise_item(uow: UnitOfWork, cmd: ReviseRegisterItem) -> CommandResult:
    require_project(cmd)
    cmd = correlated(cmd)
    conn = uow.conn()
    _read(conn, cmd.scope, cmd.item)
    _require_version(conn, cmd.item, cmd.expected_version)
    return revise_item(
        uow,
        cmd,
        cmd.item,
        revision=cmd.revision,
        source_ref=cmd.source_ref,
        local_no=cmd.local_no,
        credit_qty=cmd.credit_qty,
        values=cmd.values,
    )


def revise_item(
    uow: UnitOfWork,
    cmd: Command,
    item_id: str,
    *,
    revision: str,
    source_ref: str | None = None,
    local_no: str | None = None,
    credit_qty: str | None = None,
    values: Mapping[str, Mapping[str, Any]] | None = None,
    key_status: str | None = None,
    pattern_code: str | None = None,
) -> CommandResult:
    """Revise one Active item the viewer may read. A ``None`` argument changes nothing;
    ``key_status`` is ``ok`` or ``violation`` (an empty word changes nothing, D21)."""
    cmd = correlated(cmd)
    conn = uow.conn()
    row = _read(conn, cmd.scope, item_id)
    psets = _psets_of(row)
    changed = [v for v in _given(values) if _at(psets, v.path) != v.value]
    qty, unit = row.credit_qty, row.credit_unit
    rule = current_rules().rule(conn, cmd.scope, row.pack, row.item_type)
    source = _source_path(rule)
    if credit_qty is not None:
        qty, unit = credit_qty, unit if rule is None else rule.credit.unit
    elif rule is not None and source is not None and any(v.path == source for v in changed):
        found = next(v.value for v in changed if v.path == source)
        qty = checked_quantity(None if found is None else str(found))
        unit = rule.credit.unit
    after: dict[str, tuple[Any, Any]] = {
        "revision": (row.revision, revision),
        "credit_qty": (row.credit_qty, qty),
        "credit_unit": (row.credit_unit, unit),
    }
    if local_no is not None:
        after["local_no"] = (row.local_no, local_no)
    if key_status:
        if key_status not in KEY_STATUSES:
            raise ValueError("a key is ok or in violation")
        after["key_status"] = (row.key_status, key_status)
    if pattern_code is not None:
        after["pattern_code"] = (row.pattern_code, pattern_code)
    changes: dict[str, list[Any]] = {
        field: [old, new] for field, (old, new) in after.items() if old != new
    }
    for v in changed:
        changes["psets." + ".".join(v.path)] = [_at(psets, v.path), v.value]
    ref = row.source_ref if source_ref is None else source_ref
    if not changes and ref == row.source_ref:
        raise NoChangesError(MSG_NOTHING)
    events = _append(
        uow, cmd, item_id, ITEM_REVISED,
        {"revision": revision, "source_ref": ref, "changes": changes},
    )  # fmt: skip
    for pset, layer, props in _grouped(changed):
        written = write_values(uow, cmd, item_id, version_of(conn, item_id), pset, layer, props)
        events.extend(written.events)
    reconfig.flag_reconfig(uow, item_id, tuple(sorted(changes)))
    return CommandResult(
        stream_id=item_id, key=row.item_key, version=version_of(conn, item_id), events=events
    )


def _scope_items(conn: Connection, scope: str, item_id: str) -> list[str]:
    """The live scope items the item belongs to that the viewer may read."""
    params = {
        "id": item_id,
        "relation": SCOPE_ITEM_RELATION,
        "type": SCOPE_ITEM,
        "voided": False,
        "scopes": [scope, "company"],
    }
    found = [str(r[0]) for r in conn.execute(_SCOPE_ITEMS_SQL, params)]
    hidden = confidentiality.hidden_among(conn, found)
    return [i for i in found if i not in hidden]


def handle_supersede_item(uow: UnitOfWork, cmd: SupersedeItem) -> CommandResult:
    """The new item through the create path, then the old one Superseded, in one unit of work. The
    result names the old item, as every act's does; ``Item.Superseded`` names the new one."""
    require_project(cmd)
    cmd = correlated(cmd)
    conn = uow.conn()
    old = _read(conn, cmd.scope, cmd.item)
    _require_version(conn, cmd.item, cmd.expected_version)
    parent_id = old.parent_id if cmd.parent_id is None else cmd.parent_id
    restricted = normal(old.item_class) == RESTRICTED

    psets = _psets_of(old)
    values = {
        tuple(path): _placed(path, value)
        for path, value in flatten(psets)
        if path[0] not in _READ_ONLY
    }
    given = _given(cmd.values)
    for v in given:
        if v.value is None:
            values.pop(v.path, None)
        else:
            values[v.path] = v
    source = _source_path(current_rules().rule(conn, cmd.scope, old.pack, old.item_type))
    qty: str | None = old.credit_qty
    if source is not None and any(v.path == source for v in given):  # derived again
        found = values.get(source)
        qty = checked_quantity(None if found is None else str(found.value))
    grouped = _grouped(list(values.values()))

    made = create_item(
        uow,
        CreateItem(
            actor=cmd.actor,
            source=cmd.source,
            scope=cmd.scope,
            correlation_id=cmd.correlation_id,
            causation_id=cmd.causation_id,
            item_type=old.item_type,
            pack=old.pack,
            parent_id=parent_id,
            key=cmd.key,
            local_no=cmd.local_no,
            revision=cmd.revision,
            values={pset: props for pset, layer, props in grouped if layer == "standard"},
            credit_qty=qty,
        ),
        origin=ORIGIN_SUPERSEDE,
        item_class=RESTRICTED if restricted else None,
        scope_item_ids=_scope_items(conn, cmd.scope, cmd.item),
        layered=[g for g in grouped if g[1] != "standard"],
    )
    new_id = made.stream_id
    events = list(made.events)
    events.extend(link_from(uow, cmd, new_id, cmd.item, SUPERSEDES_RELATION).events)
    if restricted:  # keep it restricted by its own act when its parent is lowered (D35)
        under_restricted = parent_id is not None and child_class(conn, parent_id) == RESTRICTED
        act_id = old.class_act or (None if under_restricted else new_ulid())
        if act_id is not None:
            events.extend(
                _append(
                    uow,
                    cmd,
                    new_id,
                    ITEM_CLASS_SET,
                    {"class": RESTRICTED, "reason": SUPERSEDED_REASON, "act_id": act_id},
                )  # fmt: skip
            )
    events.extend(
        _append(uow, cmd, cmd.item, ITEM_SUPERSEDED, {"by_item_id": new_id, "reason": cmd.reason})
    )
    moved = handle_transition_workflow(
        uow,
        TransitionWorkflow(
            actor=cmd.actor,
            source=cmd.source,
            scope=cmd.scope,
            correlation_id=cmd.correlation_id,
            causation_id=cmd.causation_id,
            stream_id=cmd.item,
            expected_version=version_of(conn, cmd.item),
            transition=T_SUPERSEDE,
            reason=None,
        ),
        by_module=True,
    )
    events.extend(moved.events)
    return CommandResult(
        stream_id=cmd.item, key=old.item_key, version=version_of(conn, cmd.item), events=events
    )
