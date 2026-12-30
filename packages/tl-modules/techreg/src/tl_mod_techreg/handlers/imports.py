"""``ApplyRegisterImport`` and the reads behind a plan (S6b, design 3.1).

``make_plan`` reads in a fixed number of statements, whatever the size of the file: the items of
the project the viewer may read (the class filter is in the statement), every record key of the
project (only ever answered ``key not available``), and the scope items the viewer may read. Each
scope item a new row names is then asked once per item type whether it takes credit another way
(``credit_source.path_taken``: a yes or no, with no viewer).

The command plans again under the applier and refuses a plan that differs, then writes new rows
through ``create_item`` (parents first; the class is the parent's, read in this unit) and changed
rows through ``revise_item``, all in one unit of work, source ``import:<run>``.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass, replace
from functools import cache
from typing import Any

from sqlalchemy import Connection, text
from tl_core import confidentiality
from tl_core.kit.errors import KitRuleError, KitStaleError
from tl_core.ledger import Event
from tl_core.numbering.config import numbering_for
from tl_core.schema_provider import get_provider
from tl_core.services.commands import CommandResult
from tl_core.services.errors import NoChangesError, RecordNotFoundError, UnsupportedFieldError
from tl_core.uow import UnitOfWork

from tl_mod_techreg import credit_source
from tl_mod_techreg.commands import ApplyRegisterImport, CreateItem
from tl_mod_techreg.errors import (
    MSG_IMPORT_NOTHING,
    MSG_INVALID_ROWS,
    MSG_ITEM_TYPE,
    MSG_PACK_NOT_ADOPTED,
    MSG_PLAN_CHANGED,
    MSG_TOO_MANY_ROWS,
    NO_VERSION,
)
from tl_mod_techreg.handlers.changes import revise_item
from tl_mod_techreg.handlers.common import correlated, require_project
from tl_mod_techreg.handlers.create import create_item
from tl_mod_techreg.imports.mapping import (
    MappingError,
    RegisterMapping,
    parse_mapping,
    read_rows,
)
from tl_mod_techreg.imports.plan import Existing, Plan, plan_register_import
from tl_mod_techreg.imports.reading import MAX_DATA_ROWS
from tl_mod_techreg.names import ACTIVE, ITEM_TABLE, ORIGIN_IMPORT, SCOPE_ITEM
from tl_mod_techreg.rules import RuleOfItem, current_rules, item_rule

_ITEMS = (
    "SELECT r.id, r.key, r.voided, r.status, r.psets_json, t.item_type, t.pack, t.parent_id, "
    "t.local_no, t.revision, t.credit_qty, t.credit_unit "
    f"FROM {ITEM_TABLE} t JOIN cur_core_record r ON r.id = t.id WHERE r.scope = :scope AND "
)
_KEYS_SQL = text("SELECT key FROM cur_core_record WHERE scope = :scope AND key IS NOT NULL")
_SCOPE_ITEMS = (
    "SELECT r.id, r.key FROM cur_core_record r "
    "WHERE r.scope = :scope AND r.type = :type AND r.voided = :voided AND "
)


@dataclass(frozen=True)
class Planned:
    plan: Plan
    existing: dict[str, Existing]
    scope_items: dict[str, str]  # key -> id


def _items(conn: Connection, scope: str) -> tuple[list[Any], dict[str, str]]:
    """The items of the project the viewer may read, and their keys by id."""
    clause, params = confidentiality.not_hidden("r.id")
    rows = list(conn.execute(text(_ITEMS + clause), {"scope": scope, **params}))
    return rows, {str(r.id): str(r.key) for r in rows}


def make_plan(
    conn: Connection, scope: str, pack: str, mapping: RegisterMapping, rows: Sequence[object]
) -> Planned:
    """The plan of ``rows`` as the current viewer reads the project. ``pack`` must be in force:
    it is what the file's new items name."""
    version = current_rules().version_in_force(scope, pack)
    if version != pack:
        raise KitRuleError(MSG_PACK_NOT_ADOPTED.format(pack=pack, held=version or NO_VERSION))
    parsed = read_rows(rows, mapping)
    types = {r.item_type for r in parsed if r.item_type}
    rules = {
        t: known
        for t in sorted(types)
        if (known := current_rules().rule(conn, scope, pack, t)) is not None
    }
    of_items: dict[tuple[str, str], RuleOfItem] = {}

    def rule_of_item(of_pack: str, item_type: str) -> RuleOfItem:
        if (of_pack, item_type) not in of_items:
            of_items[of_pack, item_type] = item_rule(conn, scope, of_pack, item_type)
        return of_items[of_pack, item_type]

    items, keys = _items(conn, scope)
    existing: dict[str, Existing] = {}
    for r in items:
        if bool(r.voided) or (r.status or ACTIVE) != ACTIVE:
            continue
        raw = r.psets_json
        of = rule_of_item(str(r.pack), str(r.item_type))
        existing[str(r.key)] = Existing(
            id=str(r.id),
            key=str(r.key),
            item_type=str(r.item_type),
            rule=of.rule,
            upgraded=of.upgraded,
            made=of.made,
            parent_key=None if r.parent_id is None else keys.get(str(r.parent_id)),
            local_no=r.local_no,
            revision=r.revision,
            credit_qty=r.credit_qty,
            credit_unit=r.credit_unit,
            psets=json.loads(raw) if isinstance(raw, str) else dict(raw or {}),
        )
    one = mapping.item_type
    if (
        one is not None
        and current_rules().rule(conn, scope, pack, one) is None
        and all(i.item_type != one for i in existing.values())
    ):
        raise RecordNotFoundError(MSG_ITEM_TYPE)
    taken = {str(k) for (k,) in conn.execute(_KEYS_SQL, {"scope": scope})}
    clause, params = confidentiality.not_hidden("r.id")
    scope_items = {
        str(r.key): str(r.id)
        for r in conn.execute(
            text(_SCOPE_ITEMS + clause),
            {"scope": scope, "type": SCOPE_ITEM, "voided": False, **params},
        )
    }
    numbering = numbering_for(conn)
    patterns = {p.id: p.compiled() for p in numbering.all()}
    plan = plan_register_import(
        parsed,
        rules,
        existing,
        taken,
        scope_items,
        mapping=mapping,
        patterns=patterns,
        schema=get_provider().effective(scope),
        taken=cache(
            lambda key, item_type: credit_source.path_taken(conn, scope_items[key], item_type)
        ),
    )
    basis = json.dumps([pack, mapping.model_dump(mode="json")], sort_keys=True)
    return Planned(replace(plan, basis=basis), existing, scope_items)


def handle_apply_register_import(uow: UnitOfWork, cmd: ApplyRegisterImport) -> CommandResult:
    require_project(cmd)
    if len(cmd.rows) > MAX_DATA_ROWS:
        raise KitRuleError(MSG_TOO_MANY_ROWS)
    cmd = correlated(cmd)
    cmd = cmd.model_copy(update={"source": f"import:{cmd.run}"})
    try:
        mapping = parse_mapping(cmd.mapping)
        planned = make_plan(uow.conn(), cmd.scope, cmd.pack, mapping, cmd.rows)
    except MappingError as exc:
        raise UnsupportedFieldError(str(exc)) from None
    plan = planned.plan
    if plan.digest() != cmd.plan_digest:
        raise KitStaleError(MSG_PLAN_CHANGED)
    if plan.invalid and not cmd.skip_invalid:
        raise KitRuleError(MSG_INVALID_ROWS)
    if not plan.new and not plan.changed:
        raise NoChangesError(MSG_IMPORT_NOTHING)
    events: list[Event] = []
    first: CommandResult | None = None
    ids = {key: item.id for key, item in planned.existing.items()}
    fed: list[str] = []  # scope items whose packages are recorded again, once, at the end
    for row in plan.new:
        made = create_item(
            uow,
            CreateItem(
                actor=cmd.actor,
                source=cmd.source,
                scope=cmd.scope,
                correlation_id=cmd.correlation_id,
                causation_id=cmd.causation_id,
                item_type=row.item_type,
                pack=cmd.pack,
                parent_id=None if row.parent_key is None else ids[row.parent_key],
                key=row.key,
                local_no=row.local_no,
                revision=row.revision,
                values=row.values,
                credit_qty=row.credit_qty,
            ),
            origin=ORIGIN_IMPORT,
            scope_item_ids=(
                [] if row.scope_item is None else [planned.scope_items[row.scope_item]]
            ),
            key_status=row.key_status,
            pattern_code=row.pattern_code,
        )
        ids[row.key] = made.stream_id
        if row.scope_item is not None:
            fed.append(planned.scope_items[row.scope_item])
        events.extend(made.events)
        first = first or made
    for change in plan.changed:
        revised = revise_item(
            uow,
            cmd,
            change.item_id,
            revision=change.revision,
            local_no=change.local_no,
            credit_qty=change.credit_qty,
            values=change.values,
        )
        events.extend(revised.events)
        first = first or revised
        if credit_source.moved_quantity(revised.events):
            fed.extend(credit_source.scope_items_of(uow.conn(), change.item_id))
    events.extend(credit_source.recompute(uow, cmd, fed))
    assert first is not None
    return CommandResult(
        stream_id=first.stream_id, key=first.key, version=first.version, events=events
    )
