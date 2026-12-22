"""Typed text to a command, for the terminal, the web and the command line (piece S4)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from tl_schema.kit.ir import CommandIR


class AnswerError(ValueError):
    """What a person typed cannot be read. The text names the field's label and the form it takes;
    it never repeats what was typed."""


def parse_answers(command: CommandIR, answers: Mapping[str, str]) -> dict[str, Any]:
    """The inputs by name, as the command model takes them. A blank answer is left out; a blank
    required one, an unknown name or a bad form is an ``AnswerError``. A ``record`` answer stays a
    key: the caller resolves it with ``reads.resolve_record``. ``date`` is YYYY-MM-DD; ``datetime``
    is ISO and must carry a zone; ``bool`` is yes or no."""
    raise NotImplementedError("S4")
