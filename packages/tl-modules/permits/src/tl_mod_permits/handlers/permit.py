"""Permit commands: request, approve, reject, issue, revalidate, suspend, resume, hand back,
close, cancel (P2-PTW S2).

A permit is one record of ``permits.Permit``. Every state move is a ``by_module`` workflow
transition run in the same unit of work as the module's own event. Refusals use fixed messages: an
id the viewer may not read, one in another project and one that does not exist answer alike. The
clock is ``handlers.common.now``. Who may act is checked here after the platform checked the access
word: nobody approves what they requested, the holder or a controller revalidates and hands back.
Issue, Resume and Revalidate run ``guards.issue_guards``, one function. A sign-on is the person's
own act on an Active permit: recorded and shown, and read by no guard (OQ3). The stage forms of a
kind (request, sign-on, hand-back; ``kinds.stage_form``) are answered through the pin they carry
(``stage_pin``); a command with no pin is the typed command it always was.

A permit's end (``valid_until``) is set by Issue, Revalidate and Resume only, never past the last
shift that starts on ``needed_until`` (``shifts.window_end``). A one-day window is one shift:
Revalidate refuses it and Resume never moves its end later. Issue is refused until the first
shift of ``needed_from`` has started; Resume and Revalidate follow an Issue, and ``needed_from``
never changes, so they need no such check.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING, Any

from sqlalchemy import text
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import holder_for_actor, holds_word, normalise_word
from tl_core.ledger import NewEvent, iso_utc
from tl_core.services.commands import Command, CommandResult
from tl_core.services.records import create_module_record
from tl_core.subject_chain import ROOM_UNDER, is_long_traveler, require_depth
from tl_core.uow import UnitOfWork

from tl_mod_permits import MODULE, rules
from tl_mod_permits.errors import (
    MSG_DEEP_PERMIT,
    MSG_LONG_PERMIT,
    PermitBlockedError,
    PermitRuleError,
    PermitStateError,
)
from tl_mod_permits.guards import NEEDS, as_time, issue_guards, row_rule
from tl_mod_permits.handlers.common import (
    SUBMISSION,
    RecordRef,
    append,
    correlated,
    load_record,
    move,
    now,
    record_state,
    require_project,
    require_version,
    silent,
)
from tl_mod_permits.kinds import MSG_UNKNOWN_KIND, KindRule, StageForm, adopted_kinds, stage_form
from tl_mod_permits.names import (
    APPROVE,
    PERMIT,
    PERMIT_APPROVED,
    PERMIT_CANCELLED,
    PERMIT_CLOSED,
    PERMIT_HANDED_BACK,
    PERMIT_ISSUED,
    PERMIT_REJECTED,
    PERMIT_REQUESTED,
    PERMIT_RESUMED,
    PERMIT_REVALIDATED,
    PERMIT_SIGNED_ON,
    PERMIT_SUSPENDED,
    PERMIT_TABLE,
    REQUESTED,
    T_APPROVE,
    T_CANCEL,
    T_CLOSE,
    T_HAND_BACK,
    T_ISSUE,
    T_REJECT,
    T_RESUME,
    T_REVALIDATE,
    T_SUSPEND,
)
from tl_mod_permits.parties import is_party, may_decide
from tl_mod_permits.shifts import shift_bounds, window_end
from tl_mod_permits.stage_pin import MSG_PIN, check_answers, check_pin

if TYPE_CHECKING:
    from tl_mod_permits.commands import (
        ApprovePermit,
        CancelPermit,
        ClosePermit,
        HandBackPermit,
        IssuePermit,
        RejectPermit,
        RequestPermit,
        ResumePermit,
        RevalidatePermit,
        SignOnPermit,
        SuspendPermit,
    )

#: The ids of a request form that travel in the typed fields of ``RequestPermit``, not in
#: ``answers`` (``for_record`` is the subject, ``area`` also the location, ``work`` the
#: description, ``window`` the two dates).
REQUEST_RESERVED = ("for_record", "area", "work", "window")
#: The id of a hand-back form that travels in ``handback_note``.
HAND_BACK_RESERVED = ("note",)
#: Most sign-ons one permit keeps (``signons_json``).
MAX_SIGNONS = 200

MSG_SELF_APPROVE = "the person who requested a permit may not approve or reject it"
MSG_NOT_PARTY = "only the permit holder or a controller may do this to a permit"
MSG_UNKNOWN_PRECAUTION = "a ticked precaution is not one of the permit kind's"
MSG_ISSUE_REFUSED = "the permit cannot be made live: "
MSG_MAX_DAYS = "the permit has reached the longest validity of its kind; hand it back"
MSG_SELF_ISSUE = "the person who requested a permit may not issue it"
MSG_WINDOW_OVER = "the permit's window has ended"
MSG_NOT_STARTED = "the shift the permit was asked for has not started"
MSG_ONE_SHIFT = "the permit was asked for one shift or one day; request a new one"
MSG_ALREADY_SIGNED_ON = "you have already signed on this shift"
MSG_SIGNONS_FULL = "the permit has reached the most sign-ons it keeps"
MSG_SIGN_ON_FORM = "this kind of permit is signed on to with its form"
_ROW_SQL = text(f"SELECT * FROM {PERMIT_TABLE} WHERE id = :id")


@dataclass(frozen=True)
class Permit:
    """A permit as the handlers read it: the envelope, the typed row and the state shown."""

    ref: RecordRef
    state: str
    row: dict[str, Any]

    @property
    def id(self) -> str:
        return self.ref.id

    @property
    def key(self) -> str:
        return self.ref.key or ""


def load_permit(uow: UnitOfWork, scope: str, permit_id: str, at: datetime) -> Permit:
    """The permit, its state as ``rules.effective_state`` shows it at ``at``;
    ``RecordNotFoundError`` (the same words) when hidden, absent, elsewhere or not a permit."""
    ref = load_record(uow, scope, permit_id, (PERMIT,))
    row = uow.conn().execute(_ROW_SQL, {"id": ref.id}).mappings().first()
    if row is None:
        raise LookupError(f"no permit row for {ref.id}")
    stored = record_state(uow, ref.id, REQUESTED)
    until = None if row["valid_until"] is None else as_time(row["valid_until"])
    return Permit(ref=ref, state=rules.effective_state(stored, until, at), row=dict(row))


def require_state(permit: Permit, command: str) -> None:
    """The permit is in a state ``command`` takes (``guards.NEEDS``)."""
    needed = NEEDS[command]
    if permit.state not in needed:
        raise PermitStateError(
            f"a permit that is {permit.state} does not take {command}; "
            f"it needs {' or '.join(needed)}"
        )


def _is_controller(uow: UnitOfWork, cmd: Command) -> bool:
    conn = uow.conn()
    return holds_word(
        conn,
        holder_for_actor(conn, cmd.actor),
        scope=cmd.scope,
        module=MODULE,
        word=normalise_word(APPROVE),
    )


def _require_party(uow: UnitOfWork, cmd: Command, permit: Permit) -> None:
    if not is_party(permit.row["requested_by"], cmd.actor, _is_controller(uow, cmd)):
        raise ForbiddenError(MSG_NOT_PARTY)


def _shift_end(uow: UnitOfWork, scope: str, at: datetime) -> datetime:
    return shift_bounds(uow.conn(), scope, at)[1]


def shift_start(uow: UnitOfWork, scope: str, at: datetime) -> datetime:
    """The start of the shift that contains ``at``."""
    return shift_bounds(uow.conn(), scope, at)[0]


def _window_end(uow: UnitOfWork, scope: str, day: str) -> datetime:
    """The end of the window ``needed_until`` names: of the last shift that starts that day."""
    return window_end(uow.conn(), scope, date.fromisoformat(day))


def _longest(permit: Permit) -> datetime:
    """The latest ``valid_until`` the kind allows: ``max_days`` after issue."""
    days = row_rule(permit.row).max_days
    return as_time(permit.row["issued_at"]) + timedelta(days=days)


def _capped(uow: UnitOfWork, scope: str, permit: Permit, until: datetime, at: datetime) -> datetime:
    """``until`` cut at the end of the window ``needed_until`` names; refused if nothing is left."""
    if permit.row["needed_until"]:
        until = min(until, _window_end(uow, scope, str(permit.row["needed_until"])))
    if until <= at:
        raise PermitRuleError(MSG_WINDOW_OVER)
    return until


def _require_started(uow: UnitOfWork, scope: str, permit: Permit, at: datetime) -> None:
    """The first shift of ``needed_from`` has started: it starts where the window of the day
    before ends (``shifts.window_end``)."""
    first = permit.row["needed_from"]
    if first and at < window_end(uow.conn(), scope, date.fromisoformat(str(first)) - timedelta(1)):
        raise PermitRuleError(MSG_NOT_STARTED)


def _one_shift(permit: Permit) -> bool:
    return rules.one_shift_window(permit.row["needed_from"], permit.row["needed_until"])


def _refuse_blockers(uow: UnitOfWork, row: dict[str, Any], at: datetime) -> None:
    blockers = issue_guards(uow.conn(), row, at)
    if blockers:
        raise PermitBlockedError(MSG_ISSUE_REFUSED + ", ".join(blockers))


def _step(
    uow: UnitOfWork,
    cmd: Any,
    permit: Permit,
    transition: str,
    event_type: str,
    payload: dict[str, Any],
) -> CommandResult:
    """Append the module's event, then run the workflow transition (one unit of work)."""
    done = append(
        uow,
        cmd,
        permit.id,
        PERMIT,
        [NewEvent(event_type=event_type, payload=silent(permit.id, payload))],
    )
    moved = move(uow, cmd, permit.id, transition)
    return CommandResult(
        stream_id=permit.id,
        key=permit.key,
        version=moved.version,
        events=[*done.events, *moved.events],
    )


def _open(uow: UnitOfWork, cmd: Any, name: str) -> tuple[Any, Permit, datetime]:
    """Common start: project scope, correlation, the permit, its state, the version."""
    require_project(cmd)
    cmd = correlated(cmd)
    at = now()
    permit = load_permit(uow, cmd.scope, cmd.permit, at)
    require_state(permit, name)
    return cmd, permit, at


def handle_request_permit(uow: UnitOfWork, cmd: RequestPermit) -> CommandResult:
    """Request a permit in state Requested, numbered per project. ``requested_by`` is the actor.
    The kind is a code among the kinds of the packages in force for the project; the permit pins
    the package and its version (``Permit.Requested``). A code that is unknown, or that only a
    package the project does not have in force carries, is one refusal."""
    require_project(cmd)
    cmd = correlated(cmd)
    kind = next((k for k in adopted_kinds(cmd.scope) if k.code == cmd.permit_kind), None)
    if kind is None:
        raise PermitRuleError(MSG_UNKNOWN_KIND)
    stage: dict[str, Any] = {}
    if cmd.request_pin is not None and cmd.answers is not None:
        stage = _answered(kind, "request", cmd.request_pin, cmd.answers, REQUEST_RESERVED)
    subject = None
    if cmd.for_record_id is not None:
        subject = load_record(uow, cmd.scope, cmd.for_record_id, exclude=(SUBMISSION,)).id
        if is_long_traveler(uow.conn(), subject):
            raise PermitRuleError(MSG_LONG_PERMIT)
        require_depth(  # a gas test hangs on the permit
            uow.conn(), subject, room=ROOM_UNDER, refuse=lambda: PermitRuleError(MSG_DEEP_PERMIT)
        )
    made = create_module_record(
        uow,
        cmd,
        record_type=PERMIT,
        title=cmd.work_description.strip().splitlines()[0][:200],
        description=cmd.work_description,
        key=None,
    )
    done = append(
        uow,
        cmd,
        made.stream_id,
        PERMIT,
        [
            NewEvent(
                event_type=PERMIT_REQUESTED,
                payload=silent(
                    made.stream_id,
                    {
                        "permit_kind": kind.code,
                        "kind_package": kind.package,
                        "kind_version": kind.version,
                        "for_record_id": subject,
                        "area": cmd.area,
                        "location_text": cmd.location_text,
                        "holder": cmd.holder,
                        "needed_from": cmd.needed_from,
                        "needed_until": cmd.needed_until,
                        **(
                            {"request_pin": stage["pin"], "answers": stage["answers"]}
                            if stage
                            else {}
                        ),
                    },
                ),
            )
        ],
    )
    return CommandResult(
        stream_id=made.stream_id,
        key=made.key,
        version=done.new_version,
        events=[*made.events, *done.events],
    )


def _answered(
    rule: KindRule,
    stage: str,
    pin: dict[str, Any],
    answers: list[dict[str, Any]],
    reserved: tuple[str, ...],
) -> dict[str, Any]:
    """The pin and the answers to store for ``stage`` of ``rule``: the pin is exactly the form the
    kind names for the stage, the answers fit it. ``PermitRuleError`` otherwise."""
    form: StageForm | None = stage_form(rule.package, rule.version, rule.code, stage)
    if form is None:
        raise PermitRuleError(MSG_PIN)
    return {"pin": check_pin(form, pin), "answers": check_answers(form, answers, reserved)}


def _decide(uow: UnitOfWork, cmd: Any, name: str) -> tuple[Any, Permit]:
    cmd, permit, _at = _open(uow, cmd, name)
    if not may_decide(permit.row["requested_by"], cmd.actor):
        raise ForbiddenError(MSG_SELF_APPROVE)
    require_version(uow, permit.id, cmd.expected_version)
    return cmd, permit


def handle_approve_permit(uow: UnitOfWork, cmd: ApprovePermit) -> CommandResult:
    """Requested to Approved, by a controller other than the requester."""
    cmd, permit = _decide(uow, cmd, "ApprovePermit")
    return _step(uow, cmd, permit, T_APPROVE, PERMIT_APPROVED, {})


def handle_reject_permit(uow: UnitOfWork, cmd: RejectPermit) -> CommandResult:
    """Requested to Rejected, with a reason, by a controller other than the requester."""
    cmd, permit = _decide(uow, cmd, "RejectPermit")
    return _step(uow, cmd, permit, T_REJECT, PERMIT_REJECTED, {"reason": cmd.reason})


def handle_issue_permit(uow: UnitOfWork, cmd: IssuePermit) -> CommandResult:
    """Approved to Active: the asked shift has started, the issue guards pass, ``valid_until`` is
    the end of the shift (or the window's end if sooner) and the ticked precautions are stored."""
    cmd, permit, at = _open(uow, cmd, "IssuePermit")
    if not may_decide(permit.row["requested_by"], cmd.actor):
        raise ForbiddenError(MSG_SELF_ISSUE)
    require_version(uow, permit.id, cmd.expected_version)
    _require_started(uow, cmd.scope, permit, at)
    asked = {p.id: p for p in row_rule(permit.row).precautions}
    if any(tick not in asked for tick in cmd.precautions):
        raise PermitRuleError(MSG_UNKNOWN_PRECAUTION)
    ticked = [{"id": p.id, "text": p.text} for p in asked.values() if p.id in cmd.precautions]
    _refuse_blockers(uow, {**permit.row, "precautions_json": json.dumps(ticked)}, at)
    until = _shift_end(uow, cmd.scope, at)
    if permit.row["needed_until"]:
        until = min(until, _window_end(uow, cmd.scope, str(permit.row["needed_until"])))
    if until <= at:
        raise PermitRuleError(MSG_WINDOW_OVER)
    payload = {"issued_at": iso_utc(at), "valid_until": iso_utc(until), "precautions": ticked}
    return _step(uow, cmd, permit, T_ISSUE, PERMIT_ISSUED, payload)


def handle_revalidate_permit(uow: UnitOfWork, cmd: RevalidatePermit) -> CommandResult:
    """Active or Lapsed: the holder or a controller moves ``valid_until`` to the end of the next
    shift, never past the kind's longest validity from issue (a gas-test kind needs a fresh
    passing test: the issue guards again). A one-day window is refused: it is one shift."""
    cmd, permit, at = _open(uow, cmd, "RevalidatePermit")
    _require_party(uow, cmd, permit)
    require_version(uow, permit.id, cmd.expected_version)
    if _one_shift(permit):
        raise PermitRuleError(MSG_ONE_SHIFT)
    _refuse_blockers(uow, permit.row, at)
    ends = as_time(permit.row["valid_until"]) if permit.row["valid_until"] else at
    longest = _longest(permit)
    if at >= longest:
        raise PermitRuleError(MSG_MAX_DAYS)
    base = min(max(ends, at), _shift_end(uow, cmd.scope, at))  # never chain ahead of this shift
    until = _capped(uow, cmd.scope, permit, min(_shift_end(uow, cmd.scope, base), longest), at)
    return _step(
        uow,
        cmd,
        permit,
        T_REVALIDATE,
        PERMIT_REVALIDATED,
        {"at": iso_utc(at), "valid_until": iso_utc(until)},
    )


def handle_suspend_permit(uow: UnitOfWork, cmd: SuspendPermit) -> CommandResult:
    """Active or Lapsed to Suspended (stop work), by anyone holding the word."""
    cmd, permit, _at = _open(uow, cmd, "SuspendPermit")
    require_version(uow, permit.id, cmd.expected_version)
    return _step(
        uow, cmd, permit, T_SUSPEND, PERMIT_SUSPENDED, {"reason": cmd.reason, "gas_test_id": None}
    )


def handle_resume_permit(uow: UnitOfWork, cmd: ResumePermit) -> CommandResult:
    """Suspended to Active; the issue guards run again and ``valid_until`` is the end of the
    shift, never past the kind's longest validity or the window; for a one-day window never past
    the end it already had."""
    cmd, permit, at = _open(uow, cmd, "ResumePermit")
    require_version(uow, permit.id, cmd.expected_version)
    _refuse_blockers(uow, permit.row, at)
    longest = _longest(permit)
    if at >= longest:
        raise PermitRuleError(MSG_MAX_DAYS)
    until = min(_shift_end(uow, cmd.scope, at), longest)
    if _one_shift(permit):
        if not permit.row["valid_until"]:
            raise PermitRuleError(MSG_WINDOW_OVER)
        until = min(until, as_time(permit.row["valid_until"]))
    until = _capped(uow, cmd.scope, permit, until, at)
    return _step(
        uow,
        cmd,
        permit,
        T_RESUME,
        PERMIT_RESUMED,
        {"at": iso_utc(at), "valid_until": iso_utc(until)},
    )


def handle_hand_back_permit(uow: UnitOfWork, cmd: HandBackPermit) -> CommandResult:
    """Active, Lapsed or Suspended to Handed back, by the holder or a controller."""
    cmd, permit, _at = _open(uow, cmd, "HandBackPermit")
    _require_party(uow, cmd, permit)
    require_version(uow, permit.id, cmd.expected_version)
    payload: dict[str, Any] = {"note": cmd.handback_note}
    if cmd.form_pin is not None and cmd.answers is not None:
        stage = _answered(
            row_rule(permit.row), "hand_back", cmd.form_pin, cmd.answers, HAND_BACK_RESERVED
        )
        payload = {**payload, "form_pin": stage["pin"], "answers": stage["answers"]}
    return _step(uow, cmd, permit, T_HAND_BACK, PERMIT_HANDED_BACK, payload)


def handle_sign_on_permit(uow: UnitOfWork, cmd: SignOnPermit) -> CommandResult:
    """Active: the actor signs on for the shift that holds now, once per person and shift, with the
    answers of the kind's sign-on form. Any person who can read the permit may (no party check).
    The person is the actor, never a field. No guard reads a sign-on (OQ3)."""
    cmd, permit, at = _open(uow, cmd, "SignOnPermit")
    require_version(uow, permit.id, cmd.expected_version)
    rule = row_rule(permit.row)
    payload: dict[str, Any] = {}
    if cmd.form_pin is not None and cmd.answers is not None:
        stage = _answered(rule, "sign_on", cmd.form_pin, cmd.answers, ())
        payload = {"form_pin": stage["pin"], "answers": stage["answers"]}
    elif "sign_on" in rule.forms:
        raise PermitRuleError(MSG_SIGN_ON_FORM)
    began = shift_start(uow, cmd.scope, at)
    shift = iso_utc(began)
    signed = _signons(permit.row)
    if any(s["person"] == cmd.actor and as_time(s["shift"]) == began for s in signed):
        raise PermitRuleError(MSG_ALREADY_SIGNED_ON)
    if len(signed) >= MAX_SIGNONS:
        raise PermitRuleError(MSG_SIGNONS_FULL)
    done = append(
        uow,
        cmd,
        permit.id,
        PERMIT,
        [
            NewEvent(
                event_type=PERMIT_SIGNED_ON,
                payload=silent(
                    permit.id,
                    {"person": cmd.actor, "shift": shift, "at": iso_utc(at), **payload},
                ),
            )
        ],
    )
    return CommandResult(
        stream_id=permit.id, key=permit.key, version=done.new_version, events=done.events
    )


def _signons(row: dict[str, Any]) -> list[dict[str, Any]]:
    """The sign-ons kept on a permit row (``signons_json``: ``{person, shift, at}``)."""
    raw = row.get("signons_json")
    found = json.loads(raw) if isinstance(raw, str) else (raw or [])
    return [dict(item) for item in found]


def handle_close_permit(uow: UnitOfWork, cmd: ClosePermit) -> CommandResult:
    """Handed back to Closed."""
    cmd, permit, _at = _open(uow, cmd, "ClosePermit")
    require_version(uow, permit.id, cmd.expected_version)
    return _step(uow, cmd, permit, T_CLOSE, PERMIT_CLOSED, {})


def handle_cancel_permit(uow: UnitOfWork, cmd: CancelPermit) -> CommandResult:
    """Requested or Approved to Cancelled, with a reason."""
    cmd, permit, _at = _open(uow, cmd, "CancelPermit")
    require_version(uow, permit.id, cmd.expected_version)
    return _step(uow, cmd, permit, T_CANCEL, PERMIT_CANCELLED, {"reason": cmd.reason})


__all__ = [
    "Permit",
    "handle_approve_permit",
    "handle_cancel_permit",
    "handle_close_permit",
    "handle_hand_back_permit",
    "handle_issue_permit",
    "handle_reject_permit",
    "handle_request_permit",
    "handle_resume_permit",
    "handle_revalidate_permit",
    "handle_sign_on_permit",
    "handle_suspend_permit",
    "shift_start",
]
