"""Hash, ``when`` check and step configuration of a route (pure)."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, cast

from tl_schema.packages import BUILT_KEYS, UNBUILT_KEYS, RouteDef, StepDef

from tl_core.forms import rules

#: A leaf of a ``when``: a subject field (``commodity``, ``qty``) or ``psets.<pset>.<prop>``.
CONDITION_NAME = re.compile(r"^[a-z][a-z0-9_]{0,63}(\.[a-z][a-z0-9_]{0,63}){0,3}$")
_SHOWN_MAX = 120

__all__ = [
    "BUILT_KEYS",
    "CONDITION_NAME",
    "UNBUILT_KEYS",
    "RouteDef",
    "StepConfig",
    "StepDef",
    "condition_problems",
    "configure_steps",
    "route_hash",
]


@dataclass(frozen=True)
class StepConfig:
    """Whether a step is part of a traveler, and why not when it is not."""

    key: str
    included: bool
    reason: str | None


def route_hash(route: RouteDef) -> str:
    """SHA-256 (hex) of the canonical JSON of the route: sorted keys, no whitespace, no ASCII
    escapes, defaults included. The same route always has the same hash.

    An ``applies_to.subtype`` that is not set is left out, so a route written before the key hashes
    as it did and its travelers still find it (ADR-0051 d2)."""
    data = route.model_dump(mode="json")
    if data["applies_to"]["subtype"] is None:
        del data["applies_to"]["subtype"]
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def condition_problems(node: Any, *, label: str) -> list[str]:
    """Why a ``when`` cannot be published; ``[]`` when it is sound.

    The grammar is that of ``visible_when`` (ADR-0031 decision 3: comparisons joined by ``all``,
    ``any`` and ``not``, at most 3 deep) with leaf names of a subject instead of earlier questions.
    """
    found = rules.condition_problems(node, _is_name, label)
    return [_reword(text) for text in found]


def _is_name(name: str) -> bool:
    return CONDITION_NAME.fullmatch(name) is not None


def _reword(text: str) -> str:
    text = text.replace(
        "visible_when must name an earlier question",
        "when must name a subject field or a psets.<pset>.<prop> value",
    )
    return text.replace("visible_when", "when")


def configure_steps(route: RouteDef, values: Mapping[str, Any]) -> list[StepConfig]:
    """The steps of ``route`` in file order, each included or excluded for ``values``.

    ``values`` maps a leaf name (``commodity``, ``psets.site.cold_weather``) to the subject's
    value. A step with no ``when`` is included; one with a ``when`` is included when it holds, and
    otherwise excluded with the reason ``when: <the condition>``. A name with no value makes its
    leaf false. ``values`` is read, never changed.
    """
    configured: list[StepConfig] = []
    for step in route.steps:
        if step.when is None or rules.condition_holds(step.when, values):
            configured.append(StepConfig(step.key, True, None))
        else:
            configured.append(StepConfig(step.key, False, f"when: {_shown(step.when)}"))
    return configured


def _shown(node: Any) -> str:
    text = _render(node)
    return text if len(text) <= _SHOWN_MAX else text[: _SHOWN_MAX - 3] + "..."


def _render(node: Any) -> str:
    if not isinstance(node, dict):
        return "?"
    found = cast("dict[str, Any]", node)
    for combinator in ("all", "any"):
        if combinator in found:
            kids: list[Any] = found[combinator]
            return f"{combinator}({', '.join(_render(kid) for kid in kids)})"
    if "not" in found:
        return f"not({_render(found['not'])})"
    for op in ("is", "in", "gte", "lte", "answered"):
        if op in found:
            return f"{found.get('q')} {op} {json.dumps(found[op], ensure_ascii=False)}"
    return "?"
