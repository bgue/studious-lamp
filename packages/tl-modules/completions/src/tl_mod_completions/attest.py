"""What a certificate signature covered (ADR-0090 d6, Q19, Q42): counts and a fingerprint.

The fingerprint is over every member tag, the steps of each counted member's ITR traveler with
their newest fact and check sheet, and the fact and sheet of the signed step. Items, clocks, the
reader and the signed step's own state are left out. It covers the counts, so the same code means
the same counts. No tag number or answer is copied.

The code holds no attempt number: the ``seen`` fact ids bind a confirm to its attempt. A step
signed with no record gives the same code again after a withdrawal when nothing else changed; a
step recorded again has a new fact, so a new code.

Every read is the lowest viewer's, whoever asks (Q33).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from typing import Any, Final

from sqlalchemy import Connection
from tl_core import confidentiality
from tl_core.modules import ModuleHookError
from tl_mod_route.names import CONFIRMED, WAIVED

from tl_mod_completions import holds
from tl_mod_completions import members as tagged

_UNREAD_SHEET: Final = "unread"


def attest(conn: Connection, system_id: str, step_key: str) -> dict[str, Any]:
    """``TravelerSubject.attest``: ``{"hash", "counts"}``; ``ModuleHookError`` when the lowest
    viewer cannot read the subsystem or its turnover traveler."""
    found = covered(conn, system_id, step_key)
    if found is None:
        raise ModuleHookError(holds.MSG_UNREAD)
    return found


def covered(conn: Connection, system_id: str, step_key: str) -> dict[str, Any] | None:
    """``attest``, or ``None`` where it raises."""
    with confidentiality.use_viewer(confidentiality.LOWEST):
        system = holds.systems_of(conn, [system_id]).get(system_id)
        own = tagged.travelers_of(conn, [system_id]).get(system_id)
        if system is None or own is None:
            return None
        members = tagged.members_of(conn, [system_id])[system_id]
        live = tagged.travelers_of(conn, [m.tag_id for m in members])
        plan = tagged.planned(members, live, tagged.itr_routes(system[0], strict=True))
        counted = [p for p in plan if p.state in holds.COUNTED and p.traveler is not None]
        travelers = [p.traveler for p in counted if p.traveler is not None]
        ids = [t.traveler_id for t in travelers]
        records = holds.newest_records(conn, [*ids, own.traveler_id])
        states = _sheet_states(conn, records, ids)
        steps = [s for t in travelers for s in t.steps]
        counts = {
            "tags": len(plan),
            "tags_without_itr": sum(p.state == "no_route" for p in plan),
            "itr_travelers": len(travelers),
            "itr_steps_confirmed": sum(s.state == CONFIRMED for s in steps),
            "itr_steps_waived": sum(s.state == WAIVED for s in steps),
        }
        walked: list[list[Any]] = []
        for one in counted:
            assert one.traveler is not None
            traveler = one.traveler
            lines: list[list[Any]] = []
            for step in sorted(traveler.steps, key=lambda s: s.key):
                record = records.get((traveler.traveler_id, step.key, step.attempt))
                fact = None if record is None else record.event_id
                sheet = None if record is None else record.sheet
                status: Any = None
                if record is not None and sheet is not None:
                    found = states.get(sheet)  # ``None``: hidden, so not read
                    status = (
                        _UNREAD_SHEET
                        if found is None
                        else [found[0], holds.sheet_ended(*found, record.seq)]
                    )
                lines.append([step.key, step.attempt, step.state, fact, sheet, status])
            route = None if traveler.route is None else traveler.route.id
            walked.append([one.member.tag_id, traveler.traveler_id, traveler.package, route, lines])
        attempt = next((s.attempt for s in own.steps if s.key == step_key), 0)
        signed = records.get((own.traveler_id, step_key, attempt))
        document = {
            "members": sorted(
                ([p.member.tag_id, p.member.class_code or "", p.state] for p in plan),
                key=lambda m: m[0],
            ),
            "travelers": sorted(walked, key=lambda t: t[0]),
            "turnover": None if signed is None else [signed.event_id, signed.sheet],
            "counts": counts,
        }
        canonical = json.dumps(document, sort_keys=True, separators=(",", ":"))
        return {"hash": hashlib.sha256(canonical.encode()).hexdigest(), "counts": counts}


def _sheet_states(
    conn: Connection,
    records: dict[tuple[str, str, int], holds.Recorded],
    travelers: Sequence[str],
) -> dict[str, tuple[str | None, int]]:
    """The state of each sheet the travelers' records name; a hidden one is not read."""
    wanted = set(travelers)
    sheets = {r.sheet for (t, _, _), r in records.items() if t in wanted and r.sheet is not None}
    hidden = confidentiality.hidden_among(conn, sorted(sheets), confidentiality.LOWEST)
    return holds.sheet_states(conn, sorted(sheets - hidden))
