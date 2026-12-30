"""The refusals of the completions commands (fixed words)."""

from __future__ import annotations

from typing import Final

MSG_NEEDS_PARENT: Final = "a subsystem needs a system as its parent"
MSG_NO_PARENT: Final = "a system has no parent"
MSG_NO_ROUTE: Final = "no turnover route is in force for this project"
MSG_TWO_ROUTES: Final = "more than one package in force has a turnover route"
MSG_KEY_SPACE: Final = "a key has no space at its start or end"
MSG_GATE: Final = "a turnover route has no inspection step"
MSG_NOT_PROJECT: Final = "systems belong to a project"
