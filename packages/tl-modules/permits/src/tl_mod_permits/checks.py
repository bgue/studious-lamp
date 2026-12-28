"""The readiness check ``permits_planned`` (P2-PTW-S4; permits design section 6).

Found through the entry point ``throughline.readiness_checks``; the entry point's callable takes no
argument and returns the check. For one IWP it reads the permits that name it
(``cur_permits_permit.for_record_id``) and answers:

* ``n_a``: no permit counts and ``permits.required_for_iwp`` is off;
* ``blocked``: the setting is on and no permit counts; or a permit is Rejected, Suspended or Lapsed
  and no other live permit of its type exists for the IWP;
* ``pending``: a permit is Requested, or a counted permit is not yet Approved or Active (a
  Suspended or Lapsed one covered by a live permit of its type, or one Handed back);
* ``ok``: every counted permit is Approved or Active and not Lapsed.

A Cancelled, Closed or Rejected permit counts in neither number. A live permit is Requested,
Approved or Active and not Lapsed.

The moment a permit is judged at comes from the check's clock (``now``). When ``today`` is not
later than the UTC date of ``now`` (the job's "as of now", and any past day) it is ``now``. For a
later ``today`` (a plan day) it is the start of the first shift of that day on the site, and never
before ``now``. Lapsed is an Active permit that no longer runs then (``rules.effective_state``), or
a Requested or Approved one that can no longer be issued (the last shift starting on
``needed_until`` has ended by then). The check is read-only, takes no viewer (a job runs it) and
answers with keys and counts only, never a description or a holder. A failed read is ``unknown``
with a fixed detail.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import Connection, text
from tl_core import util
from tl_core.readiness import (
    MAX_RESOLVE_VIA,
    CheckResult,
    IwpFacts,
    ReadinessCheck,
    RecordRef,
    facts_fingerprint,
)
from tl_core.readiness.types import CheckState
from tl_core.settings.layers import project_of_scope
from tl_core.settings.resolver import value_of

from tl_mod_permits import rules
from tl_mod_permits.names import (
    ACTIVE,
    APPROVED,
    CANCELLED,
    CLOSED,
    LAPSED,
    PERMIT,
    PERMIT_TABLE,
    REJECTED,
    REQUESTED,
    SUSPENDED,
)
from tl_mod_permits.shifts import window_end

NAME = "permits_planned"
VERSION = "3"
SETTING = "permits.required_for_iwp"
NO_PERMITS = "no permit is planned for this work package"
REQUIRED_NONE = "a permit is required and none is planned"
UNKNOWN = "the permits of this work package could not be read"
MAX_ROWS = 1000
_OUT = frozenset({CANCELLED, CLOSED, REJECTED})
_PROBLEM = frozenset({REJECTED, SUSPENDED, LAPSED})
_LIVE = frozenset({REQUESTED, APPROVED, ACTIVE})
_GOOD = frozenset({APPROVED, ACTIVE})

#: The IWP's permits (one read-only statement); a permit with no transition yet is Requested.
_SQL = text(
    f"SELECT p.id, r.key, p.permit_kind, COALESCE(w.state, '{REQUESTED}') AS state, p.valid_until, "
    "p.needed_until "
    f"FROM {PERMIT_TABLE} p JOIN cur_core_record r ON r.id = p.id "
    "LEFT JOIN cur_workflow_state w ON w.record_id = p.id "
    "WHERE p.for_record_id = :iwp AND p.scope = :scope AND r.voided = :no "
    "ORDER BY r.key, r.id LIMIT :limit"
)


def _result(
    state: CheckState,
    detail: str,
    resolve: list[RecordRef] | None = None,
    ok: int | None = None,
    total: int | None = None,
    facts: str | None = None,
) -> CheckResult:
    return CheckResult(
        name=NAME,
        version=VERSION,
        state=state,
        detail=detail,
        resolve_via=(resolve or [])[:MAX_RESOLVE_VIA],
        count_ok=ok,
        count_total=total,
        facts=facts,
    )


def _ref(row: dict[str, Any]) -> RecordRef:
    return RecordRef(record_id=str(row["id"]), record_type=PERMIT, key=str(row["key"]))


def _when(value: Any) -> datetime | None:
    if value is None:
        return None
    moment = datetime.fromisoformat(str(value))
    return moment if moment.tzinfo is not None else moment.replace(tzinfo=UTC)


def _judged(conn: Connection, scope: str, today: date, now: datetime) -> datetime:
    """The moment the permits are judged at (see the module docstring)."""
    if now.utcoffset() is None:
        raise ValueError("the clock must give a timezone-aware datetime")
    if today <= now.astimezone(UTC).date():
        return now
    return max(now, window_end(conn, scope, today - timedelta(days=1)))


def _shown(conn: Connection, scope: str, raw: Any, at: datetime) -> dict[str, Any]:
    """The row with its state as shown at ``at`` (Lapsed derived, never stored)."""
    row = dict(raw)
    state = rules.effective_state(str(raw["state"]), _when(raw["valid_until"]), at)
    if state in (REQUESTED, APPROVED) and raw["needed_until"]:
        if at >= window_end(conn, scope, date.fromisoformat(str(raw["needed_until"]))):
            state = LAPSED
    row["state"] = state
    return row


def _answer(conn: Connection, iwp: IwpFacts, today: date, now: datetime) -> CheckResult:
    at = _judged(conn, iwp.scope, today, now)
    params = {"iwp": iwp.record_id, "scope": iwp.scope, "no": False, "limit": MAX_ROWS + 1}
    raws = conn.execute(_SQL, params).mappings().all()
    if len(raws) > MAX_ROWS:
        return _result("unknown", UNKNOWN)
    rows = [_shown(conn, iwp.scope, raw, at) for raw in raws]
    counted = [r for r in rows if r["state"] not in _OUT]
    live_types = {r["permit_kind"] for r in rows if r["state"] in _LIVE and r["state"] != LAPSED}
    blocking = [r for r in rows if r["state"] in _PROBLEM and r["permit_kind"] not in live_types]
    required = bool(value_of(conn, SETTING, project=project_of_scope(iwp.scope)))
    total = len(counted)
    ok = sum(1 for r in counted if r["state"] in _GOOD)
    if not counted and not blocking:
        if required:
            return _result(
                "blocked", REQUIRED_NONE, facts=facts_fingerprint(("required", required))
            )
        return _result("n_a", NO_PERMITS)
    detail = f"{ok}/{total} permits approved or active"
    requested = [r for r in counted if r["state"] == REQUESTED]
    other = [r for r in counted if r["state"] not in _GOOD and r["state"] != REQUESTED]
    if blocking:
        detail += f"; {len(blocking)} rejected, suspended or lapsed with no live permit of its type"
        # a blocked answer covers everything that keeps the check from ok, and counts it
        if requested:
            detail += f"; {len(requested)} awaiting approval"
        if more := [r for r in other if r not in blocking]:
            detail += f"; {len(more)} not in force"
        behind = {str(r["id"]): r for r in [*blocking, *requested, *other]}
        facts = facts_fingerprint(
            ("required", required),
            *(
                (rid, str(r["permit_kind"]), str(r["state"]))
                + (str(r["valid_until"]), str(r["needed_until"]))
                for rid, r in behind.items()
            ),
        )
        return _result("blocked", detail, [_ref(r) for r in blocking], ok, total, facts)
    if requested:
        detail += f"; {len(requested)} awaiting approval"
        return _result("pending", detail, [_ref(r) for r in requested], ok, total)
    if other:
        detail += f"; {len(other)} not in force"
        return _result("pending", detail, [_ref(r) for r in other], ok, total)
    return _result("ok", detail, ok=ok, total=total)


class PermitsPlanned:
    """The permits the IWP needs are requested, approved and in force."""

    name: str = NAME
    version: str = VERSION
    watches: frozenset[str] = frozenset({PERMIT})

    def __init__(self, clock: Callable[[], datetime] | None = None) -> None:
        self._clock = clock

    def evaluate(self, conn: Connection, iwp: IwpFacts, today: date) -> CheckResult:
        """Answer for one IWP as of ``today``. A permit is judged at the clock's ``now``, or, for a
        ``today`` after the UTC date of ``now``, at the start of that day's first shift on the site
        (never before ``now``); the clock is read at each call."""
        try:
            now = util.utcnow() if self._clock is None else self._clock()
            return _answer(conn, iwp, today, now)
        except Exception:  # noqa: BLE001  (a bad read answers unknown; the check never raises)
            return _result("unknown", UNKNOWN)


def permits_planned() -> ReadinessCheck:
    """The entry point of ``throughline.readiness_checks``: a zero-argument callable."""
    return PermitsPlanned()
