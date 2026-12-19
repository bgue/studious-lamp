"""Tests for tl_core.channels.limits (P2-FIELD-T08). No clock, no network, no database."""

from __future__ import annotations

import ast
from datetime import UTC, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from tl_core.channels.limits import (
    BASIC_ALPHABET,
    DEFAULT_QUIET,
    LimitsError,
    QuietWindow,
    alert_crossed,
    allows,
    cap_state,
    in_quiet,
    is_basic_text,
    parse_price,
    parse_quiet_hours,
    quiet_end,
    segments,
    window_open,
)

LIMITS_PATH = Path(__file__).resolve().parents[1] / "src" / "tl_core" / "channels" / "limits.py"
TORONTO = "America/Toronto"


def _utc(text: str) -> datetime:
    return datetime.fromisoformat(text)


# --- alphabet and segments ---------------------------------------------------------------


def test_basic_alphabet_has_127_characters() -> None:
    assert len(BASIC_ALPHABET) == 127


@pytest.mark.parametrize("text", ["PI-311 needs you.", "café", "£ 5", "a\nb"])
def test_basic_text_accepts(text: str) -> None:
    assert is_basic_text(text)


@pytest.mark.parametrize("text", ["^", "{", "€", "ç", "—", "😀", "ж"])
def test_basic_text_refuses(text: str) -> None:
    assert not is_basic_text(text)


def test_segments_empty_is_zero() -> None:
    assert segments("") == 0


def test_segments_basic_boundaries() -> None:
    assert segments("a" * 1) == 1
    assert segments("a" * 160) == 1
    assert segments("a" * 161) == 2
    assert segments("a" * 320) == 2
    assert segments("a" * 321) == 3


def test_segments_unicode_boundaries() -> None:
    assert segments("€" + "a" * 69) == 1
    assert segments("€" + "a" * 70) == 2
    assert segments("ж" + "a" * 139) == 2
    assert segments("ж" + "a" * 140) == 3


def test_accented_letter_keeps_basic_count() -> None:
    assert segments("é" * 160) == 1
    assert segments("é" * 161) == 2


@pytest.mark.parametrize("kind", ["chat_direct", "chat_room"])
def test_chat_is_one_unit_per_message(kind: str) -> None:
    assert segments("x", kind) == 1
    assert segments("x" * 2000, kind) == 1
    assert segments("", kind) == 0


def test_unknown_kind_raises() -> None:
    with pytest.raises(LimitsError):
        segments("hi", "mms")


# --- cap_state and allows ----------------------------------------------------------------


def test_cap_state_zero_used() -> None:
    s = cap_state(0, 2000)
    assert (s.remaining, s.percent, s.alert, s.stopped) == (2000, 0, False, False)


def test_cap_state_79_percent_no_alert() -> None:
    s = cap_state(1599, 2000)
    assert s.percent == 79
    assert not s.alert


def test_cap_state_80_percent_alert_not_stopped() -> None:
    s = cap_state(1600, 2000)
    assert s.alert
    assert not s.stopped


def test_cap_state_one_left() -> None:
    assert cap_state(1999, 2000).remaining == 1


def test_cap_state_at_cap_stopped() -> None:
    assert cap_state(2000, 2000).stopped


def test_cap_state_over_cap() -> None:
    s = cap_state(2500, 2000)
    assert (s.percent, s.remaining, s.stopped) == (100, 0, True)


def test_cap_state_zero_cap_is_stopped_and_alert() -> None:
    s = cap_state(0, 0)
    assert s.stopped and s.alert


@pytest.mark.parametrize(
    ("used", "cap", "alert_percent"),
    [(-1, 2000, 80), (True, 2000, 80), (1.5, 2000, 80), (1, -1, 80), (1, True, 80)],
)
def test_cap_state_refuses_bad_counts(used: object, cap: object, alert_percent: int) -> None:
    with pytest.raises(LimitsError):
        cap_state(used, cap, alert_percent)  # type: ignore[arg-type]


@pytest.mark.parametrize("alert_percent", [0, 101])
def test_cap_state_refuses_bad_alert_percent(alert_percent: int) -> None:
    with pytest.raises(LimitsError):
        cap_state(1, 2000, alert_percent)


def test_allows_up_to_cap() -> None:
    s = cap_state(1999, 2000)
    assert allows(s, 1)
    assert not allows(s, 2)


def test_allows_at_cap_refuses_one_allows_zero() -> None:
    s = cap_state(2000, 2000)
    assert not allows(s, 1)
    assert allows(s, 0)


def test_safety_is_always_allowed() -> None:
    assert allows(cap_state(2500, 2000), 1, safety=True)


def test_allows_negative_add_raises() -> None:
    with pytest.raises(LimitsError):
        allows(cap_state(0, 2000), -1)


# --- alert_crossed -----------------------------------------------------------------------


def test_alert_crossed_on_the_step_over() -> None:
    assert alert_crossed(1599, 1, 2000)


def test_alert_already_on_is_not_crossed() -> None:
    assert not alert_crossed(1600, 1, 2000)


def test_alert_not_crossed_from_zero_small_add() -> None:
    assert not alert_crossed(0, 1, 2000)


def test_alert_crossed_in_one_jump() -> None:
    assert alert_crossed(0, 2000, 2000)


def test_alert_crossed_zero_add() -> None:
    assert not alert_crossed(1599, 0, 2000)


def test_alert_crossed_zero_cap_is_false() -> None:
    assert not alert_crossed(0, 1, 0)


# --- window_open -------------------------------------------------------------------------


def test_window_open_without_prior_notice() -> None:
    assert window_open(None, _utc("2026-12-19T12:00:00+00:00"), 60)


def test_window_open_59_minutes_after_is_closed() -> None:
    last = _utc("2026-12-19T12:00:00+00:00")
    assert not window_open(last, last + timedelta(minutes=59), 60)


def test_window_open_exactly_60_minutes() -> None:
    last = _utc("2026-12-19T12:00:00+00:00")
    assert window_open(last, last + timedelta(minutes=60), 60)


def test_window_open_now_before_last_is_closed() -> None:
    last = _utc("2026-12-19T12:00:00+00:00")
    assert not window_open(last, last - timedelta(minutes=5), 60)


def test_window_open_naive_datetime_raises() -> None:
    with pytest.raises(LimitsError):
        window_open(datetime(2026, 12, 19, 12, 0), _utc("2026-12-19T13:00:00+00:00"), 60)


def test_window_open_negative_minutes_raises() -> None:
    last = _utc("2026-12-19T12:00:00+00:00")
    with pytest.raises(LimitsError):
        window_open(last, last, -1)


def test_window_open_huge_minutes_is_closed_not_overflow() -> None:
    last = _utc("2026-12-19T12:00:00+00:00")
    assert not window_open(last, last + timedelta(days=1), 10**20)


def test_window_open_zero_minutes_is_open() -> None:
    last = _utc("2026-12-19T12:00:00+00:00")
    assert window_open(last, last, 0)


# --- parse_quiet_hours -------------------------------------------------------------------

_DEFAULT_ENTRY = {"start": "19:00", "end": "06:00"}


def test_default_setting_gives_default_quiet_for_both_kinds() -> None:
    value = {"sms": dict(_DEFAULT_ENTRY), "chat_direct": dict(_DEFAULT_ENTRY)}
    assert parse_quiet_hours(value, "sms") == DEFAULT_QUIET
    assert parse_quiet_hours(value, "chat_direct") == DEFAULT_QUIET


def test_missing_kind_is_none() -> None:
    assert parse_quiet_hours({"sms": dict(_DEFAULT_ENTRY)}, "chat_direct") is None


def test_empty_object_is_none() -> None:
    assert parse_quiet_hours({}, "sms") is None


@pytest.mark.parametrize(
    "value",
    [
        [],
        "19:00",
        None,
        {"sms": "19:00"},
        {"sms": {"start": "19:00", "end": "06:00", "x": "y"}},
        {"sms": {"start": "7:00", "end": "06:00"}},
        {"sms": {"start": "24:00", "end": "06:00"}},
        {"sms": {"start": "19:60", "end": "06:00"}},
        {"sms": 7},
        {"sms": {"start": "19:00", "end": "19:00"}},
        {"sms": {"start": "19:00"}},
    ],
)
def test_parse_quiet_hours_refuses(value: object) -> None:
    with pytest.raises(LimitsError):
        parse_quiet_hours(value, "sms")


# --- in_quiet ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("utc", "expected"),
    [
        ("2026-12-19T23:59:00+00:00", False),  # 18:59 Toronto
        ("2026-12-20T00:00:00+00:00", True),  # 19:00
        ("2026-12-20T04:59:00+00:00", True),  # 23:59
        ("2026-12-20T05:00:00+00:00", True),  # 00:00
        ("2026-12-20T10:59:00+00:00", True),  # 05:59
        ("2026-12-20T11:00:00+00:00", False),  # 06:00
        ("2026-12-19T17:00:00+00:00", False),  # noon
    ],
)
def test_in_quiet_wrapping_window(utc: str, expected: bool) -> None:
    assert in_quiet(DEFAULT_QUIET, _utc(utc), TORONTO) is expected


def test_in_quiet_daytime_window() -> None:
    window = QuietWindow(time(9, 0), time(17, 0))
    assert in_quiet(window, _utc("2026-12-19T14:00:00+00:00"), TORONTO)  # 09:00
    assert not in_quiet(window, _utc("2026-12-19T22:00:00+00:00"), TORONTO)  # 17:00
    assert not in_quiet(window, _utc("2026-12-19T13:59:00+00:00"), TORONTO)  # 08:59


def test_in_quiet_none_window_is_false() -> None:
    assert not in_quiet(None, _utc("2026-12-19T03:00:00+00:00"), TORONTO)


def test_in_quiet_naive_now_raises() -> None:
    with pytest.raises(LimitsError):
        in_quiet(DEFAULT_QUIET, datetime(2026, 12, 19, 3, 0), TORONTO)


@pytest.mark.parametrize("zone", ["Nowhere/City", "../x"])
def test_in_quiet_bad_zone_raises(zone: str) -> None:
    with pytest.raises(LimitsError):
        in_quiet(DEFAULT_QUIET, _utc("2026-12-19T03:00:00+00:00"), zone)


# --- quiet_end ---------------------------------------------------------------------------


def test_quiet_end_evening_rolls_to_next_morning() -> None:
    got = quiet_end(DEFAULT_QUIET, _utc("2026-12-20T03:00:00+00:00"), TORONTO)
    assert got == _utc("2026-12-20T11:00:00+00:00")


def test_quiet_end_after_midnight_same_day() -> None:
    got = quiet_end(DEFAULT_QUIET, _utc("2026-12-19T07:00:00+00:00"), TORONTO)
    assert got == _utc("2026-12-19T11:00:00+00:00")


def test_quiet_end_outside_window_is_none() -> None:
    assert quiet_end(DEFAULT_QUIET, _utc("2026-12-19T17:00:00+00:00"), TORONTO) is None


def test_quiet_end_is_utc_aware() -> None:
    got = quiet_end(DEFAULT_QUIET, _utc("2026-12-20T03:00:00+00:00"), TORONTO)
    assert got is not None
    assert got.tzinfo == UTC


def test_quiet_end_across_spring_dst() -> None:
    # 23:00 on 7 March (EST); 06:00 on 8 March is EDT, six real hours later.
    got = quiet_end(DEFAULT_QUIET, _utc("2026-03-08T04:00:00+00:00"), TORONTO)
    assert got == _utc("2026-03-08T10:00:00+00:00")


def test_quiet_end_across_fall_dst() -> None:
    # 23:00 on 31 October (EDT); 06:00 on 1 November is EST, eight real hours later.
    got = quiet_end(DEFAULT_QUIET, _utc("2026-11-01T03:00:00+00:00"), TORONTO)
    assert got == _utc("2026-11-01T11:00:00+00:00")


def test_quiet_end_half_hour_offset_zone() -> None:
    got = quiet_end(DEFAULT_QUIET, _utc("2026-12-19T14:00:00+00:00"), "Asia/Kolkata")
    assert got == _utc("2026-12-20T00:30:00+00:00")


# --- parse_price -------------------------------------------------------------------------


def test_zero_prices_for_fake_adapters() -> None:
    value = {"fake-sms": 0, "fake-chat": 0}
    assert parse_price(value, "fake-sms") == Decimal(0)
    assert parse_price(value, "fake-chat") == Decimal(0)


def test_absent_adapter_costs_nothing() -> None:
    assert parse_price({}, "x") == Decimal(0)


def test_fractional_price_uses_decimal_string() -> None:
    assert parse_price({"x": 0.0075}, "x") == Decimal("0.0075")
    assert str(parse_price({"x": 0.0075}, "x")) == "0.0075"


def test_integer_price() -> None:
    assert parse_price({"x": 1}, "x") == Decimal(1)


@pytest.mark.parametrize(
    "value",
    [
        [],
        None,
        {"x": -1},
        {"x": "1"},
        {"x": True},
        {"x": float("nan")},
        {"x": float("inf")},
        {"x": 101},
        {"x": 10**400},
        {"x": -(10**400)},
    ],
)
def test_parse_price_refuses(value: object) -> None:
    with pytest.raises(LimitsError):
        parse_price(value, "x")


# --- purity of the module ----------------------------------------------------------------

_ALLOWED_IMPORTS = {"__future__", "dataclasses", "datetime", "decimal", "math", "re", "zoneinfo"}


def test_module_is_pure_standard_library() -> None:
    tree = ast.parse(LIMITS_PATH.read_text(encoding="utf-8"))
    imported: set[str] = set()
    clock_calls: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.module is not None
            imported.add(node.module.split(".")[0])
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            receiver = node.func.value
            if node.func.attr in {"now", "utcnow"}:
                clock_calls.append(node.func.attr)
            if (
                node.func.attr == "time"
                and isinstance(receiver, ast.Name)
                and receiver.id == "time"
            ):
                clock_calls.append("time.time")
    assert imported <= _ALLOWED_IMPORTS, imported - _ALLOWED_IMPORTS
    assert "random" not in imported and "socket" not in imported
    assert clock_calls == []
