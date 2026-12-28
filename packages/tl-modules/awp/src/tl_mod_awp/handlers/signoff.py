"""IWP sign-off, issue and hold (P2-I2 S3).

``SignOffIwp`` records one signer of the current record hash (``IWP.SignedOff``; no state move);
``IssueIwp`` needs two distinct signers of that hash and moves Ready to Issued; ``HoldIwp`` and
``ReleaseHold`` move to On hold and back to Constraint check. The moves are ``by_module`` workflow
transitions; the access words (``awp.iwp.signoff``, ``awp.iwp.issue``, ``awp.iwp.hold``) are the
platform's check before the handler runs. Every refusal has a fixed text: no role list, no cell.

Sign-off and issue need the saved readiness answer to say ready and the checks, run again at that
moment and read only, to say so too: a saved answer may be from before a date passed. A ``blocked``
check counts there only while its hold is waived for the facts it answers now. A sign-off counts
only when given after the package last made the move ``ready``.
"""

from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING, Any

from sqlalchemy import Connection, text
from tl_core import confidentiality
from tl_core.auth.module_roles import effective_roles, holder_for_actor
from tl_core.ledger import NewEvent, canonical_json
from tl_core.services.commands import Command, CommandResult
from tl_core.uow import UnitOfWork
from tl_core.util import new_ulid

from tl_mod_awp.common import (
    append,
    correlated,
    has_table,
    move,
    record_state,
    require_project,
    setting_value,
)
from tl_mod_awp.errors import IwpNotReadyError, IwpRuleError, IwpSignoffError
from tl_mod_awp.facts import iwp_facts
from tl_mod_awp.handlers.iwp import Iwp, check_foreman, load_iwp, require_state
from tl_mod_awp.names import (
    IWP,
    IWP_DRAFT,
    IWP_HELD,
    IWP_HOLD_RELEASED,
    IWP_ISSUED,
    IWP_ISSUED_EVENT,
    IWP_SIGNED_OFF,
    IWP_TABLE,
    READINESS_CHECK_TABLE,
    READINESS_TABLE,
    SIGNERS_NEEDED,
    SIGNOFF_ROLES_SETTING,
    UNKNOWN_CHECKS_SETTING,
)
from tl_mod_awp.projectors.iwp import live_signoffs
from tl_mod_awp.readiness import engine

if TYPE_CHECKING:
    from tl_mod_awp.commands import HoldIwp, IssueIwp, ReleaseHold, SignOffIwp

MSG_NO_ROLE = "the signer does not hold a role that may sign off a package"
MSG_REPEAT = "the signer already signed this version of the package"
MSG_STALE = "the package changed since the hash was read"
MSG_NOT_READY = "the package is not ready"
MSG_TWO = "two distinct signers must sign off the current version first"
MSG_NO_FOREMAN = "a foreman is required"

_PINS_SQL = text(
    "SELECT link_id, pin FROM cur_links WHERE from_id = :id AND status = 'active' "
    "AND pin IS NOT NULL ORDER BY link_id"
)
_HASHED = (
    "discipline",
    "cwp_id",
    "planned_start",
    "planned_finish",
    "foreman",
    "estimated_hours",
    "crew_text",
)
_FIELDS_SQL = text(f"SELECT {', '.join(_HASHED)} FROM {IWP_TABLE} WHERE id = :id")
_SIGNOFFS_SQL = text(f"SELECT signoffs_json FROM {IWP_TABLE} WHERE id = :id")
_READY_SQL = text(f"SELECT ready FROM {READINESS_TABLE} WHERE iwp_id = :id")
_UNKNOWN_SQL = text(
    f"SELECT 1 FROM {READINESS_CHECK_TABLE} WHERE iwp_id = :id AND state = 'unknown' LIMIT 1"
)


def iwp_record_hash(conn: Connection, iwp_id: str) -> str:
    """SHA-256 (hex) of the IWP as signed: discipline, work package, planned dates, foreman,
    estimated hours, crew text, the sorted scope ids and the sorted pinned document links with
    their pin codes."""
    row = conn.execute(_FIELDS_SQL, {"id": iwp_id}).mappings().one()
    pins = [
        {"link_id": str(r[0]), "pin": str(r[1])} for r in conn.execute(_PINS_SQL, {"id": iwp_id})
    ]
    scope_ids = iwp_facts(conn, iwp_id).scope_ids
    body = {
        **{name: row[name] for name in _HASHED},
        "scope_ids": sorted(i for ids in scope_ids.values() for i in ids),
        "pins": pins,
    }
    return hashlib.sha256(canonical_json(body).encode("utf-8")).hexdigest()


def _require_hash(uow: UnitOfWork, iwp: Iwp, given: str) -> str:
    current = iwp_record_hash(uow.conn(), iwp.id)
    if given != current:
        raise IwpSignoffError(MSG_STALE)
    return current


def _require_ready(conn: Connection, scope: str, iwp_id: str) -> None:
    """The last readiness result says ready (absent is not ready) and the checks, run now, agree
    (passing, or waived as they answer now); an unknown check, saved or fresh, refuses unless
    ``awp.release.allow_unknown_checks``."""
    if not has_table(conn, READINESS_TABLE):
        raise IwpNotReadyError(MSG_NOT_READY)
    ready = conn.execute(_READY_SQL, {"id": iwp_id}).scalar_one_or_none()
    if ready is None or not bool(ready):
        raise IwpNotReadyError(MSG_NOT_READY)
    allow_unknown = bool(setting_value(conn, scope, UNKNOWN_CHECKS_SETTING))
    if not allow_unknown and conn.execute(_UNKNOWN_SQL, {"id": iwp_id}).first() is not None:
        raise IwpNotReadyError(MSG_NOT_READY)
    # as the lowest viewer, whoever asks; the job reads as the system, so a pin it can read and
    # this viewer cannot gives no facts here, and its waiver does not count (documents_current)
    with confidentiality.use_viewer(confidentiality.LOWEST):
        fresh = engine.evaluate(conn, iwp_id, engine.evaluation_day(conn, scope))
    passing = engine.PASSING | {"unknown"} if allow_unknown else engine.PASSING
    waived = engine.waived_checks(conn, iwp_id, fresh.results)
    if any(r.state not in passing and r.name not in waived for r in fresh.results):
        raise IwpNotReadyError(MSG_NOT_READY)


def _signers(conn: Connection, iwp_id: str, record_hash: str) -> list[str]:
    """Who has a sign-off of this hash that still counts."""
    held = conn.execute(_SIGNOFFS_SQL, {"id": iwp_id}).scalar_one_or_none()
    rows = live_signoffs(conn, iwp_id, held)
    return [str(r["by"]) for r in rows if r["record_hash"] == record_hash]


def _signing_role(conn: Connection, actor: str, scope: str) -> str:
    """The first role of ``awp.release.signoff_roles`` the actor holds in the project (an admin
    holds them all); refused with a fixed message otherwise."""
    wanted = [str(r) for r in setting_value(conn, scope, SIGNOFF_ROLES_SETTING)]
    held = effective_roles(conn, holder_for_actor(conn, actor), scope=scope, module="awp").roles
    for role in wanted:
        if role in held:
            return role
    raise IwpSignoffError(MSG_NO_ROLE)


def handle_sign_off_iwp(uow: UnitOfWork, cmd: SignOffIwp) -> CommandResult:
    """Record one signer of the current hash. Raises ``IwpStateError`` (not Ready),
    ``IwpSignoffError`` (role, stale hash, a repeat), ``IwpNotReadyError``."""
    require_project(cmd)
    cmd = correlated(cmd)
    iwp = load_iwp(uow, cmd.scope, cmd.iwp)
    require_state(iwp, "SignOffIwp")
    conn = uow.conn()
    role = _signing_role(conn, cmd.actor, cmd.scope)
    current = _require_hash(uow, iwp, cmd.record_hash)
    _require_ready(conn, cmd.scope, iwp.id)
    if cmd.actor in _signers(conn, iwp.id, current):
        raise IwpSignoffError(MSG_REPEAT)
    done = append(
        uow,
        cmd,
        iwp.id,
        IWP,
        [
            NewEvent(
                event_type=IWP_SIGNED_OFF,
                payload={"by": cmd.actor, "role": role, "record_hash": current},
            )
        ],
    )
    return CommandResult(
        stream_id=iwp.id, key=iwp.key, version=done.new_version, events=done.events
    )


def handle_issue_iwp(uow: UnitOfWork, cmd: IssueIwp) -> CommandResult:
    """Issue to the foreman: ``IWP.Issued`` then the move ``issue``. Raises ``IwpStateError``,
    ``IwpNotReadyError``, ``IwpSignoffError`` (stale hash, fewer than two signers),
    ``IwpRuleError`` (no foreman, not an account). A missing permit is reported by the workflow."""
    require_project(cmd)
    cmd = correlated(cmd)
    iwp = load_iwp(uow, cmd.scope, cmd.iwp)
    require_state(iwp, "IssueIwp")
    conn = uow.conn()
    current = _require_hash(uow, iwp, cmd.record_hash)
    _require_ready(conn, cmd.scope, iwp.id)
    if len(set(_signers(conn, iwp.id, current))) < SIGNERS_NEEDED:
        raise IwpSignoffError(MSG_TWO)
    foreman = cmd.foreman or iwp.foreman
    if foreman is None:
        raise IwpRuleError(MSG_NO_FOREMAN)
    check_foreman(conn, foreman)
    issued = append(
        uow,
        cmd,
        iwp.id,
        IWP,
        [NewEvent(event_type=IWP_ISSUED_EVENT, payload={"by": cmd.actor, "foreman": foreman})],
    )
    moved = move(uow, cmd, iwp.id, "issue")
    return CommandResult(
        stream_id=iwp.id,
        key=iwp.key,
        version=moved.version,
        events=[*issued.events, *moved.events],
    )


def _apply(
    uow: UnitOfWork,
    cmd: Command,
    iwp_id: str,
    event: str,
    payload: dict[str, Any],
    transition: str,
    reason: str | None,
) -> CommandResult:
    """The event of a hold or release and the workflow move that follows it."""
    done = append(uow, cmd, iwp_id, IWP, [NewEvent(event_type=event, payload=payload)])
    moved = move(uow, cmd, iwp_id, transition, reason)
    return CommandResult(
        stream_id=iwp_id, key=None, version=moved.version, events=[*done.events, *moved.events]
    )


def _held(
    uow: UnitOfWork,
    cmd: Any,
    command: str,
    event: str,
    payload: dict[str, Any],
    transition: str,
    reason: str | None,
) -> CommandResult:
    require_project(cmd)
    cmd = correlated(cmd)
    iwp = load_iwp(uow, cmd.scope, cmd.iwp)
    require_state(iwp, command)
    done = _apply(uow, cmd, iwp.id, event, payload, transition, reason)
    return CommandResult(stream_id=iwp.id, key=iwp.key, version=done.version, events=done.events)


HOLD_ACTOR = "svc:awp.hold"
HOLD_SOURCE = "job:awp.hold"
MAX_HOLD_REASON = 300
_SCOPE_SQL = text("SELECT scope, type, voided FROM cur_core_record WHERE id = :id")


def hold_by_module(uow: UnitOfWork, iwp_id: str, reason: str) -> bool:
    """Issued to On hold as the module (actor ``svc:awp.hold``, source ``job:awp.hold``): the same
    ``IWP.Held`` event and ``hold`` move as ``HoldIwp``. No viewer is read. False, and nothing
    written, when the record is not a live IWP or is not Issued now."""
    conn = uow.conn()
    row = conn.execute(_SCOPE_SQL, {"id": iwp_id}).first()
    if (
        row is None
        or bool(row.voided)
        or row.type != IWP
        or not str(row.scope).startswith("project:")
    ):
        return False
    if record_state(conn, iwp_id, IWP_DRAFT) != IWP_ISSUED:
        return False
    cmd = Command(
        actor=HOLD_ACTOR, source=HOLD_SOURCE, scope=str(row.scope), correlation_id=new_ulid()
    )
    text_ = reason[:MAX_HOLD_REASON]
    _apply(uow, cmd, iwp_id, IWP_HELD, {"by": cmd.actor, "reason": text_}, "hold", text_)
    return True


def handle_hold_iwp(uow: UnitOfWork, cmd: HoldIwp) -> CommandResult:
    """Ready, Issued or In progress to On hold: ``IWP.Held`` then the move ``hold``."""
    return _held(
        uow, cmd, "HoldIwp", IWP_HELD, {"by": cmd.actor, "reason": cmd.reason}, "hold", cmd.reason
    )


def handle_release_hold(uow: UnitOfWork, cmd: ReleaseHold) -> CommandResult:
    """On hold to Constraint check (no memory of the prior state): ``IWP.HoldReleased``."""
    return _held(uow, cmd, "ReleaseHold", IWP_HOLD_RELEASED, {}, "release_hold", cmd.reason)


__all__ = [
    "hold_by_module",
    "handle_hold_iwp",
    "handle_issue_iwp",
    "handle_release_hold",
    "handle_sign_off_iwp",
    "iwp_record_hash",
]
