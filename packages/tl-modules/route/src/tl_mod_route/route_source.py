"""Where a route comes from: a published schema package, read through the schema provider.

The way the awp engine reads an edition (``tl_mod_awp.progress.engine``): ``registry().get(name,
version)`` of the process-wide provider, then the route of that package by id and version. A
traveler pins the route's hash; a package that no longer gives the same hash is refused with one
fixed text.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from typing import Any

from tl_core.routes import RouteDef, StepDef, route_hash
from tl_core.schema_provider import get_provider
from tl_schema.registry import PackageError

from tl_mod_route.errors import (
    MSG_ROUTE_CHANGED,
    MSG_ROUTE_NOT_IN_FORCE,
    MSG_ROUTE_UNKNOWN,
    RouteRuleError,
)
from tl_mod_route.readiness import StepSpec, TravelerRow

_KEY = re.compile(r"^([a-z][a-z0-9_.-]{0,62})@([0-9]+\.[0-9]+\.[0-9]+)$")


def split_package(key: str) -> tuple[str, str]:
    """``(name, version)`` of ``name@version``; ``RouteRuleError`` when it is not that shape."""
    found = _KEY.fullmatch(key)
    if found is None:
        raise RouteRuleError(MSG_ROUTE_UNKNOWN)
    return found.group(1), found.group(2)


def resolve_route(package: str, route_id: str, version: int) -> RouteDef:
    """The route ``route_id`` version ``version`` of ``package`` (``name@version``).

    ``RouteRuleError`` (``MSG_ROUTE_UNKNOWN``) when the package is not registered or does not carry
    that route."""
    name, number = split_package(package)
    registry = getattr(get_provider(), "registry", None)
    if registry is None:
        raise RouteRuleError(MSG_ROUTE_UNKNOWN)
    try:
        doc = registry().get(name, number)
    except PackageError:
        raise RouteRuleError(MSG_ROUTE_UNKNOWN) from None
    for route in doc.routes:
        if route.id == route_id and route.version == version:
            return route
    raise RouteRuleError(MSG_ROUTE_UNKNOWN)


def highest_version(package: str, route_id: str) -> int | None:
    """The highest version of the route ``route_id`` that ``package`` (``name@version``) carries;
    ``None`` when the package is not registered or has no route of that id."""
    name, number = split_package(package)
    registry = getattr(get_provider(), "registry", None)
    if registry is None:
        return None
    try:
        doc = registry().get(name, number)
    except PackageError:
        return None
    return max((r.version for r in doc.routes if r.id == route_id), default=None)


def require_in_force(scope: str, package: str) -> None:
    """``RouteRuleError`` unless ``package`` (``name@version``) is the version ``scope`` has in
    force. For a new traveler only: a running one keeps the version it was made with."""
    name, number = split_package(package)
    adopted = get_provider().effective(scope).packages
    if not any(ref.name == name and ref.version == number for ref in adopted):
        raise RouteRuleError(MSG_ROUTE_NOT_IN_FORCE)


def adopted_package(scope: str, name: str) -> str:
    """``name@version`` of the package ``name`` as ``scope`` has it in force: the version the
    project adopted, or the one of the schema directory. ``RouteRuleError``
    (``MSG_ROUTE_NOT_IN_FORCE``) when there is none."""
    for ref in get_provider().effective(scope).packages:
        if ref.name == name:
            return f"{name}@{ref.version}"
    raise RouteRuleError(MSG_ROUTE_NOT_IN_FORCE)


def pinned_route(
    package: str, route_id: str, version: int, steps: Sequence[Mapping[str, Any]]
) -> RouteDef:
    """The route of a traveler with the step lines ``steps``. With no ``from`` on any line it is
    the published route. Else it has one step for each line, in line order, and a line with
    ``from: [package, route version]`` takes its definition from there (a kept step,
    ADR-0070 d5)."""
    route = resolve_route(package, route_id, version)
    if not any(line.get("from") for line in steps):
        return route
    found: list[StepDef] = []
    for line in steps:
        origin = line.get("from")
        source = resolve_route(str(origin[0]), route_id, int(origin[1])) if origin else route
        step = step_def(source, str(line["key"]))
        if step is None:
            raise RouteRuleError(MSG_ROUTE_UNKNOWN)
        found.append(step)
    return route.model_copy(update={"steps": found})


def read_pinned(
    package: str, route_id: str, version: int, digest: str, steps: Sequence[Mapping[str, Any]]
) -> RouteDef | None:
    """``pinned_route`` for a read: ``None`` when it cannot be made or its hash is not
    ``digest``. Damaged step lines give ``None`` too."""
    try:
        route = pinned_route(package, route_id, version, steps)
    except (RouteRuleError, ValueError, TypeError, KeyError, IndexError, AttributeError):
        return None
    return route if route_hash(route) == digest else None


def composition(steps: Sequence[Mapping[str, Any]]) -> str:
    """What ``pinned_route`` takes from the step lines, as text, to cache a route by: empty when
    no line has ``from``."""
    try:
        if not any(line.get("from") for line in steps):
            return ""
        return json.dumps([[line.get("key"), line.get("from")] for line in steps])
    except (TypeError, AttributeError):
        return "damaged"


def route_of(traveler: TravelerRow) -> RouteDef:
    """The route a traveler was made with; ``MSG_ROUTE_CHANGED`` when its hash moved."""
    route = pinned_route(
        traveler.route_package, traveler.route_id, traveler.route_version, traveler.steps
    )
    if route_hash(route) != traveler.route_hash:
        raise RouteRuleError(MSG_ROUTE_CHANGED)
    return route


def step_def(route: RouteDef, key: str) -> StepDef | None:
    return next((s for s in route.steps if s.key == key), None)


def specs_for(route: RouteDef, included: Sequence[str] | set[str]) -> list[StepSpec]:
    """The readiness specs of ``route`` for a traveler whose included step keys are ``included``."""
    return [
        StepSpec(
            key=s.key,
            included=s.key in included,
            after=tuple(s.after),
            gate=s.gate,
            inspection=s.inspection is not None,
        )
        for s in route.steps
    ]


def specs_of(traveler: TravelerRow) -> list[StepSpec]:
    """The readiness specs of a stored traveler (its pinned route, its included steps)."""
    included = {str(s["key"]) for s in traveler.steps if s.get("included")}
    return specs_for(route_of(traveler), included)
