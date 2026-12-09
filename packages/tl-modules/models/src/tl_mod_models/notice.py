"""The one notice an external model carries on every surface (ADR-0033 decision 4)."""

from __future__ import annotations

from typing import Final

from tl_mod_models.names import EXTERNAL

#: Shown beside every record, pane header, hit and list row of an external model.
EXTERNAL_NOTICE: Final = "external, access not enforced by the platform"


def notice_for(storage: str) -> str | None:
    """The notice of a record whose model has this storage; ``None`` for a stored one."""
    return EXTERNAL_NOTICE if storage == EXTERNAL else None
