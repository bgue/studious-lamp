"""The problems a template's question list has, as the definition page lists them (P2-SITEFORMS T1).

Pure: no I/O. ``validate_questions`` gives the question problems; when the template may be sent by
message, ``message_problems`` adds why it cannot be. The web page calls this rather than importing
``tl_core.forms`` itself (the web import guard keeps ``tl_web`` off the core form rules).
"""

from __future__ import annotations

from typing import Any

from tl_core.forms.message import message_problems
from tl_core.forms.rules import validate_questions


def question_problems(
    fields: list[dict[str, Any]], *, fmt: int, answer_class: str | None, message: bool
) -> list[str]:
    """One text per problem; ``[]`` means the questions can be published."""
    problems = validate_questions(fields, fmt=fmt)
    if message:
        problems += message_problems(fields, answer_class=answer_class)
    return problems
