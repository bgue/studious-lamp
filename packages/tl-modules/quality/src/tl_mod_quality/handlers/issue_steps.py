"""Act on the steps of an issue from the issue (P2-QUAL Q3b; ADR-0051 d3, d7, d10).

Five commands under ``quality.issue.edit``, each also asking the route word of the act it calls.
Who may act on a step is decided by the route module's own checks: the commands and the offers
(``step_offers``) call the same ones, so none is copied here.

The evidence of a record is chosen here, never typed: the newest sent form of the step about the
issue, and the image files attached to the issue, both since the last signature. A sign covers what
the signer was shown: the traveler version the lines were read at, and only evidence they can read.
"""

from __future__ import annotations

import json
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any

from sqlalchemy import Connection, bindparam, text
from tl_core import confidentiality
from tl_core.actions import ActionOffer
from tl_core.auth.access_words import table_word
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import holder_for_actor, holds_word, require_word
from tl_core.auth.queries import find_account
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
from tl_mod_quality.names import ISSUE, ISSUE_TABLE

MSG_AGENT = "a person acts on a step; an agent does not"
MSG_NO_STEP_NOW = "no step of this issue can take that now"
MSG_WHICH_STEP = "more than one step can take that now; name the step"
MSG_NO_FORM = "this step needs a sent {form} form about this issue, made since the last signature"
MSG_NO_PHOTOS = "this step needs {count} photo(s) attached to the issue since the last signature"
MSG_UNREADABLE = "this step has evidence you may not read, so you cannot sign it"
MSG_DISAGREE = "the facts of this step disagree; read them on {key} and sign the step there"
MSG_TOO_MUCH = "there is too much recorded to show here; read it on {key} and sign the step there"
MSG_READ_FIRST = "to sign, read what follows, then pass traveler_version {version}: "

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
MAX_SHOWN, MAX_LINE = 20, 300  # ``ActionOffer.shows``
#: The answer kinds shown as they are; the others hold ids or files.
_PLAIN_KINDS = frozenset({"text", "choice", "number", "yes_no_na", "date", "datetime"})

_ISSUE_SQL = text(f"SELECT issue_status, traveler_id FROM {ISSUE_TABLE} WHERE id = :id")
_SINCE_SQL = text(
    "SELECT COALESCE("
    "(SELECT MAX(seq) FROM events WHERE stream_id = :id AND event_type IN "
    "('Step.Confirmed', 'Step.ConfirmRefused', 'Step.Added')), "
    "(SELECT MIN(seq) FROM events WHERE stream_id = :id))"
)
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
_FILES_SQL = text("SELECT file_id, record_id FROM cur_files WHERE file_id IN :ids").bindparams(
    bindparam("ids", expanding=True)
)
_FORM_SQL = text(
    "SELECT r.key AS key, r.status AS status, s.answers_json AS answers, "
    "t.form_fields_json AS fields FROM cur_forms_submission s "
    "JOIN cur_core_record r ON r.id = s.id "
    "LEFT JOIN cur_forms_template t ON t.id = s.template_id WHERE s.id = :id"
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


def _agree(ctx: _Steps, key: str) -> bool:
    """Whether the facts of the open attempt agree, by the rule of a confirmation."""
    attempt = view_of(ctx.views, key).attempt
    facts = attempt_facts(ctx.facts, key, attempt)
    try:
        check_seen(ctx.facts, key, attempt, [facts[0].event_id])
    except RouteStateError:
        return False
    return True


# --- what a signer is shown ----------------------------------------------------------------------


def _line(value: str) -> str:
    """``value`` as one plain line of at most 300 characters."""
    plain = "".join(
        " " if unicodedata.category(c) in ("Cc", "Cf", "Cs", "Zl", "Zp") else c for c in value
    )
    plain = " ".join(plain.split())
    return plain if len(plain) <= MAX_LINE else plain[: MAX_LINE - 3] + "..."


def _rows(value: Any) -> list[dict[str, Any]]:
    """A JSON column as a list of objects (SQLite gives text, Postgres a parsed value)."""
    parsed = json.loads(value) if isinstance(value, str | bytes) else value
    return [item for item in parsed or [] if isinstance(item, dict)]


def _result(answers: list[dict[str, Any]], fields: list[dict[str, Any]]) -> str:
    """The answers of a form in the order of its questions; a failing one says so."""
    given = {str(a.get("q")): a for a in answers}
    said: list[str] = []
    for field in fields:
        answer = given.get(str(field.get("id")))
        if answer is None:
            continue
        value = answer.get("value")
        if field.get("kind") not in _PLAIN_KINDS:
            value = "see the form"
        failed = field.get("fails_when") is not None and value == field.get("fails_when")
        note = answer.get("note")
        said.append(
            f"{field.get('text')}: {value}"
            + (" (fails)" if failed else "")
            + (f" ({note})" if note else "")
        )
    return "; ".join(said)


def _name(conn: Connection, actor: str) -> str:
    account = find_account(conn, username=actor.partition(":")[2])
    return actor if account is None else account.display_name


def _files_readable(conn: Connection, file_ids: Sequence[str]) -> bool:
    found = {str(r.file_id): str(r.record_id) for r in conn.execute(_FILES_SQL, {"ids": file_ids})}
    return all(i in found and not confidentiality.is_hidden(conn, found[i]) for i in file_ids)


def _shown(ctx: _Steps, key: str) -> tuple[list[str], bool]:
    """The lines a signer of the step reads, as the current viewer, and whether they may read all
    of its evidence. What they may not read is said to be there and is not named."""
    step = step_def(ctx.route, key)
    name = key if step is None else step.name
    lines: list[str] = []
    readable = True
    for fact in attempt_facts(ctx.facts, key, view_of(ctx.views, key).attempt):
        said = f"{name}: recorded by {_name(ctx.conn, fact.recorded_by)} at {fact.done_at}"
        lines.append(said + ("" if fact.quantity is None else f", quantity {fact.quantity}"))
        hidden = False
        if fact.submission_id is not None:
            form = None
            if not confidentiality.is_hidden(ctx.conn, fact.submission_id):
                form = ctx.conn.execute(_FORM_SQL, {"id": fact.submission_id}).first()
            if form is None:
                hidden = True
            else:
                result = _result(_rows(form.answers), _rows(form.fields))
                lines.append(f"form {form.key} ({form.status}): {result}")
        if fact.file_ids:
            if _files_readable(ctx.conn, fact.file_ids):
                lines.append(f"photos: {len(fact.file_ids)}")
            else:
                hidden = True
        if fact.lot_ids:
            if any(confidentiality.is_hidden(ctx.conn, i) for i in fact.lot_ids):
                hidden = True
            else:
                lines.append(f"material lots: {len(fact.lot_ids)}")
        if hidden:
            lines.append("there is evidence here that you may not read")
            readable = False
    return [_line(line) for line in lines], readable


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
            offers.append(ActionOffer(command=command, label=label))
    return offers


def _sign_offer(ctx: _Steps, label: str, keys: Sequence[str]) -> ActionOffer | None:
    """Offered for the steps whose facts agree and whose evidence the viewer reads, with all of it
    shown; none when that is more than an offer can show."""
    lines: list[str] = []
    signable: list[str] = []
    for key in keys:
        if not _agree(ctx, key):
            continue
        said, readable = _shown(ctx, key)
        if readable:
            signable.append(key)
            lines += said
    if not signable or len(lines) > MAX_SHOWN:
        return None
    carries = {"traveler_version": str(ctx.version)}
    if len(signable) == 1:
        carries["step"] = signable[0]
    return ActionOffer(command="SignIssueStep", label=label, shows=lines, carries=carries)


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


def _pick(ctx: _Steps, command: str, issue_id: str, step: str | None) -> str:
    if step is not None:
        return step
    found = _takes(ctx, command, issue_id)
    if not found:
        raise PunchStateError(MSG_NO_STEP_NOW)
    if len(found) > 1:
        raise PunchRuleError(MSG_WHICH_STEP)
    return found[0]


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
    since = conn.execute(_SINCE_SQL, {"id": ctx.traveler.id}).scalar_one()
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
    key = _pick(ctx, "RecordIssueStep", issue.id, cmd.step)
    if cmd.step is not None:  # a state is refused as a state, not as missing evidence
        _check(ctx, "RecordIssueStep", key, issue.id)
    evidence = _evidence(uow, ctx, issue, key, cmd.scope)
    record = RecordStep(**_route_cmd(cmd, ctx, key), quantity=cmd.quantity, evidence=evidence)
    return _answer(uow, issue, handle_record_step(uow, record))


def handle_sign_issue_step(uow: UnitOfWork, cmd: SignIssueStep) -> CommandResult:
    """Confirm the step as the person was shown it: every fact at ``traveler_version``."""
    cmd, issue, ctx = _open(uow, cmd, cmd.issue, cmd.expected_version)
    key = _pick(ctx, "SignIssueStep", issue.id, cmd.step)
    _check(ctx, "SignIssueStep", key, issue.id)
    if cmd.traveler_version not in (None, ctx.version):
        raise StaleVersionError(MSG_STALE)
    lines, readable = _shown(ctx, key)
    if not readable:
        raise PunchStateError(MSG_UNREADABLE)
    if not _agree(ctx, key):
        raise PunchStateError(MSG_DISAGREE.format(key=ctx.key))
    if len(lines) > MAX_SHOWN:
        raise PunchStateError(MSG_TOO_MUCH.format(key=ctx.key))
    if cmd.traveler_version is None:
        raise PunchRuleError(MSG_READ_FIRST.format(version=ctx.version) + " | ".join(lines))
    attempt = view_of(ctx.views, key).attempt
    seen = [f.event_id for f in attempt_facts(ctx.facts, key, attempt)]
    confirm = ConfirmStep(**_route_cmd(cmd, ctx, key), attempt=attempt, seen_fact_event_ids=seen)
    return _answer(uow, issue, handle_confirm_step(uow, confirm))


def handle_refuse_issue_step(uow: UnitOfWork, cmd: RefuseIssueStep) -> CommandResult:
    """Refuse to sign a recorded step."""
    cmd, issue, ctx = _open(uow, cmd, cmd.issue, cmd.expected_version)
    key = _pick(ctx, "RefuseIssueStep", issue.id, cmd.step)
    attempt = view_of(ctx.views, key).attempt
    refuse = RefuseStep(**_route_cmd(cmd, ctx, key), attempt=attempt, reason=cmd.reason)
    return _answer(uow, issue, handle_refuse_step(uow, refuse))


def handle_reopen_issue_step(uow: UnitOfWork, cmd: ReopenIssueStep) -> CommandResult:
    """Open another attempt of a step; the issue is its cause."""
    cmd, issue, ctx = _open(uow, cmd, cmd.issue, cmd.expected_version)
    add = AddStep(**_route_cmd(cmd, ctx, cmd.step), cause_ref=issue.id)
    return _answer(uow, issue, handle_add_step(uow, add))


def handle_waive_issue_step(uow: UnitOfWork, cmd: WaiveIssueStep) -> CommandResult:
    """Waive a step of the issue."""
    cmd, issue, ctx = _open(uow, cmd, cmd.issue, cmd.expected_version)
    key = _pick(ctx, "WaiveIssueStep", issue.id, cmd.step)
    attempt = view_of(ctx.views, key).attempt
    waive = WaiveStep(**_route_cmd(cmd, ctx, key), attempt=attempt, reason=cmd.reason)
    return _answer(uow, issue, handle_waive_step(uow, waive))
