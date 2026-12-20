"""Which permits a ``HALT`` names (README D13): by key or by area, as the sender, read-checked.

A key matches the record key. Anything else is an area, matched across every project the sender may
read: the permit ``area`` text equals the typed text after NFKC, case-fold and collapsed spaces,
and nothing else (README D13): a prefix, a nickname, an accent or an edge mark never matches. Only
permits whose stored state is ``Active`` count (that is ``Active`` or ``Lapsed`` as the permits
module shows it: the two states ``SuspendPermit`` takes). A permit the sender cannot read, does not
hold ``permits.view`` for in its project, or cannot suspend there (no ``permits.suspend``) is
omitted like a missing key and adds no recipient: a plan the sender could never confirm tells no
one. Cost: every Active permit of the company is read and folded per ``HALT`` (a few hundred rows).

The text is cleaned (``clean_body``: controls, lone surrogates, bidi controls) before any
database use.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from typing import Final

from sqlalchemy import Connection, text

from tl_core.auth.module_roles import holder_for_actor, holds_word
from tl_core.auth.module_roles import normalise_word as table_word
from tl_core.channels.inbound.post import clean_body
from tl_core.confidentiality import Viewer, is_hidden

#: Names of the permits module (a test holds each equal to ``tl_mod_permits.names``): core imports
#: no module.
PERMIT_TYPE: Final = "permits.Permit"
PERMIT_TABLE: Final = "cur_permits_permit"
PERMITS_MODULE: Final = "permits"
VIEW_WORD: Final = "permits.view"
SUSPEND_WORD: Final = "permits.suspend"
#: The stored state of a permit that is Active or Lapsed (Lapsed is derived from Active).
SUSPENDABLE: Final = "Active"
#: More permits than this is no stop by text (the plan must fit its column).
MAX_PERMITS: Final = 50

_ACTIVE = text(
    "SELECT r.id, r.key, r.scope, p.area FROM cur_core_record r "
    f"JOIN {PERMIT_TABLE} p ON p.id = r.id "
    "WHERE r.type = :type AND r.voided = :no AND r.status = :active ORDER BY r.key, r.id"
)


@dataclass(frozen=True)
class PermitRef:
    """A permit the sender named and may read."""

    id: str
    key: str
    scope: str


class TooManyPermits(Exception):
    """The text names more than :data:`MAX_PERMITS` permits (not a refusal reason: a fixed line)."""


def fold(typed: str) -> str:
    """NFKC, case-fold, spaces collapsed: how a typed area or key is compared to a stored one."""
    return " ".join(unicodedata.normalize("NFKC", typed).casefold().split())


def may_suspend(conn: Connection, viewer: Viewer, scope: str) -> bool:
    """The viewer holds ``permits.suspend`` in the project: without it a plan could not be run."""
    holder = holder_for_actor(conn, viewer.actor)
    return holds_word(
        conn, holder, scope=scope, module=PERMITS_MODULE, word=table_word(SUSPEND_WORD)
    )


def may_read(conn: Connection, viewer: Viewer, permit_id: str, scope: str) -> bool:
    """The viewer reads the permit by class and holds ``permits.view`` in its project."""
    if viewer.actor == "" or is_hidden(conn, permit_id, viewer):
        return False
    holder = holder_for_actor(conn, viewer.actor)
    return holds_word(conn, holder, scope=scope, module=PERMITS_MODULE, word=table_word(VIEW_WORD))


def resolve_target(conn: Connection, viewer: Viewer, typed: str) -> list[PermitRef]:
    """The permits ``typed`` names for ``viewer``, by key first, else by area; may be empty.

    Raises :class:`TooManyPermits` when more than :data:`MAX_PERMITS` match.
    """
    target = fold(clean_body(typed))  # before any database use
    if not target:
        return []
    rows = conn.execute(_ACTIVE, {"type": PERMIT_TYPE, "no": False, "active": SUSPENDABLE}).all()
    by_key = [r for r in rows if r.key is not None and fold(str(r.key)) == target]
    chosen = by_key or [r for r in rows if r.area is not None and fold(str(r.area)) == target]
    found: list[PermitRef] = []
    for row in chosen:
        scope = str(row.scope)
        if may_read(conn, viewer, str(row.id), scope) and may_suspend(conn, viewer, scope):
            found.append(PermitRef(str(row.id), str(row.key), scope))
    if len(found) > MAX_PERMITS:
        raise TooManyPermits
    return found
