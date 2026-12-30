"""The names the completions module shares between its files."""

from __future__ import annotations

from typing import Final

SYSTEM: Final = "completions.System"
RECORD_TYPES: Final = frozenset({SYSTEM})
SYSTEM_TABLE: Final = "cur_completions_system"
SYSTEM_CREATED: Final = "System.Created"
KIND_SYSTEM: Final = "system"
KIND_SUBSYSTEM: Final = "subsystem"
TURNOVER_ROUTE: Final = "subsystem-turnover"
#: The states of a check sheet that stands: not a draft, not returned (the forms module's names).
SHEET_STANDS: Final = ("Submitted", "Accepted")
