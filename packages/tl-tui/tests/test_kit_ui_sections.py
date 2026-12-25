"""A record's computed tables on the terminal and web page (P2-REGISTER T05)."""

from __future__ import annotations

from dataclasses import replace

from tl_core.kit.reads import KitDetail, KitSection
from tl_core.kit.registry import Register, find_register
from tl_tui import kit_ui
from tl_tui.display import Labels
from tl_tui.layout import Page, TableRow, plain_lines

COLUMNS = ("Step", "Confirmed")
ROWS = tuple((f"step-{n}", f"{n} of 9") for n in range(5))
NOTED = KitSection("a", "Progress", "A note.", COLUMNS, ROWS)
BARE = KitSection("b", "Plan", "", COLUMNS, ROWS[:1])


def register() -> Register:
    found = find_register("scaffolds")
    assert found is not None
    return found


def drawn(detail: KitDetail, *, panel: bool = False) -> Page:
    return kit_ui.page(register(), detail, Labels(people={}), technical=False, panel=panel)


def detail(*sections: KitSection) -> KitDetail:
    row = {c.name: None for c in register().record.columns}
    return KitDetail(
        row={**row, "key": "K-1", "version": 1}, children={"inspections": []}, sections=sections
    )


def test_each_table_is_a_section_after_the_children() -> None:
    found = drawn(detail(NOTED, BARE))
    assert [s.heading for s in found.sections[-3:]] == ["Inspections", "Progress", "Plan"]
    noted, bare = found.sections[-2:]
    assert noted.items[0] == "A note."
    assert noted.items[1:] == tuple(TableRow(COLUMNS, row) for row in ROWS)
    assert bare.items == (TableRow(COLUMNS, ROWS[0]),)
    text = "\n".join(plain_lines(found))
    assert "A note." in text and "4 of 9" in text


def test_a_panel_has_them_too_and_shortens_them_as_it_does_children() -> None:
    noted = drawn(detail(NOTED), panel=True).sections[-1]
    assert noted.items[0] == "A note."
    assert noted.items[1:4] == tuple(TableRow(COLUMNS, row) for row in ROWS[:3])
    assert len(noted.items) == 5 and "2 more" in str(noted.items[4])


def test_a_record_without_them_is_drawn_as_before() -> None:
    with_one, without = drawn(detail(BARE)), drawn(detail())
    assert without == replace(with_one, sections=with_one.sections[:-1])
    assert [s.heading for s in without.sections][-1] == "Inspections"
