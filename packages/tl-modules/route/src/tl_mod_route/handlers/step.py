"""Record, hold and lift: the acts on one step of a traveler.

``RecordStep`` writes a fact (``Step.Recorded``): the account is stamped from the actor, never
read from the body, and the time is the field time (``done_at``) inside the late window. The first
fact takes the step to ``done`` and the traveler from Open to In progress (the ``start`` guard of
the workflow, answered here first as ``MSG_BLOCKED`` so nothing is written); a second fact for the
same attempt by another account is corroboration. Readiness is ``readiness.effective_states``.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import timedelta

from sqlalchemy import Connection, text
from tl_core import confidentiality
from tl_core.auth.errors import ForbiddenError
from tl_core.confidentiality import use_viewer
from tl_core.files.photo_window import BASE_HOURS, late_window_hours
from tl_core.files.queries import get_file
from tl_core.files.uploads import holds_unclaimed
from tl_core.ledger import NewEvent, iso_utc
from tl_core.routes import RouteDef, StepDef
from tl_core.services.commands import CommandResult
from tl_core.services.errors import RecordNotFoundError, UnknownFileError
from tl_core.services.proposals import accepting_proposal
from tl_core.subject_chain import is_long_traveler, named_subject
from tl_core.uow import UnitOfWork
from tl_core.util import utcnow
from tl_schema.packages import StepEvidence

from tl_mod_route import step_guards
from tl_mod_route.commands import HoldStep, LiftHold, RecordStep
from tl_mod_route.errors import (
    MSG_ALREADY_RECORDED,
    MSG_ASSIGNMENT_MISMATCH,
    MSG_ATTEMPT_MOVED,
    MSG_BLOCKED,
    MSG_EVIDENCE,
    MSG_FUTURE,
    MSG_HELD,
    MSG_HOLDER,
    MSG_INSPECTION_STEP,
    MSG_LINKED,
    MSG_NO_QUANTITY,
    MSG_NO_STEP,
    MSG_NOT_HELD,
    MSG_NOT_HOLDABLE,
    MSG_NOT_READY,
    MSG_QUANTITY_NEEDED,
    MSG_ROUTE_MOVED,
    MSG_TOO_LATE,
    MSG_TRAVELER_STATE,
    RouteRuleError,
    RouteStateError,
)
from tl_mod_route.handlers.common import (
    Fact,
    append,
    correlated,
    doer_set,
    facts_of,
    last_holder,
    load_record,
    load_traveler,
    move,
    require_project,
    silent,
)
from tl_mod_route.names import (
    CLOCK_SKEW_MINUTES,
    DONE,
    HELD,
    IN_PROGRESS,
    ISSUE,
    NOT_READY,
    OPEN,
    READY,
    STEP_HELD,
    STEP_HOLD_LIFTED,
    STEP_RECORDED,
    STOCK_LOT,
    SUBMISSION,
    SUBMISSION_TABLE,
    SYSTEM,
    T_START,
    TAG,
    TEMPLATE_TABLE,
    TRAVELER,
    TRAVELER_TABLE,
    VOID,
)
from tl_mod_route.readiness import (
    WHY_BLOCKED,
    WHY_LINKED,
    StepView,
    TravelerRow,
    load_row,
    views_of,
)
from tl_mod_route.route_source import route_of, specs_for, step_def
from tl_mod_route.step_guards import StepAsk

_SUBMISSION_SQL = text(
    f"SELECT s.subject_id AS subject, s.template_version AS version, t.form_code AS form "
    f"FROM {SUBMISSION_TABLE} s "
    f"JOIN {TEMPLATE_TABLE} t ON t.id = s.template_id WHERE s.id = :id"
)
#: The voided travelers of a subject.
_VOIDED = (
    f"FROM {TRAVELER_TABLE} t JOIN cur_core_record r ON r.id = t.id "
    "WHERE t.subject_id = :subject AND (r.voided = :voided OR r.status = :void)"
)


def live_traveler(uow: UnitOfWork, scope: str, traveler_id: str) -> tuple[TravelerRow, RouteDef]:
    """The traveler (one text for hidden, absent, voided and another project's) that still takes
    steps, with the route it was made with."""
    traveler = load_traveler(uow, scope, traveler_id)
    return traveler, require_live(traveler)


def require_live(traveler: TravelerRow) -> RouteDef:
    """The route of a traveler that still takes steps."""
    if traveler.status not in (OPEN, IN_PROGRESS):
        raise RouteStateError(MSG_TRAVELER_STATE)
    return route_of(traveler)


def view_of(views: list[StepView], key: str) -> StepView:
    found = next((v for v in views if v.key == key), None)
    if found is None:
        raise RouteRuleError(MSG_NO_STEP)
    return found


def views_for(uow: UnitOfWork, traveler: TravelerRow, route: RouteDef) -> list[StepView]:
    return views_now(uow.conn(), traveler, route)


def views_now(conn: Connection, traveler: TravelerRow, route: RouteDef) -> list[StepView]:
    included = {str(s["key"]) for s in traveler.steps if s.get("included")}
    return views_of(conn, traveler, specs_for(route, included))


def check_recordable(view: StepView, step: StepDef) -> None:
    """The step takes a fact now. Raises; writes nothing."""
    if step.inspection is not None:
        raise RouteRuleError(MSG_INSPECTION_STEP)
    if view.state == HELD:
        raise RouteStateError(MSG_HELD)
    if view.state == NOT_READY and view.why == WHY_BLOCKED:
        raise RouteStateError(MSG_BLOCKED)
    if view.state == NOT_READY and view.why == WHY_LINKED:
        raise RouteStateError(MSG_LINKED)
    if view.state not in (READY, DONE):
        raise RouteStateError(MSG_NOT_READY)


def check_not_recorded(view: StepView, facts: Sequence[Fact], actor: str) -> None:
    """A second fact of an attempt is another person's."""
    if view.state == DONE and actor in doer_set(facts, view.key, view.attempt):
        raise RouteStateError(MSG_ALREADY_RECORDED)


def _window_hours(uow: UnitOfWork, cmd: RecordStep, traveler_id: str) -> int:
    """How old ``done_at`` may be: the longer window (ADR-0070 decision 8) only when a cited file
    is one of this traveler whose bytes the actor still holds as an unclaimed photo. The command
    cannot claim it otherwise. An id the actor cannot read is skipped here (and refused by the
    evidence check), so it answers as no photo does."""
    if cmd.done_at is None or cmd.evidence is None:
        return BASE_HOURS  # now, or no photo cited: no file is read
    project = cmd.scope.removeprefix("project:")
    for file_id in cmd.evidence.file_ids:
        try:
            found = get_file(uow, cmd.scope, file_id)
        except UnknownFileError:
            continue
        if found.record_id == traveler_id and holds_unclaimed(
            uow.conn(), actor=cmd.actor, project=project, sha256=found.sha256, now=utcnow()
        ):
            return late_window_hours(uow.conn(), "RecordStep")
    return BASE_HOURS


def _field_time(cmd: RecordStep, hours: int) -> str:
    """``done_at`` as the event carries it: now when not given; not before the late window of
    ``hours`` and not more than a few minutes ahead of the server clock (the device clock is a
    claim)."""
    now = utcnow()
    moment = now if cmd.done_at is None else cmd.done_at
    if moment < now - timedelta(hours=hours):
        raise RouteRuleError(MSG_TOO_LATE)
    if moment > now + timedelta(minutes=CLOCK_SKEW_MINUTES):
        raise RouteRuleError(MSG_FUTURE)
    return iso_utc(moment)


def evidence_audience(conn: Connection, traveler_id: str) -> confidentiality.Viewer | None:
    """The lowest viewer who can read the traveler: the one every reader of its history is at least
    as strong as. ``LOWEST`` for an open traveler, ``RESTRICTED_ONLY`` (level 1, never named) for a
    restricted one. ``None`` when only named accounts read it (privileged): their clearances differ
    and no one of them stands for all, so no evidence id is accepted for it (fail closed)."""
    for viewer in (confidentiality.LOWEST, confidentiality.RESTRICTED_ONLY):
        if not confidentiality.is_hidden(conn, traveler_id, viewer):
            return viewer
    return None


def _checked_evidence(
    uow: UnitOfWork, cmd: RecordStep, step: StepDef, traveler_id: str
) -> dict[str, object] | None:
    """What the fact is recorded with, after the checks: ids exist and are readable, the step's
    form (template and version) and photo count are met.

    The ids go into the ``Step.Recorded`` payload, which every reader of the traveler sees: so the
    submission, the files and the lots are checked as the lowest viewer who can read the traveler
    (``evidence_audience``), not as the recorder. What that viewer cannot read answers as an id that
    was never made."""
    given = cmd.evidence
    needed = step.evidence
    if needed is not None and (
        given is None or given.submission_id is None or len(given.file_ids) < needed.min_photos
    ):
        raise RouteRuleError(MSG_EVIDENCE)
    if given is None:
        return None
    named = given.submission_id is not None or bool(given.file_ids) or bool(given.lot_ids)
    audience = evidence_audience(uow.conn(), traveler_id) if named else confidentiality.LOWEST
    if audience is None:
        raise RouteRuleError(MSG_EVIDENCE)
    with use_viewer(audience):
        _check_ids(uow, cmd, needed)
    return {
        "submission_id": given.submission_id,
        "file_ids": list(given.file_ids),
        "lot_ids": list(given.lot_ids),
    }


def _names_subject(conn: Connection, traveler_id: str, submitted_on: str | None) -> bool:
    """The form may be about ``submitted_on``: on a long traveler and on an issue's, only the
    traveler's subject itself (ADR-0051 d7). On a subsystem's or a tag's, the traveler or the
    subject: the sheet of one never signs for another."""
    row = load_row(conn, traveler_id)
    if row is not None and row.subject_type in (SYSTEM, TAG):
        return submitted_on in (traveler_id, row.subject_id)
    issue = row is not None and row.subject_type == ISSUE
    if not issue and not is_long_traveler(conn, traveler_id):
        return True
    return submitted_on == named_subject(conn, traveler_id)


def _of_voided_work(conn: Connection, traveler_id: str, submission_id: str) -> bool:
    """A voided traveler of the same subsystem or tag was recorded with this form. A form about the
    subject fits every traveler of it, so without this the work that was voided would count again on
    the next traveler with no new form. The voided travelers are the current viewer's."""
    row = load_row(conn, traveler_id)
    if row is None or row.subject_type not in (SYSTEM, TAG):
        return False
    params = {"subject": row.subject_id, "voided": True, "void": VOID}
    clause, bound = confidentiality.not_hidden_for(conn, "t.id", _VOIDED, params)
    voided = conn.execute(text(f"SELECT t.id {_VOIDED} AND {clause}"), {**params, **bound})
    return any(
        fact.submission_id == submission_id
        for found in voided.scalars().all()
        for fact in facts_of(conn, str(found))
    )


def _check_ids(uow: UnitOfWork, cmd: RecordStep, needed: StepEvidence | None) -> None:
    """Each id of the evidence exists and is readable by the current viewer; the submission is of
    the step's form and version, on a long traveler or an issue's about the traveler's subject, and
    on a subsystem's or a tag's not one that voided work was recorded with. One text
    (``MSG_EVIDENCE``) for every failure."""
    given = cmd.evidence
    assert given is not None
    if given.submission_id is not None:
        try:
            load_record(uow, cmd.scope, given.submission_id, (SUBMISSION,))
        except RecordNotFoundError:
            raise RouteRuleError(MSG_EVIDENCE) from None
        row = uow.conn().execute(_SUBMISSION_SQL, {"id": given.submission_id}).mappings().first()
        if row is None or (
            needed is not None
            and (row["form"] != needed.form or int(row["version"]) != needed.version)
        ):
            raise RouteRuleError(MSG_EVIDENCE)
        if not _names_subject(uow.conn(), cmd.traveler_id, row["subject"]):
            raise RouteRuleError(MSG_EVIDENCE)
        if _of_voided_work(uow.conn(), cmd.traveler_id, given.submission_id):
            raise RouteRuleError(MSG_EVIDENCE)
    for file_id in given.file_ids:
        try:
            get_file(uow, cmd.scope, file_id)
        except UnknownFileError:
            raise RouteRuleError(MSG_EVIDENCE) from None
    for lot_id in given.lot_ids:
        try:
            load_record(uow, cmd.scope, lot_id, (STOCK_LOT,))
        except RecordNotFoundError:
            raise RouteRuleError(MSG_EVIDENCE) from None


def _check_cited(uow: UnitOfWork, cmd: RecordStep) -> None:
    """The step guards say whether a cited assignment gives the actor this step; they are asked
    without one too. One the actor cannot read, or that no module could have made, is refused as
    one that was never made. The guards are asked first: a broken one answers both alike."""
    cited: list[StepAsk] = []
    if cmd.assignment_id is not None:
        cited.append(StepAsk(cmd.scope, cmd.traveler_id, cmd.step_key, cmd.assignment_id))
    step_guards.ask(uow.conn(), cmd.actor, step_guards.RECORD, cited)
    if cmd.assignment_id is not None and (
        not step_guards.has_assignments()
        or confidentiality.is_hidden(uow.conn(), cmd.assignment_id)
    ):
        raise RouteRuleError(MSG_ASSIGNMENT_MISMATCH)


def handle_record_step(uow: UnitOfWork, cmd: RecordStep) -> CommandResult:
    """Record that a step was done. ``recorded_by`` is the actor."""
    require_project(cmd)
    cmd = correlated(cmd)
    traveler, route = live_traveler(uow, cmd.scope, cmd.traveler_id)
    view = view_of(views_for(uow, traveler, route), cmd.step_key)
    step = step_def(route, cmd.step_key)
    assert step is not None
    if cmd.attempt is not None and cmd.attempt != view.attempt:
        raise RouteStateError(MSG_ATTEMPT_MOVED)
    if cmd.route_hash is not None and cmd.route_hash != traveler.route_hash:
        raise RouteStateError(MSG_ROUTE_MOVED)
    check_recordable(view, step)
    if step.quantity is not None and cmd.quantity is None:
        raise RouteRuleError(MSG_QUANTITY_NEEDED)
    if step.quantity is None and cmd.quantity is not None:
        raise RouteRuleError(MSG_NO_QUANTITY)
    done_at = _field_time(cmd, _window_hours(uow, cmd, traveler.id))
    evidence = _checked_evidence(uow, cmd, step, traveler.id)
    _check_cited(uow, cmd)
    check_not_recorded(view, facts_of(uow.conn(), traveler.id), cmd.actor)
    recorded = append(
        uow,
        cmd,
        traveler.id,
        TRAVELER,
        [
            NewEvent(
                event_type=STEP_RECORDED,
                payload=silent(
                    {
                        "record_id": traveler.id,
                        "step_key": cmd.step_key,
                        "attempt": view.attempt,
                        "done_at": done_at,
                        "quantity": cmd.quantity,
                        "evidence": evidence,
                        "assignment_id": cmd.assignment_id,
                        "recorded_by": cmd.actor,
                        "proposal": accepting_proposal(),
                    }
                ),
            )
        ],
    )
    events = list(recorded.events)
    version = recorded.new_version
    if traveler.status == OPEN:
        moved = move(uow, cmd, traveler.id, T_START)
        events += moved.events
        version = moved.version
    return CommandResult(stream_id=traveler.id, key=None, version=version, events=events)


def handle_hold_step(uow: UnitOfWork, cmd: HoldStep) -> CommandResult:
    """Hold a step that is not confirmed: no one may record it until a controller lifts the hold."""
    require_project(cmd)
    cmd = correlated(cmd)
    traveler, route = live_traveler(uow, cmd.scope, cmd.traveler_id)
    view = view_of(views_for(uow, traveler, route), cmd.step_key)
    if view.state not in (NOT_READY, READY, DONE):
        raise RouteStateError(MSG_NOT_HOLDABLE)
    held = append(
        uow,
        cmd,
        traveler.id,
        TRAVELER,
        [
            NewEvent(
                event_type=STEP_HELD,
                payload=silent(
                    {
                        "record_id": traveler.id,
                        "step_key": cmd.step_key,
                        "attempt": view.attempt,
                        "reason": cmd.reason,
                        "held_by": cmd.actor,
                    }
                ),
            )
        ],
    )
    return CommandResult(
        stream_id=traveler.id, key=None, version=held.new_version, events=list(held.events)
    )


def handle_lift_hold(uow: UnitOfWork, cmd: LiftHold) -> CommandResult:
    """Lift the hold of a step. The person who held it may not (read from the ledger)."""
    require_project(cmd)
    cmd = correlated(cmd)
    traveler, route = live_traveler(uow, cmd.scope, cmd.traveler_id)
    view = view_of(views_for(uow, traveler, route), cmd.step_key)
    if view.state != HELD:
        raise RouteStateError(MSG_NOT_HELD)
    if last_holder(uow.conn(), traveler.id, cmd.step_key, view.attempt) == cmd.actor:
        raise ForbiddenError(MSG_HOLDER)
    lifted = append(
        uow,
        cmd,
        traveler.id,
        TRAVELER,
        [
            NewEvent(
                event_type=STEP_HOLD_LIFTED,
                payload=silent(
                    {
                        "record_id": traveler.id,
                        "step_key": cmd.step_key,
                        "attempt": view.attempt,
                        "reason": cmd.reason,
                        "lifted_by": cmd.actor,
                    }
                ),
            )
        ],
    )
    return CommandResult(
        stream_id=traveler.id, key=None, version=lifted.new_version, events=list(lifted.events)
    )
