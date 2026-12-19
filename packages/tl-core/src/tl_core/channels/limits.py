"""Pure rules for channel cost, caps and quiet hours.

See ADR-0038 d4, d5; ADR-0037 d13, d16; README D6, D14.

The notifier (S3) and the relay (S5) call these functions; they only wire them. Nothing here
reads a database or the clock, or imports anything beyond the standard library. Time comes in as
an argument. Every refusal is :class:`LimitsError`, the one closed error of this file; callers that
read settings decide their own fallback.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

SEGMENT_CHARS = 160
UNICODE_SEGMENT_CHARS = 70

# GSM 03.38 default alphabet without its escape slot: 127 characters. Anything else is "outside".
BASIC_ALPHABET: frozenset[str] = frozenset(
    "@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?¡"
    "ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà"
)

_CHAT_KINDS = frozenset({"chat_direct", "chat_room"})
_HHMM = re.compile(r"([01][0-9]|2[0-3]):[0-5][0-9]")


class LimitsError(ValueError):
    """The one closed error of this file."""


def _as_int(value: object) -> int | None:
    """The value when it is an int and not a bool, else None."""
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return None


def _check_count(name: str, value: object) -> int:
    count = _as_int(value)
    if count is None or count < 0:
        raise LimitsError(f"{name} must be an int >= 0")
    return count


def _check_aware(name: str, value: object) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise LimitsError(f"{name} must be an aware datetime")
    return value


def is_basic_text(text: str) -> bool:
    return all(ch in BASIC_ALPHABET for ch in text)


def segments(text: str, kind: str = "sms") -> int:
    """Units one message costs: SMS segments, or one unit per chat message."""
    if kind == "sms":
        if text == "":
            return 0
        n = len(text)
        size = SEGMENT_CHARS if is_basic_text(text) else UNICODE_SEGMENT_CHARS
        return math.ceil(n / size)
    if kind in _CHAT_KINDS:
        return 0 if text == "" else 1
    raise LimitsError(f"unknown channel kind: {kind!r}")


@dataclass(frozen=True)
class CapState:
    used: int
    cap: int
    remaining: int
    percent: int
    alert: bool
    stopped: bool


def cap_state(used: int, cap: int, alert_percent: int = 80) -> CapState:
    _check_count("used", used)
    _check_count("cap", cap)
    percent_in = _as_int(alert_percent)
    if percent_in is None or not 1 <= percent_in <= 100:
        raise LimitsError("alert_percent must be an int in 1..100")
    percent = 100 if cap == 0 else min(100, used * 100 // cap)
    return CapState(
        used=used,
        cap=cap,
        remaining=max(0, cap - used),
        percent=percent,
        alert=percent >= alert_percent,
        stopped=used >= cap,
    )


def allows(state: CapState, add: int, *, safety: bool = False) -> bool:
    _check_count("add", add)
    if safety:
        return True
    return state.used + add <= state.cap


def alert_crossed(used_before: int, add: int, cap: int, alert_percent: int = 80) -> bool:
    _check_count("add", add)
    before = cap_state(used_before, cap, alert_percent)
    after = cap_state(used_before + add, cap, alert_percent)
    return (not before.alert) and after.alert


def window_open(last_at: datetime | None, now: datetime, window_minutes: int) -> bool:
    """True when a blocking notice may go to a record again (one per window)."""
    if last_at is None:
        return True
    _check_aware("now", now)
    _check_aware("last_at", last_at)
    minutes = _as_int(window_minutes)
    if minutes is None or minutes < 0:
        raise LimitsError("window_minutes must be an int >= 0")
    if now < last_at:
        return False
    try:
        window = timedelta(minutes=minutes)
    except OverflowError:
        return False  # a window longer than datetime can span is never reached
    return now - last_at >= window


@dataclass(frozen=True)
class QuietWindow:
    start: time  # naive local time
    end: time  # naive local time; start > end means the window wraps midnight


DEFAULT_QUIET = QuietWindow(time(19, 0), time(6, 0))


def _parse_hhmm(value: object) -> time:
    if not isinstance(value, str) or _HHMM.fullmatch(value) is None:
        raise LimitsError("quiet hours times must be HH:MM on 24 hours")
    hh, mm = value.split(":")
    return time(int(hh), int(mm))


_MISSING: object = object()
_GET = "get"
_KEYS = "keys"


def _is_object(value: object) -> bool:
    """True for a JSON object. Callers pass plain object values; they never narrow them."""
    return isinstance(value, dict)


def _lookup(value: object, key: str) -> object:
    """The entry under key when value is a JSON object, else _MISSING."""
    if not _is_object(value):
        return _MISSING
    # getattr gives an Any-typed callable; JSON entries would otherwise be partially unknown.
    lookup = getattr(value, _GET)
    return lookup(key, _MISSING)


def _key_names(value: object) -> set[str]:
    """The key names of a JSON object (empty when value is not one)."""
    if not _is_object(value):
        return set()
    names = getattr(value, _KEYS)()
    return {str(name) for name in names}


def parse_quiet_hours(value: object, kind: str) -> QuietWindow | None:
    if not _is_object(value):
        raise LimitsError("channel.quiet_hours must be an object")
    entry = _lookup(value, kind)
    if entry is _MISSING:
        return None
    if not _is_object(entry) or _key_names(entry) != {"start", "end"}:
        raise LimitsError("a quiet-hours entry must have exactly the keys start and end")
    start = _parse_hhmm(_lookup(entry, "start"))
    end = _parse_hhmm(_lookup(entry, "end"))
    if start == end:
        raise LimitsError("quiet hours start and end must differ")
    return QuietWindow(start, end)


def _zone(zone: object) -> ZoneInfo:
    if not isinstance(zone, str):
        raise LimitsError("zone must be an IANA name")
    try:
        return ZoneInfo(zone)
    except (ZoneInfoNotFoundError, KeyError, ValueError, OSError) as exc:
        raise LimitsError(f"unknown zone: {zone!r}") from exc


def in_quiet(window: QuietWindow | None, now: datetime, zone: str) -> bool:
    _check_aware("now", now)
    tz = _zone(zone)
    if window is None:
        return False
    local = now.astimezone(tz).time().replace(tzinfo=None)
    if window.start < window.end:
        return window.start <= local < window.end
    return local >= window.start or local < window.end


def quiet_end(window: QuietWindow | None, now: datetime, zone: str) -> datetime | None:
    if not in_quiet(window, now, zone):
        return None
    assert window is not None
    tz = _zone(zone)
    local = now.astimezone(tz)
    day = local.date()
    if window.start > window.end and local.time().replace(tzinfo=None) >= window.start:
        day = day + timedelta(days=1)
    return datetime.combine(day, window.end, tzinfo=tz).astimezone(UTC)


def parse_price(value: object, adapter: str) -> Decimal:
    if not _is_object(value):
        raise LimitsError("channel.spend.price_per_unit must be an object")
    price = _lookup(value, adapter)
    if price is _MISSING:
        return Decimal(0)
    if isinstance(price, bool) or not isinstance(price, (int, float)):
        raise LimitsError("a price must be a number of US dollars")
    # Range-check before any float test: math.isfinite raises OverflowError on a huge int.
    if isinstance(price, float) and not math.isfinite(price):
        raise LimitsError("a price must be finite and within 0..100")
    if not 0 <= price <= 100:
        raise LimitsError("a price must be finite and within 0..100")
    return Decimal(str(price))
