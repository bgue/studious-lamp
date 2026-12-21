"""What a form needs to be answered safely by text message, and the numbering code check
(ADR-0080 decisions 6 and 7; design 5.2).

Pure: no database, clock or file. ``message_problems`` takes the limits as arguments (they are
constants in ``types`` until the ``forms.message.*`` settings are read by the caller), and
``numbering_code_problem`` takes the key codes already taken as an argument (the caller reads them
from the numbering patterns). Each rule has one fixed text; a text names a field id or the code and
never repeats an answer or the whole template.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

from tl_core.channels.reserved import first_word, reserved_set
from tl_core.forms.types import (
    MESSAGE_MAX_CHOICES,
    MESSAGE_MAX_FIELDS,
    MESSAGE_MAX_QUESTION,
    MESSAGE_MAX_TEXT_FIELDS,
    NUMBERING_CODE_PATTERN,
)

#: The words the message grammar of this plan reads first (``HALT`` is the stop-work verb). A label
#: that begins with one would be read as a command when it is sent back as an answer.
FORM_GRAMMAR_VERBS: tuple[str, ...] = (
    "FORMS",
    "FILL",
    "BACK",
    "SKIP",
    "SAVE",
    "NO",
    "YES",
    "HALT",
)

_CODE = re.compile(NUMBERING_CODE_PATTERN)


def _fid(field: dict[str, Any], i: int) -> str:
    fid = field.get("id")
    return fid if isinstance(fid, str) and fid else f"question {i}"


def _reserved_first(text: Any) -> bool:
    """The first word of ``text``, normalised as for opt-outs, is a reserved word or a verb."""
    if not isinstance(text, str):
        return False
    return first_word(text) in reserved_set() | set(FORM_GRAMMAR_VERBS)


def message_problems(
    fields: list[dict[str, Any]],
    *,
    answer_class: str | None,
    max_fields: int = MESSAGE_MAX_FIELDS,
    max_text_fields: int = MESSAGE_MAX_TEXT_FIELDS,
) -> list[str]:
    """Why a template cannot list ``message`` in its channels; ``[]`` means it can."""
    out: list[str] = []
    if answer_class is not None:
        out.append(f"form: a message form has no answer class, not {answer_class}")
    texts = 0
    for i, field in enumerate(fields, start=1):
        if not isinstance(field, dict):  # pyright: ignore[reportUnnecessaryIsInstance]
            continue
        fid = _fid(field, i)
        kind = field.get("kind")
        if i == max_fields + 1:
            out.append(f"{fid}: a message form has at most {max_fields} fields")
        text = field.get("text")
        if isinstance(text, str) and len(text) > MESSAGE_MAX_QUESTION:
            out.append(f"{fid}: question text is over {MESSAGE_MAX_QUESTION} characters")
        if kind in ("photo", "signature") and field.get("required") is True:
            out.append(f"{fid}: a required {kind} cannot be answered by message")
        choices = field.get("choices")
        if kind in ("choice", "multi") and isinstance(choices, list):
            if len(choices) > MESSAGE_MAX_CHOICES:  # pyright: ignore[reportUnknownArgumentType]
                out.append(f"{fid}: more than {MESSAGE_MAX_CHOICES} options for a {kind} question")
        if kind == "text":
            texts += 1
            if texts == max_text_fields + 1:
                out.append(f"{fid}: a message form has at most {max_text_fields} text questions")
        out.extend(_first_word_problems(fid, field))
    return out


def _first_word_problems(fid: str, field: dict[str, Any]) -> list[str]:
    out: list[str] = []
    if _reserved_first(field.get("text")):
        out.append(f"{fid}: question text begins with a word the message line reads as a command")
    if _reserved_first(field.get("help")):
        out.append(f"{fid}: help text begins with a word the message line reads as a command")
    choices = field.get("choices")
    if isinstance(choices, list):
        for label in choices:  # pyright: ignore[reportUnknownVariableType]
            if _reserved_first(label):
                out.append(
                    f"{fid}: a choice begins with a word the message line reads as a command"
                )
                break
    return out


def numbering_code_problem(code: str | None, taken: Iterable[str]) -> str | None:
    """Why ``code`` cannot number a lineage, or ``None``. ``taken`` holds the ``type_code`` of every
    numbering pattern: a form key must never be another record's key."""
    if code is None:
        return None
    if not isinstance(code, str) or _CODE.fullmatch(code) is None:  # pyright: ignore[reportUnnecessaryIsInstance]
        return "numbering code: two to four capital letters"
    if code in set(taken):
        return f"numbering code {code}: is the key code of another record type"
    return None
