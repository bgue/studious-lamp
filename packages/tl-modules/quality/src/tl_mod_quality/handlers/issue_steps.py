"""Act on the steps of an issue from the issue (P2-QUAL Q3b; ADR-0051 d3, d7, d10).

Five commands under ``quality.issue.edit``, each also asking the route word of the act it calls.
Who may act on a step is decided by the route module's own checks: the commands and the offers
(``step_offers``) call the same ones, so none is copied here.

The evidence of a record is chosen here, never typed: the newest sent form of the step about the
issue, and the image files attached to the issue, both since the last signature. A sign covers what
the signer was shown: the traveler version the lines were read at, and only evidence they can read.
No act guesses its step (D19): the offer carries it, or the caller names it.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any

from sqlalchemy import Connection, text
from tl_core import confidentiality
from tl_core.actions import ActionOffer
from tl_core.auth.access_words import table_word
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import holder_for_actor, holds_word, require_word
from tl_core.routes import RouteDef
from tl_core.services.commands import Command, CommandResult
from tl_core.services.errors import RecordNotFoundError
from tl_core.uow import UnitOfWork
from tl_mod_route.commands import (
    MAX_EVIDENCE_IDS,
    AddStep,
    ConfirmStep,
    RecordStep,
    RefuseStep,
    StepEvidence,
    WaiveStep,
)
from tl_mod_route.errors import MSG_LINKED, RouteError, RouteStateError
from tl_mod_route.handlers.acts import (
    check_add,
    check_cause_audience,
    check_waive,
    handle_add_step,
    handle_waive_step,
)
from tl_mod_route.handlers.common import Fact, attempt_facts, facts_of, load_traveler
from tl_mod_route.handlers.confirm import (
    check_completion,
    check_seen,
    check_step,
    handle_confirm_step,
    handle_refuse_step,
)
from tl_mod_route.handlers.step import (
    check_not_recorded,
    check_recordable,
    evidence_audience,
    handle_record_step,
    require_live,
    view_of,
    views_now,
)
from tl_mod_route.names import CONFIRMED, STEP_CONFIRM, STEP_RECORD, STEP_WAIVE, WAIVED
from tl_mod_route.readiness import StepView, TravelerRow, linked_of, load_row
from tl_mod_route.route_source import step_def

from tl_mod_quality._kit import (
    RecordIssueStep,
    RefuseIssueStep,
    ReopenIssueStep,
    SignIssueStep,
    WaiveIssueStep,
)
from tl_mod_quality.errors import PunchRuleError, PunchStateError, StaleVersionError
from tl_mod_quality.handlers.common import (
    MSG_NOT_OPEN,
    MSG_STALE,
    MSG_UNKNOWN,
    RecordRef,
    correlated,
    load_record,
    require_project,
    require_version,
    version_of,
)
from tl_mod_quality.handlers.issue_shown import (
    MAX_SHOWN,
    form_changed,
    listed,
    shown,
    wrap,
)
from tl_mod_quality.names import ISSUE, ISSUE_TABLE

MSG_AGENT = "a person acts on a step; an agent does not"
MSG_NO_STEP_NOW = "no step of this issue can take that now"
MSG_WHICH_STEP = "name the step; it can be one of these: {steps}"
MSG_NO_FORM = "this step needs a sent {form} form about this issue, made since the last signature"
MSG_NO_PHOTOS = "this step needs {count} photo(s) attached to the issue since the last signature"
MSG_UNREADABLE = "this step has evidence you may not read, so you cannot sign it"
MSG_DISAGREE = "the facts of this step disagree; read them on {key} and sign the step there"
MSG_FORM_CHANGED = (
    "the form changed since it was recorded; refuse the step and have it recorded again"
)
MSG_TOO_MUCH = "there is too much recorded to show here; read it on {key} and sign the step there"
MSG_READ_FIRST = "to sign, read what follows, then pass traveler_version {version}: "
MSG_OTHERS_WAIT = "other steps wait for a signature too"

#: (command, its label, the route word its handler asks).
ACTS = (
    ("RecordIssueStep", "Record step", STEP_RECORD),
    ("SignIssueStep", "Sign step", STEP_CONFIRM),
    ("RefuseIssueStep", "Refuse step", STEP_CONFIRM),
    ("ReopenIssueStep", "Reopen step", STEP_CONFIRM),
    ("WaiveIssueStep", "Waive step", STEP_WAIVE),
)
_WORDS = {name: word for name, _, word in ACTS}
_REFUSALS = (RouteError, ForbiddenError, RecordNotFoundError)
_ISSUE_SQL = text(f"SELECT issue_status, traveler_id FROM {ISSUE_TABLE} WHERE id = :id")
_SINCE_SQL = text(
    "SELECT COALESCE("
    "(SELECT MAX(seq) FROM events WHERE stream_id = :id AND event_type IN "
    "('Step.Confirmed', 'Step.ConfirmRefused', 'Step.Added')), "
    "(SELECT MIN(seq) FROM events WHERE stream_id = :id))"
)
_SEQ_SQL = text("SELECT seq FROM events WHERE event_id = :event")
_SENT_SQL = text(
    "SELECT r.id AS id FROM cur_forms_submission s "
    "JOIN cur_forms_template t ON t.id = s.template_id "
    "JOIN cur_core_record r ON r.id = s.id "
    "JOIN events e ON e.stream_id = s.id AND e.event_type = 'Submission.Submitted' "
    "WHERE s.subject_id = :issue AND r.scope = :scope AND r.voided = :no "
    "AND r.status IN ('Submitted', 'Accepted') AND t.form_code = :form "
    "AND s.template_version = :version AND e.seq > :since ORDER BY e.seq DESC"
)
_PHOTOS_SQL = text(
    "SELECT f.file_id FROM cur_files f "
    "JOIN events e ON e.stream_id = f.file_id AND e.event_type = 'File.Uploaded' "
    "WHERE f.scope = :scope AND f.record_id = :issue AND f.status = 'available' "
    "AND f.superseded_by IS NULL AND f.content_type LIKE :image AND e.seq > :since "
    "ORDER BY e.seq DESC LIMIT :most"
)
_KEY_SQL = text("SELECT key, version FROM cur_core_record WHERE id = :id")


@dataclass(frozen=True)
class _Steps:
    """A traveler that takes steps, as ``actor`` sees it, with the facts up to ``version``."""

    conn: Connection
    actor: str
    traveler: TravelerRow
    route: RouteDef
    views: list[StepView]
    facts: list[Fact]
    key: str  # the traveler's record key
    version: int


def _steps(conn: Connection, actor: str, traveler: TravelerRow) -> _Steps:
    # the version first: a fact written after this read has a later version and is left out
    head = conn.execute(_KEY_SQL, {"id": traveler.id}).one()
    version = int(head.version)
    route = require_live(traveler)
    return _Steps(
        conn=conn,
        actor=actor,
        traveler=traveler,
        route=route,
        views=views_now(conn, traveler, route),
        facts=[f for f in facts_of(conn, traveler.id) if f.version <= version],
        key=str(head.key),
        version=version,
    )


def _passed(ctx: _Steps, key: str, state: str) -> None:
    """``MSG_LINKED`` when passing the step would complete a traveler that is held."""
    after = [replace(v, state=state) if v.key == key else v for v in ctx.views]
    check_completion(ctx.conn, ctx.traveler, after)


def _check(ctx: _Steps, command: str, key: str, issue_id: str) -> None:
    """The route checks of one act on one step. Raises; writes nothing."""
    conn, actor, traveler, route = ctx.conn, ctx.actor, ctx.traveler, ctx.route
    if command == "ReopenIssueStep":
        check_add(conn, actor=actor, traveler=traveler, route=route, step_key=key)
        check_cause_audience(conn, issue_id, traveler.id)
        return
    view = view_of(ctx.views, key)
    if command == "RecordIssueStep":
        step = step_def(route, key)
        assert step is not None
        check_recordable(view, step)
        check_not_recorded(view, ctx.facts, actor)
    elif command == "WaiveIssueStep":
        check_waive(
            conn,
            actor=actor,
            traveler=traveler,
            route=route,
            views=ctx.views,
            step_key=key,
            attempt=view.attempt,
        )
        _passed(ctx, key, WAIVED)
    else:
        sign = command == "SignIssueStep"
        check_step(
            conn,
            actor=actor,
            traveler=traveler,
            route=route,
            views=ctx.views,
            facts=ctx.facts,
            step_key=key,
            attempt=view.attempt,
            seen=[f.event_id for f in attempt_facts(ctx.facts, key, view.attempt)]
            if sign
            else None,
        )
        if sign:
            _passed(ctx, key, CONFIRMED)


def _takes(ctx: _Steps, command: str, issue_id: str) -> list[str]:
    """The steps ``command`` can take now for this actor, in the route's order."""
    found: list[str] = []
    for step in ctx.route.steps:
        try:
            _check(ctx, command, step.key, issue_id)
            # the route takes a further fact on a held step; it is not offered or chosen
            if command == "RecordIssueStep" and step.key in linked_of(ctx.conn, ctx.traveler):
                raise RouteStateError(MSG_LINKED)
        except _REFUSALS:
            continue
        found.append(step.key)
    return found


def _facts(ctx: _Steps, key: str) -> list[Fact]:
    """The facts of the open attempt."""
    return attempt_facts(ctx.facts, key, view_of(ctx.views, key).attempt)


def _agree(ctx: _Steps, key: str) -> bool:
    """Whether the facts of the open attempt agree, by the rule of a confirmation."""
    attempt = view_of(ctx.views, key).attempt
    facts = _facts(ctx, key)
    try:
        check_seen(ctx.facts, key, attempt, [facts[0].event_id])
    except RouteStateError:
        return False
    return True


# --- the offers ----------------------------------------------------------------------------------


def step_offers(conn: Connection, issue_id: str, *, actor: str) -> list[ActionOffer]:
    """The step commands an open issue offers ``actor``: those that have a step to take now."""
    row = conn.execute(_ISSUE_SQL, {"id": issue_id}).first()
    if row is None or confidentiality.is_hidden(conn, str(row.traveler_id)):
        return []
    traveler = load_row(conn, str(row.traveler_id))
    if traveler is None or traveler.voided:
        return []
    try:
        ctx = _steps(conn, actor, traveler)
    except RouteError:  # over, or a route that no longer loads
        return []
    holder = holder_for_actor(conn, actor)
    version = {"traveler_version": str(ctx.version)}
    offers: list[ActionOffer] = []
    for command, label, word in ACTS:
        if not holds_word(
            conn, holder, scope=traveler.scope, module="route", word=table_word(word)
        ):
            continue
        keys = _takes(ctx, command, issue_id)
        if command == "SignIssueStep":
            offer = _sign_offer(ctx, label, keys)
            offers.extend([] if offer is None else [offer])
        elif keys:
            # a reopen acts on no attempt a page showed, so it takes no version
            read_at = None if command == "ReopenIssueStep" else version
            offers.append(_offer(command, label, _named_lines(ctx, command, keys), keys, read_at))
    return offers


def _offer(
    command: str,
    label: str,
    lines: list[str],
    keys: Sequence[str],
    more: dict[str, str] | None = None,
) -> ActionOffer:
    """An offer that carries its step when there is one; with more, the person names it."""
    carries = dict(more or {})
    if len(keys) == 1:
        carries["step"] = keys[0]
    return ActionOffer(command=command, label=label, shows=lines, carries=carries)


def _named_lines(ctx: _Steps, command: str, keys: Sequence[str]) -> list[str]:
    """Each step the act can take as ``name (key)``; a reopen also says whether it adds it. When
    that is more than an offer can show, the keys alone."""
    included = {str(s["key"]): bool(s["included"]) for s in ctx.traveler.steps}
    said = [listed(ctx.route, key) for key in keys]
    if command == "ReopenIssueStep":
        verbs = ["reopen" if included[key] else "add" for key in keys]
        said = [f"{verb} {step}" for verb, step in zip(verbs, said, strict=True)]
    lines = [part for line in said for part in wrap(line)]
    return lines if len(lines) <= MAX_SHOWN else wrap("; ".join(keys))


def _signable(ctx: _Steps, keys: Sequence[str]) -> dict[str, list[str]]:
    """Of ``keys``, those a signer can be shown in full and sign, each with its lines."""
    found: dict[str, list[str]] = {}
    for key in keys:
        if not _agree(ctx, key) or form_changed(ctx.conn, _facts(ctx, key)):
            continue
        lines, readable = shown(ctx.conn, ctx.route, ctx.views, ctx.facts, key)
        if readable:
            found[key] = lines
    return found


def _sign_offer(ctx: _Steps, label: str, keys: Sequence[str]) -> ActionOffer | None:
    """Offered for the steps whose facts agree, whose forms are as recorded and whose evidence the
    viewer reads, with all of it shown. When they do not fit an offer together, for the first that
    fits alone, saying that others wait; none when no step fits."""
    found = _signable(ctx, keys)
    lines = [line for said in found.values() for line in said]
    signed = list(found)
    if len(lines) > MAX_SHOWN:
        first = next((key for key, said in found.items() if len(said) < MAX_SHOWN), None)
        if first is None:
            return None
        lines, signed = [*found[first], MSG_OTHERS_WAIT], [first]
    if not signed:
        return None
    version = {"traveler_version": str(ctx.version)}
    return _offer("SignIssueStep", label, lines, signed, version)


# --- the commands --------------------------------------------------------------------------------


def _open[C: Command](
    uow: UnitOfWork, cmd: C, issue_id: str, expected: int | None
) -> tuple[C, RecordRef, _Steps]:
    """The open issue and its traveler, for a person who holds the route word of the act. A hidden
    or foreign issue answers as a missing one before anything else is asked of it."""
    require_project(cmd)
    cmd = correlated(cmd)
    if cmd.actor.startswith("agent:"):
        raise ForbiddenError(MSG_AGENT)
    issue = load_record(uow, cmd.scope, issue_id, (ISSUE,))
    conn = uow.conn()
    row = conn.execute(_ISSUE_SQL, {"id": issue.id}).first()
    if row is None:
        raise RecordNotFoundError(MSG_UNKNOWN)
    if row.issue_status != "Open":
        raise PunchStateError(MSG_NOT_OPEN)
    require_version(uow, issue.id, expected)
    name = type(cmd).__name__
    require_word(
        conn,
        holder_for_actor(conn, cmd.actor),
        scope=cmd.scope,
        module="route",
        word=table_word(_WORDS[name]),
        what=name,
    )
    traveler = load_traveler(uow, cmd.scope, str(row.traveler_id))
    return cmd, issue, _steps(conn, cmd.actor, traveler)


def _named(ctx: _Steps, command: str, issue_id: str, step: str | None) -> str:
    """The step the caller named. None is never guessed: the refusal lists those it can be."""
    if step:
        return step
    found = _takes(ctx, command, issue_id)
    if command == "SignIssueStep":
        found = list(_signable(ctx, found))
    if not found:
        raise PunchStateError(MSG_NO_STEP_NOW)
    steps = ", ".join(listed(ctx.route, key) for key in found)
    raise PunchRuleError(MSG_WHICH_STEP.format(steps=steps))


def _current(ctx: _Steps, read_at: int | None) -> None:
    """A page acts on the traveler it showed: ``read_at``, when given, is the current version."""
    if read_at not in (None, ctx.version):
        raise StaleVersionError(MSG_STALE)


def _route_cmd(cmd: Command, ctx: _Steps, key: str) -> dict[str, Any]:
    return {
        "actor": cmd.actor,
        "source": cmd.source,
        "scope": cmd.scope,
        "correlation_id": cmd.correlation_id,
        "causation_id": cmd.causation_id,
        "traveler_id": ctx.traveler.id,
        "step_key": key,
    }


def _answer(uow: UnitOfWork, issue: RecordRef, done: CommandResult) -> CommandResult:
    version = version_of(uow, issue.id)
    return CommandResult(stream_id=issue.id, key=issue.key, version=version, events=done.events)


def _since(ctx: _Steps, after: Sequence[str]) -> int:
    """The evidence of a record is younger than the last signature and than the last record of
    each step directly before it."""
    since = int(ctx.conn.execute(_SINCE_SQL, {"id": ctx.traveler.id}).scalar_one())
    if before := [f for f in ctx.facts if f.step_key in after]:
        last = max(before, key=lambda f: f.version).event_id
        since = max(since, int(ctx.conn.execute(_SEQ_SQL, {"event": last}).scalar_one()))
    return since


def _evidence(
    uow: UnitOfWork, ctx: _Steps, issue: RecordRef, key: str, scope: str
) -> StepEvidence | None:
    """The evidence the step asks for, from what both the actor and every reader of the traveler
    can read. What one of them cannot read is as if it were not there."""
    step = step_def(ctx.route, key)
    if step is None or step.evidence is None:
        return None
    needed = step.evidence
    conn = uow.conn()
    since = _since(ctx, step.after)
    audience = evidence_audience(conn, ctx.traveler.id)
    sent = conn.execute(
        _SENT_SQL,
        {
            "issue": issue.id,
            "scope": scope,
            "no": False,
            "form": needed.form,
            "version": needed.version,
            "since": since,
        },
    ).scalars()
    found = None
    for submission in map(str, sent.all()):
        if audience is not None and not (
            confidentiality.is_hidden(conn, submission)
            or confidentiality.is_hidden(conn, submission, audience)
        ):
            found = submission
            break
    if found is None:
        raise PunchRuleError(MSG_NO_FORM.format(form=needed.form))
    photos: list[str] = []
    if needed.min_photos:
        asked = {"scope": scope, "issue": issue.id, "image": "image/%", "since": since}
        rows = conn.execute(_PHOTOS_SQL, {**asked, "most": MAX_EVIDENCE_IDS}).scalars()
        photos = [str(i) for i in rows.all()]
        if len(photos) < needed.min_photos:
            raise PunchRuleError(MSG_NO_PHOTOS.format(count=needed.min_photos))
    return StepEvidence(submission_id=found, file_ids=photos)


def handle_record_issue_step(uow: UnitOfWork, cmd: RecordIssueStep) -> CommandResult:
    """Record a step of the issue with the evidence the server finds."""
    cmd, issue, ctx = _open(uow, cmd, cmd.issue, cmd.expected_version)
    key = _named(ctx, "RecordIssueStep", issue.id, cmd.step)
    _current(ctx, cmd.traveler_version)
    _check(ctx, "RecordIssueStep", key, issue.id)  # a state is refused as one, before evidence
    evidence = _evidence(uow, ctx, issue, key, cmd.scope)
    record = RecordStep(**_route_cmd(cmd, ctx, key), quantity=cmd.quantity, evidence=evidence)
    return _answer(uow, issue, handle_record_step(uow, record))


def handle_sign_issue_step(uow: UnitOfWork, cmd: SignIssueStep) -> CommandResult:
    """Confirm the step as the person was shown it: every fact at ``traveler_version``."""
    cmd, issue, ctx = _open(uow, cmd, cmd.issue, cmd.expected_version)
    key = _named(ctx, "SignIssueStep", issue.id, cmd.step)
    _check(ctx, "SignIssueStep", key, issue.id)
    _current(ctx, cmd.traveler_version)
    lines, readable = shown(ctx.conn, ctx.route, ctx.views, ctx.facts, key)
    if not readable:
        raise PunchStateError(MSG_UNREADABLE)
    if form_changed(ctx.conn, _facts(ctx, key)):
        raise PunchStateError(MSG_FORM_CHANGED)
    if not _agree(ctx, key):
        raise PunchStateError(MSG_DISAGREE.format(key=ctx.key))
    if len(lines) > MAX_SHOWN:
        raise PunchStateError(MSG_TOO_MUCH.format(key=ctx.key))
    if cmd.traveler_version is None:
        raise PunchRuleError(MSG_READ_FIRST.format(version=ctx.version) + "\n".join(lines))
    attempt = view_of(ctx.views, key).attempt
    seen = [f.event_id for f in _facts(ctx, key)]
    confirm = ConfirmStep(**_route_cmd(cmd, ctx, key), attempt=attempt, seen_fact_event_ids=seen)
    return _answer(uow, issue, handle_confirm_step(uow, confirm))


def handle_refuse_issue_step(uow: UnitOfWork, cmd: RefuseIssueStep) -> CommandResult:
    """Refuse to sign a recorded step."""
    cmd, issue, ctx = _open(uow, cmd, cmd.issue, cmd.expected_version)
    key = _named(ctx, "RefuseIssueStep", issue.id, cmd.step)
    _current(ctx, cmd.traveler_version)
    attempt = view_of(ctx.views, key).attempt
    refuse = RefuseStep(**_route_cmd(cmd, ctx, key), attempt=attempt, reason=cmd.reason)
    return _answer(uow, issue, handle_refuse_step(uow, refuse))


def handle_reopen_issue_step(uow: UnitOfWork, cmd: ReopenIssueStep) -> CommandResult:
    """Open another attempt of a step; the issue is its cause."""
    cmd, issue, ctx = _open(uow, cmd, cmd.issue, cmd.expected_version)
    key = _named(ctx, "ReopenIssueStep", issue.id, cmd.step)
    add = AddStep(**_route_cmd(cmd, ctx, key), cause_ref=issue.id)
    return _answer(uow, issue, handle_add_step(uow, add))


def handle_waive_issue_step(uow: UnitOfWork, cmd: WaiveIssueStep) -> CommandResult:
    """Waive a step of the issue."""
    cmd, issue, ctx = _open(uow, cmd, cmd.issue, cmd.expected_version)
    key = _named(ctx, "WaiveIssueStep", issue.id, cmd.step)
    _current(ctx, cmd.traveler_version)
    attempt = view_of(ctx.views, key).attempt
    waive = WaiveStep(**_route_cmd(cmd, ctx, key), attempt=attempt, reason=cmd.reason)
    return _answer(uow, issue, handle_waive_step(uow, waive))
