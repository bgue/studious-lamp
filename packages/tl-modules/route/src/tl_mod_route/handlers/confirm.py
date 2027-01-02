"""Confirm and refuse a recorded step (ADR-0040 decision 23); the checks the assign module reuses.

The doer set of an attempt is read from the ledger (every ``recorded_by`` of its ``Step.Recorded``
events and the proposer of each), never from the body or the projection cache. The author of a check
sheet a fact names is a doer too. A confirmer who is in it, or whom a step guard refuses (the
assignee of a line for the step), is refused. What the confirmer saw is the
list of fact event ids they give: a fact they did not see that disagrees with every fact they did
(quantity, lot) refuses the confirmation; one that agrees does not. Hidden, absent, voided and
another project's traveler answer with one text.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import Connection, bindparam, text
from tl_core.auth.access_words import load_access_words, table_word
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import holder_for_actor, holds_word
from tl_core.constraints.guard import open_blocking
from tl_core.ledger import Event, NewEvent
from tl_core.routes import RouteDef, StepDef
from tl_core.services.commands import Command, CommandResult
from tl_core.uow import UnitOfWork

from tl_mod_route import step_guards
from tl_mod_route.commands import ConfirmStep, RefuseStep
from tl_mod_route.credit_source import recompute_for_traveler
from tl_mod_route.errors import (
    MSG_BEFORE,
    MSG_BLOCKED,
    MSG_DOER,
    MSG_FACT_CHANGED,
    MSG_HELD,
    MSG_INSPECTION_STEP,
    MSG_LINKED,
    MSG_NOT_DONE,
    MSG_REDONE,
    MSG_SHEET_ENDED,
    MSG_SIGN,
    RouteRuleError,
    RouteStateError,
)
from tl_mod_route.handlers.attest import require_attest
from tl_mod_route.handlers.common import (
    Fact,
    append,
    attempt_facts,
    correlated,
    doer_set,
    facts_of,
    load_traveler,
    move,
    require_project,
    sheet_authors,
    silent,
    version_of,
)
from tl_mod_route.handlers.step import live_traveler, view_of, views_for
from tl_mod_route.names import (
    CONFIRMED,
    DONE,
    HELD,
    IN_PROGRESS,
    ISSUE,
    OPEN,
    SHEET_STANDS,
    START_PHASE,
    STEP_CONFIRM_REFUSED,
    STEP_CONFIRMED,
    SYSTEM,
    T_COMPLETE,
    T_START,
    TRAVELER,
    TRAVELER_TABLE,
    VOID,
    WAIVED,
)
from tl_mod_route.readiness import StepView, TravelerRow, linked_of, load_row
from tl_mod_route.route_source import route_of, step_def
from tl_mod_route.step_guards import StepAsk
from tl_mod_route.subjects import subjects

#: Each check sheet's state and the place of its last send, return or void in the ledger.
_SHEETS_SQL = text(
    "SELECT r.id, r.status, (SELECT MAX(e.seq) FROM events e WHERE e.stream_id = r.id "
    "AND e.event_type IN "
    "('Submission.Submitted', 'Submission.Returned', 'Submission.Voided')) AS changed "
    "FROM cur_core_record r WHERE r.id IN :sheets"
).bindparams(bindparam("sheets", expanding=True))
#: The place of each fact in the ledger.
_CITED_SQL = text("SELECT event_id, seq FROM events WHERE event_id IN :facts").bindparams(
    bindparam("facts", expanding=True)
)
#: The traveler that has an inspection as a gate: it stores the first id of the chain.
_GATE_SQL = text(
    f"SELECT id FROM {TRAVELER_TABLE} "
    "WHERE scope = :scope AND CAST(gate_inspections_json AS TEXT) LIKE :gate"
)


def _normal(quantity: str | None) -> str | None:
    if quantity is None:
        return None
    try:
        return format(Decimal(quantity).normalize(), "f")
    except InvalidOperation:
        return quantity


def check_seen(facts: Sequence[Fact], step_key: str, attempt: int, seen: Sequence[str]) -> None:
    """``MSG_FACT_CHANGED`` unless ``seen`` are fact events of this attempt and every fact that is
    not among them agrees (quantity and lot) with at least one that is."""
    mine = attempt_facts(facts, step_key, attempt)
    by_id = {f.event_id: f for f in mine}
    saw = [by_id[i] for i in seen if i in by_id]
    if not seen or len(saw) != len(set(seen)):
        raise RouteStateError(MSG_FACT_CHANGED)
    known = {(_normal(f.quantity), f.lot_ids) for f in saw}
    for fact in mine:
        if fact.event_id not in seen and (_normal(fact.quantity), fact.lot_ids) not in known:
            raise RouteStateError(MSG_FACT_CHANGED)


def require_sign(conn: Connection, actor: str, traveler: TravelerRow, step: StepDef) -> None:
    """``ForbiddenError(MSG_SIGN)`` unless a step that names ``sign`` is acted on by someone who
    holds that word's table word in its module (ADR-0051 d3). The command's own word is separate.

    Nobody signs with a word that is not a controller word of the module of the traveler's subject
    type: a package read from a file never went through publish rule R008."""
    if step.sign is None:
        return
    module = traveler.subject_type.split(".")[0]
    if (
        step.sign.split(".")[0] != module
        or load_access_words().get(step.sign) != "controller"
        or not holds_word(
            conn,
            holder_for_actor(conn, actor),
            scope=traveler.scope,
            module=module,
            word=table_word(step.sign),
        )
    ):
        raise ForbiddenError(MSG_SIGN)


def steps_before(route: RouteDef, key: str) -> set[str]:
    """The keys of every step before ``key``, followed to the end (through steps a traveler left
    out): a step follows those it names in ``after`` and the gates earlier in the route, and a gate,
    which cannot name ``after``, follows every earlier step (as publish rule R008 reads it). So does
    a signed step of a turnover traveler: its signatures stand and are withdrawn in route order."""
    turnover = route.applies_to.record_type == SYSTEM
    follows: dict[str, set[str]] = {}
    earlier: list[str] = []
    gates: list[str] = []
    for step in route.steps:
        every = step.gate or (turnover and step.sign is not None)
        follows[step.key] = {*step.after, *gates, *(earlier if every else ())}
        earlier.append(step.key)
        if step.gate:
            gates.append(step.key)
    wanted = [*follows.get(key, ())]
    found: set[str] = set()
    while wanted:
        if (each := wanted.pop()) not in found:
            found.add(each)
            wanted += follows.get(each, ())
    return found


def is_ordered(traveler: TravelerRow) -> bool:
    """Whether the traveler's subject type asks for its steps in order."""
    return subjects()[traveler.subject_type].ordered


def require_signed_before(
    route: RouteDef, views: Sequence[StepView], step: StepDef, *, ordered: bool
) -> None:
    """``MSG_BEFORE`` when a step would be confirmed or waived while an included step before it is
    neither Confirmed nor Waived: for every step of an ``ordered`` traveler, and elsewhere for a
    step that names ``sign``, as a signature comes after what it signs (D20)."""
    if step.sign is None and not ordered:
        return
    before = steps_before(route, step.key)
    open_ = {v.key for v in views if v.state not in (CONFIRMED, WAIVED)} & before
    if waiting := [f"{s.name} ({s.key})" for s in route.steps if s.key in open_]:
        raise RouteStateError(MSG_BEFORE.format(steps=", ".join(waiting)))


def require_not_redone(route: RouteDef, facts: Sequence[Fact], step: StepDef, attempt: int) -> None:
    """``MSG_REDONE`` when a step before this one was recorded after the newest fact of this open
    attempt: what was checked is not what is there now. The order is the traveler's own version,
    never a clock. A step left out takes no fact."""
    mine = max((f.version for f in attempt_facts(facts, step.key, attempt)), default=0)
    before = steps_before(route, step.key)
    later = {f.step_key for f in facts if f.step_key in before and f.version > mine}
    if redone := next((s for s in route.steps if s.key in later), None):
        raise RouteStateError(MSG_REDONE.format(step=f"{redone.name} ({redone.key})"))


def check_step(
    conn: Connection,
    *,
    actor: str,
    traveler: TravelerRow,
    route: RouteDef,
    views: Sequence[StepView],
    facts: Sequence[Fact],
    step_key: str,
    attempt: int,
    seen: Sequence[str] | None,
    assignment_id: str | None = None,
) -> StepView:
    """Everything that must hold before ``actor`` confirms (``seen`` given) or refuses (``None``)
    the open attempt of a step. ``assignment_id`` is the assignment being confirmed with it.
    Raises; writes nothing."""
    view = view_of(list(views), step_key)
    step = step_def(route, step_key)
    if step is not None and step.inspection is not None:
        raise RouteStateError(MSG_INSPECTION_STEP)
    if view.state == HELD:
        raise RouteStateError(MSG_HELD)
    if view.state != DONE or view.attempt != attempt:
        raise RouteStateError(MSG_NOT_DONE)
    if step is not None:
        require_sign(conn, actor, traveler, step)
    if seen is not None and step_key in linked_of(conn, traveler):
        raise RouteStateError(MSG_LINKED)
    if actor in doer_set(facts, step_key, attempt):
        raise ForbiddenError(MSG_DOER)
    sheets = attempt_facts(facts, step_key, attempt)
    if actor in sheet_authors(conn, sheets, must_read=seen is not None):
        raise ForbiddenError(MSG_DOER)
    # after the reader check above, so it tells nothing new. An issue's traveler is asked by
    # ``handle_confirm_step``: quality's sign asks these checks first and says a changed form itself
    if seen is not None and traveler.subject_type != ISSUE:
        require_sheet_stands(conn, sheets)
    # a refusal to confirm asks as a waiver does: an open assignment does not keep a wrong step
    phase = step_guards.WAIVE if seen is None else step_guards.CONFIRM
    item = StepAsk(traveler.scope, traveler.id, step_key, assignment_id)
    step_guards.ask(conn, actor, phase, [item])
    if seen is not None:
        if step is not None:  # a refusal stays free
            ordered = is_ordered(traveler)
            require_signed_before(route, views, step, ordered=ordered)
            if ordered:
                require_not_redone(route, facts, step, attempt)
        check_seen(facts, step_key, attempt, seen)
    return view


def require_sheet_stands(conn: Connection, facts: Sequence[Fact]) -> None:
    """``MSG_SHEET_ENDED`` unless every check sheet the attempt cites is Submitted or Accepted and
    was not sent, returned or voided after the newest fact that cites it: one sent again may be
    about another record and have other answers than the one that was recorded. ``facts`` are
    oldest first; the caller has asked the class filter of every sheet."""
    cited = {f.submission_id: f.event_id for f in facts if f.submission_id is not None}
    if not cited:
        return
    sheets = {str(r.id): r for r in conn.execute(_SHEETS_SQL, {"sheets": list(cited)})}
    rows = conn.execute(_CITED_SQL, {"facts": list(cited.values())})
    places = {str(r.event_id): int(r.seq) for r in rows}
    for sheet, fact in cited.items():
        row = sheets.get(sheet)
        if row is None or row.status not in SHEET_STANDS or (row.changed or 0) > places[fact]:
            raise RouteStateError(MSG_SHEET_ENDED)


def confirmed_event(
    traveler_id: str,
    step_key: str,
    attempt: int,
    seen: Sequence[str],
    actor: str,
    assignment_id: str | None,
    attest: dict[str, Any] | None = None,
) -> NewEvent:
    return NewEvent(
        event_type=STEP_CONFIRMED,
        payload=silent(
            {
                "record_id": traveler_id,
                "step_key": step_key,
                "attempt": attempt,
                "seen_fact_event_ids": list(seen),
                "confirmed_by": actor,
                "assignment_id": assignment_id,
                **({} if attest is None else {"attest": attest}),
            }
        ),
    )


def check_completion(conn: Connection, traveler: TravelerRow, views: Sequence[StepView]) -> bool:
    """Whether these states finish the traveler; ``MSG_LINKED`` when a linked record holds one of
    them, even one signed or waived before the record was raised."""
    if not views or any(v.state not in (CONFIRMED, WAIVED) for v in views):
        return False
    if {v.key for v in views} & set(linked_of(conn, traveler)):
        raise RouteStateError(MSG_LINKED)
    return True


def complete_if_finished(uow: UnitOfWork, cmd: Command, traveler_id: str) -> list[Event]:
    """Move the traveler In progress to Complete when every included step is now confirmed or
    waived. While a linked record holds one of them, even one signed or waived before the record
    was raised, the act that would complete the traveler is refused (``MSG_LINKED``)."""
    traveler = load_traveler(uow, cmd.scope, traveler_id)
    if traveler.status != IN_PROGRESS:
        return []
    views = views_for(uow, traveler, route_of(traveler))
    if not check_completion(uow.conn(), traveler, views):
        return []
    return list(move(uow, cmd, traveler_id, T_COMPLETE).events)


def complete_after_gate(
    uow: UnitOfWork, cmd: Command, traveler_id: str, first_inspection_id: str
) -> list[Event]:
    """Complete a traveler whose last open step was a gate, as the verify of its inspection
    passes it: no act on a step follows. It raises, and so refuses the whole verify, while a
    linked record holds a step (``MSG_LINKED``) or a blocking constraint holds the start of a
    traveler with no act yet (``MSG_BLOCKED``): no later command would complete it. A held gate is
    not passed (``MSG_HELD``). One whose route no longer loads is left as it is: the verify is
    refused for it only while the gate is held."""
    traveler = load_traveler(uow, cmd.scope, traveler_id)
    if traveler.status not in (OPEN, IN_PROGRESS):
        return []
    for key, stored in traveler.gate_inspections.items():
        row = traveler.rows.get(key)
        if stored == first_inspection_id and row is not None and row.state == HELD:
            raise RouteStateError(MSG_HELD)
    try:
        route = route_of(traveler)
    except RouteRuleError:
        return []
    return complete_without_an_act(uow, cmd, traveler, route)


def complete_without_an_act(
    uow: UnitOfWork, cmd: Command, traveler: TravelerRow, route: RouteDef
) -> list[Event]:
    """Start and complete an Open or In progress traveler whose included steps are all confirmed
    or waived, when no act on a step is what finishes it. ``MSG_LINKED`` or, for one with no act
    yet under a blocking start constraint, ``MSG_BLOCKED`` refuses the caller's command."""
    views = views_for(uow, traveler, route)
    if not views or any(v.state not in (CONFIRMED, WAIVED) for v in views):
        return []
    if {v.key for v in views} & set(linked_of(uow.conn(), traveler)):
        raise RouteStateError(MSG_LINKED)
    events: list[Event] = []
    if traveler.status == OPEN:
        if open_blocking(uow.conn(), traveler.id, START_PHASE):
            raise RouteStateError(MSG_BLOCKED)
        events += move(uow, cmd, traveler.id, T_START).events
    return events + complete_if_finished(uow, cmd, traveler.id)


def gate_checklist(uow: UnitOfWork, scope: str, first_inspection_id: str) -> str | None:
    """The checklist code that the route step names, for the traveler that has the inspection as a
    gate; ``None`` when no traveler that is not voided has it. ``first_inspection_id`` is the first
    of the reinspection chain, which the traveler stores. ``RouteRuleError`` when the route cannot
    be read: the rule is never skipped."""
    gate = {"scope": scope, "gate": f'%"{first_inspection_id}"%'}
    for traveler_id in uow.conn().execute(_GATE_SQL, gate).scalars().all():
        traveler = load_row(uow.conn(), str(traveler_id))
        if traveler is None or traveler.voided or traveler.status == VOID:
            continue
        route = route_of(traveler)
        for key, stored in traveler.gate_inspections.items():
            step = step_def(route, key)
            if stored == first_inspection_id and step is not None and step.inspection is not None:
                return step.inspection.checklist
    return None


def pass_gate(uow: UnitOfWork, cmd: Command, first_inspection_id: str) -> list[Event]:
    """What the verify of an accepted result does to the traveler that has the inspection, or the
    one it reinspects, as a gate: complete it when nothing is left, and record the credit."""
    gate = {"scope": cmd.scope, "gate": f'%"{first_inspection_id}"%'}
    found = uow.conn().execute(_GATE_SQL, gate)
    events: list[Event] = []
    for traveler_id in found.scalars().all():
        events += complete_after_gate(uow, cmd, str(traveler_id), first_inspection_id)
        events += recompute_for_traveler(uow, cmd, str(traveler_id))  # a gate earns on verify
    return events


def handle_confirm_step(uow: UnitOfWork, cmd: ConfirmStep) -> CommandResult:
    """Confirm the open attempt of a done step as a controller who did not do it."""
    require_project(cmd)
    cmd = correlated(cmd)
    traveler, route = live_traveler(uow, cmd.scope, cmd.traveler_id)
    check_step(
        uow.conn(),
        actor=cmd.actor,
        traveler=traveler,
        route=route,
        views=views_for(uow, traveler, route),
        facts=facts_of(uow.conn(), traveler.id),
        step_key=cmd.step_key,
        attempt=cmd.attempt,
        seen=cmd.seen_fact_event_ids,
    )
    if traveler.subject_type == ISSUE:  # no assignment of one, so this is its only confirm
        facts = facts_of(uow.conn(), traveler.id)
        require_sheet_stands(uow.conn(), attempt_facts(facts, cmd.step_key, cmd.attempt))
    step = step_def(route, cmd.step_key)
    assert step is not None  # an included step of the pinned route
    attest = require_attest(uow.conn(), traveler, step, cmd.attest_hash)
    written = append(
        uow,
        cmd,
        traveler.id,
        TRAVELER,
        [
            confirmed_event(
                traveler.id,
                cmd.step_key,
                cmd.attempt,
                cmd.seen_fact_event_ids,
                cmd.actor,
                None,
                attest,
            )
        ],
    )
    events = [*written.events, *complete_if_finished(uow, cmd, traveler.id)]
    events += recompute_for_traveler(uow, cmd, traveler.id)  # credit follows confirmation
    return CommandResult(
        stream_id=traveler.id, key=None, version=version_of(uow, traveler.id), events=events
    )


def handle_refuse_step(uow: UnitOfWork, cmd: RefuseStep) -> CommandResult:
    """Refuse to confirm: the attempt fails and the next one opens."""
    require_project(cmd)
    cmd = correlated(cmd)
    traveler, route = live_traveler(uow, cmd.scope, cmd.traveler_id)
    check_step(
        uow.conn(),
        actor=cmd.actor,
        traveler=traveler,
        route=route,
        views=views_for(uow, traveler, route),
        facts=facts_of(uow.conn(), traveler.id),
        step_key=cmd.step_key,
        attempt=cmd.attempt,
        seen=None,
    )
    written = append(
        uow,
        cmd,
        traveler.id,
        TRAVELER,
        [
            NewEvent(
                event_type=STEP_CONFIRM_REFUSED,
                payload=silent(
                    {
                        "record_id": traveler.id,
                        "step_key": cmd.step_key,
                        "attempt": cmd.attempt,
                        "reason": cmd.reason,
                        "refused_by": cmd.actor,
                    }
                ),
            )
        ],
    )
    return CommandResult(
        stream_id=traveler.id, key=None, version=written.new_version, events=list(written.events)
    )
