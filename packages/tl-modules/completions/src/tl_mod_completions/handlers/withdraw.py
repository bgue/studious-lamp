"""WithdrawCertificate: the last signature of a subsystem is withdrawn (ADR-0090 d5; Q44).

Nothing is deleted or rewritten: the signed step gets a new attempt (``reopen_step``) and the
system's stream says who withdrew which attempt, and why. The new attempt is recorded and signed
like the first, under every hold. No hold is asked here: a certificate that no longer holds is
the one to withdraw.
"""

from __future__ import annotations

import json
from typing import Final, NamedTuple

from sqlalchemy import Connection, text
from tl_core.kit.common import correlated
from tl_core.kit.errors import MSG_STALE, KitRuleError, KitStaleError
from tl_core.ledger import NewEvent
from tl_core.services.commands import CommandResult
from tl_core.uow import UnitOfWork
from tl_mod_route.handlers.common import load_traveler
from tl_mod_route.handlers.reopen import reopen_step
from tl_mod_route.names import CONFIRMED, STEP_CONFIRMED, STEP_WAIVED, WAIVED
from tl_mod_route.subject_reads import live_step_states

from tl_mod_completions._kit import WithdrawCertificate
from tl_mod_completions.errors import MSG_NOT_PROJECT, MSG_NOTHING_SIGNED
from tl_mod_completions.handlers.common import read_system
from tl_mod_completions.holds import signed_steps
from tl_mod_completions.names import CERTIFICATE_WITHDRAWN, SYSTEM

_SIGNED: Final = text(
    "SELECT seq, payload FROM events WHERE stream_id = :id "
    "AND event_type IN (:confirmed, :waived) ORDER BY seq"
)


class Signature(NamedTuple):
    traveler_id: str
    step_key: str
    attempt: int


def standing(conn: Connection, system_id: str) -> Signature | None:
    """The last signed step in route order that stands confirmed or waived on the turnover
    traveler the viewer reads; ``None`` when there is none (a system has no traveler)."""
    traveler = live_step_states(conn, [system_id]).get(system_id)
    if traveler is None:
        return None
    signed = signed_steps(traveler)
    for step in reversed(traveler.steps):
        if step.key in signed and step.state in (CONFIRMED, WAIVED):
            return Signature(traveler.traveler_id, step.key, step.attempt)
    return None


def signed_at(conn: Connection, system_id: str) -> tuple[int, ...] | None:
    """The place in the ledger of every signature that stands on the turnover traveler the viewer
    reads; ``None`` when that traveler cannot be read in full, so nobody can say."""
    traveler = live_step_states(conn, [system_id]).get(system_id)
    if traveler is None:
        return ()
    if not traveler.complete:
        return None
    signed = signed_steps(traveler)
    stands = {
        (s.key, s.attempt)
        for s in traveler.steps
        if s.key in signed and s.state in (CONFIRMED, WAIVED)
    }
    found: list[int] = []
    params = {"id": traveler.traveler_id, "confirmed": STEP_CONFIRMED, "waived": STEP_WAIVED}
    for row in conn.execute(_SIGNED, params):
        body = json.loads(row.payload) if isinstance(row.payload, str | bytes) else row.payload
        if (str(body["step_key"]), int(body["attempt"])) in stands:
            found.append(int(row.seq))
    return tuple(found)


def handle_withdraw_certificate(uow: UnitOfWork, cmd: WithdrawCertificate) -> CommandResult:
    if not cmd.scope.startswith("project:"):
        raise KitRuleError(MSG_NOT_PROJECT)
    cmd = correlated(cmd)
    conn = uow.conn()
    row = read_system(conn, cmd.scope, cmd.system)
    if cmd.expected_version is not None and cmd.expected_version != row.version:
        raise KitStaleError(MSG_STALE)
    found = standing(conn, cmd.system)
    if found is None:
        raise KitRuleError(MSG_NOTHING_SIGNED)
    traveler = load_traveler(uow, cmd.scope, found.traveler_id)
    events = reopen_step(uow, cmd, traveler, found.step_key, cmd.system)
    withdrawn = uow.append(
        stream_id=cmd.system,
        stream_type=SYSTEM,
        scope=cmd.scope,
        expected_version=row.version,
        events=[
            NewEvent(
                event_type=CERTIFICATE_WITHDRAWN,
                payload={
                    "record_id": cmd.system,
                    "traveler_id": found.traveler_id,
                    "step_key": found.step_key,
                    "attempt": found.attempt,
                    "reason": cmd.reason,
                },
            )
        ],
        actor=cmd.actor,
        source=cmd.source,
        correlation_id=cmd.correlation_id,
        causation_id=cmd.causation_id,
    )
    return CommandResult(
        stream_id=cmd.system,
        key=row.key,
        version=withdrawn.new_version,
        events=[*events, *withdrawn.events],
    )
