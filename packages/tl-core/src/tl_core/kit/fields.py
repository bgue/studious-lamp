"""The base and the field types of the generated command models (``_kit.py``)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BeforeValidator, ConfigDict, Field

from tl_core.services.commands import Command
from tl_core.text import clean_text

MAX_ID = 40


def _one_line(value: str) -> str:
    if not clean_text(value).strip():
        raise ValueError("text must not be blank")
    return value


def _newlines(value: object) -> object:
    """A web form sends a line break as CR LF; a lone CR stays and is refused."""
    return value.replace("\r\n", "\n") if isinstance(value, str) else value


def _block(value: str) -> str:
    if not value.strip():
        raise ValueError("text must not be blank")
    clean_text(value.replace("\n", "").replace("\t", ""))
    return value


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("a time must carry its time zone")
    return value


#: A text with something in it, no control or direction characters.
Line = Annotated[str, AfterValidator(_one_line)]
#: Text of several lines, not blank: newline and tab, no other control or direction character.
Block = Annotated[str, BeforeValidator(_newlines), AfterValidator(_block)]
#: A time that carries its zone.
AwareTime = Annotated[datetime, AfterValidator(_aware)]


class KitCommand(Command):
    """Refuses a field it does not know: an actor field is never an input."""

    model_config = ConfigDict(extra="forbid")


RecordId = Annotated[str, Field(min_length=1, max_length=MAX_ID)]
