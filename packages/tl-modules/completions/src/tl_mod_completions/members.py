"""The tags of a subsystem and where their ITRs stand (ADR-0090 d2, d4).

A member is a tag with a ``belongs_to`` link of source ``module`` to the subsystem. Every read is
the current viewer's: a tag the viewer may not read is in no list, plan or count.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Final, Literal

from sqlalchemy import Connection, bindparam, text
from tl_core import confidentiality
from tl_core.routes import RouteDef
from tl_core.schema_provider import get_provider
from tl_mod_engineering.actions import ENDED
from tl_mod_engineering.names import TAG, TAG_TABLE
from tl_mod_route.subject_reads import SubjectTraveler, live_step_states
from tl_schema.registry import PackageError

#: The most ids one statement names (the class filter makes a statement long).
BATCH: Final = 200

_FROM = (
    f"FROM cur_links l JOIN {TAG_TABLE} t ON t.id = l.from_id "
    "JOIN cur_core_record r ON r.id = l.from_id "
    "JOIN cur_core_record s ON s.id = l.to_id AND s.scope = l.scope "
    "WHERE l.to_id IN :systems "
    "AND l.relation = 'belongs_to' AND l.source = 'module' AND l.status <> 'retracted'"
)

State = Literal["ended", "itrs", "other_route", "no_route", "no_class", "ambiguous", "due"]
Routes = Mapping[str, list[tuple[str, RouteDef]]]


@dataclass(frozen=True)
class Member:
    link_id: str
    tag_id: str
    number: str
    class_code: str | None
    state: str | None  # the workflow state; ``None``: the initial one
    voided: bool


@dataclass(frozen=True)
class Planned:
    member: Member
    state: State
    route: tuple[str, RouteDef] | None = None  # ``(name@version, route)`` of a ``due`` member
    traveler: SubjectTraveler | None = None  # the member's live traveler the viewer reads


def members_of(conn: Connection, system_ids: Sequence[str]) -> dict[str, list[Member]]:
    """The members of each system that the viewer reads, by number, in the system's own scope;
    ended and voided tags stay members."""
    found: dict[str, list[Member]] = {system: [] for system in system_ids}
    systems = sorted(found)
    for start in range(0, len(systems), BATCH):
        params = {"systems": systems[start : start + BATCH]}
        clause, bound = confidentiality.not_hidden_for(conn, "l.from_id", _FROM, params)
        statement = text(
            "SELECT l.to_id, l.link_id, l.from_id, t.number, t.class_code, r.status, r.voided "
            f"{_FROM} AND {clause} ORDER BY l.to_id, t.number, l.from_id"
        ).bindparams(bindparam("systems", expanding=True))
        for r in conn.execute(statement, {**params, **bound}):
            member = Member(r.link_id, r.from_id, r.number, r.class_code, r.status, bool(r.voided))
            found[str(r.to_id)].append(member)
    return found


def members(conn: Connection, system_id: str) -> list[Member]:
    """``members_of`` one system."""
    return members_of(conn, [system_id])[system_id]


def itr_routes(scope: str, *, strict: bool = False) -> Routes:
    """Class code to the ITR routes of the packages in force: those for a tag of that class, the
    highest version of each route of each package. A route with no subtype is not one. A package
    that cannot be read is passed over, or with ``strict`` raises ``PackageError``."""
    provider = get_provider()
    registry = getattr(provider, "registry", None)
    found: dict[str, list[tuple[str, RouteDef]]] = {}
    for ref in provider.effective(scope).packages if registry is not None else ():
        try:
            doc = registry().get(ref.name, ref.version)  # type: ignore[misc]
        except PackageError:
            if strict:
                raise
            continue
        # by class first: a later version of a route may be for another class
        newest: dict[tuple[str, str], RouteDef] = {}
        for route in sorted(doc.routes, key=lambda r: r.version):
            applies = route.applies_to
            if applies.record_type == TAG and applies.subtype is not None:
                newest[applies.subtype, route.id] = route
        for (class_code, _), route in newest.items():
            found.setdefault(class_code, []).append((f"{ref.name}@{ref.version}", route))
    return found


def travelers_of(conn: Connection, subject_ids: Sequence[str]) -> dict[str, SubjectTraveler]:
    """``live_step_states`` of any number of subjects."""
    live: dict[str, SubjectTraveler] = {}
    for start in range(0, len(subject_ids), BATCH):
        live.update(live_step_states(conn, subject_ids[start : start + BATCH]))
    return live


def planned(
    found: Sequence[Member], live: Mapping[str, SubjectTraveler], routes: Routes
) -> list[Planned]:
    """One state per member, in the order given."""
    return [_planned(m, live.get(m.tag_id), routes.get(m.class_code or "", [])) for m in found]


def plan_itrs(conn: Connection, scope: str, system_id: str) -> list[Planned]:
    """One state per member, in number order."""
    found = members(conn, system_id)
    live = travelers_of(conn, [m.tag_id for m in found])
    return planned(found, live, itr_routes(scope))


def _is_of(traveler: SubjectTraveler, member: Member, package: str, route: RouteDef) -> bool:
    """The traveler is on ``route`` of that package, in any version made for the member's class. The
    route id alone would take the sheets of a former class, or of another package, for its ITRs."""
    pinned = traveler.route
    return (
        pinned is not None
        and pinned.id == route.id
        and pinned.applies_to.record_type == TAG
        and pinned.applies_to.subtype == member.class_code
        and traveler.package.partition("@")[0] == package.partition("@")[0]
    )


def _planned(
    member: Member, traveler: SubjectTraveler | None, routes: list[tuple[str, RouteDef]]
) -> Planned:
    if member.voided or member.state in ENDED:
        return Planned(member, "ended")
    if traveler is not None:
        ours = len(routes) == 1 and _is_of(traveler, member, *routes[0])
        return Planned(member, "itrs" if ours else "other_route", traveler=traveler)
    if not routes:
        # Q22 lets a class without an ITR pass, not a tag nobody has classed
        return Planned(member, "no_route" if member.class_code else "no_class")
    if len(routes) > 1:
        return Planned(member, "ambiguous")
    return Planned(member, "due", routes[0])
