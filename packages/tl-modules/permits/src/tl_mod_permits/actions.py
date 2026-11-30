"""Which commands the viewer may run on a permit now: the table and the hook (ADR-0010).

``RULES`` gives each permit command its label and its access level (a test holds every level equal
to the table word of the command's access word) and takes the states in which it applies from
``guards.NEEDS``, the one table the handlers use, so the two cannot drift. The state is the one the
handlers see: ``rules.effective_state`` at the clock, so an Active permit past its ``valid_until``
is Lapsed. ``permit_actions`` is the hook the module gives ``ModuleSpec.actions``. An offer is
advice: the handler still checks who may act (the requester does not approve or issue their own
permit; the holder or a controller revalidates or hands back) and the access word when the command
runs.
``RequestPermit`` needs no record and is not an offer.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import Connection, text
from tl_core.actions import ActionOffer, Holds, Level

from tl_mod_permits import rules
from tl_mod_permits.guards import NEEDS, as_time
from tl_mod_permits.handlers import common
from tl_mod_permits.names import PERMIT, REQUESTED

_STATE_SQL = text(
    "SELECT r.type, r.status, r.voided, p.valid_until FROM cur_core_record r "
    "LEFT JOIN cur_permits_permit p ON p.id = r.id WHERE r.id = :id"
)


@dataclass(frozen=True)
class Rule:
    """One command a screen may offer: its label and its access level."""

    command: str  # the command model's class name, as in ``module.COMMANDS``
    label: str
    level: Level


RULES: tuple[Rule, ...] = (
    Rule("ApprovePermit", "Approve", "controller"),
    Rule("RejectPermit", "Reject", "controller"),
    Rule("IssuePermit", "Issue", "controller"),
    Rule("RevalidatePermit", "Revalidate", "user"),
    Rule("SuspendPermit", "Suspend", "user"),
    Rule("ResumePermit", "Resume", "controller"),
    Rule("HandBackPermit", "Hand back", "user"),
    Rule("ClosePermit", "Close", "controller"),
    Rule("CancelPermit", "Cancel", "controller"),
)


def permit_actions(conn: Connection, record_id: str, holds: Holds) -> list[ActionOffer]:
    """The commands the viewer may run on this permit now, in the order of ``RULES``."""
    row = conn.execute(_STATE_SQL, {"id": record_id}).first()
    if row is None or row.type != PERMIT or bool(row.voided):
        return []
    until = None if row.valid_until is None else as_time(row.valid_until)
    stored = REQUESTED if row.status is None else str(row.status)
    state = rules.effective_state(stored, until, common.now())
    return [
        ActionOffer(command=rule.command, label=rule.label)
        for rule in RULES
        if state in NEEDS[rule.command] and holds(rule.level)
    ]


__all__ = ["RULES", "Rule", "permit_actions"]
