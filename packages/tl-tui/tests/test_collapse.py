"""One shared rule: a section of only dashes is one note line (P2-UX1-U7a).

A function of the rendered values only, so a hidden record and a missing one collapse alike.
"""

from __future__ import annotations

from tl_tui.details import DetailRow, rows_page, table_rows
from tl_tui.layout import EMPTY, Prop, group_rows, missing, plain_lines, shown


def rows(*pairs: tuple[str, str, str]) -> list[DetailRow]:
    return [DetailRow(label, value, section=section) for section, label, value in pairs]


def test_a_section_of_dashes_collapses_to_one_note_line() -> None:
    page = rows_page(rows(("Dates", "Raised", EMPTY), ("Dates", "Answered", EMPTY)), identity="X")
    section = page.sections[0]
    assert section.items == ()
    assert section.note == "No dates yet."
    lines = plain_lines(page)
    assert "No dates yet." in lines
    assert "Raised" not in "\n".join(lines)


def test_blank_and_bare_dash_values_count_as_dashes() -> None:
    page = rows_page(rows(("People", "To", ""), ("People", "From", "-")))
    assert page.sections[0].note == "No people yet."


def test_a_mixed_section_keeps_its_rows() -> None:
    page = rows_page(rows(("Dates", "Raised", "2026-10-01"), ("Dates", "Answered", EMPTY)))
    assert page.sections[0].items == (Prop("Raised", "2026-10-01"), Prop("Answered", EMPTY))
    assert page.sections[0].note == ""


def test_group_rows_collapses_alike() -> None:
    sections = group_rows([("Source", "Origin", EMPTY), ("Source", "Ref", None)])  # type: ignore[list-item]
    assert sections[0].note == "No source yet."


def test_the_note_depends_on_the_values_only() -> None:
    a = rows_page(rows(("Dates", "Raised", EMPTY)), identity="X", panel=True)
    b = rows_page(rows(("Dates", "Raised", EMPTY)), identity="X", panel=False)
    assert plain_lines(a)[-1] == plain_lines(b)[-1] == "No dates yet."


def test_shown_is_the_one_missing_value_helper() -> None:
    assert [shown(v) for v in (None, "", "  ", "0", "x", "-")] == [EMPTY] * 3 + ["0", "x", "-"]
    assert [missing(v) for v in (None, "", "-", "0")] == [EMPTY] * 3 + ["0"]


def test_a_real_dash_in_technical_mode_survives() -> None:
    raw = [DetailRow("Revision", "-", section="Technical details", technical=True)]
    page = rows_page(raw, technical=True)
    assert page.sections[0].items == (Prop("Revision", "-"),)
    assert rows_page(raw).sections == ()


def test_a_section_with_text_or_a_table_is_kept() -> None:
    text = rows_page([*rows(("Q", "Owner", EMPTY)), DetailRow("", "Some text", section="Q")])
    assert text.sections[0].items and text.sections[0].note == ""
    table = rows_page([*rows(("Q", "Owner", EMPTY)), *table_rows("Q", ("A", "B"), [("1", "2")])])
    assert table.sections[0].note == "" and len(table.sections[0].items) == 2
