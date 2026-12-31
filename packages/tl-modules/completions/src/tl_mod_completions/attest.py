"""What a certificate signature covered (ADR-0090 d6, Q19, Q42): counts and a fingerprint.

The fingerprint is over every member tag, the steps of each counted member's ITR traveler with
their newest fact and check sheet, and the fact and sheet of the signed step. Of a sheet it says
which one it is and whether it still stands as it was recorded: accepting it changes nothing, and
the sheet of a waived step is not asked, as the holds do not ask it (Q41). Items, clocks, the reader
and the signed step's own state are left out. It covers the counts, so the same code means the same
counts. No tag number or answer is copied.

The code holds no attempt number: the ``seen`` fact ids bind a confirm to its attempt. A step
signed with no record gives the same code again after a withdrawal when nothing else changed; a
step recorded again has a new fact, so a new code.

Every read is the lowest viewer's, whoever asks (Q33).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from typing import Any

from sqlalchemy import Connection
from tl_core import confidentiality
from tl_core.modules import ModuleHookError
from tl_mod_route.names import CONFIRMED, WAIVED

from tl_mod_completions import holds
from tl_mod_completions import members as tagged


def attest(conn: Connection, system_id: str, step_key: str) -> dict[str, Any]:
    """``TravelerSubject.attest``: ``{"hash", "counts"}``; ``ModuleHookError`` when the lowest
    viewer cannot read the subsystem or its turnover traveler."""
    found = covered(conn, system_id, step_key)
    if found is None:
        raise ModuleHookError(holds.MSG_UNREAD)
    return found


def covered(conn: Connection, system_id: str, step_key: str) -> dict[str, Any] | None:
    """``attest``, or ``None`` where it raises: also when a check sheet it would speak of is hidden
    from the lowest viewer."""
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
        steps = [s for t in travelers for s in t.steps]
        attempt = next((s.attempt for s in own.steps if s.key == step_key), 0)
        signed = records.get((own.traveler_id, step_key, attempt))
        asked = [
            records.get((t.traveler_id, s.key, s.attempt))
            for t in travelers
            for s in t.steps
            if s.state != WAIVED
        ]
        ended = _ended(conn, [signed, *asked])
        if ended is None:
            return None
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
                lines.append([step.key, step.attempt, step.state, fact, sheet, ended.get(fact)])
            route = None if traveler.route is None else traveler.route.id
            walked.append([one.member.tag_id, traveler.traveler_id, traveler.package, route, lines])
        document = {
            "members": sorted(
                ([p.member.tag_id, p.member.class_code or "", p.state] for p in plan),
                key=lambda m: m[0],
            ),
            "travelers": sorted(walked, key=lambda t: t[0]),
            "turnover": None
            if signed is None
            else [signed.event_id, signed.sheet, ended.get(signed.event_id)],
            "counts": counts,
        }
        canonical = json.dumps(document, sort_keys=True, separators=(",", ":"))
        return {"hash": hashlib.sha256(canonical.encode()).hexdigest(), "counts": counts}


def _ended(
    conn: Connection, records: Iterable[holds.Recorded | None]
) -> dict[str | None, bool] | None:
    """Fact id to whether its check sheet no longer stands as recorded, for the facts that name one;
    ``None`` when a sheet is hidden."""
    named = [(r.event_id, r.sheet, r.seq) for r in records if r is not None and r.sheet is not None]
    sheets = sorted({sheet for _, sheet, _ in named})
    if confidentiality.hidden_among(conn, sheets, confidentiality.LOWEST):
        return None
    states = holds.sheet_states(conn, sheets)
    return {fact: holds.sheet_ended(*states[sheet], seq) for fact, sheet, seq in named}
