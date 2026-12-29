"""The ``DataTable`` every screen uses: it is never left clipped (P2-CI-FX1).

In Textual 8.2.8 ``add_row`` only marks the table; the column widths are measured later, in the
idle step. A paint in between caches the cells at the width of the header. The cache keys hold no
width and the idle step drops no cache when widths change, so the cut cells stayed until something
else changed the table. The two methods below are that idle step's (``_update_column_widths`` for
changed cells, ``_update_dimensions`` for new rows).
"""

from __future__ import annotations

from collections.abc import Iterable
from contextlib import contextmanager
from typing import TYPE_CHECKING

from textual.widgets import DataTable

if TYPE_CHECKING:
    from collections.abc import Generator

    from textual.widgets.data_table import CellKey, RowKey


class SettledTable[CellType](DataTable[CellType]):
    """Drops the cached renders and repaints when the idle step changed a column's width."""

    def _update_column_widths(self, updated_cells: set[CellKey]) -> None:
        with self._repaint_if_widths_change():
            super()._update_column_widths(updated_cells)

    def _update_dimensions(self, new_rows: Iterable[RowKey]) -> None:
        with self._repaint_if_widths_change():
            super()._update_dimensions(new_rows)

    @contextmanager
    def _repaint_if_widths_change(self) -> Generator[None]:
        before = self._drawn_widths()
        yield
        if self._drawn_widths() != before:
            self._clear_caches()
            self.refresh()

    def _drawn_widths(self) -> list[int]:
        labels = self._label_column.content_width  # the row labels are a column of their own
        return [labels, *(column.content_width for column in self.columns.values())]
