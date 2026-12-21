"""Send a filled form through the typed command of its binding (V3-F1s).

``record`` is the one door for a record that offers a form (an inspection, a permit): it reads the
binding of the record under the viewer (hidden, absent and typeless all answer ``MSG_UNKNOWN``),
then checks, in this order, that the binding is available, that the actor holds the typed
command's own access word (the module's refusal, never a forms one), that the answers fit the
template under the source's own rules, and only then builds the module's command and runs its
handler in the caller's unit of work. No event is written before the answers pass, and a refusal
by the handler rolls back the caller's block. The forms module adds no word and no event: the
events are the typed module's own.

Two more doors (P2-SITEFORMS S3, decision D16), both through optional methods of the source found
with ``hasattr`` (forms and the typed module import each other never; ``tl_core.forms.types`` is
frozen): ``record(..., stage="sign_on" | "hand_back")`` reads ``source.stage_binding`` for a record
that already exists, and ``raise_record`` reads ``source.raise_binding`` for a record that does not
(a permit raised through its request form, the kind named by ``kind``). Every other step is the
same, in the same order, with the same refusal texts; a record type or kind that does not answer is
``MSG_UNKNOWN``.

A source adds three calls to the contract of ``tl_core.forms.types.FormSource``: ``fields`` (the
questions of the binding's template), ``problems`` (the module's answer rules) and ``arguments``
(answers to the command's arguments). A source without them cannot be sent through here.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Protocol, cast

from pydantic import ValidationError
from sqlalchemy import Connection, text
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import require_command_access
from tl_core.confidentiality import Viewer, not_hidden_each, use_viewer
from tl_core.forms.registry import load_form_sources
from tl_core.forms.types import FormBinding
from tl_core.modules import ModuleCommand, module_commands
from tl_core.services.commands import Command, CommandResult
from tl_core.services.errors import RecordNotFoundError
from tl_core.uow import UnitOfWork

from tl_mod_forms import views
from tl_mod_forms.errors import MSG_UNKNOWN, FormAnswersError, FormRuleError, FormStateError
from tl_mod_forms.views import _view_word_held

MSG_NOT_AVAILABLE = "that record takes no form now"
MSG_NO_SEND = "that record's form cannot be sent from here"
MSG_ARGS = "the form does not make a valid command for that record"


class SendableSource(Protocol):
    """What a source adds to ``FormSource`` to be sent through ``record``."""

    def fields(
        self, conn: Connection, binding: FormBinding, viewer: Viewer
    ) -> list[dict[str, Any]]: ...

    def problems(
        self, fields: list[dict[str, Any]], answers: list[dict[str, Any]]
    ) -> list[str]: ...

    def arguments(self, binding: FormBinding, answers: list[dict[str, Any]]) -> dict[str, Any]: ...


class StagedSource(Protocol):
    """What a source adds to hand out the form of a later stage of a record."""

    def stage_binding(
        self, conn: Connection, record_id: str, stage: str, viewer: Viewer, now: datetime
    ) -> FormBinding | None: ...


class RaisingSource(Protocol):
    """What a source adds to hand out the form that raises a record of a kind."""

    def raise_binding(
        self, conn: Connection, scope: str, kind: str, viewer: Viewer, now: datetime
    ) -> FormBinding | None: ...


def _safe(problem: str, ids: set[str]) -> str:
    """A rule's problem as ``<id>: <what>`` for a known question; never an answer value."""
    head, _, rest = problem.rpartition(": ")  # a sent id may hold ": "; the rule text has none
    return f"{head if head in ids else 'an answer'}: {rest}" if rest else "an answer: not valid"


def binding_of(
    conn: Connection, record_id: str, *, now: datetime, viewer: Viewer, stage: str | None = None
) -> FormBinding | None:
    """The binding the record's source answers for the viewer (``None``: hidden or absent). With a
    ``stage`` it is the source's ``stage_binding`` (a permit's sign-on or hand-back form), under
    the same first tests as ``views.form_for``: hidden, absent and typeless answer ``None``, and a
    source with no ``stage_binding`` method has no stage."""
    with use_viewer(viewer):
        if stage is None:
            return views.form_for(conn, record_id, now=now, viewer=viewer)
        visible, extra = not_hidden_each("r.id", viewer)
        row = conn.execute(
            text(
                "SELECT r.type AS record_type, r.scope AS scope FROM cur_core_record r "
                f"WHERE r.id = :id AND r.voided = :no AND {visible} LIMIT 1"
            ),
            {"id": record_id, "no": False, **extra},
        ).first()
        if row is None:
            return None
        produced = load_form_sources().get(str(row.record_type))
        if (
            produced is None
            or not hasattr(produced, "stage_binding")
            or not _view_word_held(conn, viewer.actor, produced.view_word, str(row.scope))
        ):
            return None
        return cast(StagedSource, produced).stage_binding(conn, record_id, stage, viewer, now)


def raise_binding_of(
    conn: Connection, record_type: str, kind: str, *, scope: str, now: datetime, viewer: Viewer
) -> FormBinding | None:
    """The binding to raise a record of ``record_type`` of kind ``kind`` in ``scope`` (a permit
    through its request form): the source's ``raise_binding``. ``None`` for a record type that has
    no such source or a kind it does not answer."""
    produced = load_form_sources().get(record_type)
    if produced is None or not hasattr(produced, "raise_binding"):
        return None
    with use_viewer(viewer):
        return cast(RaisingSource, produced).raise_binding(conn, scope, kind, viewer, now)


def fields_of(conn: Connection, binding: FormBinding, viewer: Viewer) -> list[dict[str, Any]]:
    """The questions of the binding's template (``[]`` for a source that cannot be sent)."""
    produced = load_form_sources().get(binding.record_type)
    if produced is None or not hasattr(produced, "fields") or not binding.available:
        return []
    return cast(SendableSource, produced).fields(conn, binding, viewer)


def record(
    uow: UnitOfWork,
    *,
    record_id: str,
    answers: list[dict[str, Any]],
    actor: str,
    scope: str,
    source: str,
    now: datetime,
    viewer: Viewer,
    stage: str | None = None,
) -> CommandResult:
    """Send ``answers`` for the record ``record_id`` through its binding's typed command; with a
    ``stage`` the binding is the one of that stage (``sign_on``, ``hand_back``)."""
    conn = uow.conn()
    binding = binding_of(conn, record_id, now=now, viewer=viewer, stage=stage)
    found_scope = conn.execute(
        text("SELECT scope FROM cur_core_record WHERE id = :id"), {"id": record_id}
    ).scalar_one_or_none()
    if binding is None or found_scope != scope:  # hidden, absent, typeless or in another scope
        raise RecordNotFoundError(MSG_UNKNOWN)
    return _send(uow, binding, answers, actor=actor, scope=scope, source=source, viewer=viewer)


def raise_record(
    uow: UnitOfWork,
    *,
    record_type: str,
    kind: str,
    answers: list[dict[str, Any]],
    actor: str,
    scope: str,
    source: str,
    now: datetime,
    viewer: Viewer,
) -> CommandResult:
    """Raise a record of ``record_type`` of kind ``kind`` from the answers to its request form,
    through the typed command of the source's ``raise_binding`` (a permit: ``RequestPermit``)."""
    binding = raise_binding_of(uow.conn(), record_type, kind, scope=scope, now=now, viewer=viewer)
    if binding is None:  # a record type or a kind that does not answer
        raise RecordNotFoundError(MSG_UNKNOWN)
    return _send(uow, binding, answers, actor=actor, scope=scope, source=source, viewer=viewer)


def _send(
    uow: UnitOfWork,
    binding: FormBinding,
    answers: list[dict[str, Any]],
    *,
    actor: str,
    scope: str,
    source: str,
    viewer: Viewer,
) -> CommandResult:
    """The steps ``record`` and ``raise_record`` share: the command built by ``_built`` (the
    checks, in their order) and its handler run in the caller's unit of work."""
    row, command = _built(
        uow.conn(), binding, answers, actor=actor, scope=scope, source=source, viewer=viewer
    )
    with use_viewer(viewer):
        return row.handler(uow, command)


def command_of(
    conn: Connection,
    binding: FormBinding,
    answers: list[dict[str, Any]],
    *,
    actor: str,
    scope: str,
    source: str,
    viewer: Viewer,
) -> Command:
    """The typed command ``binding`` sends for ``answers``, with every check ``record`` makes and
    in the same order, but run by nobody (a channel runs it through its own gated door). Raises
    what ``record`` raises; nothing is written."""
    return _built(conn, binding, answers, actor=actor, scope=scope, source=source, viewer=viewer)[1]


def holds_command(
    conn: Connection, binding: FormBinding, *, actor: str, scope: str, source: str
) -> bool:
    """Whether ``actor`` holds the word of the command ``binding`` sends in ``scope``: the same
    check ``_built`` makes first (``require_command_access``), asked as a yes or no. A binding
    whose command is not a plain module command is a no."""
    row = next((c for c in module_commands() if c.name == binding.command), None)
    if row is None or row.needs_holds or row.takes_roles:
        return False
    try:
        require_command_access(
            conn, row.model.model_construct(actor=actor, source=source, scope=scope)
        )
    except ForbiddenError:
        return False
    return True


def _built(
    conn: Connection,
    binding: FormBinding,
    answers: list[dict[str, Any]],
    *,
    actor: str,
    scope: str,
    source: str,
    viewer: Viewer,
) -> tuple[ModuleCommand, Command]:
    """In this order: the source and the command exist, the typed command's own word, the
    binding's availability, the answers under the source's rules, the command built."""
    produced = load_form_sources().get(binding.record_type)
    row = next((c for c in module_commands() if c.name == binding.command), None)
    if (
        produced is None
        or row is None
        or row.needs_holds
        or row.takes_roles
        or not all(hasattr(produced, n) for n in ("fields", "problems", "arguments"))
    ):
        raise FormRuleError(MSG_NO_SEND)
    sendable = cast(SendableSource, produced)
    # the typed command's own word, before the state of the record and the answers
    require_command_access(conn, row.model.model_construct(actor=actor, source=source, scope=scope))
    if not binding.available:
        raise FormStateError(
            f"{MSG_NOT_AVAILABLE} ({binding.reason})" if binding.reason else MSG_NOT_AVAILABLE
        )
    fields = sendable.fields(conn, binding, viewer)
    found = sendable.problems(fields, answers)
    if found:
        ids = {str(f.get("id")) for f in fields}
        raise FormAnswersError(tuple(_safe(p, ids) for p in found))
    args = {
        **sendable.arguments(binding, answers),
        "actor": actor,
        "source": source,
        "scope": scope,
    }
    try:
        return row, row.model.model_validate(args)
    except ValidationError:
        raise FormRuleError(MSG_ARGS) from None


__all__ = [
    "MSG_ARGS",
    "MSG_NOT_AVAILABLE",
    "MSG_NO_SEND",
    "binding_of",
    "command_of",
    "fields_of",
    "holds_command",
    "raise_binding_of",
    "raise_record",
    "record",
]
