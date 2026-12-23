"""Scaffold's real rules on the module kit: what no declaration can say (ADR-0046).

Access, visibility, state, version and the closed state are the engine's. The refusals a rule
raises are ``ctx.errors.rule`` (the module passes its own classes) and ``DismantleRefused``.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import Connection, text
from tl_core import confidentiality, sitetime
from tl_core.kit.hooks import CommandHooks, Ctx, KitHooks, Step
from tl_core.ledger import iso_utc
from tl_core.services.records import create_module_record
from tl_core.settings.layers import project_of_scope
from tl_core.settings.resolver import value_of
from tl_mod_requisitions import api as requisitions_api

from tl_mod_scaffold import rules
from tl_mod_scaffold.errors import DismantleRefused
from tl_mod_scaffold.names import (
    ERECTING_STATE,
    FAIL,
    GREEN,
    IN_USE,
    INSPECTED_STATE,
    INSPECTION,
    INTERVAL_SETTING,
    IWP_INITIAL,
    IWP_TYPE,
    MODIFIED,
    MODIFY,
    PASS,
    REQUEST_REGISTERABLE,
    REQUEST_TABLE,
    REQUIRES,
    SCAFFOLD_TABLE,
    T_MODIFY,
    T_PASS,
)

MSG_REQUEST_STATE = "a scaffold needs an approved scaffold request"
MSG_ONE_PER_REQUEST = "that scaffold request already has a scaffold"
MSG_NOT_GREEN = "a scaffold is released only with a green tag"
#: What the kit says of a removed scaffold (``closed`` in ``kit.yaml``).
MSG_REMOVED = "a removed scaffold accepts no further change"
MSG_FAILED_INSPECTION = "failed inspection"
MSG_INTERVAL = "the inspection interval setting must be 1 to 90 days"
MSG_FUTURE = "the time is in the future"
MSG_BEFORE_RAISED = "the time is before the day the scaffold was registered"

_ONE_SQL = text(f"SELECT 1 FROM {SCAFFOLD_TABLE} WHERE request_id = :request")
_REQUEST_SQL = text(
    f"SELECT for_record_id, elevation, gridline, load_class FROM {REQUEST_TABLE} WHERE id = :id"
)
_REQUIRING_SQL = text(
    "SELECT cr.id, cr.key, COALESCE(cr.status, :initial) AS state FROM cur_links l "
    "JOIN cur_core_record cr ON cr.id = l.from_id "
    "WHERE l.scope = :scope AND l.relation = :relation AND l.to_id = :scaffold "
    "AND l.status <> 'retracted' AND cr.type = :iwp AND cr.voided = :no "
    "ORDER BY cr.key, cr.id"
)


def _interval_days(ctx: Ctx[Any]) -> int:
    """Days between inspections: the project's ``scaffold.inspection.interval_days``."""
    days = int(value_of(ctx.conn, INTERVAL_SETTING, project=project_of_scope(ctx.cmd.scope)))
    if not 1 <= days <= 90:
        raise ctx.errors.rule(MSG_INTERVAL)
    return days


def _check_register(ctx: Ctx[Any]) -> None:
    request = ctx.refs["request_id"]
    if request.state not in REQUEST_REGISTERABLE:
        raise ctx.errors.rule(MSG_REQUEST_STATE)
    if ctx.conn.execute(_ONE_SQL, {"request": request.id}).first() is not None:
        raise ctx.errors.rule(MSG_ONE_PER_REQUEST)


def _prepare_register(ctx: Ctx[Any]) -> Step:
    """The request's elevation, gridline, load class and subject are copied."""
    request = ctx.refs["request_id"]
    found = ctx.conn.execute(_REQUEST_SQL, {"id": request.id}).mappings().first()
    if found is None:
        raise LookupError(f"no scaffold request row for {request.id}")
    return Step(values=dict(found))


def _prepare_erect(ctx: Ctx[Any]) -> Step:
    """The first inspection falls due one interval after today, the day on the site."""
    today = sitetime.site_day(ctx.conn, ctx.cmd.scope, ctx.now)
    return Step(values={"next_due_on": rules.next_due(today, _interval_days(ctx)).isoformat()})


def _inspection(ctx: Ctx[Any], result: str) -> tuple[Step, dict[str, Any]]:
    """Make the inspection record and work out the tag and the days. ``at`` is now when not given,
    never in the future and never before the day the scaffold was registered. The inspection is
    dated by the day on the site; the registration guard compares two UTC days."""
    moment = ctx.now if ctx.cmd.at is None else ctx.cmd.at
    if moment > ctx.now:
        raise ctx.errors.rule(MSG_FUTURE)
    at = iso_utc(moment)
    if at[:10] < ctx.on.created_on:
        raise ctx.errors.rule(MSG_BEFORE_RAISED)
    day = sitetime.site_day(ctx.conn, ctx.cmd.scope, moment)
    inspected_on = day.isoformat()
    due = rules.next_due(day, _interval_days(ctx))
    made = create_module_record(
        ctx.uow,
        ctx.cmd,
        record_type=INSPECTION,
        title=f"Inspection of {ctx.on.key}",
        description=None,
        key=None,
    )
    values: dict[str, Any] = {
        "inspection_id": made.stream_id,
        "tag": rules.tag_for(result),
        "inspected_on": inspected_on,
        "next_due_on": due.isoformat(),
        "at": at,
    }
    return Step(made=tuple(made.events)), values


def _prepare_inspect(ctx: Ctx[Any]) -> Step:
    """A conditional or failed inspection; a fail on a standing scaffold also does ``modify``."""
    step, values = _inspection(ctx, ctx.cmd.result)
    if ctx.cmd.result == FAIL and ctx.on.state in (INSPECTED_STATE, IN_USE):
        return Step(
            values=values,
            made=step.made,
            more_events=((MODIFIED, {"reason": MSG_FAILED_INSPECTION}),),
            transition=T_MODIFY,
        )
    return Step(values=values, made=step.made)


def _prepare_green(ctx: Ctx[Any]) -> Step:
    """A passed inspection; from Erecting or Modify the scaffold also does ``pass``."""
    step, values = _inspection(ctx, PASS)
    return Step(
        values={**values, "result": PASS},
        made=step.made,
        transition=T_PASS if ctx.on.state in (ERECTING_STATE, MODIFY) else None,
    )


def _check_release(ctx: Ctx[Any]) -> None:
    if ctx.on.row["tag"] != GREEN:
        raise ctx.errors.rule(MSG_NOT_GREEN)


def _hidden(conn: Connection, record_ids: list[str]) -> set[str]:
    """The ids among ``record_ids`` the actor (the ambient viewer) may not read."""
    return confidentiality.hidden_among(conn, record_ids)


def dismantle_inputs(
    conn: Connection, scope: str, scaffold_id: str, request_id: str
) -> tuple[dict[str, str], list[str], list[str]]:
    """What ``rules.dismantle_blockers`` takes: the states of the visible work packages with a live
    ``requires`` link to this scaffold, the states of the hidden ones (counted, never named), and
    the keys of the other open scaffold requests of those packages, read as the lowest viewer."""
    rows = conn.execute(
        _REQUIRING_SQL,
        {
            "initial": IWP_INITIAL,
            "scope": scope,
            "relation": REQUIRES,
            "scaffold": scaffold_id,
            "iwp": IWP_TYPE,
            "no": False,
        },
    ).all()
    hidden = _hidden(conn, [str(r.id) for r in rows])
    states: dict[str, str] = {}
    hidden_states: list[str] = []
    requests: set[str] = set()
    for r in rows:
        if str(r.id) in hidden:
            hidden_states.append(str(r.state))
        else:
            states[str(r.key)] = str(r.state)
        for found in requisitions_api.open_requisitions_for(
            conn, str(r.id), kinds=["scaffold"], viewer=confidentiality.LOWEST
        ):
            if found.id != request_id:
                requests.add(found.key)
    return states, sorted(requests), hidden_states


def _check_dismantle(ctx: Ctx[Any]) -> None:
    states, requests, hidden_states = dismantle_inputs(
        ctx.conn, ctx.cmd.scope, ctx.on.id, str(ctx.on.row["request_id"])
    )
    reasons = rules.dismantle_blockers(states, requests, hidden_states)
    if reasons:
        raise DismantleRefused("; ".join(reasons))


HOOKS = KitHooks(
    commands={
        "RegisterScaffold": CommandHooks(check=_check_register, prepare=_prepare_register),
        "ErectScaffold": CommandHooks(prepare=_prepare_erect),
        "InspectScaffold": CommandHooks(prepare=_prepare_inspect),
        "TagScaffoldGreen": CommandHooks(prepare=_prepare_green),
        "ReleaseScaffold": CommandHooks(check=_check_release),
        "DismantleScaffold": CommandHooks(check=_check_dismantle),
    }
)
