"""Which actions may a viewer take on a record now (P1-UX2-S1; ADR-0010 addendum).

The question is answered by the module that owns the record type: its ``ModuleSpec.actions`` maps a
record type to a hook that is a pure function over the module's own rows and ``holds``. The core
decides three things only, in this order:

1. **Visibility first.** A record the viewer may not read (ADR-0016) and a record that does not
   exist raise the same ``RecordNotFoundError`` with the same text, before any hook runs.
2. **An agent proposes, it never changes a record.** An actor ``agent:*`` is offered nothing.
3. **The module's hook** for the record's type; a type with no hook is offered nothing. When the
   entry point passes the caller's ``Holder``, the hook's ``holds`` is the module role table at the
   record's own scope (``scoped_holds``, ADR-0021): ``admin`` from the caller's ``holds``,
   ``user`` and ``controller`` from the roles the caller holds in that module on that project, so
   an offer is never one the command's endpoint would refuse for lack of the word.

An offer names a command of the module's own table and a label in plain words. It is advice for a
screen, not a permission: the command still checks its state and its access word when it runs, and
a refusal is shown as it is. The viewer is the one set by the entry point (``use_viewer``), as for
every read.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Literal, Protocol

from pydantic import AfterValidator, BaseModel, Field
from sqlalchemy import Connection, text

from tl_core import confidentiality
from tl_core.auth.module_roles import Holder, scoped_holds
from tl_core.modules import load_modules
from tl_core.services.errors import RecordNotFoundError
from tl_core.uow import UnitOfWork

#: The access a command asks for: ``user`` is any signed-in person.
Level = Literal["user", "controller", "admin"]
#: Whether the viewer holds a level: the decision the API authorizer or the embedded gates make.
Holds = Callable[[Level], bool]


#: Controls, line and paragraph separators and the bidirectional overrides: not plain text.
_NOT_PLAIN = re.compile("[\x00-\x1f\x7f-\x9f\u2028\u2029\u202a-\u202e\u2066-\u2069]")


def _one_line(line: str) -> str:
    if _NOT_PLAIN.search(line):
        raise ValueError("a shown line is one line of plain text")
    return line


ShownLine = Annotated[str, Field(max_length=300), AfterValidator(_one_line)]


class ActionOffer(BaseModel):
    """One thing the viewer may do: the module command to run and its label in plain words.

    ``shows`` are lines the person reads before acting; ``carries`` are inputs of the command
    (name to value) that a screen sends back as it showed them, without asking. The hook that makes
    the offer runs as the viewer: it writes into both only what that viewer may read. A carried
    value comes back from the person's screen, so it is only an assertion: the command decides."""

    command: str
    label: str
    shows: list[ShownLine] = Field(default_factory=list[str], max_length=20)
    carries: dict[str, str] = Field(default_factory=dict[str, str], max_length=5)


class RecordActions(BaseModel):
    """The actions offered on one record. ``state`` is the workflow state the record is in now
    (``Void`` once voided; ``None`` while a record has not moved from its initial state)."""

    record_id: str
    state: str | None
    actions: list[ActionOffer]


#: ``(conn, record_id, holds)`` to the offers for a record the viewer may read.
ActionsHook = Callable[[Connection, str, Holds], list[ActionOffer]]


class ViewerActionsHook(Protocol):
    """A hook that also learns who is asking, for commands whose refusal depends on the actor (a
    party rule: not your own request, only the holder or a controller). The actor is the one
    ``allowed_actions`` was given."""

    def __call__(
        self, conn: Connection, record_id: str, holds: Holds, *, actor: str
    ) -> list[ActionOffer]: ...


@dataclass(frozen=True)
class ViewerAware:
    """Opt-in marker: ``ModuleSpec.actions`` holds ``ViewerAware(hook)`` for a viewer-aware hook;
    a bare 3-argument ``ActionsHook`` is called as before."""

    hook: ViewerActionsHook


_RECORD_SQL = text("SELECT type, status, voided, scope FROM cur_core_record WHERE id = :id")
_AGENT_PREFIX = "agent:"


def allowed_actions(
    uow: UnitOfWork,
    record_id: str,
    *,
    actor: str,
    holds: Holds,
    holder: Holder | None = None,
) -> RecordActions:
    """What ``actor`` may do on the record now. Raises ``RecordNotFoundError`` for a record that
    is missing or hidden from the viewer, with the same text for both.

    With a ``holder`` the hook sees ``scoped_holds`` for the record's scope and the owning module;
    without one it sees ``holds`` as given (an entry point that has not moved to module roles)."""
    conn = uow.conn()
    confidentiality.require_visible(conn, record_id)
    row = conn.execute(_RECORD_SQL, {"id": record_id}).first()
    if row is None:
        raise RecordNotFoundError(f"no record {record_id!r}")
    state: str | None = "Void" if bool(row.voided) else row.status
    if actor.startswith(_AGENT_PREFIX):
        return RecordActions(record_id=record_id, state=state, actions=[])
    for spec in load_modules():
        hook = spec.actions.get(row.type)
        if hook is not None:
            offered = (
                holds
                if holder is None
                else scoped_holds(conn, holder, scope=str(row.scope), module=spec.name, base=holds)
            )
            offers = (
                hook.hook(conn, record_id, offered, actor=actor)
                if isinstance(hook, ViewerAware)
                else hook(conn, record_id, offered)
            )
            return RecordActions(record_id=record_id, state=state, actions=offers)
    return RecordActions(record_id=record_id, state=state, actions=[])
