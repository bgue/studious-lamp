"""The register's own code on the module kit (ADR-0046): what no declaration can say.

``CreateItem`` (``handlers/create.py``), ``SetItemClass`` (``handlers/classify.py``),
``ReviseRegisterItem`` and ``SupersedeItem`` (``handlers/changes.py``) and ``ApplyRegisterImport``
(``handlers/imports.py``) are custom. Two events are custom too: ``Item.ClassSet`` stores NULL for
``internal``, and ``Item.SampleSelected`` replaces the row of one item and exam. Each moves the
``last_seq`` of the item's row, which the kit does for declared operations only.

The class is written from the events of the item's own stream only: ``Item.Created`` sets it (the
parent's class when the item was made), each ``Item.ClassSet`` replaces it and names its act in
``class_act``. A rebuild therefore recomputes every class from the ledger and reads no other row.
The module keeps no total derived from children.

``VoidItem`` is declared, with one ``check``: an item on any traveler of which a step was ever
confirmed or a gate inspection Verified (voided travelers included) is replaced, not voided (R8).
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import Connection, text
from tl_core.kit.common import require_row
from tl_core.kit.errors import KitStateError
from tl_core.kit.hooks import CommandHooks, Ctx, KitHooks
from tl_core.ledger import Event
from tl_mod_route.subject_reads import work_ever_confirmed

from tl_mod_techreg import credit_source
from tl_mod_techreg.classes import normal
from tl_mod_techreg.errors import MSG_CONFIRMED_WORK, MSG_WORK_UNREAD
from tl_mod_techreg.handlers.changes import handle_revise_item, handle_supersede_item
from tl_mod_techreg.handlers.classify import handle_set_item_class
from tl_mod_techreg.handlers.create import handle_create_item
from tl_mod_techreg.handlers.imports import handle_apply_register_import
from tl_mod_techreg.names import (
    ITEM_CLASS_SET,
    ITEM_SAMPLE_SELECTED,
    ITEM_TABLE,
    SAMPLE_TABLE,
)

_SET_CLASS = text(
    f"UPDATE {ITEM_TABLE} SET class = :class, class_act = :class_act, "
    "last_seq = :last_seq WHERE id = :id"
)
_BUMP = text(f"UPDATE {ITEM_TABLE} SET last_seq = :last_seq WHERE id = :id")
_SAMPLE_DELETE = text(f"DELETE FROM {SAMPLE_TABLE} WHERE item_id = :item AND exam = :exam")
_SAMPLE_INSERT = text(
    f"INSERT INTO {SAMPLE_TABLE} (item_id, exam, lot, reason, selected_by_event) "
    "VALUES (:item, :exam, :lot, :reason, :event)"
)


def _class_set(conn: Connection, event: Event) -> None:
    params = {
        "id": event.stream_id,
        "class": normal(event.payload["class"]),
        "class_act": event.payload["act_id"],
        "last_seq": event.seq,
    }
    require_row(conn.execute(_SET_CLASS, params).rowcount, ITEM_TABLE, event)


def _sample_selected(conn: Connection, event: Event) -> None:
    payload = event.payload
    key = {"item": event.stream_id, "exam": payload["exam"]}
    conn.execute(_SAMPLE_DELETE, key)
    conn.execute(
        _SAMPLE_INSERT,
        {**key, "lot": payload.get("lot"), "reason": payload["reason"], "event": event.event_id},
    )
    bumped = conn.execute(_BUMP, {"id": event.stream_id, "last_seq": event.seq}).rowcount
    require_row(bumped, ITEM_TABLE, event)


def _no_confirmed_work(ctx: Ctx[Any]) -> None:
    """The kit has read the item as the viewer before this runs. Whether a traveler's route still
    resolves does not matter; a traveler that cannot be read whole refuses too."""
    work = work_ever_confirmed(ctx.conn, ctx.on.id)
    if work.confirmed:
        raise KitStateError(MSG_CONFIRMED_WORK)
    if not work.complete:
        raise KitStateError(MSG_WORK_UNREAD)


def _recompute_voided(ctx: Ctx[Any]) -> None:
    """A voided item stops counting: the packages of its scope items are recorded again."""
    fed = credit_source.scope_items_of(ctx.conn, ctx.on.id)
    credit_source.recompute(ctx.uow, ctx.cmd, fed)


HOOKS = KitHooks(
    commands={"VoidItem": CommandHooks(check=_no_confirmed_work, after=_recompute_voided)},
    handlers={
        "CreateItem": handle_create_item,
        "SetItemClass": handle_set_item_class,
        "ReviseRegisterItem": handle_revise_item,
        "SupersedeItem": handle_supersede_item,
        "ApplyRegisterImport": handle_apply_register_import,
    },
    events={ITEM_CLASS_SET: _class_set, ITEM_SAMPLE_SELECTED: _sample_selected},
)
