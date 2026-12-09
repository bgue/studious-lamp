"""The expected failures of the Models module. Each takes a fixed message: never a locator, a
document id or a count the viewer could not read.

They subclass core error classes that ``tl_api.errors`` already maps (the first class on the MRO
with a row answers): no registry line is added.
"""

from __future__ import annotations

from tl_core.services.errors import InvalidStateError, UnsupportedFieldError

MSG_UNKNOWN_MODEL = "no model with that id"
MSG_UNKNOWN_SCOPE = "no scope with that id"
MSG_UNKNOWN_DOCUMENT = "no document with that id"
MSG_UNKNOWN_RECORD = "no record with that id"
MSG_RETIRED = "that model or scope is retired"
MSG_NOT_EXTERNAL = "only an external model takes a new address"
MSG_LOCATOR = (
    "An external location must be an https address of at most 2 000 characters "
    "with no user or password."
)
MSG_STORAGE = (
    "a stored record names a document and no address; an external one names an address only"
)
MSG_EXTERNAL_CLASS = "An external model is always internal."
MSG_CLASS = "A class is internal, restricted or privileged."
MSG_STORAGE_WORD = "Storage is stored or external."


class ModelsRuleError(UnsupportedFieldError):
    """A rule of the fields (the nearest mapped core class with a 422 row)."""


class ModelsStateError(InvalidStateError):
    """The record is in a state that does not take the command (already retired, not external)."""
