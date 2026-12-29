"""Which commands the viewer may run on a punch item now: the table and the hook (ADR-0010).

``RULES`` is the one source for three things that must not drift apart: the access of each command
(a test holds every row's ``level`` equal to the table word of the command's access word), the label
a screen shows for it, and the workflow states in which the handlers take it (``states_for``).
``punch_actions`` is the hook the module gives ``ModuleSpec.actions``: a pure function of the
record's state and ``holds``. An offer is advice: the handler still checks the state, who may act
(the raiser, the assignee or a verifier edits; nobody verifies what they cleared) and the access
word when the command runs. ``RaisePunchItem`` needs no record and is not an offer.

An issue has no workflow: ``issue_actions`` offers from the status its projector keeps.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import Connection, text
from tl_core import sitetime
from tl_core.actions import ActionOffer, Holds, Level
from tl_core.kit.offers import actions_hook

from tl_mod_quality._kit import KIT
from tl_mod_quality.handlers.instrument import (
    SAID_EARLIER,
    certificates,
    default_certificate,
    file_name,
    history,
    kept_certificate,
)
from tl_mod_quality.handlers.issue_shown import name_of, wrap
from tl_mod_quality.handlers.issue_steps import step_offers
from tl_mod_quality.names import (
    CHECKLIST,
    CLEARED,
    DONE,
    DRAFT,
    INSPECTION,
    INSPECTION_TABLE,
    ISSUE,
    ISSUE_TABLE,
    OPEN,
    PLANNED,
    PUBLISHED,
    PUNCH_ITEM,
    PUNCH_ITEM_TABLE,
    SCHEDULED,
    VERIFIED,
)
from tl_mod_quality.parties import may_verify

_DONE_BY_SQL = {
    PUNCH_ITEM: text(f"SELECT cleared_by FROM {PUNCH_ITEM_TABLE} WHERE id = :id"),
    INSPECTION: text(f"SELECT recorded_by FROM {INSPECTION_TABLE} WHERE id = :id"),
}
_VERIFY = frozenset({"VerifyInspection", "VerifyPunchItem"})
_RESULT_SQL = text("SELECT result FROM cur_quality_inspection WHERE id = :id")
_STATE_SQL = text("SELECT type, status, voided FROM cur_core_record WHERE id = :id")
_ISSUE_SQL = text(f"SELECT issue_status FROM {ISSUE_TABLE} WHERE id = :id")


@dataclass(frozen=True)
class Rule:
    """One command a screen may offer: its label, its access level, the record types it takes and
    the workflow states in which it is offered and taken."""

    command: str  # the command model's class name, as in ``module.QUALITY_COMMANDS``
    label: str
    level: Level
    record_types: tuple[str, ...]
    states: tuple[str, ...]


RULES: tuple[Rule, ...] = (
    Rule("EditPunchItem", "Edit", "user", (PUNCH_ITEM,), (OPEN,)),
    Rule("ClearPunchItem", "Clear", "user", (PUNCH_ITEM,), (OPEN,)),
    Rule("VerifyPunchItem", "Verify", "controller", (PUNCH_ITEM,), (CLEARED,)),
    Rule("ReopenPunchItem", "Reopen", "controller", (PUNCH_ITEM,), (CLEARED, VERIFIED)),
    Rule("VoidPunchItem", "Void", "controller", (PUNCH_ITEM,), (OPEN, CLEARED)),
    # checklists and inspections (P2-INSP S2); the plan and create commands need no record
    Rule("EditChecklist", "Edit", "user", (CHECKLIST,), (DRAFT,)),
    Rule("PublishChecklist", "Publish", "controller", (CHECKLIST,), (DRAFT,)),
    Rule("RetireChecklist", "Retire", "controller", (CHECKLIST,), (DRAFT, PUBLISHED)),
    Rule("ReviseChecklist", "Revise", "controller", (CHECKLIST,), (PUBLISHED,)),
    Rule("ScheduleInspection", "Schedule", "user", (INSPECTION,), (PLANNED, SCHEDULED)),
    Rule("RecordInspectionResult", "Record result", "user", (INSPECTION,), (SCHEDULED,)),
    Rule("VerifyInspection", "Verify", "controller", (INSPECTION,), (DONE,)),
    Rule("ReinspectInspection", "Reinspect", "user", (INSPECTION,), (DONE, VERIFIED)),
    Rule("CancelInspection", "Cancel", "controller", (INSPECTION,), (PLANNED, SCHEDULED)),
)

#: The state of a record no transition has moved yet (its status is not set).
_INITIAL: Mapping[str, str] = {PUNCH_ITEM: OPEN, CHECKLIST: DRAFT, INSPECTION: PLANNED}

_STATES: Mapping[tuple[str, str], tuple[str, ...]] = {
    (rule.command, record_type): rule.states for rule in RULES for record_type in rule.record_types
}


def states_for(command: str, record_type: str = PUNCH_ITEM) -> tuple[str, ...]:
    """The workflow states in which ``command`` takes a record of ``record_type`` (``KeyError``
    for a pair the table does not hold: a handler asking for a rule not written is a bug)."""
    return _STATES[(command, record_type)]


def punch_actions(
    conn: Connection, record_id: str, holds: Holds, *, actor: str
) -> list[ActionOffer]:
    """The commands ``actor`` may run on this punch item now, in the order of ``RULES``."""
    return offers_for(conn, record_id, holds, PUNCH_ITEM, actor=actor)


def inspection_actions(
    conn: Connection, record_id: str, holds: Holds, *, actor: str
) -> list[ActionOffer]:
    """The commands ``actor`` may run on this inspection now, in the order of ``RULES``."""
    offered = offers_for(conn, record_id, holds, INSPECTION, actor=actor)
    # the handler takes a reinspection of a reject or conditional result only
    result = conn.execute(_RESULT_SQL, {"id": record_id}).scalar()
    if result not in ("reject", "conditional"):
        offered = [o for o in offered if o.command != "ReinspectInspection"]
    return offered


def issue_actions(
    conn: Connection, record_id: str, holds: Holds, *, actor: str | None = None
) -> list[ActionOffer]:
    """``EditIssue`` on an Open issue for a person who holds ``user``, ``VoidIssue`` for one who
    holds ``controller``. The envelope of an issue
    has no status, so this reads the issue's own row and not the table of ``RULES``. With an
    ``actor``, the step commands that have a step to take now (``handlers.issue_steps``)."""
    row = conn.execute(_STATE_SQL, {"id": record_id}).first()
    if row is None or row.type != ISSUE or bool(row.voided):
        return []
    status = conn.execute(_ISSUE_SQL, {"id": record_id}).scalar()
    if status != OPEN:
        return []
    offers = [ActionOffer(command="EditIssue", label="Edit")] if holds("user") else []
    if holds("controller"):
        offers.append(ActionOffer(command="VoidIssue", label="Void"))
    if actor is not None and holds("user"):
        offers += step_offers(conn, record_id, actor=actor)
    return offers


_INSTRUMENT_ACTS = actions_hook(KIT, "Instrument")
_SCOPE_SQL = text("SELECT scope FROM cur_core_record WHERE id = :id")


def instrument_actions(conn: Connection, record_id: str, holds: Holds) -> list[ActionOffer]:
    """The kit's offers. The two that take a certificate show the files they may take, or that
    there is none, and carry the default's id, so that a person never sends a file they were not
    shown."""
    offers = _INSTRUMENT_ACTS(conn, record_id, holds)
    certified = {"RecordCalibration", "FailCalibration"}
    if not certified & {o.command for o in offers}:
        return offers
    scope = str(conn.execute(_SCOPE_SQL, {"id": record_id}).scalar_one())
    files = certificates(conn, scope, record_id)
    found = default_certificate(files)
    carries: dict[str, str] = {}
    said = SAID_EARLIER if files else "No certificate attached since the last entry"
    if found is not None:
        at = datetime.fromisoformat(str(found.uploaded_at))
        said = (
            f"Certificate: {file_name(str(found.filename))}, attached by "
            f"{name_of(conn, str(found.uploaded_by))} on "
            f"{sitetime.site_day(conn, scope, at).isoformat()}"
        )
        carries["certificate"] = str(found.file_id)
    others = [f for f in files if f is not found]
    also = [f"Also attached: {file_name(str(f.filename))} ({f.file_id})" for f in others[:3]]
    if len(others) > 3:
        also.append(f"and {len(others) - 3} more")
    entries = history(conn, record_id)
    kept = kept_certificate(conn, entries[0]) if entries else None
    keeps: list[str] = []
    if kept is not None:
        name = file_name(str(kept.filename))
        keeps = [
            f"A correction of the last calibration can keep {name}: certificate {kept.file_id}"
        ]
        if found is not None:
            keeps = [
                f"This form sends {file_name(str(found.filename))}; to keep {name} in a "
                f"correction, pass certificate {kept.file_id} on the command line or the API"
            ]
    for offer in offers:
        if offer.command in certified:
            lines = [said, *also, *(keeps if offer.command == "RecordCalibration" else [])]
            offer.shows = [part for line in lines for part in wrap(line)]
            offer.carries = carries
    return offers


def offers_for(
    conn: Connection,
    record_id: str,
    holds: Holds,
    record_type: str,
    *,
    actor: str | None = None,
) -> list[ActionOffer]:
    """The rules of ``record_type`` that the record's state and the viewer's levels allow. With an
    ``actor``, Verify is withheld from the person who did the work (``may_verify``); checklists
    have no party rule and pass none."""
    row = conn.execute(_STATE_SQL, {"id": record_id}).first()
    if row is None or row.type != record_type or bool(row.voided):
        return []
    state = _INITIAL.get(str(row.type), OPEN) if row.status is None else str(row.status)
    offers = [
        ActionOffer(command=rule.command, label=rule.label)
        for rule in RULES
        if row.type in rule.record_types and state in rule.states and holds(rule.level)
    ]
    if actor is not None and record_type in _DONE_BY_SQL:
        done_by = conn.execute(_DONE_BY_SQL[record_type], {"id": record_id}).scalar()
        if not may_verify(done_by, actor):
            offers = [o for o in offers if o.command not in _VERIFY]
    return offers


__all__ = [
    "RULES",
    "Rule",
    "inspection_actions",
    "issue_actions",
    "offers_for",
    "punch_actions",
    "states_for",
]
