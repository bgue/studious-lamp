"""The scaffold register and record: the generic register screens with their slug set (ADR-0046).

``state_filter`` and ``overdue`` name two of the register's filters, as callers of the old screen
read and set them.
"""

from __future__ import annotations

from tl_tui.widgets.register_log import RegisterLogScreen
from tl_tui.widgets.register_page import RegisterPage


class ScaffoldScreen(RegisterPage):
    """One scaffold in full, with its inspections."""

    slug = "scaffolds"


class ScaffoldLogScreen(RegisterLogScreen):
    """The scaffolds of ``project`` (the id, not the scope)."""

    slug = "scaffolds"

    @property
    def state_filter(self) -> str | None:
        return self.filters.get("state")

    @state_filter.setter
    def state_filter(self, value: str | None) -> None:
        if value is None:
            self.filters.pop("state", None)
        else:
            self.filters["state"] = value

    @property
    def overdue(self) -> bool:
        return "overdue" in self.filters

    @overdue.setter
    def overdue(self, value: bool) -> None:
        if value:
            self.filters["overdue"] = "true"
        else:
            self.filters.pop("overdue", None)

    def page_screen(self, key: str) -> ScaffoldScreen:
        return ScaffoldScreen(self.client, self.project, key)


__all__ = ["ScaffoldLogScreen", "ScaffoldScreen"]
