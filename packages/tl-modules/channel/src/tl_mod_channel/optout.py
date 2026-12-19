"""Opt-out and opt-in as functions of a binding (ADR-0036 d4, d14).

``apply_opt_out`` is the one place an opt-out is written: the commands ``OptOut`` call it with the
reason ``web``; the inbound path of a later piece calls it with ``word``, ``press`` or ``blocked``.
It has no command wrapper. It is idempotent: a binding already opted out answers
``changed=False`` and writes nothing, so a repeated STOP or a redelivered press is one event. An
ended binding answers an opt-out the same way (a late STOP is not an error) and refuses an opt-in
with one fixed text; only a proved binding takes an opt-in. Opting out moves no state: the binding
stays, silent, until ``START`` or a signed-in re-opt-in.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from tl_core.uow import UnitOfWork

from tl_mod_channel.handlers import texts
from tl_mod_channel.handlers.common import (
    Acting,
    Row,
    event,
    guard,
    load_row,
    refuse_unknown,
    services,
)
from tl_mod_channel.handlers.common import append as append_events
from tl_mod_channel.names import (
    BINDING_OPTED_IN,
    BINDING_OPTED_OUT,
    CONSENT_OPTED_IN,
    CONSENT_OPTED_OUT,
    ENDED,
    OPT_OUT_REASONS,
)

UNKNOWN_ADDRESS_REPLY = texts.UNKNOWN_ADDRESS_REPLY
CONSENT_VERSION = texts.CONSENT_VERSION


@dataclass(frozen=True)
class OptOutResult:
    """What an opt-out or an opt-in did: whether it wrote an event, and where the binding is."""

    binding_id: str
    changed: bool
    state: str
    consent: str
    events: tuple[Any, ...] = ()


def _result(row: Row, consent: str, events: list[Any]) -> OptOutResult:
    return OptOutResult(row.id, bool(events), row.state, consent, tuple(events))


def apply_opt_out(uow: UnitOfWork, binding_id: str, reason: str, by: Acting) -> OptOutResult:
    """Opt the binding out for ``reason`` (``word``, ``press``, ``blocked`` or ``web``)."""
    if reason not in OPT_OUT_REASONS:
        raise ValueError(f"reason is one of {', '.join(OPT_OUT_REASONS)}")
    row = load_row(uow.conn(), binding_id)
    if row is None:
        raise refuse_unknown()
    if row.state == ENDED:  # a STOP that arrives after the end: nothing to silence, nothing written
        return _result(row, row.consent, [])
    guard(row, BINDING_OPTED_OUT)
    if row.consent == CONSENT_OPTED_OUT:
        return _result(row, CONSENT_OPTED_OUT, [])
    now = services().clock()
    done = append_events(
        uow, by, row.id, [event(BINDING_OPTED_OUT, now, binding_id=row.id, reason=reason)]
    )
    return _result(row, CONSENT_OPTED_OUT, list(done.events))


def apply_opt_in(uow: UnitOfWork, binding_id: str, by: Acting) -> OptOutResult:
    """A signed-in re-opt-in (the signed-in reverse of an opt-out)."""
    row = load_row(uow.conn(), binding_id)
    if row is None:
        raise refuse_unknown()
    guard(row, BINDING_OPTED_IN)
    if row.consent == CONSENT_OPTED_IN:
        return _result(row, CONSENT_OPTED_IN, [])
    now = services().clock()
    done = append_events(
        uow,
        by,
        row.id,
        [event(BINDING_OPTED_IN, now, binding_id=row.id, consent_version=CONSENT_VERSION)],
    )
    return _result(row, CONSENT_OPTED_IN, list(done.events))
