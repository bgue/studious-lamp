"""The company's counts for ``tl channel status`` (P2-FIELD T11): plain functions of a connection.

Only an admin reads them (``is_admin``, the same refusal as ``all_bindings``). The SQL counts by
binding state, by notice class and state, by kind for units, and sums the spend. It never selects
a notice's record columns: a count names no record (ADR, D4). The month is ``YYYY-MM``, the format
``ch_meter.month`` is documented with (``ops.yaml``); a notice's ``created_at`` is an ISO-8601 UTC
timestamp, so its month is the prefix ``YYYY-MM-``.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import Connection, text
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import holder_for_actor
from tl_core.settings.resolver import value_of

from tl_mod_channel.handlers import texts
from tl_mod_channel.handlers.common import is_admin

VOLUME_CAP_KEY = "channel.volume.monthly_cap_units"
SPEND_CAP_KEY = "channel.spend.monthly_cap_usd"

BINDING_COUNT_SQL = "SELECT state, COUNT(*) AS n FROM cur_channel_binding GROUP BY state"
NOTICE_COUNT_SQL = (
    'SELECT "class" AS notice_class, state, COUNT(*) AS n FROM ch_notice '
    'WHERE created_at LIKE :prefix GROUP BY "class", state'
)
UNITS_SQL = "SELECT kind, SUM(units) AS units FROM ch_meter WHERE month = :month GROUP BY kind"
SPEND_SQL = "SELECT SUM(usd_micro) AS usd_micro FROM ch_meter WHERE month = :month"


@dataclass(frozen=True)
class Status:
    month: str
    #: active, notices_only, pending, ended: each present, zero when absent.
    bindings: dict[str, int]
    #: (class, state, n), sorted, only the pairs present.
    notices: list[tuple[str, str, int]]
    #: (kind, units), sorted by kind, only the kinds present.
    units: list[tuple[str, int]]
    spend_micro: int
    volume_cap: int | None
    spend_cap: Decimal | None


def _cap(conn: Connection, key: str) -> object:
    return value_of(conn, key)


def status(conn: Connection, actor: str, month: str) -> Status:
    """The counts of ``month`` (``YYYY-MM``). Refused unless ``actor`` is an admin."""
    if not is_admin(conn, holder_for_actor(conn, actor)):
        raise ForbiddenError(texts.MSG_WHO)
    bindings = {"active": 0, "notices_only": 0, "pending": 0, "ended": 0}
    for row in conn.execute(text(BINDING_COUNT_SQL)).all():
        bindings[str(row.state)] = int(row.n)
    notices = sorted(
        (str(r.notice_class), str(r.state), int(r.n))
        for r in conn.execute(text(NOTICE_COUNT_SQL), {"prefix": f"{month}-%"}).all()
    )
    units = sorted(
        (str(r.kind), int(r.units or 0))
        for r in conn.execute(text(UNITS_SQL), {"month": month}).all()
    )
    spend = conn.execute(text(SPEND_SQL), {"month": month}).one().usd_micro
    volume_cap = _cap(conn, VOLUME_CAP_KEY)
    spend_cap = _cap(conn, SPEND_CAP_KEY)
    return Status(
        month=month,
        bindings=bindings,
        notices=notices,
        units=units,
        spend_micro=int(spend or 0),
        volume_cap=None if volume_cap is None else int(volume_cap),  # type: ignore[call-overload]
        spend_cap=None if spend_cap is None else Decimal(str(spend_cap)),
    )


def dollars(micro: int) -> str:
    """Millionths of a dollar as ``1.50``: two decimals."""
    return f"{Decimal(micro) / Decimal(1_000_000):.2f}"
