"""The texts of the stop-work: the echo and the results (ADR-0037 d9; wording is the G6b review).

Each text is a row of the notifier's closed set (``notify/templates.py``), filled with record keys
only, so a line can never carry a title, an area or a name. This module only picks the row.
"""

from __future__ import annotations

from collections.abc import Sequence

from tl_core.channels.notify.templates import (
    HALT_CANCELLED,
    HALT_DONE,
    HALT_ECHO,
    HALT_LIMIT,
    HALT_NONE,
    HALT_NOTHING,
    HALT_PARTIAL,
    HALT_REFUSED,
    HALT_TOLD,
    HALT_TOOMANY,
    HALT_WHICH,
    render,
)

#: The labels of the two chat buttons (their ids are S4's ``confirm`` and ``decline`` actions).
LABEL_SUSPEND = "Suspend"
LABEL_CANCEL = "Cancel"
#: The reason of every ``SuspendPermit`` run by text: fixed, no text of the sender's.
REASON = "Stop work by text"


def echo(keys: Sequence[str]) -> tuple[str, str]:
    """The template id and the text that says what a ``Y`` would suspend."""
    return HALT_ECHO, render(HALT_ECHO, keys=keys)


def result(suspended: Sequence[str], skipped: Sequence[str]) -> tuple[str, str]:
    """What the confirm did: all suspended, or some, with the ones no longer active named."""
    if skipped or not suspended:
        return HALT_PARTIAL, render(HALT_PARTIAL, keys=suspended, skipped=skipped)
    return HALT_DONE, render(HALT_DONE, keys=suspended)


def fixed(template_id: str) -> tuple[str, str]:
    """A line with no filling (``halt.which``, ``halt.none``, ``halt.nothing``, ...)."""
    return template_id, render(template_id)


WHICH = HALT_WHICH
NONE = HALT_NONE
TOOMANY = HALT_TOOMANY
LIMIT = HALT_LIMIT
TOLD = HALT_TOLD
NOTHING = HALT_NOTHING
REFUSED = HALT_REFUSED
CANCELLED = HALT_CANCELLED
