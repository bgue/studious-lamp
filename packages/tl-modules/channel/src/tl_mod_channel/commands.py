"""The channel commands (P2-FIELD S2b): bind, confirm, opt out, opt in, set notices only, end.

Every model is ``extra="forbid"``. The account is never a field: a binding is the actor's own,
stamped from the authenticated actor, so a body that names another account is refused as an unknown
field (D12; L-P1-SEC1-1). The address is a field of ``StartBinding`` only, is cleaned of control
characters, and is never echoed: ``hide_input_in_errors`` keeps it out of a validation error.
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import ConfigDict, Field, field_validator
from tl_core.services.commands import Command
from tl_core.text import clean_text

MAX_ADDRESS = 64
MAX_ID = 40
_DIGITS = re.compile(r"[0-9]{4,10}")
_ADAPTER = r"^[a-z][a-z0-9-]{1,31}$"


#: The one text of a refused idempotency key: a replay of a start or a confirm would answer with
#: the first answer instead of sending or checking again, so these two take no key.
NO_KEY = "this command takes no idempotency key"


class _Strict(Command):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class _NoKey(_Strict):
    """A command whose repeat must run again (a resend, a retry of a code): no idempotency key."""

    @field_validator("idempotency_key")
    @classmethod
    def _no_key(cls, value: str | None) -> str | None:
        if value is not None:
            raise ValueError(NO_KEY)
        return value


class StartBinding(_NoKey):
    """Start proving an address of the actor's own: a one-time code goes to it through the adapter.

    ``adapter_instance`` names the adapter (``throughline.channels``); its instance id is kept by
    the module. A second ask for the same address sends a new code (a resend, within the hourly
    caps); a different address while a code is live is refused."""

    address_kind: Literal["phone_e164", "chat_user_id"]
    address: str = Field(min_length=1, max_length=MAX_ADDRESS + 12)
    adapter_instance: str = Field(pattern=_ADAPTER)

    @field_validator("address")
    @classmethod
    def _address(cls, value: str) -> str:
        return clean_text(value).strip()


class ConfirmBinding(_NoKey):
    """The code, typed back. It proves the actor's one pending address."""

    code: str = Field(min_length=4, max_length=10)

    @field_validator("code")
    @classmethod
    def _digits(cls, value: str) -> str:
        if _DIGITS.fullmatch(value) is None:
            raise ValueError("a code is digits")
        return value


class OptOut(_Strict):
    """Stop notices to the actor's own binding (every live one when none is named)."""

    reason: Literal["web"] = "web"
    binding_id: str | None = Field(default=None, min_length=1, max_length=MAX_ID)


class OptIn(_Strict):
    """A signed-in re-opt-in: the reverse of an opt-out."""

    binding_id: str | None = Field(default=None, min_length=1, max_length=MAX_ID)


class EndBinding(_Strict):
    """End a binding: the actor's own under ``channel.bind``, another account's under
    ``channel.end``."""

    binding_id: str = Field(min_length=1, max_length=MAX_ID)


class SetNoticesOnly(_Strict):
    """Make the actor's own active binding notices only (a crew phone)."""

    binding_id: str = Field(min_length=1, max_length=MAX_ID)
