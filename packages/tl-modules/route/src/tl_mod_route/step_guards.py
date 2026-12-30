"""Who may record, confirm or waive a step: the guards other modules add (ADR-0070 d4).

A guard is a function ``(conn, actor, phase, items) -> {item: StepRefusal}``, registered under the
entry point group ``throughline.route.step_guards`` with the name of its module. It only refuses,
and it runs where it cannot write. Route does not decide what it reads.

The group fails closed: a guard that does not load, raises, writes or answers something else
refuses the act, and so does a missing ``assign`` guard while that module is installed.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from importlib.metadata import entry_points
from typing import Final, Literal, cast

from sqlalchemy import Connection
from tl_adapters.db import read_only
from tl_core.auth.errors import ForbiddenError
from tl_core.modules import load_modules

from tl_mod_route.errors import MSG_UNCHECKED, RouteRuleError, RouteStateError

GROUP: Final = "throughline.route.step_guards"

#: The phases: a fact that cites an assignment; a confirmation; a waiver or a refusal to confirm.
RECORD: Final = "record"
CONFIRM: Final = "confirm"
WAIVE: Final = "waive"

#: The guard that must be there while its module is installed.
_REQUIRED: Final = "assign"


@dataclass(frozen=True)
class StepAsk:
    """One step asked about. ``assignment_id`` is the assignment a fact cites (``record``) or the
    one being confirmed (``confirm``), else ``None``."""

    scope: str
    traveler_id: str
    step_key: str
    assignment_id: str | None


@dataclass(frozen=True)
class StepRefusal:
    kind: Literal["rule", "state", "forbidden"]
    text: str


StepGuard = Callable[[Connection, str, str, Sequence[StepAsk]], Mapping[StepAsk, StepRefusal]]

_ERRORS: Final = {"rule": RouteRuleError, "state": RouteStateError, "forbidden": ForbiddenError}
_log = logging.getLogger(__name__)
_loaded: tuple[tuple[str, StepGuard], ...] | None = None


def reset() -> None:
    """For a test: the next ask loads the group again."""
    global _loaded  # noqa: PLW0603
    _loaded = None


def _group() -> tuple[tuple[str, StepGuard], ...]:
    global _loaded  # noqa: PLW0603
    if _loaded is None:  # a group that failed to load is not kept: the next ask tries again
        points = sorted(entry_points(group=GROUP), key=lambda point: point.name)
        _loaded = tuple((point.name, cast("StepGuard", point.load())) for point in points)
    return _loaded


def has_assignments() -> bool:
    """Whether the module that makes assignments is in use."""
    return any(spec.name == _REQUIRED for spec in load_modules())


def _refusals(
    conn: Connection, actor: str, phase: str, items: tuple[StepAsk, ...]
) -> dict[StepAsk, StepRefusal]:
    installed = {spec.name for spec in load_modules()}
    guards = [(name, guard) for name, guard in _group() if name in installed]
    if _REQUIRED in installed and _REQUIRED not in {name for name, _ in guards}:
        raise LookupError("the required step guard is not installed")
    found: dict[StepAsk, StepRefusal] = {}
    for _, guard in guards:
        with read_only(conn):
            answer = cast("object", guard(conn, actor, phase, items))
        if not isinstance(answer, Mapping):
            raise TypeError("a step guard answers with a mapping")
        for item, refusal in cast("Mapping[object, object]", answer).items():
            if (
                item not in items
                or not isinstance(refusal, StepRefusal)
                or refusal.kind not in _ERRORS
            ):
                raise TypeError("a step guard answers with refusals of the items asked")
            found.setdefault(cast("StepAsk", item), refusal)
    return found


def ask(conn: Connection, actor: str, phase: str, items: Sequence[StepAsk]) -> None:
    """Raise the error of the first item a guard refuses; raise ``RouteStateError`` when the
    guards cannot be asked. Every guard runs, with no items too. Writes nothing."""
    asked = tuple(items)
    try:
        refusals = _refusals(conn, actor, phase, asked)
    except Exception as exc:
        _log.warning("step guards could not be asked: %s", type(exc).__name__)
        raise RouteStateError(MSG_UNCHECKED) from None
    for item in asked:
        if (refusal := refusals.get(item)) is not None:
            raise _ERRORS[refusal.kind](refusal.text)
