"""RaiseIssue, EditIssue and VoidIssue (ADR-0050 decisions 1 to 4; ADR-0051 decisions 5, 7, 10).

An issue is hidden with the root of the chain of the record it is raised against: ``subject_id``
is that root, read as the actor, and the record at the root names nothing. A chain that would not
stay within the two hops of the confidentiality join from the issue's traveler is refused, never
cut short.

Raising an issue also makes the traveler of its type, on the route ``issue-<type>`` of the schema
package in force, and plans its gate inspections, all in one unit and under the issue word alone
(d10): the route's own commands cannot make or void that traveler. Voiding an issue voids it the
same way, under the void word alone.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy import Connection, text
from tl_core import confidentiality
from tl_core.auth.queries import find_account
from tl_core.ledger import NewEvent
from tl_core.routes import RouteDef
from tl_core.schema_provider import get_provider
from tl_core.services.commands import CommandResult
from tl_core.services.errors import RecordNotFoundError
from tl_core.services.links import AddLink, handle_add_link
from tl_core.services.records import create_module_record
from tl_core.subject_chain import ROOM_CONSTRAINT, named_subject, require_depth
from tl_core.uow import UnitOfWork
from tl_mod_route.commands import CreateTraveler
from tl_mod_route.handlers.acts import void_traveler
from tl_mod_route.handlers.common import load_traveler
from tl_mod_route.handlers.create import create_traveler
from tl_schema.registry import PackageError

from tl_mod_quality._kit import EditIssue, RaiseIssue, VoidIssue
from tl_mod_quality.errors import PunchRuleError, PunchStateError
from tl_mod_quality.handlers.common import (
    MSG_NOT_OPEN as MSG_NOT_OPEN,
)
from tl_mod_quality.handlers.common import (
    MSG_UNKNOWN,
    append,
    correlated,
    load_record,
    require_project,
    require_version,
    silent,
)
from tl_mod_quality.handlers.inspection import plan_for_issue
from tl_mod_quality.names import (
    ISSUE,
    ISSUE_EDITED,
    ISSUE_KEY_KINDS,
    ISSUE_RAISED,
    ISSUE_TABLE,
    ISSUE_VOIDED,
    RAISED_AGAINST,
    RULE_LINK_SOURCE,
    SEVERITY_TYPES,
)

MSG_ROOT = "raise the issue against the record the work belongs to, not against this one"
MSG_SEVERITY = "this kind of issue takes a severity and no category"
MSG_CATEGORY = "this kind of issue takes a category and no severity"
MSG_OWNER = "the owner is not a person or a party that can be named"
MSG_NO_ROUTE = "no route is in force for that kind of issue"
MSG_TWO_ROUTES = "more than one package in force has a route for that kind of issue"
MSG_DUE = "a date must be a calendar date, YYYY-MM-DD"
MSG_NOTHING = "nothing to change"
MSG_NO_TITLE = "the title cannot be cleared"
_PARTY = "correspondence.Party"
_TYPE_SQL = text("SELECT type FROM cur_core_record WHERE id = :id")
_PARTY_SQL = text("SELECT type, scope, voided FROM cur_core_record WHERE id = :id")
_ROW_SQL = text(f"SELECT * FROM {ISSUE_TABLE} WHERE id = :id")


def _refused_types() -> frozenset[str]:
    """Types that are never in the chain of an issue: a constraint (the statement follows one only
    as the record under test), a record with a second subject or with a class of its own that the
    issue would not carry (a submission can also take a new subject later,
    ``subject_chain._CHANGEABLE``)."""
    also = {row[0] for row in confidentiality.ALSO_SUBJECT_LINKS}
    return frozenset({"core.Constraint"} | also | confidentiality.OWN_CLASS_TYPES)


def root_of(conn: Connection, about_id: str) -> str:
    """The record that governs who reads an issue raised against ``about_id``: the end of its
    chain of subjects, which names no subject. The actor has already read ``about_id``."""
    require_depth(conn, about_id, room=ROOM_CONSTRAINT, refuse=lambda: PunchRuleError(MSG_ROOT))
    chain = [about_id]
    while len(chain) <= ROOM_CONSTRAINT and (found := named_subject(conn, chain[-1])) is not None:
        chain.append(found)
    if named_subject(conn, chain[-1]) is not None:
        raise PunchRuleError(MSG_ROOT)
    refused = _refused_types()
    if any(conn.execute(_TYPE_SQL, {"id": i}).scalar_one() in refused for i in chain):
        raise PunchRuleError(MSG_ROOT)
    return chain[-1]


def _adopted_route(scope: str, issue_type: str) -> tuple[str, RouteDef]:
    """The route ``issue-<type>`` (its highest version) of the one package in force that has it."""
    wanted = f"issue-{issue_type}"
    provider = get_provider()
    registry = getattr(provider, "registry", None)
    found: dict[str, RouteDef] = {}
    for ref in provider.effective(scope).packages if registry is not None else ():
        try:
            doc = registry().get(ref.name, ref.version)  # type: ignore[misc]
        except PackageError:
            continue
        routes = [r for r in doc.routes if r.id == wanted]
        if routes:
            found[f"{ref.name}@{ref.version}"] = max(routes, key=lambda r: r.version)
    if not found:
        raise PunchRuleError(MSG_NO_ROUTE)
    if len(found) > 1:
        raise PunchRuleError(MSG_TWO_ROUTES)
    return next(iter(found.items()))


def _check_kind(issue_type: str, severity: str | None, category: str | None) -> None:
    if issue_type in SEVERITY_TYPES:
        if severity is None or category is not None:
            raise PunchRuleError(MSG_SEVERITY)
    elif category is None or severity is not None:
        raise PunchRuleError(MSG_CATEGORY)


def _check_due(due_on: str | None) -> None:
    """The pattern of the command lets through a day that no calendar has; it is never stored."""
    if due_on is None:
        return
    try:
        date.fromisoformat(due_on)
    except ValueError:
        raise PunchRuleError(MSG_DUE) from None


def _check_owner(uow: UnitOfWork, scope: str, kind: str | None, ref: str | None) -> None:
    """Both or neither; a person is a person's account, a party a party the actor reads."""
    if kind is None and ref is None:
        return
    if kind is None or ref is None:
        raise PunchRuleError(MSG_OWNER)
    conn = uow.conn()
    if kind == "person":
        account = find_account(conn, account_id=ref)
        if account is None or account.kind != "person":
            raise PunchRuleError(MSG_OWNER)
        return
    try:
        confidentiality.require_visible(conn, ref)
    except RecordNotFoundError:
        raise PunchRuleError(MSG_OWNER) from None
    row = conn.execute(_PARTY_SQL, {"id": ref}).first()
    if row is None or row.type != _PARTY or row.scope not in (scope, "company") or row.voided:
        raise PunchRuleError(MSG_OWNER)


def handle_raise_issue(uow: UnitOfWork, cmd: RaiseIssue) -> CommandResult:
    """Raise an issue (Open, key ``P123-NCR-0001`` by kind) with its ``raised_against`` link and
    its traveler. A record the actor may not read answers as one that does not exist."""
    require_project(cmd)
    cmd = correlated(cmd)
    about = subject_id = None
    if cmd.about_id is not None:
        about = load_record(uow, cmd.scope, cmd.about_id).id
        subject_id = root_of(uow.conn(), about)
    category = cmd.category
    if category is None and cmd.issue_type not in SEVERITY_TYPES:
        category = "B"
    _check_kind(cmd.issue_type, cmd.severity, category)
    _check_due(cmd.due_on)
    _check_owner(uow, cmd.scope, cmd.owner_kind, cmd.owner_ref)
    package, route = _adopted_route(cmd.scope, cmd.issue_type)
    made = create_module_record(
        uow,
        cmd,
        record_type=ISSUE,
        title=cmd.title,
        description=cmd.description,
        key=None,
        numbering={"kind": ISSUE_KEY_KINDS[cmd.issue_type]},
    )
    payload: dict[str, Any] = {
        "record_id": made.stream_id,
        "issue_type": cmd.issue_type,
        "subject_id": subject_id,
        "about_id": about,
        "severity": cmd.severity,
        "category": category,
        "area": cmd.area,
        "system": cmd.system,
        "owner_kind": cmd.owner_kind,
        "owner_ref": cmd.owner_ref,
        "due_on": cmd.due_on,
        "raised_by": cmd.actor,
    }
    raised = append(
        uow, cmd, made.stream_id, ISSUE, [NewEvent(event_type=ISSUE_RAISED, payload=payload)]
    )
    events = [*made.events, *raised.events]
    if about is not None:
        linked = handle_add_link(
            uow,
            AddLink(
                actor=cmd.actor,
                source=cmd.source,
                scope=cmd.scope,
                correlation_id=cmd.correlation_id,
                causation_id=cmd.causation_id,
                from_id=made.stream_id,
                to_id=about,
                relation=RAISED_AGAINST,
                link_source=RULE_LINK_SOURCE,
            ),
            by_module=True,
        )
        events.extend(linked.events)
    traveler = create_traveler(
        uow,
        CreateTraveler(
            actor=cmd.actor,
            source=cmd.source,
            scope=cmd.scope,
            correlation_id=cmd.correlation_id,
            causation_id=cmd.causation_id,
            subject_id=made.stream_id,
            route_package=package,
            route_id=route.id,
            route_version=route.version,
        ),
        plan=plan_for_issue,
    )
    events.extend(traveler.events)
    version = raised.new_version
    return CommandResult(stream_id=made.stream_id, key=made.key, version=version, events=events)


def handle_edit_issue(uow: UnitOfWork, cmd: EditIssue) -> CommandResult:
    """Change fields of an open issue. A field left out stays; one sent as null is cleared."""
    require_project(cmd)
    cmd = correlated(cmd)
    issue = load_record(uow, cmd.scope, cmd.issue, (ISSUE,))
    row = uow.conn().execute(_ROW_SQL, {"id": issue.id}).mappings().first()
    if row is None:
        raise RecordNotFoundError(MSG_UNKNOWN)
    if row["issue_status"] != "Open":
        raise PunchStateError(MSG_NOT_OPEN)
    require_version(uow, issue.id, cmd.expected_version)
    old: dict[str, Any] = {**row, "title": issue.title, "description": issue.description}
    named = cmd.model_fields_set & {
        "title",
        "description",
        "severity",
        "category",
        "area",
        "system",
        "owner_kind",
        "owner_ref",
        "due_on",
    }
    new = {**old, **{f: getattr(cmd, f) for f in named}}
    if new["title"] is None:
        raise PunchRuleError(MSG_NO_TITLE)
    changes = {f: [old[f], new[f]] for f in sorted(named) if old[f] != new[f]}
    if not changes:
        raise PunchRuleError(MSG_NOTHING)
    _check_kind(str(row["issue_type"]), new["severity"], new["category"])
    _check_due(cmd.due_on)
    if {"owner_kind", "owner_ref"} & set(changes):
        _check_owner(uow, cmd.scope, new["owner_kind"], new["owner_ref"])
    events: list[NewEvent] = []
    envelope = {f: c for f, c in changes.items() if f in ("title", "description")}
    if envelope:
        events.append(NewEvent(event_type="Record.Updated", payload={"changes": envelope}))
    edited = silent({"record_id": issue.id, "changes": changes})
    events.append(NewEvent(event_type=ISSUE_EDITED, payload=edited))
    done = append(uow, cmd, issue.id, ISSUE, events)
    return CommandResult(
        stream_id=issue.id, key=issue.key, version=done.new_version, events=done.events
    )


def handle_void_issue(uow: UnitOfWork, cmd: VoidIssue) -> CommandResult:
    """Void an open issue and its traveler. The record stays readable; the issues raised against it
    and the inspections of its gates are left as they are. Void is final."""
    require_project(cmd)
    cmd = correlated(cmd)
    issue = load_record(uow, cmd.scope, cmd.issue, (ISSUE,))
    row = uow.conn().execute(_ROW_SQL, {"id": issue.id}).mappings().first()
    if row is None:
        raise RecordNotFoundError(MSG_UNKNOWN)
    if row["issue_status"] != "Open":
        raise PunchStateError(MSG_NOT_OPEN)
    require_version(uow, issue.id, cmd.expected_version)
    payload = {"record_id": issue.id, "reason": cmd.reason, "voided_by": cmd.actor}
    done = append(uow, cmd, issue.id, ISSUE, [NewEvent(event_type=ISSUE_VOIDED, payload=payload)])
    traveler = load_traveler(uow, cmd.scope, str(row["traveler_id"]))
    events = [*done.events, *void_traveler(uow, cmd, traveler, cmd.reason)]
    return CommandResult(stream_id=issue.id, key=issue.key, version=done.new_version, events=events)
