"""Which commands the viewer may run on a permit now: the table and the hook (ADR-0010).

``RULES`` gives each permit command its label and its access level (a test holds every level equal
to the table word of the command's access word) and takes the states in which it applies from
``guards.NEEDS``, the one table the handlers use, so the two cannot drift. The state is the one the
handlers see, with one difference that changes nothing here: the stored state is read, so a permit
shown Lapsed is Active, and every command that takes Active takes Lapsed (``guards.NEEDS``; a test
pins it) but ``SignOnPermit``, which takes Active only and is not an offer (a person signs on in
person; ``RULES`` has no row for it). ``permit_actions`` is the hook the module gives
``ModuleSpec.actions``. An offer is advice: the handler still checks who may act (the requester
does not approve or issue their own permit; the holder or a controller revalidates or hands back)
and the access word when the command runs.
``RequestPermit`` needs no record and is not an offer. ``RevalidatePermit`` is not offered for a
one-day window (``rules.one_shift_window``): the handler refuses it.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import Connection, text
from tl_core.actions import ActionOffer, Holds, Level

from tl_mod_permits.guards import NEEDS
from tl_mod_permits.names import PERMIT, PERMIT_TABLE, REQUESTED
from tl_mod_permits.parties import is_party, may_decide
from tl_mod_permits.rules import one_shift_window

_STATE_SQL = text("SELECT type, status, voided FROM cur_core_record WHERE id = :id")
_BY_SQL = text(f"SELECT requested_by, needed_from, needed_until FROM {PERMIT_TABLE} WHERE id = :id")
_DECIDE = frozenset({"ApprovePermit", "RejectPermit", "IssuePermit"})
_PARTY = frozenset({"RevalidatePermit", "HandBackPermit"})


@dataclass(frozen=True)
class Rule:
    """One command a screen may offer: its label and its access level."""

    command: str  # the command model's class name, as in ``module.COMMANDS``
    label: str
    level: Level


#: ``SignOnPermit`` is not offered: see the module docstring.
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


def permit_actions(
    conn: Connection, record_id: str, holds: Holds, *, actor: str
) -> list[ActionOffer]:
    """The commands ``actor`` may run on this permit now, in the order of ``RULES``: the state and
    the access word as before, and the party rules of the commands that have one."""
    row = conn.execute(_STATE_SQL, {"id": record_id}).first()
    if row is None or row.type != PERMIT or bool(row.voided):
        return []
    state = REQUESTED if row.status is None else str(row.status)
    permit = conn.execute(_BY_SQL, {"id": record_id}).first()
    requested_by = None if permit is None else permit.requested_by
    one_shift = permit is not None and one_shift_window(permit.needed_from, permit.needed_until)
    controller = holds("controller")

    def party_ok(command: str) -> bool:
        if command in _DECIDE:
            return may_decide(requested_by, actor)
        if command in _PARTY:
            return is_party(requested_by, actor, controller)
        return True

    return [
        ActionOffer(command=rule.command, label=rule.label)
        for rule in RULES
        if state in NEEDS[rule.command]
        and holds(rule.level)
        and party_ok(rule.command)
        and not (one_shift and rule.command == "RevalidatePermit")
    ]


__all__ = ["RULES", "Rule", "permit_actions"]
