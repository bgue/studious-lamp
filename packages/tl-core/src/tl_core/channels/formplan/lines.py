"""The six fixed lines of a form's confirm (ADR-0038 d1; P2-SITEFORMS-S5). Their texts are rows of
the closed set in ``notify/templates.py``; this module only picks the row. None holds a code, a
key, a name or record text; ``form.wrong`` names the tries left and nothing else."""

from __future__ import annotations

from tl_core.channels.notify.templates import (
    FORM_CHANGED,
    FORM_EXPIRED,
    FORM_LOCKED,
    FORM_REFUSED,
    FORM_VOID,
    FORM_WRONG,
    render,
)

WRONG = FORM_WRONG
VOID = FORM_VOID
LOCKED = FORM_LOCKED
EXPIRED = FORM_EXPIRED
CHANGED = FORM_CHANGED
REFUSED = FORM_REFUSED


def fixed(template_id: str) -> tuple[str, str]:
    """A line with no filling: the template id and its text."""
    return template_id, render(template_id)


def wrong(tries: int) -> tuple[str, str]:
    """``form.wrong`` with the number of tries left (1 or 2)."""
    return WRONG, render(WRONG, tries=tries)
