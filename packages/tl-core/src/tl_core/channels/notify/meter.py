"""The meter: units and cost per project, month and kind (``ch_meter``; ADR-0037 d13, d16).

Units come from ``segments(body, kind)`` of ``tl_core.channels.limits``, never from an adapter's
receipt (the fake SMS counts an accented letter on its own). A non-safety notice stops at the
volume cap or the spend cap; a safety notice is exempt and still counted. ``usd_micro`` is
millionths of a US dollar; the project is the scope text (``project:<id>``).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import Connection, text

from tl_core.channels.limits import alert_crossed, allows, cap_state
from tl_core.channels.notify.caps import MICRO, Limits


@dataclass(frozen=True)
class Used:
    units: int
    usd_micro: int


def cost_micro(units: int, price: Decimal) -> int:
    """What ``units`` cost at ``price`` US dollars each, in millionths, rounded half up."""
    return int((Decimal(units) * price * MICRO).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def used(conn: Connection, project: str, month: str) -> Used:
    """Units and cost of the month over every kind."""
    row = conn.execute(
        text(
            "SELECT COALESCE(SUM(units), 0) AS u, COALESCE(SUM(usd_micro), 0) AS c "
            "FROM ch_meter WHERE project = :p AND month = :m"
        ),
        {"p": project, "m": month},
    ).one()
    return Used(int(row.u), int(row.c))


def allow(
    conn: Connection,
    limits: Limits,
    project: str,
    month: str,
    *,
    units: int,
    usd_micro: int,
    safety: bool,
) -> bool:
    """The budget hook: whether a send of ``units`` may go, by the volume and the spend caps."""
    now = used(conn, project, month)
    pct = limits.alert_percent
    volume = cap_state(now.units, limits.volume_cap, pct)
    spend = cap_state(now.usd_micro, limits.spend_cap_micro, pct)
    return allows(volume, units, safety=safety) and allows(spend, usd_micro, safety=safety)


def record(
    conn: Connection,
    limits: Limits,
    project: str,
    month: str,
    kind: str,
    *,
    units: int,
    usd_micro: int,
) -> list[str]:
    """Count a send. Returns the alerts it crossed: ``volume`` and ``spend``, each once."""
    before = used(conn, project, month)
    pct = limits.alert_percent
    crossed: list[str] = []
    if alert_crossed(before.units, units, limits.volume_cap, pct):
        crossed.append("volume")
    if alert_crossed(before.usd_micro, usd_micro, limits.spend_cap_micro, pct):
        crossed.append("spend")
    params = {"p": project, "m": month, "k": kind, "u": units, "c": usd_micro}
    done = conn.execute(
        text(
            "UPDATE ch_meter SET units = units + :u, usd_micro = usd_micro + :c "
            "WHERE project = :p AND month = :m AND kind = :k"
        ),
        params,
    )
    if done.rowcount == 0:
        conn.execute(
            text(
                "INSERT INTO ch_meter (project, month, kind, units, usd_micro) "
                "VALUES (:p, :m, :k, :u, :c)"
            ),
            params,
        )
    return crossed


def unrecord(
    conn: Connection, project: str, month: str, kind: str, *, units: int, usd_micro: int
) -> None:
    """Take back a count whose send did not go out (it was counted before the send, F1)."""
    conn.execute(
        text(
            "UPDATE ch_meter SET units = units - :u, usd_micro = usd_micro - :c "
            "WHERE project = :p AND month = :m AND kind = :k"
        ),
        {"p": project, "m": month, "k": kind, "u": units, "c": usd_micro},
    )
