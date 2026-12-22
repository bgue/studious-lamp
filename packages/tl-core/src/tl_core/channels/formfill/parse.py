"""Text to the value of one question, by its kind (P2-SITEFORMS-S6; design 5.3). Pure: no database,
no clock, never raises. A refusal is ``None``; :func:`shape_of` is the one closed phrase that says
what was expected (never the answer). ``NO`` is the discard word and is never an answer.
"""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, Final

from tl_core.forms.types import MAX_ANSWER_TEXT

#: Kinds a message cannot answer; an optional one is skipped by the driver.
SKIPPED_KINDS: Final = frozenset({"photo", "signature", "record"})
_NUMBER = re.compile(r"[+-]?[0-9]{1,15}(?:[.,][0-9]{1,6})?")
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_TIME = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]")
_YES: Final = {"1": "yes", "Y": "yes", "YES": "yes"}
_NO: Final = {"2": "no", "N": "no"}
_NA: Final = {"3": "na", "NA": "na", "N/A": "na"}
_ANSWERS: Final = {**_YES, **_NO, **_NA}
_SEPARATORS = re.compile(r"[,\s]+")


def _clean(raw: str) -> str:
    """The text as typed, without control characters; the ends trimmed."""
    return "".join(c for c in raw if c == "\n" or c.isprintable()).strip()


def _num(value: Decimal) -> int | float:
    return int(value) if value == value.to_integral_value() else float(value)


def _choices(field: dict[str, Any]) -> list[str]:
    raw: Any = field.get("choices") or []
    return [c for c in raw if isinstance(c, str)] if isinstance(raw, list) else []  # pyright: ignore[reportUnknownVariableType]


def _one(text: str, choices: list[str]) -> str | None:
    if text.isdecimal() and 1 <= int(text) <= len(choices):
        return choices[int(text) - 1]
    folded = text.casefold()
    hits = [c for c in choices if c.casefold() == folded]
    return hits[0] if len(hits) == 1 else None


def value_of(field: dict[str, Any], raw: str) -> Any | None:
    """The value ``raw`` stands for as an answer to ``field``, or ``None`` when it is none."""
    kind = field.get("kind")
    text = _clean(raw)
    if not text:
        return None
    if kind == "yes_no_na":
        return _ANSWERS.get(text.upper())
    if kind == "number":
        if _NUMBER.fullmatch(text) is None:
            return None
        try:
            value = _num(Decimal(text.replace(",", ".")))
        except InvalidOperation:
            return None
        low, high = field.get("min"), field.get("max")
        if isinstance(low, (int, float)) and value < low:
            return None
        if isinstance(high, (int, float)) and value > high:
            return None
        return value
    if kind == "choice":
        return _one(text, _choices(field))
    if kind == "multi":
        picked: list[str] = []
        for part in _SEPARATORS.split(text):
            hit = _one(part, _choices(field))
            if hit is None or hit in picked:
                return None
            picked.append(hit)
        return picked or None
    if kind == "date":
        if _DATE.fullmatch(text) is None:
            return None
        try:
            date.fromisoformat(text)
        except ValueError:
            return None
        return text
    if kind == "time":
        return text if _TIME.fullmatch(text) else None
    if kind == "text":
        return text if len(text) <= MAX_ANSWER_TEXT else None
    return None


def _bound(value: Any) -> str | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    shown = f"{value:.6f}".rstrip("0").rstrip(".") if isinstance(value, float) else str(value)
    return shown if re.fullmatch(r"-?[0-9]{1,15}(?:\.[0-9]{1,6})?", shown) else None


def shape_of(field: dict[str, Any]) -> str:
    """One phrase of the closed set of ``form.bad``: what the question expects."""
    kind = field.get("kind")
    if kind == "number":
        low, high = _bound(field.get("min")), _bound(field.get("max"))
        if low is not None and high is not None:
            return f"a number from {low} to {high}"
        if low is not None:
            return f"a number of at least {low}"
        if high is not None:
            return f"a number of at most {high}"
        return "a number"
    if kind == "yes_no_na":
        return "1, 2 or 3"
    if kind in ("choice", "multi"):
        n = min(len(_choices(field)), 99)
        return f"a number from 1 to {n}" if kind == "choice" else f"numbers from 1 to {n}, as 1 3"
    if kind == "date":
        return "a date as YYYY-MM-DD"
    if kind == "time":
        return "a time as HH:MM"
    return "a shorter answer" if kind == "text" else "an answer in words"
