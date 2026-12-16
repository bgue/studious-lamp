"""The traveler as a source of earned progress, and the recompute a confirmation triggers.

Credit follows confirmation (P2-RT1 S5; ADR-0040 decision 20). For a scope item with exactly one
live traveler the earned fraction is the sum of the ``credit`` weights of its confirmed steps over
the sum of the weights of every included step that carries one. A step that is only ``done`` earns
nothing; a gate earns when its inspection is Verified with a passing result (the effective state
``confirmed``); a ``by_quantity`` step earns ``weight x min(1, confirmed / planned)`` and counts in
full when no quantity was planned. Exact ``Fraction``; the engine rounds once. Rows only: no viewer
is applied (the figure never depends on who asks), and a traveler whose route can no longer be
resolved answers ``None`` so the item falls back to the rules of credit.

``recompute_for_traveler`` is what the two confirm handlers call after ``Step.Confirmed``: the
package of the traveler's scope item gets a fresh ``IWP.ProgressRecorded`` when the figure moved.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from fractions import Fraction
from typing import Final

from sqlalchemy import Connection, text
from tl_core.ledger import Event
from tl_core.services.commands import Command
from tl_core.uow import UnitOfWork
from tl_mod_awp.handlers.progress import owner_iwp, record_progress
from tl_mod_awp.progress.engine import ScopeItemRow
from tl_mod_awp.progress.sources import SourceFigure, register_source

from tl_mod_route.errors import RouteRuleError
from tl_mod_route.names import CONFIRMED, STEP_TABLE, TRAVELER_TABLE, VOID
from tl_mod_route.readiness import TravelerRow, load_row, views_of
from tl_mod_route.route_source import route_of, specs_for

SOURCE_NAME: Final = "route.traveler"

_LIVE_SQL = text(
    f"SELECT t.id FROM {TRAVELER_TABLE} t JOIN cur_core_record r ON r.id = t.id "
    "WHERE t.subject_id = :subject AND r.voided = :voided AND COALESCE(r.status, 'Open') <> :void "
    "ORDER BY t.id"
)
_QUANTITY_SQL = text(
    f"SELECT step_key, attempt, quantity FROM {STEP_TABLE} WHERE traveler_id = :id"
)


def _decimal(value: object) -> Decimal | None:
    if value is None:
        return None
    try:
        found = Decimal(str(value))
    except InvalidOperation:
        return None
    return found if found.is_finite() else None


def _quantity_share(planned: object, confirmed: object) -> Fraction:
    """``min(1, confirmed / planned)`` of a step credited by quantity; 1 when none was planned."""
    plan = _decimal(planned)
    if plan is None or plan <= 0:
        return Fraction(1)
    done = _decimal(confirmed)
    if done is None or done <= 0:
        return Fraction(0)
    return min(Fraction(1), Fraction(done) / Fraction(plan))


def traveler_fraction(conn: Connection, traveler: TravelerRow) -> SourceFigure | None:
    """The earned figure of one traveler, or ``None`` when no included step carries credit."""
    route = route_of(traveler)
    included = {str(s["key"]) for s in traveler.steps if s.get("included")}
    planned = {str(s["key"]): s.get("quantity_planned") for s in traveler.steps}
    credited = [s for s in route.steps if s.key in included and s.credit is not None]
    total = sum((Fraction(s.credit.weight) for s in credited if s.credit), Fraction(0))
    if not credited or total == 0:
        return None
    views = {v.key: v for v in views_of(conn, traveler, specs_for(route, included))}
    quantities = {
        (str(r["step_key"]), int(r["attempt"])): r["quantity"]
        for r in conn.execute(_QUANTITY_SQL, {"id": traveler.id}).mappings()
    }
    earned = Fraction(0)
    names: list[str] = []
    for step in credited:
        credit = step.credit
        view = views.get(step.key)
        if credit is None or view is None or view.state != CONFIRMED:
            continue
        share = Fraction(1)
        if credit.by_quantity:
            share = _quantity_share(planned.get(step.key), quantities.get((step.key, view.attempt)))
        earned += Fraction(credit.weight) * share
        names.append(step.name)
    return SourceFigure(fraction=earned / total, steps=tuple(names), source=SOURCE_NAME)


class TravelerSource:
    """``ProgressSource`` of the route module: a scope item with one live traveler is its."""

    name = SOURCE_NAME

    def item_fraction(self, conn: Connection, item: ScopeItemRow) -> SourceFigure | None:
        found = (
            conn.execute(_LIVE_SQL, {"subject": item.id, "voided": False, "void": VOID})
            .scalars()
            .all()
        )
        if len(found) != 1:
            return None
        traveler = load_row(conn, str(found[0]))
        if traveler is None:
            return None
        try:
            return traveler_fraction(conn, traveler)
        except RouteRuleError:
            return None  # the route is gone or changed: the rules of credit stand


TRAVELER_SOURCE: Final = TravelerSource()


def register() -> None:
    """Register the traveler as a progress source (idempotent: the name replaces itself)."""
    register_source(TRAVELER_SOURCE)


def recompute_for_traveler(uow: UnitOfWork, cmd: Command, traveler_id: str) -> list[Event]:
    """Record the figure of the package of the traveler's scope item; ``[]`` when it is in none or
    the figure did not move. Derived data: the scope-item moves write it the same way."""
    traveler = load_row(uow.conn(), traveler_id)
    if traveler is None:
        return []
    iwp_id = owner_iwp(uow, traveler.subject_id)
    if iwp_id is None:
        return []
    return record_progress(uow, cmd, iwp_id)


__all__ = ["SOURCE_NAME", "TRAVELER_SOURCE", "TravelerSource", "recompute_for_traveler", "register"]
