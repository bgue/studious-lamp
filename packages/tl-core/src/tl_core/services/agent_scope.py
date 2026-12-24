"""What an agent may file (P2-X2). S1: ``check_filing``; S2: ``check_queue_cap``."""

from __future__ import annotations

import json

from sqlalchemy import Connection, bindparam, text

from tl_core import confidentiality
from tl_core.auth import module_roles
from tl_core.modules import load_modules, module_commands
from tl_core.services.commands import Command
from tl_core.services.errors import QueueFullError, RecordNotFoundError
from tl_core.settings.resolver import value_of


def _refusal(scope: str) -> RecordNotFoundError:
    """The one refusal: the text of a scope that does not exist (140). No module, no word."""
    return RecordNotFoundError(f"no scope {scope!r}")


_EXPLICIT = frozenset({"granted", "granted_all_modules", "admin"})


def _explicit(
    conn: Connection, holder: module_roles.Holder, scope: str, module: str
) -> module_roles.EffectiveRoles | None:
    """The holder's roles on ``scope`` for ``module`` when an explicit grant gave them, else None.

    A role derived from the account role does not count at filing (closed by default, ADR-0009).
    """
    found = module_roles.effective_roles(conn, holder, scope=scope, module=module)
    return found if found.source in _EXPLICIT else None


def _holds_any_role(conn: Connection, holder: module_roles.Holder, scope: str) -> bool:
    """Whether an explicit grant gives the holder any module role (any module) on ``scope``."""
    modules = {spec.name for spec in load_modules()} | {module_roles.ALL_MODULES}
    return any(
        (found := _explicit(conn, holder, scope, m)) is not None and found.roles
        for m in sorted(modules)
    )


_RESERVED = "excluded:reserved"
_TYPES_SQL = text("SELECT type FROM cur_core_record WHERE id IN :ids").bindparams(
    bindparam("ids", expanding=True)
)


def _closed_record_types() -> frozenset[str]:
    """The record types of the modules closed to agents: every command of the module is
    ``excluded:reserved`` and it gives an agent none to propose."""
    commands = module_commands()
    open_ = {c.module for c in commands if c.meta.get("delegation") != _RESERVED}
    closed = {c.module for c in commands} - open_
    return frozenset(
        record_type
        for spec in load_modules()
        if spec.name in closed and not spec.proposable
        for record_type in spec.record_types
    )


def names_a_closed_record(conn: Connection, agent: str, command_type: str, payload: object) -> bool:
    """Whether a core command (no module declares it) carries the id of a record, one the agent may
    read, of a module closed to agents (SX1 F3). The one test of filing, of a dispatch's plan and of
    accept. A hidden record is not looked at: it answers as one that was never made."""
    if command_type in module_roles.command_index():
        return False
    # lazy: actor_access imports services; proposals imports this module
    from tl_core.integration.actor_access import viewer_of
    from tl_core.services.proposals import _carried_ids  # pyright: ignore[reportPrivateUsage]

    carried: set[str] = set()
    _carried_ids(payload, carried)
    hidden = confidentiality.hidden_among(conn, sorted(carried), viewer_of(conn, agent))
    readable = sorted(carried - hidden)
    if not readable:
        return False
    closed = _closed_record_types()
    return any(str(row[0]) in closed for row in conn.execute(_TYPES_SQL, {"ids": readable}))


def check_command(
    conn: Connection, agent: str, *, command_type: str, scope: str, payload: object
) -> None:
    """:func:`check_filing` for a command given by name, scope and fields (a planned one)."""
    holder = module_roles.holder_for_actor(conn, agent)
    found = module_roles.command_index().get(command_type)
    if found is None:
        if not _holds_any_role(conn, holder, scope) or names_a_closed_record(
            conn, agent, command_type, payload
        ):
            raise _refusal(scope)
        return
    module, _word = found
    granted = _explicit(conn, holder, scope, module)
    if granted is None or "user" not in granted.words:
        raise _refusal(scope)


def check_filing(conn: Connection, agent: str, command: Command) -> None:
    """Refuse a filing the agent has no explicit module ``user`` grant for (ADR-0027 F1).

    Only an explicit grant counts (``granted``, ``granted_all_modules``, ``admin``); a role derived
    from the account role does not. The command's own word is checked at accept, not here. A core
    command (no module declares it) needs any explicitly granted module role on the scope, and is
    refused on a record of a module closed to agents (SX1 F3). A refusal reads as a scope that
    does not exist.
    """
    check_command(
        conn,
        agent,
        command_type=type(command).__name__,
        scope=command.scope,
        payload=command.model_dump(mode="json"),
    )


QUEUE_CAP_SETTING = "ai.agents.max_pending_per_project"
#: The one refusal of a full queue: no number, no scope, no agent.
QUEUE_FULL_TEXT = "this review queue is full; ask a reviewer to clear it, then file again"


def _queue_limit(conn: Connection, scope: str) -> int:
    project = scope.partition(":")[2] if scope.startswith("project:") else None
    return int(value_of(conn, QUEUE_CAP_SETTING, project=project))


def pending_visible_count(conn: Connection, scope: str, viewer: confidentiality.Viewer) -> int:
    """Pending proposals in ``scope`` the viewer may read (one with a hidden record is not counted).

    The filter runs over every pending row first and the count is taken after it; no LIMIT.
    """
    # lazy: proposals imports this module
    from tl_core.services.proposals import _carried_ids  # pyright: ignore[reportPrivateUsage]

    rows = conn.execute(
        text(
            "SELECT proposal_id, command_json FROM cur_proposals "
            "WHERE scope = :s AND status = 'pending'"
        ),
        {"s": scope},
    ).all()
    carried: dict[str, set[str]] = {}
    every: set[str] = set()
    for row in rows:
        ids: set[str] = set()
        command = row.command_json
        if isinstance(command, str):
            command = json.loads(command)
        _carried_ids(command, ids)
        carried[row.proposal_id] = ids
        every |= ids
    hidden = confidentiality.hidden_among(conn, sorted(every), viewer)
    return sum(1 for ids in carried.values() if not (ids & hidden))


def check_queue_cap(conn: Connection, agent: str, command: Command) -> None:
    """Refuse a filing when the queue holds the cap of pending proposals the agent may read.

    The queue is ``command.scope``. Fixed text, no counts (a count can leak a hidden record).
    """
    # lazy: actor_access imports services
    from tl_core.integration.actor_access import viewer_of

    if pending_visible_count(conn, command.scope, viewer_of(conn, agent)) >= _queue_limit(
        conn, command.scope
    ):
        raise QueueFullError(QUEUE_FULL_TEXT)
