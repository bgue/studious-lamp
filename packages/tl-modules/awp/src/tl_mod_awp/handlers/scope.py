"""Scope items and the scope of an IWP: create an item, add and remove scope, split a package.

A scope item (``awp.ScopeItem``, numbered ``{project}-SCI-{seq:6}``) or an engineering tag is in the
scope of an IWP when a link from it to the IWP of relation ``belongs_to`` and source ``rule`` is
active (the IWP reads it as ``contains``; the vocabulary holds ``contains`` only as the inverse, so
it cannot be written forward). The module writes and retracts these links (``by_module``); a person
cannot. An item belongs to at most one IWP that is not Closed, Split or Cancelled. The
estimated hours of an IWP follow its scope while they are unset or equal to the sum of the
items' hours; a value a person gave stays. Fixed messages, never a cell of the input.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import Connection, text
from tl_core import confidentiality
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import holder_for_actor, holds_word, normalise_word
from tl_core.constraints import clear_constraint
from tl_core.constraints.commands import ACCESS_MODULE, MAX_REASON, SOURCE_CHECK, WAIVE_WORD
from tl_core.ledger import NewEvent
from tl_core.services.commands import Command, CommandResult
from tl_core.services.links import (
    AddLink,
    HeldRow,
    RetractLink,
    carry_link,
    handle_add_link,
    handle_retract_link,
    held_rows,
)
from tl_core.services.records import create_module_record
from tl_core.uow import UnitOfWork

from tl_mod_awp.common import (
    append,
    correlated,
    load_record_of,
    move,
    record_state,
    require_list_code,
    require_project,
    silent,
)
from tl_mod_awp.errors import IwpRuleError, ScopeRuleError, ScopeTakenError
from tl_mod_awp.facts import MAX_SCOPE_IDS
from tl_mod_awp.handlers.iwp import (
    Iwp,
    IwpFields,
    create_iwp,
    load_iwp,
    require_cwp,
    require_state,
    size_bounds,
    size_warnings,
    with_warnings,
)
from tl_mod_awp.limits import MAX_SPLIT_GROUPS, MAX_TITLE
from tl_mod_awp.names import (
    CONSTRAINT_TABLE,
    DOCUMENT_TYPE,
    IWP,
    IWP_DOCUMENT_PINNED,
    IWP_REVISED,
    IWP_SCOPE_ADDED,
    IWP_SCOPE_REMOVED,
    IWP_SPLIT,
    IWP_TERMINAL,
    PIN_RELATION,
    RULE_LINK_SOURCE,
    SCI_PLANNED,
    SCI_VERIFIED,
    SCI_VOID,
    SCOPE_ITEM,
    SCOPE_ITEM_CREATED,
    SCOPE_RELATION,
    TAG_TYPE,
)
from tl_mod_awp.readiness import engine

if TYPE_CHECKING:
    from tl_mod_awp.commands import AddIwpScope, CreateScopeItem, RemoveIwpScope, SplitIwp

COMMODITY_LIST = "Commodity"
UNIT_LIST = "UnitOfMeasure"
MSG_REPEAT = "a record is already in the scope of this package"
MSG_NOT_MEMBER = "a record of the list is not in the scope of this package"
MSG_TOO_MANY = "a package holds at most 5000 scope records"
MSG_UNUSABLE = "a verified or void scope item cannot be added to a package"
MSG_TAKEN = "the item already belongs to another package"
MSG_BOUND = "the estimated hours would be above 10000000.0"
MSG_NO_SCOPE = "a package with no scope cannot be split"
MSG_GROUPS = "the groups must be non-empty and together hold exactly the scope"
MSG_ONE_GROUP = "the split gives fewer than two packages"
MSG_MANY_GROUPS = "the split gives more than 50 packages"
MSG_CWP_UNKNOWN = "no work package with that id in the project"
MSG_OPEN_CONSTRAINTS = "clear or withdraw the open constraints of this package first"
MSG_CHECK_HOLD = (
    "a readiness check raised a hold on this package: "
    "splitting it needs the core.constraint.waive access word"
)
SPLIT_REASON = "split into "
MAX_NAMED = 10
SCOPE_REASON = "removed from the scope of the package"
MOVE_REASON = "moved to a package made by a split"
MAX_HOURS = Decimal("10000000.0")
ONE_DP = Decimal("0.1")

_MEMBERS_SQL = text(
    "SELECT l.link_id, l.from_id AS item_id, r.type AS record_type, r.key AS key, "
    "s.est_hours AS est_hours FROM cur_links l JOIN cur_core_record r ON r.id = l.from_id "
    "LEFT JOIN cur_awp_scope_item s ON s.id = l.from_id "
    "WHERE l.to_id = :iwp AND l.relation = :relation AND l.source = :source "
    "AND l.status = 'active' AND r.type IN (:item_type, :tag_type) ORDER BY r.key, l.from_id"
)
_OWNER_SQL = text(
    "SELECT r.id, r.key, r.status FROM cur_links l JOIN cur_core_record r ON r.id = l.to_id "
    "WHERE l.from_id = :item AND l.relation = :relation AND l.source = :source "
    "AND l.status = 'active' AND r.type = :iwp_type AND r.id <> :iwp ORDER BY r.key"
)
_ITEM_HOURS_SQL = text("SELECT est_hours FROM cur_awp_scope_item WHERE id = :id")
_OPEN_CONSTRAINTS_SQL = text(
    f"SELECT c.id, c.source, r.key FROM {CONSTRAINT_TABLE} c JOIN cur_core_record r "
    "ON r.id = c.id WHERE c.subject_id = :iwp AND r.voided = :no "
    "AND COALESCE(r.status, 'Open') NOT IN ('Cleared', 'Withdrawn') ORDER BY r.key, c.id"
)
_REVISION_ID_SQL = text(
    "SELECT id FROM v_documents_revision WHERE document_id = :document AND code = :code"
)
_CURRENT_ID_SQL = text(
    "SELECT id FROM v_documents_revision WHERE document_id = :document AND is_current = :yes"
)


@dataclass(frozen=True)
class Member:
    """One record in the scope of an IWP: the link that holds it and its hours (tags have none)."""

    link_id: str
    item_id: str
    record_type: str
    key: str
    hours: Decimal | None


def members_of(conn: Connection, iwp_id: str) -> list[Member]:
    """The scope of an IWP in key order."""
    rows = conn.execute(
        _MEMBERS_SQL,
        {
            "iwp": iwp_id,
            "relation": SCOPE_RELATION,
            "source": RULE_LINK_SOURCE,
            "item_type": SCOPE_ITEM,
            "tag_type": TAG_TYPE,
        },
    ).all()
    return [
        Member(
            str(r.link_id),
            str(r.item_id),
            str(r.record_type),
            str(r.key or ""),
            None if r.est_hours is None else Decimal(str(r.est_hours)),
        )
        for r in rows
    ]


def hours_sum(rows: list[Member]) -> Decimal:
    return sum((m.hours for m in rows if m.hours is not None), Decimal("0.0"))


def _hours_text(value: Decimal | None) -> str | None:
    return None if value is None else f"{value.quantize(ONE_DP):.1f}"


def _derived(rows: list[Member]) -> str | None:
    """The hours the scope gives: ``None`` while no scope item has hours."""
    if not any(m.hours is not None for m in rows):
        return None
    return _hours_text(hours_sum(rows))


def _is_derived(iwp: Iwp, rows: list[Member]) -> bool:
    """The IWP's hours are unset or equal the sum of its scope (so they follow the scope)."""
    return iwp.estimated_hours is None or Decimal(iwp.estimated_hours) == (
        hours_sum(rows).quantize(ONE_DP)
    )


def _rehours(
    iwp: Iwp, before: list[Member], after: list[Member]
) -> tuple[str | None, list[NewEvent]]:
    """The IWP's hours after the change and the ``IWP.Revised`` event when they move."""
    current = iwp.estimated_hours
    if not _is_derived(iwp, before):
        return current, []
    new = _derived(after)
    if new is not None and Decimal(new) > MAX_HOURS:
        raise IwpRuleError(MSG_BOUND)
    if new == current:
        return current, []
    event = NewEvent(
        event_type=IWP_REVISED, payload={"changes": {"estimated_hours": [current, new]}}
    )
    return new, [event]


def handle_create_scope_item(uow: UnitOfWork, cmd: CreateScopeItem) -> CommandResult:
    """Create a scope item: ``Numbering.Allocated``, ``Record.Created``, ``ScopeItem.Created`` (no
    card). Raises ``UnknownListCodeError`` (commodity, unit), ``IwpRuleError`` (work package)."""
    require_project(cmd)
    cmd = correlated(cmd)
    conn = uow.conn()
    require_list_code(conn, cmd.scope, COMMODITY_LIST, cmd.commodity, "the commodity")
    require_list_code(conn, cmd.scope, UNIT_LIST, cmd.uom, "the unit of measure")
    require_cwp(uow, cmd.scope, cmd.cwp_id)
    made = create_module_record(
        uow,
        cmd,
        record_type=SCOPE_ITEM,
        title=cmd.description,
        key=None,
        description=None,
        extra_events=[
            NewEvent(
                event_type=SCOPE_ITEM_CREATED,
                payload=silent(
                    {
                        "commodity": cmd.commodity,
                        "description": cmd.description,
                        "qty": cmd.qty,
                        "uom": cmd.uom,
                        "est_hours": cmd.est_hours,
                        "cwp_id": cmd.cwp_id,
                    }
                ),
            )
        ],
    )
    return CommandResult(
        stream_id=made.stream_id, key=made.key, version=made.version, events=made.events
    )


def _check_item(conn: Connection, iwp: Iwp, item_id: str, record_type: str) -> None:
    """A scope item is usable and free: not Verified or Void, in no other live IWP."""
    if record_type != SCOPE_ITEM:
        return
    if record_state(conn, item_id, SCI_PLANNED) in (SCI_VERIFIED, SCI_VOID):
        raise ScopeRuleError(MSG_UNUSABLE)
    for owner in conn.execute(
        _OWNER_SQL,
        {
            "item": item_id,
            "relation": SCOPE_RELATION,
            "source": RULE_LINK_SOURCE,
            "iwp_type": IWP,
            "iwp": iwp.id,
        },
    ):
        if (owner.status or "Draft") in IWP_TERMINAL:
            continue
        if confidentiality.is_hidden(conn, str(owner.id)):
            raise ScopeTakenError(MSG_TAKEN)
        raise ScopeTakenError(f"the item already belongs to package {owner.key}")


def _link(uow: UnitOfWork, cmd: Command, from_id: str, to_id: str) -> list[Any]:
    added = handle_add_link(
        uow,
        AddLink(
            actor=cmd.actor,
            source=cmd.source,
            scope=cmd.scope,
            correlation_id=cmd.correlation_id,
            causation_id=cmd.causation_id,
            from_id=from_id,
            to_id=to_id,
            relation=SCOPE_RELATION,
            link_source=RULE_LINK_SOURCE,
        ),
        by_module=True,
    )
    return list(added.events)


def _unlink(uow: UnitOfWork, cmd: Command, link_id: str, reason: str) -> list[Any]:
    gone = handle_retract_link(
        uow,
        RetractLink(
            actor=cmd.actor,
            source=cmd.source,
            scope=cmd.scope,
            correlation_id=cmd.correlation_id,
            causation_id=cmd.causation_id,
            link_id=link_id,
            reason=reason,
        ),
        by_module=True,
    )
    return list(gone.events)


def _scope_event(kind: str, item_id: str, record_type: str) -> NewEvent:
    return NewEvent(
        event_type=kind, payload=silent({"record_id": item_id, "record_type": record_type})
    )


def handle_add_iwp_scope(uow: UnitOfWork, cmd: AddIwpScope) -> CommandResult:
    """Add scope items or tags to an IWP: ``IWP.ScopeAdded`` each, ``IWP.Revised`` when the derived
    hours move, ``Link.Added`` each. Raises ``IwpStateError``, ``ScopeRuleError`` (a repeat, a
    verified or void item, the bound), ``ScopeTakenError`` (an item of another live package),
    ``IwpRuleError`` (hours above the bound). The sizing warning rides on the last IWP event."""
    require_project(cmd)
    cmd = correlated(cmd)
    conn = uow.conn()
    iwp = load_iwp(uow, cmd.scope, cmd.iwp)
    require_state(iwp, "AddIwpScope")
    before = members_of(conn, iwp.id)
    if len(before) + len(cmd.items) > MAX_SCOPE_IDS:
        raise ScopeRuleError(MSG_TOO_MANY)
    held = {m.item_id for m in before}
    added: list[Member] = []
    for item_id in cmd.items:
        ref = load_record_of(uow, cmd.scope, item_id, (SCOPE_ITEM, TAG_TYPE))
        if ref.id in held:
            raise ScopeRuleError(MSG_REPEAT)
        _check_item(conn, iwp, ref.id, ref.record_type)
        raw = conn.execute(_ITEM_HOURS_SQL, {"id": ref.id}).scalar_one_or_none()
        hours = None if raw is None else Decimal(str(raw))
        added.append(Member("", ref.id, ref.record_type, ref.key or "", hours))
    after = [*before, *added]
    hours_now, revised = _rehours(iwp, before, after)
    events = [_scope_event(IWP_SCOPE_ADDED, m.item_id, m.record_type) for m in added]
    events.extend(revised)
    with_warnings(events, size_warnings(conn, cmd.scope, hours_now))
    made = append(uow, cmd, iwp.id, IWP, events)
    result = list(made.events)
    for m in added:
        result.extend(_link(uow, cmd, m.item_id, iwp.id))
    return CommandResult(stream_id=iwp.id, key=iwp.key, version=made.new_version, events=result)


def handle_remove_iwp_scope(uow: UnitOfWork, cmd: RemoveIwpScope) -> CommandResult:
    """Remove records from the scope of an IWP: ``IWP.ScopeRemoved`` each, ``IWP.Revised`` when the
    derived hours move, ``Link.Retracted`` each. Raises ``IwpStateError``, ``ScopeRuleError`` (a
    record that is not in the scope)."""
    require_project(cmd)
    cmd = correlated(cmd)
    conn = uow.conn()
    iwp = load_iwp(uow, cmd.scope, cmd.iwp)
    require_state(iwp, "RemoveIwpScope")
    before = members_of(conn, iwp.id)
    by_id = {m.item_id: m for m in before}
    gone: list[Member] = []
    for item_id in cmd.items:
        confidentiality.require_visible(conn, item_id)
        if item_id not in by_id:
            raise ScopeRuleError(MSG_NOT_MEMBER)
        gone.append(by_id[item_id])
    drop = {m.item_id for m in gone}
    after = [m for m in before if m.item_id not in drop]
    hours_now, revised = _rehours(iwp, before, after)
    events = [_scope_event(IWP_SCOPE_REMOVED, m.item_id, m.record_type) for m in gone]
    events.extend(revised)
    with_warnings(events, size_warnings(conn, cmd.scope, hours_now))
    made = append(uow, cmd, iwp.id, IWP, events)
    result = list(made.events)
    for m in gone:
        result.extend(_unlink(uow, cmd, m.link_id, SCOPE_REASON))
    return CommandResult(stream_id=iwp.id, key=iwp.key, version=made.new_version, events=result)


def split_by_hours(rows: list[Member], high: Decimal) -> list[list[Member]]:
    """The records in key order cut into the fewest consecutive groups each at most ``high``
    hours (a single record above ``high`` is a group of its own)."""
    groups: list[list[Member]] = []
    current: list[Member] = []
    total = Decimal("0.0")
    for member in rows:
        hours = member.hours or Decimal("0.0")
        if current and total + hours > high:
            groups.append(current)
            current, total = [], Decimal("0.0")
        current.append(member)
        total += hours
    if current:
        groups.append(current)
    return groups


def split_by_scope(rows: list[Member], groups: list[list[str]]) -> list[list[Member]]:
    """The given groups: each non-empty, together exactly the scope, no record twice."""
    by_id = {m.item_id: m for m in rows}
    flat = [item for group in groups for item in group]
    if any(not group for group in groups) or len(flat) != len(set(flat)) or set(flat) != set(by_id):
        raise ScopeRuleError(MSG_GROUPS)
    return [sorted((by_id[i] for i in group), key=lambda m: (m.key, m.item_id)) for group in groups]


def _title(source: str, number: int, count: int) -> str:
    suffix = f" ({number}/{count})"
    return source[: MAX_TITLE - len(suffix)] + suffix


def _leaves_behind(conn: Connection, scope: str, iwp_id: str, links: list[HeldRow]) -> bool:
    """A check of the source does not pass and its cause stays with the source (D24). The checks
    run read only, as the job reads them. A check that names a record no carried link targets
    leaves it behind; one that fails to answer may, so it counts too."""
    with confidentiality.use_viewer(confidentiality.LOWEST):
        found = engine.evaluate(conn, iwp_id, engine.evaluation_day(conn, scope))
    carried = {link.to_id for link in links}
    return any(
        result.state == "unknown"
        or (
            result.state not in engine.PASSING
            and any(ref.record_id not in carried for ref in result.resolve_via)
        )
        for result in found.results
    )


def _check_holds(conn: Connection, cmd: Command, iwp_id: str, links: list[HeldRow]) -> list[str]:
    """The open check constraints a split closes, after the refusals of D23 and D24. The reader of
    the package reads its constraints, so the refusal names them by key."""
    rows = conn.execute(_OPEN_CONSTRAINTS_SQL, {"iwp": iwp_id, "no": False}).all()
    others = [str(r.key or "") for r in rows if r.source != SOURCE_CHECK]
    if others:
        named = ", ".join(others[:MAX_NAMED])
        raise ScopeRuleError(f"{MSG_OPEN_CONSTRAINTS} ({len(others)}: {named})")
    waives = holds_word(
        conn,
        holder_for_actor(conn, cmd.actor),
        scope=cmd.scope,
        module=ACCESS_MODULE,
        word=normalise_word(WAIVE_WORD),
    )
    if not waives and (rows or _leaves_behind(conn, cmd.scope, iwp_id, links)):
        raise ForbiddenError(MSG_CHECK_HOLD)
    return [str(r.id) for r in rows]


def _carry(uow: UnitOfWork, cmd: Command, iwp_id: str, link: HeldRow) -> list[Any]:
    """One held link written again from a new package, with ``IWP.DocumentPinned`` for a pin. A
    target the actor may not read gives no event to the result and none on the package's stream
    (the link's own stream is hidden with its target)."""
    events = carry_link(uow, cmd, link, iwp_id)
    conn = uow.conn()
    if confidentiality.is_hidden(conn, link.to_id):
        return []
    if (link.to_type, link.relation) != (DOCUMENT_TYPE, PIN_RELATION) or link.status == "suggested":
        return events
    if link.pin is None:
        found = conn.execute(_CURRENT_ID_SQL, {"document": link.to_id, "yes": True})
    else:
        found = conn.execute(_REVISION_ID_SQL, {"document": link.to_id, "code": link.pin})
    revision = found.scalar_one_or_none()
    pinned = append(
        uow,
        cmd,
        iwp_id,
        IWP,
        [
            NewEvent(
                event_type=IWP_DOCUMENT_PINNED,
                payload={
                    "document_id": link.to_id,
                    "revision_id": None if revision is None else str(revision),
                },
            )
        ],
    )
    return [*pinned.events, *events]


def handle_split_iwp(uow: UnitOfWork, cmd: SplitIwp) -> CommandResult:
    """Split an IWP into two or more of the same discipline, each taking a group of the scope.

    The new packages copy the foreman, the work package, the planned dates and the crew text; the
    ``belongs_to`` scope links move to them; the source gets ``IWP.Split`` {new_ids} and goes to
    Split. A split drops no hold (P2-REQ1-C3, D23). Before anything is made: an open constraint
    that no check raised refuses it for everybody; an open constraint that a check raised needs
    ``core.constraint.waive``, and the split then clears it (by the module) with the reason
    ``split into <keys>``, under the split's correlation id. The same word is needed when a check
    of the source, run now and read only, does not pass and names a record that no carried link
    targets, or fails to answer (D24): that cause would stay behind. Every new package gets every
    link of the source that a readiness check reads, in the state it has, so its own checks block
    again; a link to a record the actor may not read is carried too and is not in the result.
    Raises ``IwpStateError``, ``ScopeRuleError`` (no scope, bad groups, fewer than two or more
    than 50 packages, open constraints), ``ForbiddenError`` (a check's hold or cause)."""
    require_project(cmd)
    cmd = correlated(cmd)
    conn = uow.conn()
    iwp = load_iwp(uow, cmd.scope, cmd.iwp)
    require_state(iwp, "SplitIwp")
    rows = members_of(conn, iwp.id)
    if not rows:
        raise ScopeRuleError(MSG_NO_SCOPE)
    if cmd.mode == "by_hours":
        groups = split_by_hours(rows, size_bounds(conn, cmd.scope)[1])
    else:
        groups = split_by_scope(rows, cmd.groups or [])
    if len(groups) < 2:
        raise ScopeRuleError(MSG_ONE_GROUP)
    if len(groups) > MAX_SPLIT_GROUPS:
        raise ScopeRuleError(MSG_MANY_GROUPS)
    links = held_rows(conn, iwp.id)
    check_holds = _check_holds(conn, cmd, iwp.id, links)
    events: list[Any] = []
    new_ids: list[str] = []
    keys: list[str] = []
    for number, group in enumerate(groups, start=1):
        made = create_iwp(
            uow,
            cmd,
            IwpFields(
                discipline=iwp.discipline,
                title=_title(iwp.title, number, len(groups)),
                cwp_id=iwp.cwp_id,
                planned_start=iwp.planned_start,
                planned_finish=iwp.planned_finish,
                foreman=iwp.foreman,
                estimated_hours=_derived(group),
                crew_text=iwp.crew_text,
            ),
        )
        events.extend(made.events)
        new_ids.append(made.stream_id)
        keys.append(made.key or "")
        for member in group:
            events.extend(_unlink(uow, cmd, member.link_id, MOVE_REASON))
            events.extend(_link(uow, cmd, member.item_id, made.stream_id))
        for link in links:
            events.extend(_carry(uow, cmd, made.stream_id, link))
    reason = (SPLIT_REASON + ", ".join(keys))[:MAX_REASON]
    for constraint_id in check_holds:
        clear_constraint(
            uow,
            constraint_id=constraint_id,
            reason=reason,
            by_module="awp",
            correlation_id=cmd.correlation_id,
        )
    split = append(
        uow, cmd, iwp.id, IWP, [NewEvent(event_type=IWP_SPLIT, payload={"new_ids": new_ids})]
    )
    events.extend(split.events)
    moved = move(uow, cmd, iwp.id, "split", cmd.reason)
    events.extend(moved.events)
    return CommandResult(stream_id=iwp.id, key=iwp.key, version=moved.version, events=events)


__all__ = [
    "Member",
    "handle_add_iwp_scope",
    "handle_create_scope_item",
    "handle_remove_iwp_scope",
    "handle_split_iwp",
    "hours_sum",
    "members_of",
    "split_by_hours",
    "split_by_scope",
]
