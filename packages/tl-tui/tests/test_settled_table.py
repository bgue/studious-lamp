"""A table painted before its idle step is not left clipped (P2-CI-FX1).

``add_row`` only marks the table: the column widths are measured later, in the idle step. A paint
in between caches the cells at the width of the header. The paint is made here by hand, so the
tests use no timing.
"""

from __future__ import annotations

import ast
import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest
import tl_tui
from textual.app import App, ComposeResult
from textual.pilot import Pilot
from textual.widgets import DataTable
from tl_testkit.tui.helpers import screen_text
from tl_tui.widgets.settled_table import SettledTable

SOURCE = Path(tl_tui.__file__).resolve().parent
ONE_PLACE = SOURCE / "widgets" / "settled_table.py"
LONG = "2026-12-29 Received"


class TableApp(App[None]):
    def compose(self) -> ComposeResult:
        yield SettledTable[str]()


Steps = Callable[[Pilot[None], SettledTable[str]], Awaitable[None]]


def run(steps: Steps) -> None:
    async def go() -> None:
        app = TableApp()
        async with app.run_test(size=(60, 10)) as pilot:
            table: SettledTable[str] = app.query_one(SettledTable)
            table.add_column("Date", key="date")
            table.add_column("Kind", key="kind")
            await pilot.pause()
            await steps(pilot, table)

    asyncio.run(go())


def paint(table: DataTable[str]) -> str:
    """What the table draws now, which is also what it caches."""
    return "\n".join(table.render_line(y).text for y in range(table.row_count + 1))


def test_rows_painted_before_the_idle_step_are_drawn_in_full_after_it() -> None:
    async def steps(pilot: Pilot[None], table: SettledTable[str]) -> None:
        table.add_row(LONG, "Receipt")
        assert LONG not in paint(table)  # the paint came first: cut at the header's width
        await pilot.pause()
        assert LONG in screen_text(pilot.app)
        assert "Receipt" in screen_text(pilot.app)

    run(steps)


def test_a_cell_updated_and_painted_before_the_idle_step_is_drawn_in_full() -> None:
    async def steps(pilot: Pilot[None], table: SettledTable[str]) -> None:
        table.add_row("x", "y", key="r")
        await pilot.pause()
        table.update_cell("r", "date", LONG, update_width=True)
        assert LONG not in paint(table)
        await pilot.pause()
        assert LONG in screen_text(pilot.app)

    run(steps)


def test_rows_that_fit_the_columns_drop_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    async def steps(pilot: Pilot[None], table: SettledTable[str]) -> None:
        table.add_row(LONG, "Receipt")
        await pilot.pause()
        dropped: list[int] = []
        real = table._clear_caches  # pyright: ignore[reportPrivateUsage]

        def counting() -> None:
            dropped.append(1)
            real()

        monkeypatch.setattr(table, "_clear_caches", counting)
        table.add_row("short", "Issue")  # the next chunk of a long list: the widths hold
        await pilot.pause()
        assert dropped == []
        table.add_row(LONG + " and more", "Issue")
        await pilot.pause()
        assert dropped == [1]

    run(steps)


def test_type_selectors_and_queries_still_find_the_subclass() -> None:
    async def steps(pilot: Pilot[None], table: SettledTable[str]) -> None:
        assert pilot.app.query_one(DataTable) is table
        assert pilot.app.query_one("DataTable") is table

    run(steps)


def _made_plain(source: str) -> list[int]:
    """The lines that call ``DataTable(...)`` or ``DataTable[...](...)``."""
    lines: list[int] = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        made = node.func.value if isinstance(node.func, ast.Subscript) else node.func
        name = made.attr if isinstance(made, ast.Attribute) else getattr(made, "id", "")
        if name == "DataTable":
            lines.append(node.lineno)
    return lines


def test_the_scan_sees_each_way_of_making_a_plain_table() -> None:
    source = "DataTable()\nDataTable[str](id='a')\nwidgets.DataTable()\nSettledTable[str]()\n"
    assert _made_plain(source) == [1, 2, 3]


def test_tl_tui_makes_no_plain_data_table() -> None:
    found: dict[str, Any] = {}
    for path in sorted(SOURCE.rglob("*.py")):
        if path == ONE_PLACE:
            continue
        source = path.read_text()
        bases = [
            node.lineno
            for node in ast.walk(ast.parse(source))
            if isinstance(node, ast.ClassDef)
            and any(ast.unparse(base).split("[")[0] == "DataTable" for base in node.bases)
        ]
        if lines := _made_plain(source) + bases:
            found[str(path.relative_to(SOURCE))] = lines
    assert found == {}, "use tl_tui.widgets.settled_table.SettledTable"
