"""P2-REQ1-C1: the card of a record that is hidden with another record names it, so the class
filter hides the card (ADR-0016).

The walk runs the real commands of ``tests/property/test_record_subject.py`` (one case for every
declared subject type; a new module has to add its case there) and reads the feed tags.
"""

from __future__ import annotations

import sys
from collections.abc import Callable, Sequence
from pathlib import Path

import pytest
from sqlalchemy import bindparam, text
from tl_adapters.db import DbTarget, create_schema, open_uow, rebuild_projections
from tl_core import confidentiality as cf
from tl_core import modules as core_modules
from tl_core.constraints import raise_constraint
from tl_core.constraints.commands import RaiseConstraint
from tl_core.feed.cards import disposition, subjects_of
from tl_core.feed.types import FeedItem
from tl_core.ledger import Event, NewEvent
from tl_core.modules import ConfidentialSource
from tl_core.services.feed_queries import list_feed
from tl_core.util import new_ulid
from tl_mod_assign.testing import RtWorld, provider
from tl_testkit.kit.world import KitWorld
from tl_testkit.requisitions.req_world import IWP, SCOPE, World

sys.path.insert(0, str(Path(__file__).parent))
from test_record_subject import CASES, declaring, new_world  # noqa: E402

NewDb = Callable[[], DbTarget]
#: Five kinds of reader: two who read a restricted record and three who may not.
LOWS = {
    "nobody": cf.LOWEST,
    "person": cf.Viewer("user:rob", 0, "user:rob"),
    "agent": cf.Viewer("agent:bot", 0, ""),
}
HIGHS = {
    "controller": cf.Viewer("user:ctl", 1, "user:ctl"),
    "admin": cf.Viewer("user:ada", 1, "user:ada"),
}


def events_of(db: DbTarget) -> list[Event]:
    with open_uow(db, readonly=True) as uow:
        return list(uow.ledger.read_after(0, limit=10_000))


def head(db: DbTarget) -> int:
    return max((e.seq for e in events_of(db)), default=0)


def tagged(db: DbTarget) -> set[str]:
    with open_uow(db, readonly=True) as uow:
        sql = text("SELECT record_id FROM cur_feed_tags WHERE kind = 'record'")
        return {str(r[0]) for r in uow.conn().execute(sql)}


def assert_cards_name_the_record(db: DbTarget, types: frozenset[str]) -> None:
    """Every card-making event of a stream of ``types`` is about its stream, which is a record of
    that type: no card of it goes untagged."""
    with open_uow(db, readonly=True) as uow:
        rows = uow.conn().execute(text("SELECT id, type FROM cur_core_record"))
        records = {str(r[0]): str(r[1]) for r in rows}
    seen: set[str] = set()
    tags = tagged(db)
    for event in events_of(db):
        kind = records.get(event.stream_id)
        if kind in types:  # nothing about such a record is recorded under another stream type
            assert event.stream_type == kind, (event.event_type, event.stream_type, kind)
        if event.stream_type not in types:
            continue
        assert records.get(event.stream_id) == event.stream_type, event.event_type
        if disposition(None, event) == "ignore":
            continue
        assert subjects_of(event) == [event.stream_id], event.event_type
        assert event.stream_id in tags, event.event_type
        seen.add(event.stream_type)
    assert sorted(types - seen) == [], "a declared type made no card in its case"


@pytest.mark.parametrize("name", sorted(CASES))
def test_every_declared_subject_type_makes_only_tagged_cards(
    name: str, new_db: NewDb, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = new_db()
    new_world(db, name, tmp_path, monkeypatch)
    assert_cards_name_the_record(db, CASES[name].types)


def test_the_walk_covers_every_declared_type() -> None:
    assert sorted(set(declaring()) - {t for case in CASES.values() for t in case.types}) == []


# --- what a reader is given ----------------------------------------------------------------


def restrict(
    db: DbTarget, monkeypatch: pytest.MonkeyPatch, record_type: str, hidden: Sequence[str]
) -> None:
    """A test-only class source: ``hidden`` are restricted, the rest of ``record_type`` internal."""
    with open_uow(db) as uow:
        conn = uow.conn()
        conn.execute(text("CREATE TABLE x_c1_class (id TEXT PRIMARY KEY, cls TEXT)"))
        conn.execute(
            text(
                "INSERT INTO x_c1_class SELECT id, CASE WHEN id IN :h THEN 'restricted' "
                "ELSE 'internal' END FROM cur_core_record WHERE type = :t"
            ).bindparams(bindparam("h", expanding=True)),
            {"h": list(hidden), "t": record_type},
        )
    real = core_modules.confidential_sources
    source = ConfidentialSource(frozenset({record_type}), "x_c1_class", "id", "cls")
    monkeypatch.setattr(cf, "confidential_sources", lambda: [*real(), source])


def cards(db: DbTarget, viewer: cf.Viewer, after: int, scope: str = SCOPE) -> list[FeedItem]:
    with cf.use_viewer(viewer), open_uow(db, readonly=True) as uow:
        return [i for i in list_feed(uow, scope, limit=200).items if i.seq > after]


def assert_only_cleared_read(db: DbTarget, after: int, record: str, scope: str = SCOPE) -> None:
    for name, viewer in LOWS.items():
        assert cards(db, viewer, after, scope) == [], name
    for name, viewer in HIGHS.items():
        found = cards(db, viewer, after, scope)
        assert record in {r for card in found for r in card.record_ids}, name


def requisition_world(db: DbTarget) -> World:
    create_schema(db)
    world = World(db)
    world.people()
    world.editions()
    return world


def approved_for(world: World, key: str) -> tuple[str, str]:
    """An IWP and an approved requisition that serves it."""
    iwp = world.record(IWP, key)
    requisition = world.raise_labor(for_record_id=iwp)
    version = world.version(requisition)
    world.call("sue", "ApproveRequisition", requisition=requisition, expected_version=version)
    return iwp, requisition


def shortage(world: World, requisition: str) -> str:
    """The constraint a module raises on a short fulfilment."""
    with open_uow(world.db) as uow:
        made = raise_constraint(
            uow,
            subject_id=requisition,
            phase="start",
            severity="advisory",
            category="materials",
            source="check",
            check_name="shortage",
            facts_hash="a" * 64,
            by_module="requisitions",
        )
    assert made.constraint_id is not None
    return made.constraint_id


def by_hand(world: World, requisition: str) -> str:
    """A person's constraint on the requisition (advisory: no workflow gates it yet)."""
    command = RaiseConstraint(
        actor="user:sue",
        source="test",
        scope=SCOPE,
        subject=requisition,
        phase="start",
        severity="advisory",
        category="materials",
        description="No pipe",
        owner="user:sue",
    )
    return str(world.core_call("sue", command).stream_id)


@pytest.mark.parametrize("how", ["module", "hand"])
def test_a_constraint_on_a_hidden_requisition_makes_no_card_for_the_lowest(
    how: str, new_db: NewDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = new_db()
    world = requisition_world(db)
    iwp, requisition = approved_for(world, "IWP-1")
    after = head(db)
    if how == "module":
        constraint = shortage(world, requisition)
    else:
        constraint = by_hand(world, requisition)
    restrict(db, monkeypatch, IWP, [iwp])
    assert_only_cleared_read(db, after, constraint)
    with open_uow(db) as uow:  # cards of an earlier release named no record: the rebuild does
        uow.conn().execute(text("DELETE FROM cur_feed_tags"))
    rebuild_projections(db, types=["feed"])
    assert_only_cleared_read(db, after, constraint)


def test_a_folded_card_with_a_hidden_record_tells_nothing_of_it(
    new_db: NewDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = new_db()
    world = requisition_world(db)
    made = [approved_for(world, key) for key in ("IWP-1", "IWP-2")]
    constraints = [by_hand(world, requisition) for _, requisition in made]
    after = head(db)
    with open_uow(db) as uow:  # two events of one actor and type: one card
        for constraint in constraints:
            version = world.version(constraint)
            uow.append(
                stream_id=constraint,
                stream_type="core.Constraint",
                scope=SCOPE,
                expected_version=version,
                events=[
                    NewEvent(
                        event_type="Constraint.Assigned",
                        payload={"constraint_id": constraint, "owner": "user:sue"},
                    )
                ],
                actor="user:sue",
                source="test",
                correlation_id=new_ulid(),
                causation_id=None,
            )
    assert [c.event_count for c in cards(db, HIGHS["admin"], after)] == [2]
    restrict(db, monkeypatch, IWP, [made[1][0]])
    # the card stays and counts, names and dates the readable constraint alone (P2-READY S2)
    for name, viewer in LOWS.items():
        (card,) = cards(db, viewer, after)
        assert (card.event_count, card.record_ids) == (1, (constraints[0],)), name
        assert card.summary == "sue assigned a constraint", name
        assert card.seq == max(e.seq for e in events_of(db) if e.stream_id == constraints[0]), name
    assert [c.event_count for c in cards(db, HIGHS["admin"], after)] == [2]


@pytest.mark.parametrize("record_type", ["quality.PunchItem", "quality.Inspection"])
def test_a_quality_record_with_a_hidden_subject_makes_no_card_for_the_lowest(
    record_type: str, new_db: NewDb
) -> None:
    db = new_db()
    create_schema(db)
    world = KitWorld(db, "quality")
    try:
        world.people()
        about = world.record(IWP)
        after = head(db)
        if record_type == "quality.PunchItem":
            made = world.call("RaisePunchItem", subject="Rail", from_record_id=about)
        else:
            made = world.call("PlanInspection", subject_id=about, title="Flange", point="hold")
        record = str(made.stream_id)
        assert world.hide(record)
        assert_only_cleared_read(db, after, record, world.scope)
    finally:
        world.close()


def test_an_assignment_with_a_hidden_subject_makes_no_card_for_the_lowest(
    new_db: NewDb, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with provider(tmp_path):
        db = new_db()
        create_schema(db)
        world = RtWorld(db)
        world.people()
        world.editions()
        traveler = world.traveler()
        after = head(db)
        world.call(
            "uma",
            "OfferAssignment",
            assignee_id="user:rob",
            window_start="2026-12-02",
            window_end="2026-12-03",
            lines=[{"kind": "step", "traveler_id": traveler, "step_key": "formwork"}],
        )
        offered = [e for e in events_of(db) if e.stream_type == "assign.Assignment"]
        with open_uow(db, readonly=True) as uow:
            sql = text(
                "SELECT r.id, r.type, r.scope FROM cur_core_subject s "
                "JOIN cur_core_record r ON r.id = s.subject_id WHERE s.id = :i"
            )
            about = uow.conn().execute(sql, {"i": traveler}).one()
        restrict(db, monkeypatch, str(about.type), [str(about.id)])
        assert_only_cleared_read(db, after, offered[0].stream_id, str(about.scope))
