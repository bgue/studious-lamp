"""AssignMembers, RemoveMembers, GenerateItrs and RedoItrs (ADR-0090 d4, d11).

No command writes to the system's stream: the events are the links or the travelers, and the answer
carries the system's own version. ``AssignMembers`` and ``RemoveMembers`` ask the completions word
only: they write the link as the module (ADR-0090 d4), so no engineering word is asked.
``GenerateItrs`` and ``RedoItrs`` ask the route module's word too (Q46).
"""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import Connection, Row, text
from tl_core import confidentiality
from tl_core.auth.module_roles import require_command_access
from tl_core.kit.common import correlated
from tl_core.kit.errors import MSG_STALE, MSG_UNKNOWN, KitRuleError, KitStaleError
from tl_core.ledger import Event
from tl_core.services.commands import CommandResult
from tl_core.services.errors import NoChangesError, RecordNotFoundError, ServiceError
from tl_core.services.links import AddLink, RetractLink, handle_add_link, handle_retract_link
from tl_core.uow import UnitOfWork
from tl_mod_engineering.actions import ENDED
from tl_mod_engineering.registry import TagRow, find_tag
from tl_mod_route.commands import CreateTraveler, VoidTraveler
from tl_mod_route.handlers.acts import void_traveler
from tl_mod_route.handlers.common import load_traveler
from tl_mod_route.handlers.create import handle_create_traveler
from tl_mod_route.route_source import split_package

from tl_mod_completions import errors as e
from tl_mod_completions._kit import AssignMembers, GenerateItrs, RedoItrs, RemoveMembers
from tl_mod_completions.handlers.common import read_system
from tl_mod_completions.handlers.withdraw import signed_at, standing
from tl_mod_completions.holds import MSG_UNREAD
from tl_mod_completions.members import Member, members, plan_itrs, travelers_of
from tl_mod_completions.names import KIND_SUBSYSTEM, SYSTEM_TABLE

#: Every link a tag ever had to another subsystem, with the place of its ``Link.Added``.
_OTHERS = (
    f"FROM cur_links l JOIN {SYSTEM_TABLE} y ON y.id = l.to_id "
    "JOIN cur_core_record s ON s.id = l.to_id AND s.scope = l.scope "
    "JOIN events e ON e.stream_id = l.link_id AND e.stream_version = 1 "
    "WHERE l.from_id = :tag AND l.scope = :scope AND l.to_id <> :system "
    "AND l.relation = 'belongs_to' AND l.source = 'module'"
)
MAX_TAGS = 100
#: The most travelers one act makes: it holds the ledger's write lock while it runs.
MAX_TRAVELERS = 30

#: The live ``belongs_to`` links of one tag, with the subsystem each goes to (``None``: not one).
_LINKS_SQL = text(
    "SELECT l.to_id, l.source, r.key, s.id AS system_id FROM cur_links l "
    f"LEFT JOIN {SYSTEM_TABLE} s ON s.id = l.to_id "
    "LEFT JOIN cur_core_record r ON r.id = s.id "
    "WHERE l.from_id = :tag AND l.scope = :scope AND l.relation = 'belongs_to' "
    "AND l.status <> 'retracted' ORDER BY l.link_id"
)


def _subsystem(conn: Connection, cmd: Any) -> Row[Any]:
    """The target: a subsystem of the project, read as the viewer, at the version given."""
    if not cmd.scope.startswith("project:"):
        raise KitRuleError(e.MSG_NOT_PROJECT)
    row = read_system(conn, cmd.scope, cmd.system)
    if row.kind != KIND_SUBSYSTEM:
        raise KitRuleError(e.MSG_NOT_SUBSYSTEM)
    if cmd.expected_version is not None and cmd.expected_version != row.version:
        raise KitStaleError(MSG_STALE)
    return row


def _numbers(tags: str, most: int = MAX_TAGS) -> list[str]:
    """One per line or comma separated; trimmed, blanks dropped, repeats once, order kept."""
    found = list(dict.fromkeys(n for part in re.split(r"[\n,]", tags) if (n := part.strip())))
    if not found:
        raise KitRuleError(e.MSG_NO_TAG)
    if len(found) > most:
        raise KitRuleError(e.MSG_TOO_MANY_TAGS.format(most=most))
    return found


def _tag(conn: Connection, scope: str, number: str) -> TagRow:
    """The tag the viewer reads; unknown, hidden, voided and another project's are one answer."""
    tag = find_tag(conn, scope, number)
    if tag is None or confidentiality.is_hidden(conn, tag.id):
        raise RecordNotFoundError(MSG_UNKNOWN)
    return tag


def _require_free(conn: Connection, scope: str, tag: TagRow, system_id: str) -> None:
    if tag.status in ENDED:
        raise KitRuleError(e.MSG_TAG_ENDED.format(number=tag.number, state=tag.status))
    links = conn.execute(_LINKS_SQL, {"tag": tag.id, "scope": scope}).all()
    for link in links:
        if link.source == "module" and link.system_id is not None:
            if confidentiality.is_hidden(conn, link.system_id):
                raise KitRuleError(e.MSG_IN_OTHER.format(number=tag.number))
            raise KitRuleError(e.MSG_IN_SUBSYSTEM.format(number=tag.number, key=link.key))
    if any(link.to_id == system_id for link in links):  # core refuses a second link (D11)
        raise KitRuleError(e.MSG_HAS_LINK.format(number=tag.number))


def _answer(cmd: Any, row: Row[Any], events: list[Event]) -> CommandResult:
    return CommandResult(stream_id=cmd.system, key=row.key, version=row.version, events=events)


def _origin(cmd: Any) -> dict[str, Any]:
    return cmd.model_dump(include={"actor", "source", "scope", "correlation_id", "causation_id"})


def handle_assign_members(uow: UnitOfWork, cmd: AssignMembers) -> CommandResult:
    cmd = correlated(cmd)
    conn = uow.conn()
    row = _subsystem(conn, cmd)
    # every number is read before any tag is judged: a refusal names a readable tag only
    tags = [_tag(conn, cmd.scope, number) for number in _numbers(cmd.tags)]
    events: list[Event] = []
    for tag in tags:
        _require_free(conn, cmd.scope, tag, cmd.system)
        link = AddLink(
            **_origin(cmd),
            from_id=tag.id,
            to_id=cmd.system,
            relation="belongs_to",
            link_source="module",
        )
        events.extend(handle_add_link(uow, link, by_module=True).events)
    return _answer(cmd, row, events)


def handle_remove_members(uow: UnitOfWork, cmd: RemoveMembers) -> CommandResult:
    cmd = correlated(cmd)
    conn = uow.conn()
    row = _subsystem(conn, cmd)
    # the only door to a link id: the retraction below checks no visibility (by_module)
    joined: dict[str, list[Member]] = {}
    for member in members(conn, cmd.system):
        joined.setdefault(member.number, []).append(member)
    events: list[Event] = []
    for number in _numbers(cmd.tags):
        if number not in joined:
            _tag(conn, cmd.scope, number)
            raise KitRuleError(e.MSG_NOT_MEMBER.format(number=number))
        for member in joined[number]:
            retract = RetractLink(**_origin(cmd), link_id=member.link_id, reason=cmd.reason)
            events.extend(handle_retract_link(uow, retract, by_module=True).events)
    return _answer(cmd, row, events)


def handle_generate_itrs(uow: UnitOfWork, cmd: GenerateItrs) -> CommandResult:
    cmd = correlated(cmd)
    conn = uow.conn()
    # before anything is read: the right to create a traveler, by the route module's own word
    require_command_access(
        conn,
        CreateTraveler.model_construct(actor=cmd.actor, source=cmd.source, scope=cmd.scope),
    )
    row = _subsystem(conn, cmd)
    plan = plan_itrs(conn, cmd.scope, cmd.system)
    if not plan:
        raise KitRuleError(e.MSG_NO_MEMBERS)
    for one in plan:
        if one.state == "ambiguous":
            raise KitRuleError(e.MSG_TWO_ITR_ROUTES.format(class_code=one.member.class_code))
    due = [(p.member, p.route) for p in plan if p.route is not None]
    if not due:
        raise NoChangesError(e.MSG_NOTHING_WAITING)
    events: list[Event] = []
    for member, (package, route) in due[:MAX_TRAVELERS]:
        traveler = CreateTraveler(
            **_origin(cmd),
            subject_id=member.tag_id,
            route_package=split_package(package)[0],
            route_id=route.id,
            route_version=route.version,
        )
        try:
            events.extend(handle_create_traveler(uow, traveler, planned_package=package).events)
        except RecordNotFoundError:  # a live traveler the actor may not read: name no tag
            raise
        except ServiceError as exc:
            exc.args = (f"{member.number}: {exc}",)
            raise
    return _answer(cmd, row, events)


def _refuse_signed_for(conn: Connection, scope: str, system: str, tag: Member) -> None:
    """Refuse when a signature of another subsystem covers the tag: a member then, whether or not it
    was taken out since. Else a move out, a redo and a move back would leave that certificate
    standing on voided ITRs. The subsystems are the viewer's."""
    params = {"tag": tag.tag_id, "scope": scope, "system": system}
    clause, bound = confidentiality.not_hidden_for(conn, "l.to_id", _OTHERS, params)
    links = conn.execute(
        text(f"SELECT l.to_id, l.status, l.last_seq, e.seq AS added, s.key {_OTHERS} AND {clause}"),
        {**params, **bound},
    ).all()
    for link in links:
        signed = signed_at(conn, str(link.to_id))
        if signed is None:
            raise KitRuleError(MSG_UNREAD)
        if any(
            link.added < at and (link.status != "retracted" or at < link.last_seq) for at in signed
        ):
            raise KitRuleError(e.MSG_SIGNED_FOR.format(number=tag.number, key=link.key))


def handle_redo_itrs(uow: UnitOfWork, cmd: RedoItrs) -> CommandResult:
    """Void the live travelers of member tags, finished ones too (Q45: the whole tag), also one that
    is on another route: it holds the certificate and nothing else ends a finished one. Every tag is
    judged before any traveler is voided. Never while a signature covers the tag (Q46)."""
    cmd = correlated(cmd)
    conn = uow.conn()
    # before anything is read: the right to void a traveler, by the route module's own word
    require_command_access(
        conn,
        VoidTraveler.model_construct(actor=cmd.actor, source=cmd.source, scope=cmd.scope),
    )
    row = _subsystem(conn, cmd)
    turnover = travelers_of(conn, [cmd.system]).get(cmd.system)
    if turnover is None or not turnover.complete:  # a signature that cannot be read may stand
        raise KitRuleError(MSG_UNREAD)
    if standing(conn, cmd.system) is not None:
        raise KitRuleError(e.MSG_SIGNED)
    joined: dict[str, list[Member]] = {}
    for member in members(conn, cmd.system):
        joined.setdefault(member.number, []).append(member)
    numbers = _numbers(cmd.tags, MAX_TRAVELERS)
    for number in numbers:
        if number not in joined:
            _tag(conn, cmd.scope, number)
            raise KitRuleError(e.MSG_NOT_MEMBER.format(number=number))
    live = travelers_of(conn, [m.tag_id for number in numbers for m in joined[number]])
    due: list[str] = []
    for number in numbers:
        found = [live[m.tag_id].traveler_id for m in joined[number] if m.tag_id in live]
        if not found:
            raise KitRuleError(e.MSG_NO_ITRS.format(number=number))
        for member in joined[number]:
            _refuse_signed_for(conn, cmd.scope, cmd.system, member)
        due.extend(found)
    events: list[Event] = []
    for traveler_id in due:
        traveler = load_traveler(uow, cmd.scope, traveler_id)
        events.extend(void_traveler(uow, cmd, traveler, cmd.reason, finished=True))
    return _answer(cmd, row, events)
