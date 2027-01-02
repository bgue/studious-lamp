"""CreateTravelers: a traveler for an item and for every item under it that needs one (D40).

Two words: the dispatcher asks ``techreg.item.create`` (this command's), and the handler asks for
the right to run ``CreateTraveler`` before it reads any item. A person needs both, and
``quality.inspection.plan`` too when a route has a gate, as for ``CreateTraveler`` itself.

Then, in order: ``under`` read as the actor (hidden equals missing); the walk down, level by level,
with the viewer's class filter in the SQL of each level, so an item the actor may not read is not
walked, made, counted or named; of the Active items those whose type has a route and that have no
live traveler the actor reads; the refusals of an act that would make none or more than
``MAX_TRAVELERS``; then ``CreateTraveler`` for each, in the same unit of work. The first refusal
undoes the whole act. Nothing is appended to ``under``.

The walk goes through a superseded or void item to what is under it: an Active item there is still
under ``under``.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import Connection, bindparam, text
from tl_core import confidentiality
from tl_core.auth.module_roles import require_command_access
from tl_core.kit.common import version_of
from tl_core.kit.errors import KitRuleError
from tl_core.services.commands import CommandResult
from tl_core.services.errors import NoChangesError, ServiceError, UnsupportedRecordTypeError
from tl_core.uow import UnitOfWork
from tl_mod_route.commands import CreateTraveler
from tl_mod_route.handlers.create import handle_create_traveler
from tl_mod_route.route_source import split_package
from tl_mod_route.subject_reads import live_step_states

from tl_mod_techreg.commands import CreateTravelers
from tl_mod_techreg.errors import (
    MSG_ITEM,
    MSG_NO_TRAVELERS,
    MSG_PACK_GONE,
    MSG_TOO_MANY_TRAVELERS,
)
from tl_mod_techreg.handlers.common import correlated, load_active_item, require_project
from tl_mod_techreg.names import ACTIVE, ITEM_TABLE
from tl_mod_techreg.rules import ItemTypeRule, item_rule, package_of_item

#: The most travelers one act makes. The act holds the ledger's write lock while it runs: on
#: Postgres 15 take 2.4 s, 50 take 6.8 s and 100 take 13 s (P2-TOOLS-PG4 halved it), so 30 stay
#: under 5 s.
MAX_TRAVELERS = 30
#: The most ids one statement names (the class filter makes a statement long).
BATCH = 200

_COLUMNS = "SELECT t.id, t.item_key, t.item_type, t.pack, r.status, r.voided "
_FROM = f"FROM {ITEM_TABLE} t JOIN cur_core_record r ON r.id = t.id WHERE t.scope = :scope AND "
_SELF = text(f"{_COLUMNS}{_FROM}t.id = :id")
_CHILDREN = f"{_FROM}t.parent_id IN :parents"


@dataclass(frozen=True)
class _Item:
    id: str
    key: str
    item_type: str
    pack: str
    active: bool


@dataclass(frozen=True)
class Due:
    """An item a traveler is to be made for, with the route it takes."""

    id: str
    key: str
    package: str  # name@version
    route_id: str
    route_version: int


def _item(row: object) -> _Item:
    found = row._mapping  # pyright: ignore[reportUnknownVariableType, reportAttributeAccessIssue, reportUnknownMemberType]
    return _Item(
        id=str(found["id"]),
        key=str(found["item_key"]),
        item_type=str(found["item_type"]),
        pack=str(found["pack"]),
        active=not found["voided"] and (found["status"] or ACTIVE) == ACTIVE,
    )


def _walk(conn: Connection, scope: str, root_id: str) -> list[_Item]:
    """The root (which the caller has read) and every item below it the viewer reads, level by
    level, each level in key order."""
    found = [_item(conn.execute(_SELF, {"scope": scope, "id": root_id}).one())]
    seen = {root_id}
    level = [root_id]
    while level:
        below: list[_Item] = []
        for start in range(0, len(level), BATCH):
            params = {"scope": scope, "parents": level[start : start + BATCH]}
            clause, bound = confidentiality.not_hidden_for(conn, "t.id", _CHILDREN, params)
            statement = text(f"{_COLUMNS}{_CHILDREN} AND {clause}").bindparams(
                bindparam("parents", expanding=True)
            )
            rows = conn.execute(statement, {**params, **bound})
            below.extend(_item(row) for row in rows)
        below = sorted((i for i in below if i.id not in seen), key=lambda i: (i.key, i.id))
        found.extend(below)
        level = [i.id for i in below]
        seen.update(level)
    return found


def _due(scope: str, item: _Item, rule: ItemTypeRule) -> Due:
    """The route of ``item``: the highest version of its type's route in the version in force of
    its pack. A route the pack has not is left to ``CreateTraveler`` to refuse."""
    package = package_of_item(scope, item.pack)
    if package is None:
        raise UnsupportedRecordTypeError(f"{item.key}: {MSG_PACK_GONE}")
    version = max((r.version for r in package.routes if r.id == rule.route), default=1)
    return Due(item.id, item.key, package.key(), str(rule.route), version)


def plan_travelers(conn: Connection, scope: str, root_id: str) -> list[Due]:
    """The items under ``root_id`` (and itself) a traveler is to be made for, as the current
    viewer reads them. ``UnsupportedRecordTypeError`` for one whose pack is gone."""
    active = [i for i in _walk(conn, scope, root_id) if i.active]
    live: set[str] = set()
    for start in range(0, len(active), BATCH):
        live.update(live_step_states(conn, [i.id for i in active[start : start + BATCH]]))
    rules: dict[tuple[str, str], ItemTypeRule | None] = {}
    found: list[tuple[_Item, ItemTypeRule]] = []
    for item in active:
        if item.id in live:
            continue
        kind = (item.pack, item.item_type)
        if kind not in rules:
            rules[kind] = item_rule(conn, scope, *kind).rule
        rule = rules[kind]
        if rule is None:
            raise UnsupportedRecordTypeError(f"{item.key}: {MSG_PACK_GONE}")
        if rule.route is not None:
            found.append((item, rule))
    if len(found) > MAX_TRAVELERS:
        raise KitRuleError(MSG_TOO_MANY_TRAVELERS.format(count=len(found), most=MAX_TRAVELERS))
    return [_due(scope, item, rule) for item, rule in found]


def handle_create_travelers(uow: UnitOfWork, cmd: CreateTravelers) -> CommandResult:
    """Create every traveler due under ``cmd.under``, or none."""
    require_project(cmd)
    cmd = correlated(cmd)
    conn = uow.conn()
    # before any item is read: the right to create a traveler, by the route module's own word
    require_command_access(
        conn,
        CreateTraveler.model_construct(actor=cmd.actor, source=cmd.source, scope=cmd.scope),
    )
    root = load_active_item(conn, cmd.scope, cmd.under, MSG_ITEM)
    due = plan_travelers(conn, cmd.scope, root.id)
    if not due:
        raise NoChangesError(MSG_NO_TRAVELERS)
    events = []
    for one in due:
        try:
            made = handle_create_traveler(
                uow,
                CreateTraveler(
                    actor=cmd.actor,
                    source=cmd.source,
                    scope=cmd.scope,
                    correlation_id=cmd.correlation_id,
                    causation_id=cmd.causation_id,
                    subject_id=one.id,
                    route_package=split_package(one.package)[0],
                    route_id=one.route_id,
                    route_version=one.route_version,
                ),
                planned_package=one.package,
            )
        except ServiceError as exc:  # the same refusal, naming the item (the actor reads it)
            exc.args = (f"{one.key}: {exc}",)
            raise
        events.extend(made.events)
    return CommandResult(
        stream_id=root.id, key=root.key, version=version_of(conn, root.id), events=events
    )
