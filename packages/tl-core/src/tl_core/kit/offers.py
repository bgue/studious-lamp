"""Which declared commands a viewer may run on a record now (piece S3; ``tl_core.actions``)."""

from __future__ import annotations

from typing import cast

from sqlalchemy import Connection, text
from tl_schema.kit.ir import InputIR, KitModule

from tl_core.actions import ActionOffer, ActionsHook, Holds, Level
from tl_core.auth.access_words import AccessWordError
from tl_core.auth.module_roles import Holder, holds_word, normalise_word
from tl_core.kit.engine import initial_state
from tl_core.kit.hooks import KitHooks
from tl_core.modules import load_modules

_STATE_SQL = text("SELECT type, status, voided, scope FROM cur_core_record WHERE id = :id")


def _level(word: str) -> str | None:
    """The level ``holds`` is asked for; ``None`` for a word that is never offered."""
    try:
        level = normalise_word(word)
    except AccessWordError:
        return None
    return None if level == "company" else level


def actions_hook(kit: KitModule, record: str, hooks: KitHooks | None = None) -> ActionsHook:
    """Offers the acts on ``record`` whose ``states`` hold the record's state and whose table word
    the viewer holds, in the order of ``kit.commands``. State and word only: a ``check`` hook is
    the command's to refuse. A voided or closed record is offered nothing."""
    del hooks  # no hook runs for an offer
    declared = kit.record(record)
    acts = tuple(c for c in kit.commands if c.record == record and c.kind != "create" and c.target)

    def offered(conn: Connection, record_id: str, holds: Holds) -> list[ActionOffer]:
        row = conn.execute(_STATE_SQL, {"id": record_id}).first()
        if row is None or row.type != declared.record_type or bool(row.voided):
            return []
        state = row.status
        if state is None:
            state = initial_state(declared.record_type, str(row.scope))
        if state in declared.closed:
            return []
        found: list[ActionOffer] = []
        for command in acts:
            level = _level(command.word)
            if (
                state in (command.states or ("",))
                and level is not None
                and holds(cast(Level, level))
            ):
                found.append(ActionOffer(command=command.name, label=command.label))
        return found

    return offered


def readable_types(conn: Connection, holder: Holder, field: InputIR, scope: str) -> tuple[str, ...]:
    """The types of a ``record`` input whose owning module's ``read`` table word ``holder`` holds at
    ``scope``; a core type has no module and is kept. A picker never lists a register the person
    may not open, even when the command's own word lets them name one of its records."""
    owners = {t: spec.name for spec in load_modules() for t in spec.record_types}
    return tuple(
        t
        for t in field.record_types
        if t not in owners or holds_word(conn, holder, scope=scope, module=owners[t], word="read")
    )
