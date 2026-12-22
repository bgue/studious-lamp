"""Typed text to a command, for the terminal, the web and the command line (piece S4)."""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping
from datetime import date, datetime
from typing import Any, Final

from tl_schema.kit.ir import CommandIR, InputIR, InputKind

MSG_UNKNOWN_INPUT: Final = "unknown input"
_INT: Final = re.compile(r"[+-]?[0-9]+")
_DECIMAL: Final = re.compile(r"[+-]?([0-9]+(\.[0-9]*)?|\.[0-9]+)")
_DATE: Final = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


class AnswerError(ValueError):
    """What a person typed cannot be read. The text names the field's label and the form it takes;
    it never repeats what was typed."""


def _matched(pattern: re.Pattern[str], value: str) -> str:
    if pattern.fullmatch(value) is None:
        raise ValueError
    return value


def _bool(value: str) -> bool:
    return {"yes": True, "no": False}[value.lower()]


def _date(value: str) -> str:
    date.fromisoformat(_matched(_DATE, value))
    return value


def _datetime(value: str) -> str:
    parsed = datetime.fromisoformat(value)
    if parsed.utcoffset() is None:
        raise ValueError
    return parsed.isoformat()


def _no_constant(_: str) -> Any:
    raise ValueError


#: Per kind with a form of its own: the reader (of the stripped text) and what to say it takes.
_FORMS: Final[Mapping[InputKind, tuple[Callable[[str], Any], str]]] = {
    "int": (lambda v: int(_matched(_INT, v)), "a whole number"),
    "decimal": (lambda v: _matched(_DECIMAL, v), "a number"),
    "bool": (_bool, "yes or no"),
    "date": (_date, "a date, YYYY-MM-DD"),
    "datetime": (_datetime, "a date and time with its zone, such as 2026-01-31T14:30+01:00"),
    "json": (lambda v: json.loads(v, parse_constant=_no_constant), "JSON"),
}


def _read(field: InputIR, typed: str) -> Any:
    if field.kind in ("line", "text"):
        return typed
    value = typed.strip()
    if field.kind == "choice":
        if value not in field.choices:
            raise AnswerError(f"{field.label} takes one of: {', '.join(field.choices)}")
        return value
    if field.kind not in _FORMS:
        return value  # a record: the key, for ``reads.resolve_record``
    read, form = _FORMS[field.kind]
    try:
        return read(value)
    except (ValueError, KeyError, OverflowError, RecursionError):
        # ``from None``: the cause would quote what was typed
        raise AnswerError(f"{field.label} takes {form}") from None


def parse_answers(command: CommandIR, answers: Mapping[str, str]) -> dict[str, Any]:
    """The inputs by name, as the command model takes them. A blank answer is left out; a blank
    required one, an unknown name or a bad form is an ``AnswerError``. A ``record`` answer stays a
    key: the caller resolves it with ``reads.resolve_record``. ``date`` is YYYY-MM-DD; ``datetime``
    is ISO and must carry a zone; ``bool`` is yes or no."""
    if set(answers) - {field.name for field in command.inputs}:
        raise AnswerError(MSG_UNKNOWN_INPUT)
    parsed: dict[str, Any] = {}
    for field in command.inputs:
        typed = answers.get(field.name, "")
        if typed.strip():
            parsed[field.name] = _read(field, typed)
        elif field.required:
            raise AnswerError(f"{field.label} is required")
    return parsed
