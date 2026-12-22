"""The limits a notice is judged against: settings read on every batch, counts from ``ch_notice``.

``Limits`` reads the settings of a project once for one decision. The two ``json`` settings an
admin can set badly (``channel.quiet_hours``, ``channel.spend.price_per_unit``) go through the
parsers of ``tl_core.channels.limits`` on every read: a ``LimitsError`` falls back to the safe side
(quiet hours to ``DEFAULT_QUIET``, held and not off; the price to 0), logs the setting key and
never the value, and lands in ``fallbacks`` so the caller can show an admin one feed line.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any, Final
from zoneinfo import ZoneInfo

from sqlalchemy import Connection, text

from tl_core.channels.limits import (
    DEFAULT_QUIET,
    LimitsError,
    QuietWindow,
    parse_price,
    parse_quiet_hours,
)
from tl_core.settings.resolver import value_of

log = logging.getLogger(__name__)

KEY_PER_DAY: Final = "channel.notices.per_person_per_day"
KEY_SAFETY_PER_DAY: Final = "channel.notices.safety_per_person_per_day"
KEY_RECORD_WINDOW: Final = "channel.notices.record_window_minutes"
KEY_DEDUPE_HOURS: Final = "channel.inbound_dedupe_hours"
KEY_QUIET: Final = "channel.quiet_hours"
KEY_PRICE: Final = "channel.spend.price_per_unit"
KEY_SPEND_CAP: Final = "channel.spend.monthly_cap_usd"
KEY_ALERT: Final = "channel.spend.alert_percent"
KEY_VOLUME_CAP: Final = "channel.volume.monthly_cap_units"
KEY_KILL: Final = "channel.kill_switch"
MICRO: Final = 1_000_000
#: The states of a notice that count against a cap (a feed-only or failed one does not).
_COUNTED = "('queued', 'held', 'sent', 'delivered')"


def project_of(scope: str) -> str | None:
    """The bare project id of a ``project:<id>`` scope; ``None`` for the company."""
    return scope.removeprefix("project:") if scope.startswith("project:") else None


def killed(conn: Connection, scope: str | None = None) -> bool:
    """``channel.kill_switch`` as the company or the project (``scope``) sets it, read now."""
    project = None if scope is None else project_of(scope)
    return value_of(conn, KEY_KILL, project=project) is True


class Limits:
    """The settings of one project, as one decision reads them."""

    def __init__(self, conn: Connection, scope: str) -> None:
        self._conn = conn
        self._project = project_of(scope)
        self.fallbacks: list[str] = []

    def _value(self, key: str) -> Any:
        return value_of(self._conn, key, project=self._project)

    def number(self, key: str) -> int:
        return int(self._value(key))

    @property
    def alert_percent(self) -> int:
        return self.number(KEY_ALERT)

    @property
    def volume_cap(self) -> int:
        return self.number(KEY_VOLUME_CAP)

    @property
    def spend_cap_micro(self) -> int:
        return int(Decimal(str(self._value(KEY_SPEND_CAP))) * MICRO)

    def _fell_back(self, key: str) -> None:
        if key not in self.fallbacks:
            self.fallbacks.append(key)
        log.warning("setting %s is not usable; the safe fallback applies", key)

    def quiet(self, kind: str) -> QuietWindow | None:
        try:
            return parse_quiet_hours(self._value(KEY_QUIET), kind)
        except LimitsError:
            self._fell_back(KEY_QUIET)
            return DEFAULT_QUIET  # held, not off: the safer side for a person at night

    def price(self, adapter: str) -> Decimal:
        try:
            return parse_price(self._value(KEY_PRICE), adapter)
        except LimitsError:
            self._fell_back(KEY_PRICE)
            return Decimal(0)


def as_time(value: Any) -> datetime:
    """A stored time (text or datetime) as an aware UTC datetime."""
    moment = value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
    return moment if moment.tzinfo is not None else moment.replace(tzinfo=UTC)


def day_start(now: datetime, zone: str) -> datetime:
    """The start of the person's local day (the project zone), as a UTC instant."""
    local = now.astimezone(ZoneInfo(zone))
    midnight = datetime.combine(local.date(), datetime.min.time(), tzinfo=ZoneInfo(zone))
    return midnight.astimezone(UTC)


#: ``ch_notice.record_key`` of a stop-work question that was only asked again: it uses no cap.
ASKED_AGAIN = "asked-again"


def notices_since(
    conn: Connection,
    account: str,
    kind: str,
    since: datetime,
    *,
    safety_only: bool = False,
    exclude: str | None = None,
) -> int:
    """How many notices (queued, held or sent) the account has on ``kind`` since ``since``.

    ``exclude`` is a notice id left out (a held notice being released does not count itself).
    """
    extra = " AND n.class = 'safety'" if safety_only else ""
    extra += " AND n.notice_id <> :x" if exclude is not None else ""
    extra += f" AND n.record_key <> '{ASKED_AGAIN}'"
    sql = (
        "SELECT COUNT(*) FROM ch_notice n JOIN cur_channel_binding b ON b.id = n.binding_id "
        f"WHERE b.account = :a AND n.kind = :k AND n.created_at >= :s AND n.state IN {_COUNTED}"
        f"{extra}"
    )
    since_text = since.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")
    params = {"a": account, "k": kind, "s": since_text}
    if exclude is not None:
        params["x"] = exclude
    return int(conn.execute(text(sql), params).scalar_one())


def last_blocking(conn: Connection, account: str, record_id: str) -> datetime | None:
    """When the account was last given a ``blocking`` notice about the record (any kind)."""
    sql = (
        "SELECT MAX(n.created_at) FROM ch_notice n "
        "JOIN cur_channel_binding b ON b.id = n.binding_id "
        f"WHERE b.account = :a AND n.record_id = :r AND n.class = 'blocking' "
        f"AND n.state IN {_COUNTED}"
    )
    found = conn.execute(text(sql), {"a": account, "r": record_id}).scalar_one()
    return None if found is None else as_time(found)


def last_safety(conn: Connection, account: str, record_id: str) -> datetime | None:
    """When the account was last given a ``safety`` notice about the record (any kind)."""
    sql = (
        "SELECT MAX(n.created_at) FROM ch_notice n "
        "JOIN cur_channel_binding b ON b.id = n.binding_id "
        f"WHERE b.account = :a AND n.record_id = :r AND n.class = 'safety' "
        f"AND n.state IN {_COUNTED}"
    )
    found = conn.execute(text(sql), {"a": account, "r": record_id}).scalar_one()
    return None if found is None else as_time(found)


def month_of(now: datetime, zone: str) -> str:
    return now.astimezone(ZoneInfo(zone)).strftime("%Y-%m")


def window_end(now: datetime, minutes: int) -> datetime:
    return now + timedelta(minutes=minutes)
