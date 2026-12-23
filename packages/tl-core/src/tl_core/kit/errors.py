"""The refusals every kit module shares, so a new module adds no row to the API's error table.

A module that had its own classes before it moved to the kit passes them as ``KitErrors`` and keeps
its API error codes.
"""

from __future__ import annotations

from dataclasses import dataclass

from tl_core.services.errors import ServiceError

MSG_UNKNOWN = "no record with that id"
MSG_STALE = "the record changed since it was read"


class KitError(ServiceError):
    """Base of the shared refusals."""


class KitScopeError(KitError):
    """The record belongs to a project scope."""


class KitRuleError(KitError):
    """A rule of the module refused the values."""


class KitStateError(KitError):
    """The record is in a state that does not take the command."""


class KitStaleError(KitError):
    """The record changed since the caller read it."""


@dataclass(frozen=True)
class KitErrors:
    scope: type[ServiceError] = KitScopeError
    rule: type[ServiceError] = KitRuleError
    state: type[ServiceError] = KitStateError
    stale: type[ServiceError] = KitStaleError
