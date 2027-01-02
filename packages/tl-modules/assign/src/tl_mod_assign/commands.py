"""The assign commands (P2-RT1 S3): offer, accept, mark done, confirm, cancel; decline, counter and
answer a counter (P2-RT2A S4).

Every model is ``extra="forbid"``. ``offered_by``, ``accepted_by``, ``done_by``, ``confirmed_by``,
``cancelled_by``, ``declined_by``, ``countered_by``, ``answered_by`` and ``actor_roles`` are never
fields: the handler stamps them from the authenticated actor (L-P1-SEC1-1). Every text has a length
and is cleaned with ``tl_core.text``;
free text holds no record id.
"""

from __future__ import annotations

from datetime import date
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from tl_core.services.commands import Command
from tl_core.text import clean_text, refuse_record_ids

MAX_ID = 40
MAX_KEY = 64
MAX_REASON = 300
MAX_LINES = 20
MAX_TEXT = 200
MAX_SHORT = 64
MAX_SEEN = 50
DATE_PATTERN = r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"
QUANTITY_PATTERN = r"^[0-9]{1,12}(\.[0-9]{1,3})?$"


class _Strict(Command):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


def _one_line(value: str) -> str:
    if not clean_text(value).strip():
        raise ValueError("text must not be blank")
    return refuse_record_ids(value)


def _day(value: str) -> str:
    try:
        date.fromisoformat(value)
    except ValueError:
        raise ValueError("a date must be a calendar date, YYYY-MM-DD") from None
    return value


class Line(_Body):
    """One line of an offer: a step of a traveler, or a piece of work in words."""

    kind: Literal["step", "work"]
    traveler_id: str | None = Field(default=None, min_length=1, max_length=MAX_ID)
    step_key: str | None = Field(default=None, min_length=1, max_length=MAX_KEY)
    text: str | None = Field(default=None, min_length=1, max_length=MAX_TEXT)
    qty: str | None = Field(default=None, pattern=QUANTITY_PATTERN)
    unit: str | None = Field(default=None, min_length=1, max_length=16)

    @field_validator("text", "unit")
    @classmethod
    def _text(cls, value: str | None) -> str | None:
        return None if value is None else _one_line(value)

    @model_validator(mode="after")
    def _fits_kind(self) -> Self:
        if self.kind == "step":
            ok = (
                self.traveler_id is not None
                and self.step_key is not None
                and self.text is None
                and self.qty is None
                and self.unit is None
            )
        else:
            ok = self.text is not None and self.traveler_id is None and self.step_key is None
        if not ok:
            raise ValueError("a line needs a step of a traveler, or the words of the work")
        return self


class OfferAssignment(_Strict):
    """Offer lines of work to a person or a crew for a window of days. ``assignee_id`` is the
    person's actor (``user:<name>``), or the crew's record id when ``assignee_kind`` is ``crew``;
    the step lines of one offer belong to one traveler. ``reassigned_from`` names a declined,
    missed or cancelled assignment this one replaces; whom that one bars is barred here too."""

    assignee_kind: Literal["person", "crew"] = "person"
    assignee_id: str = Field(min_length=1, max_length=MAX_ID)
    window_start: str = Field(pattern=DATE_PATTERN)
    window_end: str = Field(pattern=DATE_PATTERN)
    shift: str | None = Field(default=None, min_length=1, max_length=MAX_SHORT)
    place: str | None = Field(default=None, min_length=1, max_length=MAX_TEXT)
    location_ref: str | None = Field(default=None, min_length=1, max_length=MAX_ID)
    lines: list[Line] = Field(min_length=1, max_length=MAX_LINES)
    reassigned_from: str | None = Field(default=None, min_length=1, max_length=MAX_ID)

    @field_validator("window_start", "window_end")
    @classmethod
    def _days(cls, value: str) -> str:
        return _day(value)

    @field_validator("shift", "place", "location_ref")
    @classmethod
    def _words(cls, value: str | None) -> str | None:
        return None if value is None else _one_line(value)


class _OnAssignment(_Strict):
    assignment_id: str = Field(min_length=1, max_length=MAX_ID)


class AcceptAssignment(_OnAssignment):
    """The assignee, or the foreman of an assigned crew, accepts an offered assignment."""


class MarkAssignmentDone(_OnAssignment):
    """The assignee, or a member of an assigned crew, says the work is done; each step line needs a
    fact of its current attempt recorded under it."""


class MarkOnTheWay(_OnAssignment):
    """The assignee, or a member of an assigned crew, says the accepted work is on its way; an open
    blocking constraint of the start phase refuses it."""


class MarkOnSite(_OnAssignment):
    """The assignee, or a member of an assigned crew, says they are on site."""


class MarkMissed(_OnAssignment):
    """The person who offered it, or a controller, marks work missed after the last day of its
    window; nobody the work was offered to may."""

    reason: str = Field(min_length=1, max_length=MAX_REASON)

    @field_validator("reason")
    @classmethod
    def _reason(cls, value: str) -> str:
        return _one_line(value)


class CancelAssignment(_OnAssignment):
    """The person who offered it, or a controller, cancels an offered, countered, accepted, on the
    way or done one; not one that is on site."""

    reason: str = Field(min_length=1, max_length=MAX_REASON)

    @field_validator("reason")
    @classmethod
    def _reason(cls, value: str) -> str:
        return _one_line(value)


class DeclineAssignment(_OnAssignment):
    """The assignee, or the foreman of an assigned crew, declines an offered or countered one."""

    reason: str = Field(min_length=1, max_length=MAX_REASON)

    @field_validator("reason")
    @classmethod
    def _reason(cls, value: str) -> str:
        return _one_line(value)


class CounterAssignment(_OnAssignment):
    """The assignee, or the foreman of an assigned crew, proposes another window for an offered
    one. Nothing of the offer changes until the proposal is accepted."""

    window_start: str = Field(pattern=DATE_PATTERN)
    window_end: str = Field(pattern=DATE_PATTERN)
    shift: str | None = Field(default=None, min_length=1, max_length=MAX_SHORT)
    reason: str = Field(min_length=1, max_length=MAX_REASON)

    @field_validator("window_start", "window_end")
    @classmethod
    def _days(cls, value: str) -> str:
        return _day(value)

    @field_validator("shift", "reason")
    @classmethod
    def _words(cls, value: str | None) -> str | None:
        return None if value is None else _one_line(value)


class AnswerCounter(_OnAssignment):
    """The person who offered it, or a controller, accepts or rejects a proposed window; nobody the
    work was offered to may. ``window_start`` and ``window_end`` name the proposal the answer is
    about; when another one stands by then the answer is refused."""

    accept: bool
    window_start: str | None = Field(default=None, pattern=DATE_PATTERN)
    window_end: str | None = Field(default=None, pattern=DATE_PATTERN)

    @model_validator(mode="after")
    def _names_both_days(self) -> Self:
        if (self.window_start is None) != (self.window_end is None):
            raise ValueError("window_start and window_end come together")
        return self


class SeenLine(_Body):
    """What the confirmer saw for one step line: the attempt and its fact events."""

    traveler_id: str = Field(min_length=1, max_length=MAX_ID)
    step_key: str = Field(min_length=1, max_length=MAX_KEY)
    attempt: int = Field(ge=1)
    seen_fact_event_ids: list[str] = Field(min_length=1, max_length=MAX_SEEN)

    @field_validator("seen_fact_event_ids")
    @classmethod
    def _ids(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value) or any(not v or len(v) > MAX_ID for v in value):
            raise ValueError("an id is listed twice or is not an id")
        return value


class ConfirmAssignment(_OnAssignment):
    """Confirm a done assignment: every step line is confirmed in the same unit, or none is. Needs
    both ``assign.confirm`` and ``route.step.confirm``."""

    seen: list[SeenLine] = Field(default_factory=list, max_length=MAX_LINES)
