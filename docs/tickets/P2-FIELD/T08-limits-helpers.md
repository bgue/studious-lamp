# P2-FIELD-T08: pure helpers `segments`, `cap_state` and the quiet window

Status: ready (r3 2026-12-19; no S2a dependency)
Tier: haiku
Kind: ticket
Review: lite (pure functions over plain values with a specified test; no access, SQL, route or screen)
Labels: core
Depends on: nothing in the tree (standard library only; S1 merged is the branch point, head `f9e3216ea`)
Branch: `p2/field-t08-limits`
Worktree: `/home/user/wt/field-t08`

## Haiku-ability check (`01-tiers.md` section 6), run r3
1 reads: this ticket only (plus the report template): yes. 2 depends on no interface: yes. 3 the test is specified case by case below: yes. 4 about 170 lines of code and 220 of test, 2 files: yes. 5 no Sonnet-table row (counting and time arithmetic; the caps and the meter table are S3): yes. 6 no schema, setting, dependency or interface change: yes. 7 yes.

## Goal
`tl_core/channels/limits.py` holds the pure rules S3 (notifier) and S5 (relay) use for cost, caps and quiet hours, so the engine only wires them: `segments` (units of a text), `cap_state` with `allows` and `alert_crossed` (volume and spend), `window_open` (one blocking notice per record per window), the quiet window with an injected clock and a zone, and two value parsers for the json settings that raise a closed error on bad data (S3 falls back safely; this file never does). No database, no clock read, no import beyond the standard library.

## Brief references (pasted; ADR-0038 d4, d5; ADR-0037 d13, d16; README D6, D14)
- Metering: a segment is 160 characters, or 70 when the text has a character outside the basic SMS alphabet; chat is one unit per message; counted per project per month.
- Caps: `channel.volume.monthly_cap_units` 2000, `channel.spend.monthly_cap_usd` 100, alert at 80 percent, hard stop at the cap for every class except `safety`, which is exempt (still counted). One `blocking` notice per record per person per `channel.notices.record_window_minutes` (60).
- Quiet hours: `channel.quiet_hours` is an object of channel kind (`sms`, `chat_direct`) to `{"start": "HH:MM", "end": "HH:MM"}` on 24 hours, in the project's local time; a kind that is missing has no quiet hours; default 19:00 to 06:00. A `blocking` notice raised inside the window waits until its end. All time comes in as an argument (D14).
- `channel.spend.price_per_unit`: an object of adapter name to a non-negative number of US dollars; an adapter that is missing costs nothing.

## Interfaces (to create; the whole public surface)
```python
SEGMENT_CHARS = 160
UNICODE_SEGMENT_CHARS = 70
# GSM 03.38 default alphabet without its escape slot: 127 characters. Anything else is "outside".
BASIC_ALPHABET: frozenset[str] = frozenset(
    "@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?¡"
    "ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà"
)

def is_basic_text(text: str) -> bool
def segments(text: str, kind: str = "sms") -> int
    # kind "sms": 0 for "", else ceil(n / 160) when is_basic_text, else ceil(n / 70), n = len(text)
    # kind "chat_direct" or "chat_room": 0 for "", else 1; any other kind: LimitsError

class LimitsError(ValueError): ...          # the one closed error of this file

@dataclass(frozen=True)
class CapState:
    used: int; cap: int; remaining: int; percent: int; alert: bool; stopped: bool

def cap_state(used: int, cap: int, alert_percent: int = 80) -> CapState
    # used and cap are ints >= 0 (a bool is refused), alert_percent 1..100, else LimitsError.
    # remaining = max(0, cap - used); percent = 100 when cap == 0, else min(100, used * 100 // cap);
    # alert = percent >= alert_percent; stopped = used >= cap
def allows(state: CapState, add: int, *, safety: bool = False) -> bool
    # add >= 0 else LimitsError; safety is always True; else state.used + add <= state.cap
def alert_crossed(used_before: int, add: int, cap: int, alert_percent: int = 80) -> bool
    # True only when the alert was off at used_before and is on at used_before + add

def window_open(last_at: datetime | None, now: datetime, window_minutes: int) -> bool
    # None: True. Both datetimes aware, window_minutes >= 0, else LimitsError.
    # True when now - last_at >= window_minutes; now earlier than last_at is False.

@dataclass(frozen=True)
class QuietWindow:
    start: time; end: time                  # naive local times; start > end means it wraps midnight
DEFAULT_QUIET = QuietWindow(time(19, 0), time(6, 0))
def parse_quiet_hours(value: object, kind: str) -> QuietWindow | None
    # value must be a dict, else LimitsError; kind absent: None. The entry must be a dict with exactly
    # the keys start and end, each a string matching ^([01][0-9]|2[0-3]):[0-5][0-9]$, and start != end,
    # else LimitsError.
def in_quiet(window: QuietWindow | None, now: datetime, zone: str) -> bool
    # None: False. now must be aware and zone a known IANA name (zoneinfo), else LimitsError.
    # local = now in zone; start < end: start <= local time < end; wrapping: local >= start or local < end.
def quiet_end(window: QuietWindow | None, now: datetime, zone: str) -> datetime | None
    # None when not in quiet. Else the next instant the local clock reads window.end, as an aware UTC
    # datetime: the local date, plus one day when the window wraps and local time >= start.
    # Build it as datetime.combine(day, window.end, tzinfo=ZoneInfo(zone)).astimezone(timezone.utc).

def parse_price(value: object, adapter: str) -> Decimal
    # value must be a dict, else LimitsError; adapter absent: Decimal(0); else int or float (not bool),
    # finite, 0 <= x <= 100, as Decimal(str(x)); anything else LimitsError.
```

## Context (read these, nothing else)
This ticket; `docs/templates/haiku-report.md`. Do not import `tl_core` or any other package.

## Allowed paths
`packages/tl-core/src/tl_core/channels/limits.py` (create); `packages/tl-core/tests/test_channels_limits.py` (create); `docs/reports/P2-FIELD/T08.md`. Not allowed: `channels/__init__.py`, any pyproject, any other file.

## Tests to add (`packages/tl-core/tests/test_channels_limits.py`)
- Alphabet: `len(BASIC_ALPHABET) == 127`; `is_basic_text("PI-311 needs you.")` and with `é`, `£`, `\n` true; false for `^`, `{`, `€`, `ç`, `—`, `😀`, `ж`.
- `segments` sms: `""` is 0; 1, 160 basic characters is 1; 161 is 2; 320 is 2; 321 is 3; one `€` among 70 characters is 1; among 71 is 2; 140 with one `ж` is 2; 141 is 3; `é` does not change the basic count; kind `chat_direct` and `chat_room`: 1 for any non-empty text of 1 or 2000 characters, 0 for `""`; kind `"mms"` raises `LimitsError`.
- `cap_state`: `(0, 2000)`: remaining 2000, percent 0, not alert, not stopped; `(1599, 2000)` percent 79 no alert; `(1600, 2000)` alert, not stopped; `(1999, 2000)` remaining 1; `(2000, 2000)` stopped; `(2500, 2000)` percent 100, remaining 0, stopped; `(0, 0)` stopped and alert; refused: negative, `True`, a float, `alert_percent` 0 and 101.
- `allows`: `(1999, 2000)` with add 1 true, add 2 false; `used == cap` with add 1 false; `safety=True` true even past the cap; add -1 raises; `used == cap` with add 0 true.
- `alert_crossed(1599, 1, 2000)` true; `(1600, 1, 2000)` false (already on); `(0, 1, 2000)` false; `(0, 2000, 2000)` true; `(1599, 0, 2000)` false; `cap 0` false.
- `window_open`: `None` true; 59 minutes after false; exactly 60 true; `now` before `last_at` false; naive datetime raises; negative minutes raises; 0 minutes true.
- `parse_quiet_hours`: the S2a default `{"sms": {"start": "19:00", "end": "06:00"}, "chat_direct": {...same...}}` gives `DEFAULT_QUIET` for both kinds; a missing kind gives `None`; a `{}` gives `None`; each of these raises `LimitsError`: a list, a string, `None`, an entry that is a string, an entry with an extra key, `"7:00"`, `"24:00"`, `"19:60"`, an integer, `start == end`, a missing `end`.
- `in_quiet` (zone `America/Toronto`, window 19:00 to 06:00): 18:59 local false; 19:00 true; 23:59 true; 00:00 true; 05:59 true; 06:00 false; noon false; a daytime window 09:00 to 17:00: 09:00 true, 17:00 false, 08:59 false; window `None` false; a naive `now` raises; zone `"Nowhere/City"` and `"../x"` raise `LimitsError`. Use fixed UTC datetimes (`2026-12-19T...+00:00`, Toronto is UTC-5 in December) and no wall clock.
- `quiet_end` (Toronto, 19:00 to 06:00): now `2026-12-20T03:00:00+00:00` (22:00 on the 19th) gives `2026-12-20T11:00:00+00:00`; now `2026-12-19T07:00:00+00:00` (02:00 on the 19th) gives `2026-12-19T11:00:00+00:00`; noon local gives `None`; the result is aware with `tzinfo == timezone.utc`. DST: now `2026-03-08T04:00:00+00:00` (23:00 on the 7th, EST) gives `2026-03-08T10:00:00+00:00` (06:00 EDT; six real hours); now `2026-11-01T03:00:00+00:00` (23:00 on 31 October, EDT) gives `2026-11-01T11:00:00+00:00` (06:00 EST; eight real hours). A zone with a half-hour offset (`Asia/Kolkata`, window 19:00 to 06:00): now `2026-12-19T14:00:00+00:00` (19:30 local) gives `2026-12-20T00:30:00+00:00`.
- `parse_price`: `{"fake-sms": 0, "fake-chat": 0}` gives `Decimal(0)` for both; absent adapter `Decimal(0)`; `{"x": 0.0075}` gives `Decimal("0.0075")`; `{"x": 1}` gives `Decimal(1)`; raises: a list, `None`, `{"x": -1}`, `{"x": "1"}`, `{"x": True}`, `{"x": float("nan")}`, `{"x": float("inf")}`, `{"x": 101}`.
- AST of `limits.py`: imports only from `__future__`, `dataclasses`, `datetime`, `decimal`, `math`, `re`, `zoneinfo`; no `time` module import (the name `time` is `datetime.time`), no `random`, no `socket`, and no call of `datetime.now`, `datetime.utcnow` or `time.time`.

## Acceptance
```
just check
mkdir -p .gate && just gate packages/tl-core/tests/test_channels_limits.py | tee .gate/summary.txt
```
Expected: `gate: PASS`. Commits `P2-FIELD-T08: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-FIELD/T08.md` (deviations first, at most 60 lines, at most 5 output lines per command).

## Decision envelope
D? `segments` counts characters (code points) and does not use the 153 and 67 characters of a concatenated message; the plan's 160 and 70 stand (a cap on the meter, not a carrier bill), default yes. D? the GSM extension characters (`^ { } \ [ ] ~ | €`) count as outside the basic alphabet (over-count, safe), default yes. The fake SMS adapter counts ASCII against non-ASCII on its own (T03), so an accented letter may differ from this count: S3 meters by this function, not by the receipt.

## Escalation triggers
Stop and report *Blocked* if: two lines of this ticket cannot both hold (say which); a test date's expected value differs from what `zoneinfo` gives (report the value, do not change the rule); a file outside Allowed paths must change; two attempts at one failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
D6, D14 (plan).
