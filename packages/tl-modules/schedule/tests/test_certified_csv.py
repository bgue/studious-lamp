"""The certified schedule's column lists and its pure CSV writer (P2-SCH2-T02)."""

from __future__ import annotations

import csv
import io

import pytest
from tl_mod_schedule.certified_csv import (
    ACTIVITY_COLUMNS,
    ACTIVITY_TEXT_COLUMNS,
    RELATIONSHIP_COLUMNS,
    RELATIONSHIP_TEXT_COLUMNS,
    csv_text,
)


def _parse(text: str) -> list[list[str]]:
    return list(csv.reader(io.StringIO(text, newline="")))


def test_column_lists_match_the_brief() -> None:
    assert ACTIVITY_COLUMNS == (
        "activity_id",
        "name",
        "wbs_id",
        "wbs_path",
        "calendar_id",
        "calendar_name",
        "status",
        "target_start",
        "target_finish",
        "early_start",
        "early_finish",
        "actual_start",
        "actual_finish",
        "percent_complete",
        "remaining_duration_days",
        "total_float_days",
        "critical",
    )
    assert len(ACTIVITY_COLUMNS) == 17
    assert RELATIONSHIP_COLUMNS == (
        "pred_activity_id",
        "succ_activity_id",
        "relationship_type",
        "lag_hours",
    )
    assert len(RELATIONSHIP_COLUMNS) == 4
    assert ACTIVITY_TEXT_COLUMNS <= frozenset(ACTIVITY_COLUMNS)
    assert RELATIONSHIP_TEXT_COLUMNS <= frozenset(RELATIONSHIP_COLUMNS)


def test_header_then_crlf_lines() -> None:
    text = csv_text(("a", "b"), [{"a": "x", "b": 1}, {"a": "y", "b": 2}], frozenset({"a"}))
    assert text == "a,b\r\nx,1\r\ny,2\r\n"


def test_empty_rows_give_header_only() -> None:
    assert csv_text(("a", "b"), [], frozenset()) == "a,b\r\n"


def test_none_bool_int_and_float_cells() -> None:
    columns = ("n", "flag", "count", "ratio", "lag")
    rows = [{"n": None, "flag": True, "count": 7, "ratio": 2.5, "lag": -2.5}]
    rows.append({"n": None, "flag": False, "count": 0, "ratio": 3.0, "lag": 0.07})
    assert (
        csv_text(columns, rows, frozenset())
        == "n,flag,count,ratio,lag\r\n,true,7,2.5,-2.5\r\n,false,0,3,0.07\r\n"
    )


def test_float_without_exponent_or_trailing_zeros() -> None:
    assert csv_text(("v",), [{"v": 1e-07}, {"v": 1.5e20}, {"v": -0.0}], frozenset()) == (
        "v\r\n0.0000001\r\n150000000000000000000\r\n0\r\n"
    )


def test_comma_quote_and_newline_round_trip() -> None:
    value = 'a, "quoted"\nsecond line'
    text = csv_text(("name",), [{"name": value}], frozenset({"name"}))
    assert _parse(text) == [["name"], [value]]


@pytest.mark.parametrize("lead", ["=", "+", "-", "@", "\t", "\r"])
def test_text_cell_with_formula_lead_gets_one_apostrophe(lead: str) -> None:
    value = f"{lead}SUM(A1)"
    text = csv_text(("name",), [{"name": value}], frozenset({"name"}))
    assert _parse(text) == [["name"], ["'" + value]]


def test_text_cell_that_only_contains_a_lead_is_untouched() -> None:
    text = csv_text(("name",), [{"name": "a=b-c@d"}], frozenset({"name"}))
    assert _parse(text) == [["name"], ["a=b-c@d"]]


def test_numeric_column_is_never_guarded() -> None:
    columns = ("name", "remaining_duration_days")
    rows = [{"name": "=x", "remaining_duration_days": -2.5}]
    assert _parse(csv_text(columns, rows, frozenset({"name"}))) == [
        ["name", "remaining_duration_days"],
        ["'=x", "-2.5"],
    ]


def test_missing_column_is_a_value_error_naming_it() -> None:
    with pytest.raises(ValueError, match="'b'"):
        csv_text(("a", "b"), [{"a": "x"}], frozenset())


def test_extra_column_is_a_value_error_naming_it() -> None:
    with pytest.raises(ValueError, match="'zz'"):
        csv_text(("a",), [{"a": "x", "zz": "y"}], frozenset())


def test_same_input_gives_same_output() -> None:
    columns = ("a", "b")
    rows = [{"a": "=1", "b": 0.5}, {"a": None, "b": -1}]
    first = csv_text(columns, rows, frozenset({"a"}))
    second = csv_text(columns, rows, frozenset({"a"}))
    assert first == second
