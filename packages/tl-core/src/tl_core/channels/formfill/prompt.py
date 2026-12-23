"""The question text of a message form as a prompt (P2-SITEFORMS-S6; ADR-0038 d1; plan Sec-7).

The prompt class holds the question text of a Published, message-checked template (at most 160
characters), the numbered choices and the fixed instructions, and nothing else: no record text, no
project text, no lookup display, no earlier answer. This is the only place that builds the one
filling of ``form.question``; ``render`` checks its bound (480 characters). Choice labels are cut
for display only (they are still matched whole).
"""

from __future__ import annotations

from typing import Any, Final

from tl_core.channels.notify.templates import MAX_PROMPT_CHARS
from tl_core.forms.runner import Step

HELP_LINE: Final = "Reply NO to stop this form. A reply that starts with STOP ends all texts."
_LABEL_CHARS: Final = 30
_QUESTION_CHARS: Final = 160


def _line(value: object, cap: int) -> str:
    """One line of template text: whitespace folded, cut at ``cap``."""
    return " ".join(str(value).split())[:cap]


def prompt_of(step: Step, number: int, total: int) -> str:
    """The prompt of the current question, within ``MAX_PROMPT_CHARS``. ``number`` and ``total``
    count the questions a message can answer (a skipped photo is not one)."""
    lines = [f"Question {number} of {total}: {_line(step.text, _QUESTION_CHARS)}"]
    kind = step.kind
    if kind == "yes_no_na":
        lines.append("1 yes, 2 no, 3 n/a")
    elif kind in ("choice", "multi"):
        if kind == "multi":
            lines.append("Reply with the numbers, like 1 3")
        lines += [f"{i}. {_line(c, _LABEL_CHARS)}" for i, c in enumerate(step.choices, start=1)]
    elif kind == "number":
        unit = _line(step.unit, 12) if step.unit else ""
        low, high = step.min, step.max
        span = "" if low is None and high is None else f" ({_range(low, high)})"
        lines.append(f"A number{f' in {unit}' if unit else ''}{span}")
    elif kind == "date":
        lines.append("A date as YYYY-MM-DD")
    elif kind == "time":
        lines.append("A time as HH:MM")
    if not step.required:
        lines.append("Reply SKIP to leave it out.")
    if kind == "text":
        lines.append(HELP_LINE)
    return "\n".join(lines)[:MAX_PROMPT_CHARS]


def _range(low: Any, high: Any) -> str:
    if low is not None and high is not None:
        return f"{low} to {high}"
    return f"at least {low}" if low is not None else f"at most {high}"
