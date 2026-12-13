"""The Models commands: register and retire models and scopes, add an external revision.

Every model is ``extra="forbid"``; the actor is never a field. ``storage`` is fixed at
registration: a stored record names a document and no address, an external one an address only.
The address goes through ``check_locator`` here and again in the service. ``Viewpoint`` has no
command: it is written by ``service.record_viewpoint``, whose caller is ``CreateFromFragment`` (with
``AttachView``, in ``create_from_fragment.py``).
"""

from __future__ import annotations

from typing import Literal, Self

from pydantic import ConfigDict, Field, field_validator, model_validator
from tl_core.services.commands import Command
from tl_core.text import clean_text

from tl_mod_models.errors import MSG_STORAGE
from tl_mod_models.locator import check_locator
from tl_mod_models.names import MAX_TITLE

MAX_REASON = 300
MAX_NOTE = 300
MAX_ID = 40

Storage = Literal["stored", "external"]


def _text(value: str) -> str:
    if not clean_text(value).strip():
        raise ValueError("text must not be blank")
    return value


class _Strict(Command):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class _Located(_Strict):
    """What a model and a scope share: where the file is."""

    storage: Storage
    document_id: str | None = Field(default=None, min_length=1, max_length=MAX_ID)
    locator: str | None = None

    @field_validator("locator")
    @classmethod
    def _locator(cls, value: str | None) -> str | None:
        return None if value is None else check_locator(value)

    @model_validator(mode="after")
    def _one_place(self) -> Self:
        stored = self.storage == "stored"
        if stored != (self.document_id is not None) or stored == (self.locator is not None):
            raise ValueError(MSG_STORAGE)
        return self


class RegisterModel(_Located):
    """Register a model. External: the address is its first revision."""

    title: str = Field(min_length=1, max_length=MAX_TITLE)
    note: str | None = Field(default=None, min_length=1, max_length=MAX_NOTE)

    @field_validator("title")
    @classmethod
    def _title(cls, value: str) -> str:
        return _text(value)

    @model_validator(mode="after")
    def _note_is_external(self) -> Self:
        if self.note is not None and self.storage != "external":
            raise ValueError(MSG_STORAGE)
        return self


class AddModelRevision(_Strict):
    """Record a new address of an external model: a new address is a new revision."""

    model_id: str = Field(min_length=1, max_length=MAX_ID)
    locator: str
    note: str | None = Field(default=None, min_length=1, max_length=MAX_NOTE)

    @field_validator("locator")
    @classmethod
    def _locator(cls, value: str) -> str:
        return check_locator(value)


class RetireModel(_Strict):
    """Take a model out of use; its scopes answer as retired."""

    model_id: str = Field(min_length=1, max_length=MAX_ID)
    reason: str = Field(min_length=1, max_length=MAX_REASON)

    @field_validator("reason")
    @classmethod
    def _reason(cls, value: str) -> str:
        return _text(value)


class AddScope(_Located):
    """Add a named part of a model; ``link_id`` may name the record it stands for."""

    model_id: str = Field(min_length=1, max_length=MAX_ID)
    title: str = Field(min_length=1, max_length=MAX_TITLE)
    link_id: str | None = Field(default=None, min_length=1, max_length=MAX_ID)

    @field_validator("title")
    @classmethod
    def _title(cls, value: str) -> str:
        return _text(value)


class RetireScope(_Strict):
    """Take a scope out of use."""

    scope_id: str = Field(min_length=1, max_length=MAX_ID)
    reason: str = Field(min_length=1, max_length=MAX_REASON)

    @field_validator("reason")
    @classmethod
    def _reason(cls, value: str) -> str:
        return _text(value)
