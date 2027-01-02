"""The route commands (P2-RT1 S3): create a traveler, record, confirm, refuse, hold, lift; and
waive, add a step, void (ADR-0051 decision 8).

Every model is ``extra="forbid"``. ``recorded_by``, ``confirmed_by``, ``refused_by``, ``held_by``,
``lifted_by``, ``waived_by``, ``added_by``, ``voided_by``, ``proposal`` and ``actor_roles`` are
never fields: the handler stamps them from the authenticated actor, and a body that names one is
refused as an unknown field (L-P1-SEC1-1).
Every text has a length and is cleaned with ``tl_core.text`` before a handler reads it; free text
holds no record id.
"""

from __future__ import annotations

import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator
from tl_core.services.commands import Command
from tl_core.text import clean_text, refuse_record_ids

MAX_ID = 40
MAX_LOCATION = 40
MAX_KEY = 64
MAX_REASON = 300
MAX_PACKAGE = 80
MAX_INPUTS = 20
MAX_INPUT_TEXT = 200
MAX_SEEN = 50
MAX_EVIDENCE_IDS = 10
ATTEST_PATTERN = r"^[0-9a-f]{64}$"
QUANTITY_PATTERN = r"^[0-9]{1,12}(\.[0-9]{1,3})?$"
_INPUT_KEY = re.compile(r"^[a-z][a-z0-9_]{0,63}(\.[a-z][a-z0-9_]{0,63}){0,3}$")


class _Strict(Command):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


def _one_line(value: str) -> str:
    """A one-line text with something in it, no control or direction characters and no record
    id."""
    if not clean_text(value).strip():
        raise ValueError("text must not be blank")
    return refuse_record_ids(value)


def _aware(value: datetime | None) -> datetime | None:
    if value is not None and (value.tzinfo is None or value.utcoffset() is None):
        raise ValueError("a time must carry its time zone")
    return value


class CreateTraveler(_Strict):
    """Create a traveler for a scope item from a published route. The route's steps are configured
    from the item's fields, its property values and ``inputs`` (extra values: scalar, at most 20).
    The inspection of each gate step is planned and linked in the same unit; the actor needs the
    plan word of the quality module too."""

    subject_id: str = Field(min_length=1, max_length=MAX_ID)
    # the name alone; the handler takes the version the scope has in force
    route_package: str = Field(min_length=1, max_length=MAX_PACKAGE)
    route_id: str = Field(min_length=1, max_length=MAX_KEY)
    route_version: int = Field(ge=1)
    inputs: dict[str, str | int | bool] = Field(default_factory=dict, max_length=MAX_INPUTS)
    activity_ref: str | None = Field(default=None, min_length=1, max_length=MAX_ID)
    location_ref: str | None = Field(default=None, min_length=1, max_length=MAX_ID)

    @field_validator("activity_ref", "location_ref")
    @classmethod
    def _refs(cls, value: str | None) -> str | None:
        return None if value is None else _one_line(value)

    @field_validator("inputs")
    @classmethod
    def _inputs(cls, value: dict[str, str | int | bool]) -> dict[str, str | int | bool]:
        for key, item in value.items():
            if _INPUT_KEY.fullmatch(key) is None:
                raise ValueError("an input name is a lower case name")
            if isinstance(item, str):
                if len(item) > MAX_INPUT_TEXT:
                    raise ValueError("an input text is at most 200 characters")
                # an empty text is allowed; a control or direction mark and a record id are not
                refuse_record_ids(clean_text(item))
        return value


class StepEvidence(_Body):
    """What a step was recorded with: a submission, files, stock lots (each must be readable)."""

    submission_id: str | None = Field(default=None, min_length=1, max_length=MAX_ID)
    file_ids: list[str] = Field(default_factory=list, max_length=MAX_EVIDENCE_IDS)
    lot_ids: list[str] = Field(default_factory=list, max_length=MAX_EVIDENCE_IDS)

    @field_validator("file_ids", "lot_ids")
    @classmethod
    def _ids(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value) or any(not v or len(v) > MAX_ID for v in value):
            raise ValueError("an id is listed twice or is not an id")
        return value


class _OnStep(_Strict):
    traveler_id: str = Field(min_length=1, max_length=MAX_ID)
    step_key: str = Field(min_length=1, max_length=MAX_KEY)


class RecordStep(_OnStep):
    """Record that a step was done: a fact, stamped with the actor and the server time. A second
    fact for the same attempt corroborates the first. ``done_at`` defaults to now. ``attempt`` is
    the attempt the caller saw: the step on another one refuses the command."""

    done_at: datetime | None = None
    quantity: str | None = Field(default=None, pattern=QUANTITY_PATTERN)
    evidence: StepEvidence | None = None
    assignment_id: str | None = Field(default=None, min_length=1, max_length=MAX_ID)
    attempt: int | None = Field(default=None, ge=1)
    # a reconfigure may redefine a step on the same attempt; the value goes into no event
    route_hash: str | None = Field(
        default=None,
        pattern=ATTEST_PATTERN,
        description="The hash of the traveler the caller saw; a traveler on another route "
        "refuses the command.",
    )

    @field_validator("done_at")
    @classmethod
    def _done_at(cls, value: datetime | None) -> datetime | None:
        return _aware(value)


class _OnAttempt(_OnStep):
    attempt: int = Field(ge=1)


class ConfirmStep(_OnAttempt):
    """Confirm a recorded step. ``seen_fact_event_ids`` are the fact events the confirmer saw.
    ``attest_hash`` is the sign code the signer was shown, for a step that has one."""

    seen_fact_event_ids: list[str] = Field(min_length=1, max_length=MAX_SEEN)
    attest_hash: str | None = Field(default=None, pattern=ATTEST_PATTERN)

    @field_validator("seen_fact_event_ids")
    @classmethod
    def _seen(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value) or any(not v or len(v) > MAX_ID for v in value):
            raise ValueError("an id is listed twice or is not an id")
        return value


class RefuseStep(_OnAttempt):
    """Refuse to confirm a recorded step: the attempt fails and the next one opens."""

    reason: str = Field(min_length=1, max_length=MAX_REASON)

    @field_validator("reason")
    @classmethod
    def _reason(cls, value: str) -> str:
        return _one_line(value)


class HoldStep(_OnStep):
    """Hold a step: no one may record it until the hold is lifted."""

    reason: str = Field(min_length=1, max_length=MAX_REASON)

    @field_validator("reason")
    @classmethod
    def _reason(cls, value: str) -> str:
        return _one_line(value)


class LiftHold(_OnStep):
    """Lift the hold of a step. The person who held it may not lift it."""

    reason: str = Field(min_length=1, max_length=MAX_REASON)

    @field_validator("reason")
    @classmethod
    def _reason(cls, value: str) -> str:
        return _one_line(value)


class WaiveStep(_OnAttempt):
    """Waive the open attempt of a step: it needs no work and earns no credit. Not on a strict
    route. ``attest_hash`` is the sign code the signer was shown, for a step that has one."""

    reason: str = Field(min_length=1, max_length=MAX_REASON)
    attest_hash: str | None = Field(default=None, pattern=ATTEST_PATTERN)

    @field_validator("reason")
    @classmethod
    def _reason(cls, value: str) -> str:
        return _one_line(value)


class AddStep(_OnStep):
    """Add another attempt of a finished step, or a step of the pinned route that was left out.
    ``cause_ref`` is the record that calls for it."""

    cause_ref: str = Field(min_length=1, max_length=MAX_ID)


class ReconfigureTraveler(_Strict):
    """Move a traveler that is Open or In progress to another version of its route and to the
    values its subject has now. ``delta_hash`` is that of the preview the actor saw."""

    traveler_id: str = Field(min_length=1, max_length=MAX_ID)
    target_version: int = Field(ge=1)
    delta_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    reason: str = Field(min_length=1, max_length=MAX_REASON)

    @field_validator("reason")
    @classmethod
    def _reason(cls, value: str) -> str:
        return _one_line(value)


class SetTravelerLocation(_Strict):
    """Say where the carried thing is, on a traveler that is Open or In progress."""

    traveler_id: str = Field(min_length=1, max_length=MAX_ID)
    location_ref: str = Field(min_length=1, max_length=MAX_LOCATION)

    @field_validator("location_ref")
    @classmethod
    def _location(cls, value: str) -> str:
        return _one_line(value)


class VoidTraveler(_Strict):
    """Void a traveler that is Open or In progress."""

    traveler_id: str = Field(min_length=1, max_length=MAX_ID)
    reason: str = Field(min_length=1, max_length=MAX_REASON)

    @field_validator("reason")
    @classmethod
    def _reason(cls, value: str) -> str:
        return _one_line(value)
