"""SetItemClass: the class of one item and of everything under it, in one unit of work (D13).

The rule: no item under a restricted one is internal. A child's key holds its parent's key, so a
readable child of a restricted item would show that key.

In order: the project check, the target read as the viewer (hidden equals missing), the version, the
refusal to restrict by a person who could not read the item afterwards, the refusal to lower under
a restricted parent, the walk down, the refusals of an act that changes
nothing or too much, the refusal to restrict a successor before the item it replaced, then one
``Item.ClassSet`` per item on its own stream under one ``act_id``.

An item is *restricted by its own act* when it is restricted and either its parent is not (a
supersede under another parent can leave it so, with no act) or its ``class_act`` is one its parent
does not hold. The walk leaves such an item and everything under it alone, so that lowering an item
above does not lower it.

A successor is restricted no earlier than the item it replaced (SX1 F2): that item's act holds the
successor's id. The item replaced is restricted in the same act or before it, one step of a chain
per act. One the viewer cannot read is restricted already and refuses nothing.

The walk reads ids and classes only, and no item the viewer may not read: ``hidden_among`` takes
them out of each batch. That changes no result. It descends only from items it writes, which a
viewer without clearance reads as internal, and under an internal item every restricted child is
its own act and would be left alone anyway. So what is counted and written, the actor can read. (A
row with a class the register never writes is hidden from everyone and is left as it is.)
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import Connection, bindparam, text
from tl_core import confidentiality
from tl_core.auth.errors import ForbiddenError
from tl_core.kit.common import version_of
from tl_core.kit.errors import MSG_STALE, KitRuleError, KitStaleError
from tl_core.ledger import NewEvent
from tl_core.services.commands import CommandResult
from tl_core.services.errors import NoChangesError, RecordNotFoundError
from tl_core.uow import UnitOfWork
from tl_core.util import new_ulid

from tl_mod_techreg.commands import SetItemClass
from tl_mod_techreg.errors import (
    MSG_CLASS_SAME,
    MSG_ITEM,
    MSG_LOWER_PARENT,
    MSG_REPLACED_FIRST,
    MSG_TOO_MANY,
)
from tl_mod_techreg.handlers.common import correlated, require_project, silent
from tl_mod_techreg.names import INTERNAL, ITEM, ITEM_CLASS_SET, ITEM_TABLE, RESTRICTED

MSG_ONLY_CLEARED = (
    "only an admin or a document controller may restrict an item: "
    "without that role you could not read it afterwards"
)
#: The most items one act sets; the subtrees it leaves alone are not counted.
MAX_SUBTREE = 1000
#: The most ids one statement of the walk names.
BATCH = 500

_ITEM_SQL = text(
    f"SELECT scope, parent_id, item_key, class AS item_class, class_act FROM {ITEM_TABLE} "
    "WHERE id = :id"
)
_CHILDREN_SQL = text(
    f"SELECT id, parent_id, class AS item_class, class_act FROM {ITEM_TABLE} "
    "WHERE scope = :scope AND parent_id IN :parents ORDER BY id"
).bindparams(bindparam("parents", expanding=True))
#: The internal items that one of ``ids`` replaced.
_REPLACED_SQL = text(
    f"SELECT id FROM {ITEM_TABLE} WHERE scope = :scope AND superseded_by IN :ids "
    "AND (class IS NULL OR class = :internal)"
).bindparams(bindparam("ids", expanding=True))


@dataclass(frozen=True)
class _Target:
    key: str
    item_class: str | None
    own_act: bool
    parent_restricted: bool
    class_act: str | None


def _own_act(
    item_class: str | None,
    class_act: str | None,
    parent_class: str | None,
    parent_act: str | None,
) -> bool:
    if item_class != RESTRICTED:
        return False
    return parent_class != RESTRICTED or (class_act is not None and class_act != parent_act)


def _target(conn: Connection, scope: str, item_id: str) -> _Target:
    """The item in ``scope`` the viewer may read, in any state; anything else is ``MSG_ITEM``."""
    if confidentiality.is_hidden(conn, item_id):
        raise RecordNotFoundError(MSG_ITEM)
    row = conn.execute(_ITEM_SQL, {"id": item_id}).first()
    if row is None or row.scope != scope:
        raise RecordNotFoundError(MSG_ITEM)
    parent = None
    if row.parent_id is not None:
        parent = conn.execute(_ITEM_SQL, {"id": row.parent_id}).one()
    above = (None, None) if parent is None else (parent.item_class, parent.class_act)
    return _Target(
        key=str(row.item_key),
        item_class=row.item_class,
        own_act=_own_act(row.item_class, row.class_act, *above),
        parent_restricted=above[0] == RESTRICTED,
        class_act=row.class_act,
    )


def _subtree(conn: Connection, scope: str, item_id: str, target: _Target) -> dict[str, str | None]:
    """``{id: class}`` of the items the act writes: the target first, then level by level every
    item below it that is not restricted by its own act, nor below one that is."""
    found = {item_id: target.item_class}
    # id to the class and the act it held before this one
    level = {item_id: (target.item_class, target.class_act)}
    while level:
        parents = list(level)
        below: dict[str, tuple[str | None, str | None]] = {}
        for start in range(0, len(parents), BATCH):
            params = {"scope": scope, "parents": parents[start : start + BATCH]}
            rows = conn.execute(_CHILDREN_SQL, params).all()
            hidden = confidentiality.hidden_among(conn, [str(row.id) for row in rows])
            for row in rows:
                if str(row.id) in hidden:
                    continue
                if not _own_act(row.item_class, row.class_act, *level[row.parent_id]):
                    found[str(row.id)] = row.item_class
                    below[str(row.id)] = (row.item_class, row.class_act)
        level = below
    return found


def _leaves_replaced_internal(conn: Connection, scope: str, items: dict[str, str | None]) -> bool:
    """Whether an item of ``items`` replaced an internal item the viewer can read that the act
    does not write."""
    ids = list(items)
    for start in range(0, len(ids), BATCH):
        params = {"scope": scope, "ids": ids[start : start + BATCH], "internal": INTERNAL}
        found = {str(row.id) for row in conn.execute(_REPLACED_SQL, params)} - items.keys()
        if found - confidentiality.hidden_among(conn, sorted(found)):
            return True
    return False


def handle_set_item_class(uow: UnitOfWork, cmd: SetItemClass) -> CommandResult:
    """Set the class of the item and of everything under it that follows it."""
    require_project(cmd)
    cmd = correlated(cmd)
    conn = uow.conn()
    target = _target(conn, cmd.scope, cmd.item)
    expected = cmd.expected_version
    if expected is not None and version_of(conn, cmd.item) != expected:
        raise KitStaleError(MSG_STALE)
    if cmd.item_class == RESTRICTED and not confidentiality.viewer_for_actor(conn, cmd.actor).level:
        raise ForbiddenError(MSG_ONLY_CLEARED)
    if cmd.item_class == INTERNAL and target.parent_restricted:
        raise KitRuleError(MSG_LOWER_PARENT)
    items = _subtree(conn, cmd.scope, cmd.item, target)
    # restricting an item that only inherited the class makes it its own act
    takes_over = (
        cmd.item_class == RESTRICTED and target.item_class == RESTRICTED and not target.own_act
    )
    if not takes_over and all((c or INTERNAL) == cmd.item_class for c in items.values()):
        raise NoChangesError(MSG_CLASS_SAME)
    if len(items) > MAX_SUBTREE:
        raise KitRuleError(MSG_TOO_MANY.format(count=len(items), most=MAX_SUBTREE))
    if cmd.item_class == RESTRICTED and _leaves_replaced_internal(conn, cmd.scope, items):
        raise KitRuleError(MSG_REPLACED_FIRST)
    act_id = new_ulid()
    events = []
    version = 0
    for item_id in items:
        done = uow.append(
            stream_id=item_id,
            stream_type=ITEM,
            scope=cmd.scope,
            expected_version=version_of(conn, item_id),
            events=[
                NewEvent(
                    event_type=ITEM_CLASS_SET,
                    payload=silent(
                        {
                            "record_id": item_id,
                            "class": cmd.item_class,
                            "reason": cmd.reason,
                            "act_id": act_id,
                        }
                    ),
                )
            ],
            actor=cmd.actor,
            source=cmd.source,
            correlation_id=cmd.correlation_id,
            causation_id=cmd.causation_id,
        )
        events.extend(done.events)
        if item_id == cmd.item:
            version = done.new_version
    return CommandResult(stream_id=cmd.item, key=target.key, version=version, events=events)
