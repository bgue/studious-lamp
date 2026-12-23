"""The forms commands (P2-FORMS S3, S7c): templates (draft, edit, publish, revise, retire),
submissions (save a draft, discard, submit), review (accept, return, void) and intake (issue and
revoke a code, accept and reject a received item).

``FORMS_COMMANDS`` (``module.py``) holds one row per model. ``access`` is the fine access word of
``schema/settings/access-words.yaml``. Every model is ``extra="forbid"``: the author of a submission
is never a field, it is the actor of the command. A command that changes a record takes
``expected_version`` (``None`` skips the check). Texts are cleaned with ``tl_core.text``. A list of
answers or fields is bounded here so a hostile body costs a bounded amount of work; what the rules
say about its content is the handler's (``tl_core.forms.rules``).
"""

from __future__ import annotations

import json
from datetime import date
from typing import Any, Literal

from pydantic import ConfigDict, Field, StrictInt, field_validator, model_validator
from tl_core.forms.types import CHANNELS, MAX_FIELDS, NUMBERING_CODE_PATTERN
from tl_core.services.commands import Command
from tl_core.text import clean_text

from tl_mod_forms.audience import MAX_AUDIENCE_BODY

MAX_TITLE = 200
MAX_NOTE = 300
MAX_ID = 40
MAX_TYPE = 64
MAX_ANSWERS = 2 * MAX_FIELDS
MAX_FIELD_LIST = 2 * MAX_FIELDS
MAX_ACCEPTS = 5
MAX_HEADING = 60
MAX_ROLE = 64
MAX_COMMAND_ARGS_BYTES = 64 * 1024
CODE_HASH_PATTERN = r"^[0-9a-f]{64}$"

AnswerClass = Literal["internal", "restricted", "privileged"]
Channel = Literal["web", "message"]  # the members of ``tl_core.forms.types.CHANNELS``
EDIT_FIELDS = (
    "title",
    "fields",
    "form_code",
    "answer_class",
    "intake",
    "purpose",
    "accepts_as",
    "numbering_code",
    "channels",
)
#: The code a route step names a form by: the route code of ADR-0040 (``ROUTE_CODE_PATTERN``).
FORM_CODE_PATTERN = r"^[a-z][a-z0-9_-]{0,39}$"


def _text(value: str) -> str:
    """A one-line text with something in it, with no control or direction characters."""
    if not clean_text(value).strip():
        raise ValueError("text must not be blank")
    return value


def _clean_tree(value: Any) -> None:
    """Every text inside a field list is one clean line (a template holds no control character)."""
    if isinstance(value, str):
        clean_text(value)
    elif isinstance(value, dict):
        for key, item in value.items():  # pyright: ignore[reportUnknownVariableType]
            clean_text(str(key))  # pyright: ignore[reportUnknownArgumentType]
            _clean_tree(item)
    elif isinstance(value, list):
        for item in value:  # pyright: ignore[reportUnknownVariableType]
            _clean_tree(item)


def _channels(value: list[str] | None) -> list[str] | None:
    """One to two distinct channels from ``CHANNELS``."""
    if value is not None:
        if not value or len(set(value)) != len(value) or not set(value) <= set(CHANNELS):
            raise ValueError("channels are web, message or both, each once")
    return value


def _field_list(value: list[dict[str, Any]] | None) -> list[dict[str, Any]] | None:
    if value is not None:
        _clean_tree(value)
    return value


class _Strict(Command):
    model_config = ConfigDict(extra="forbid")


# --- templates ---------------------------------------------------------------------------------


class DraftFormTemplate(_Strict):
    """Make a template as a Draft (company scope, key ``TPL-0001``). The field list must be clean
    (``validate_questions``): an incomplete template is not stored."""

    title: str = Field(min_length=1, max_length=MAX_TITLE)
    format_version: Literal[1, 2, 3] = 3
    fields: list[dict[str, Any]] = Field(max_length=MAX_FIELD_LIST)
    form_code: str | None = Field(default=None, pattern=FORM_CODE_PATTERN)
    bound_record_type: str | None = Field(default=None, min_length=1, max_length=MAX_TYPE)
    answer_class: AnswerClass | None = None
    intake: Literal["public"] | None = None
    purpose: Literal["request", "sign_on"] | None = None
    accepts_as: list[str] | None = Field(default=None, max_length=MAX_ACCEPTS)
    numbering_code: str | None = Field(default=None, pattern=NUMBERING_CODE_PATTERN)
    channels: list[Channel] = Field(default_factory=lambda: ["web"], max_length=len(CHANNELS))

    @field_validator("channels")
    @classmethod
    def _channel_list(cls, value: list[str]) -> list[str]:
        return _channels(value) or []

    @field_validator("title", "bound_record_type")
    @classmethod
    def _one_line(cls, value: str | None) -> str | None:
        return None if value is None else _text(value)

    @field_validator("fields")
    @classmethod
    def _fields(cls, value: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return _field_list(value) or []

    @field_validator("accepts_as")
    @classmethod
    def _accepts(cls, value: list[str] | None) -> list[str] | None:
        if value is not None:
            for name in value:
                _text(name)
        return value


class _OnTemplate(_Strict):
    template_id: str = Field(min_length=1, max_length=MAX_ID)
    expected_version: int | None = Field(default=None, ge=1)


class EditFormTemplate(_OnTemplate):
    """Change fields of a Draft template; at least one is named. A field left out stays; an optional
    field sent as ``null`` clears (the title and the field list cannot be cleared)."""

    title: str | None = Field(default=None, min_length=1, max_length=MAX_TITLE)
    fields: list[dict[str, Any]] | None = Field(default=None, max_length=MAX_FIELD_LIST)
    form_code: str | None = Field(default=None, pattern=FORM_CODE_PATTERN)
    answer_class: AnswerClass | None = None
    intake: Literal["public"] | None = None
    purpose: Literal["request", "sign_on"] | None = None
    accepts_as: list[str] | None = Field(default=None, max_length=MAX_ACCEPTS)
    numbering_code: str | None = Field(default=None, pattern=NUMBERING_CODE_PATTERN)
    channels: list[Channel] | None = Field(default=None, max_length=len(CHANNELS))

    @field_validator("title")
    @classmethod
    def _one_line(cls, value: str | None) -> str | None:
        return None if value is None else _text(value)

    @field_validator("channels")
    @classmethod
    def _channel_list(cls, value: list[str] | None) -> list[str] | None:
        return _channels(value)

    @field_validator("fields")
    @classmethod
    def _fields(cls, value: list[dict[str, Any]] | None) -> list[dict[str, Any]] | None:
        return _field_list(value)

    @field_validator("accepts_as")
    @classmethod
    def _accepts(cls, value: list[str] | None) -> list[str] | None:
        if value is not None:
            for name in value:
                _text(name)
        return value

    @model_validator(mode="after")
    def _something(self) -> EditFormTemplate:
        sent = [f for f in EDIT_FIELDS if f in self.model_fields_set]
        if not sent:
            raise ValueError("name at least one field to change")
        for required in ("title", "fields", "channels"):
            if required in sent and getattr(self, required) is None:
                raise ValueError(f"{required} cannot be cleared")
        return self


class PublishFormTemplate(_OnTemplate):
    """Draft to Published: the questions are checked again, the content hash is fixed."""


class ReviseFormTemplate(_OnTemplate):
    """A Published or Retired template to a new Draft, version n+1, same fields and flags."""


class RetireFormTemplate(_OnTemplate):
    """A Published or Draft template to Retired, the final state."""


# --- submissions -------------------------------------------------------------------------------


class _Fill(_Strict):
    """What a save and a submit carry: the whole state of the draft. ``template_id`` starts a form
    (no ``draft_id``); ``draft_id`` continues one, whose template is the one it was started with."""

    template_id: str | None = Field(default=None, min_length=1, max_length=MAX_ID)
    draft_id: str | None = Field(default=None, min_length=1, max_length=MAX_ID)
    subject_id: str | None = Field(default=None, min_length=1, max_length=MAX_ID)
    answers: list[dict[str, Any]] = Field(max_length=MAX_ANSWERS)
    expected_version: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def _one_of(self) -> _Fill:
        if (self.template_id is None) == (self.draft_id is None):
            raise ValueError("name the template to start a form or the draft to continue, not both")
        return self


class SaveFormDraft(_Fill):
    """Save a draft: answers may be incomplete (``partial``). The first save makes the record with
    no number; ``draft_id`` saves again. ``subject_id`` is the record the form is about."""


class SubmitForm(_Fill):
    """Submit a form: answers are complete. Takes the number (``P123-FRM-0001``, or
    ``P123-PSC-0001`` when the lineage has a numbering code) at submit; a resubmit of a returned
    form keeps it."""


class _OnSubmission(_Strict):
    submission_id: str = Field(min_length=1, max_length=MAX_ID)
    expected_version: int | None = Field(default=None, ge=1)


class DiscardFormDraft(_OnSubmission):
    """Discard a draft of the actor's own (state Draft); it never takes a number. Also clears the
    working draft of a returned form (D49); the sent answers stay."""


class AcceptFormSubmission(_OnSubmission):
    """Submitted to Accepted, by someone other than the person who filled the form."""

    note: str | None = Field(default=None, min_length=1, max_length=MAX_NOTE)

    @field_validator("note")
    @classmethod
    def _note(cls, value: str | None) -> str | None:
        return None if value is None else _text(value)


class ReturnFormSubmission(_OnSubmission):
    """Submitted to Returned, by someone other than the person who filled the form."""

    note: str = Field(min_length=1, max_length=MAX_NOTE)

    @field_validator("note")
    @classmethod
    def _note(cls, value: str) -> str:
        return _text(value)


class VoidFormSubmission(_OnSubmission):
    """Submitted, Accepted or Returned to Voided, the final state."""

    reason: str = Field(min_length=1, max_length=MAX_NOTE)

    @field_validator("reason")
    @classmethod
    def _reason(cls, value: str) -> str:
        return _text(value)


# --- distributions (ADR-0080 decision 2) ---------------------------------------------------------

Cadence = Literal["once", "daily", "each_shift"]
MAX_VERSION = 999_999
DUE_TIME_PATTERN = r"^([01][0-9]|2[0-3]):[0-5][0-9]$"


class DistributeForm(_Strict):
    """Ask people for a form: the form code, the audience (entries, resolved when read), how often,
    the time of day, the days it runs and where it is shown (``web``, ``message``). A distribution
    names no record. Takes the key ``P123-FDS-0001``."""

    form_code: str = Field(pattern=FORM_CODE_PATTERN)
    version_policy: Literal["latest"] | StrictInt = "latest"
    audience: list[str] = Field(max_length=MAX_AUDIENCE_BODY)
    cadence: Cadence
    due_time: str | None = Field(default=None, pattern=DUE_TIME_PATTERN)
    surfaces: list[Channel] = Field(
        default_factory=lambda: ["web"], min_length=1, max_length=len(CHANNELS)
    )
    active_from: date
    active_until: date | None = None
    heading: str = Field(min_length=1, max_length=MAX_HEADING)

    @field_validator("version_policy")
    @classmethod
    def _version(cls, value: str | int) -> str | int:
        if isinstance(value, int) and not 1 <= value <= MAX_VERSION:
            raise ValueError("a pinned version is a number from 1 to 999999, or latest")
        return value

    @field_validator("audience")
    @classmethod
    def _entries(cls, value: list[str]) -> list[str]:
        for entry in value:
            if len(entry) > 100:
                raise ValueError("an audience entry is at most 100 characters")
            clean_text(entry)
        return value

    @field_validator("surfaces")
    @classmethod
    def _surface_list(cls, value: list[str]) -> list[str]:
        return _channels(value) or []

    @field_validator("heading")
    @classmethod
    def _one_line(cls, value: str) -> str:
        return _text(value)


class WithdrawDistribution(_Strict):
    """An Active distribution to Withdrawn, the final state."""

    distribution_id: str = Field(min_length=1, max_length=MAX_ID)
    expected_version: int | None = Field(default=None, ge=1)


# --- intake (S7c) --------------------------------------------------------------------------------

IntakeRejectReason = Literal["spam", "duplicate", "not_ours", "unclear"]


class IssueIntakeCode(_Strict):
    """Issue a public intake code in a project. The caller makes the code (``tl_core.qr.codes``)
    and sends its hash: the server never sees the code (D16). ``template_id`` is a Published public
    intake template; ``context_id`` (optional) is a record the issuer may read in the project."""

    code_hash: str = Field(pattern=CODE_HASH_PATTERN)
    template_id: str = Field(min_length=1, max_length=MAX_ID)
    context_id: str | None = Field(default=None, min_length=1, max_length=MAX_ID)
    heading: str = Field(min_length=1, max_length=MAX_HEADING)
    controller_role: str = Field(min_length=1, max_length=MAX_ROLE)
    expires_on: date

    @field_validator("heading", "controller_role")
    @classmethod
    def _one_line(cls, value: str) -> str:
        return _text(value)


class RevokeIntakeCode(_Strict):
    """An Active code to Revoked, the final state."""

    code_id: str = Field(min_length=1, max_length=MAX_ID)
    reason: str = Field(min_length=1, max_length=MAX_NOTE)
    expected_version: int | None = Field(default=None, ge=1)

    @field_validator("reason")
    @classmethod
    def _reason(cls, value: str) -> str:
        return _text(value)


class _OnItem(_Strict):
    item_id: str = Field(min_length=1, max_length=MAX_ID)
    expected_version: int | None = Field(default=None, ge=1)


class AcceptIntakeItem(_OnItem):
    """Pending to Accepted: the controller's completed command runs through the nested seam (D17).
    The staged body never becomes the command; the controller's ``command_args`` do."""

    command_type: str = Field(min_length=1, max_length=MAX_TYPE)
    command_args: dict[str, Any]

    @field_validator("command_args")
    @classmethod
    def _bounded(cls, value: dict[str, Any]) -> dict[str, Any]:
        if len(json.dumps(value, default=str)) > MAX_COMMAND_ARGS_BYTES:
            raise ValueError("command_args is too large")
        return value


class RejectIntakeItem(_OnItem):
    """Pending to Rejected; the body stays for the retention window."""

    reason: IntakeRejectReason


__all__ = [
    "AcceptFormSubmission",
    "AcceptIntakeItem",
    "DiscardFormDraft",
    "DistributeForm",
    "DraftFormTemplate",
    "EditFormTemplate",
    "IntakeRejectReason",
    "IssueIntakeCode",
    "PublishFormTemplate",
    "RejectIntakeItem",
    "RetireFormTemplate",
    "ReturnFormSubmission",
    "RevokeIntakeCode",
    "ReviseFormTemplate",
    "SaveFormDraft",
    "SubmitForm",
    "VoidFormSubmission",
    "WithdrawDistribution",
]
