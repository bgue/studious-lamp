"""P2-READY S10: for every card and every reader, ``event_count`` is the number of the card's
events that reader may read in ``/events``, and a card with none is absent.

The ledger holds one event of each scanned stream type that makes a card (IWP, weekly plan,
transmittal, register item, traveler, assignment), once naming a restricted record and once an
open one, in bursts that mix both. The events of numbering counters, proposals and threads make
no card (the card rules pass over them). The oracle is the card rules over the ledger and
``filter_events``, which ``/events`` calls.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from contextlib import AbstractContextManager
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from tl_adapters.db import DbTarget, create_schema, open_uow, rebuild_projections
from tl_core import confidentiality as cf
from tl_core import modules as core_modules
from tl_core.feed.cards import OpenCard, card_id_for, disposition, policy_of, to_us
from tl_core.feed.types import FeedItem
from tl_core.ledger import Event, NewEvent
from tl_core.modules import ConfidentialSource
from tl_core.services.feed_queries import list_feed
from tl_core.util import new_ulid
from tl_mod_assign.testing import provider
from tl_mod_assign.walk_world import WalkWorld
from tl_mod_documents.testing import DocumentsWorld
from tl_mod_techreg.testing import RULES, ItemWorld, use_rules
from tl_testkit.quality.punch_world import SCOPE

CLEARED = cf.Viewer(actor="user:ada", level=1, account="user:ada")
VIEWERS: dict[str, Callable[[], AbstractContextManager[None]]] = {
    "lowest": lambda: cf.use_viewer(cf.LOWEST),
    "cleared": lambda: cf.use_viewer(CLEARED),
    "system": cf.system_view,
}
WHO = {"lowest": cf.LOWEST, "cleared": CLEARED}
NO_CARD_STREAMS = ("numbering.Counter", "core.Proposal", "core.Thread")


class Ledger:
    """The built ledger and the ids the tests ask about."""

    def __init__(self, db: DbTarget) -> None:
        self.db = db
        self.ids: dict[str, str] = {}

    def events(self) -> list[Event]:
        with open_uow(self.db, readonly=True) as uow:
            return [e for e in uow.ledger.read_after(0, limit=10_000) if e.scope == SCOPE]

    def readable(self, viewer: str) -> set[str]:
        """The ids of the events ``/events`` gives this reader."""
        events = self.events()
        if viewer == "system":
            return {e.event_id for e in events}
        with open_uow(self.db, readonly=True) as uow:
            return {e.event_id for e in cf.filter_events(uow.conn(), events, WHO[viewer])}

    def cards(self, viewer: str, **kw: Any) -> list[FeedItem]:
        with VIEWERS[viewer](), open_uow(self.db, readonly=True) as uow:
            return list_feed(uow, SCOPE, item_type="card", limit=500, **kw).items

    def pin_burst(self, iwp: str, documents: Sequence[str]) -> None:
        """Pins of one IWP in a row, which the commands never write (a link follows each).
        ``revision_id`` here is an id that names no record."""
        events = [
            NewEvent(
                event_type="IWP.DocumentPinned",
                payload={"document_id": d, "revision_id": new_ulid()},
            )
            for d in documents
        ]
        with open_uow(self.db) as uow:
            version = max(e.stream_version for e in uow.ledger.read_stream(iwp))
            uow.append(
                stream_id=iwp,
                stream_type="awp.IWP",
                scope=SCOPE,
                expected_version=version,
                events=events,
                actor="user:ada",
                source="test",
                correlation_id="c",
            )

    def tags(self) -> list[tuple[Any, ...]]:
        with open_uow(self.db, readonly=True) as uow:
            rows = uow.conn().exec_driver_sql(
                "SELECT tag_row_id, item_id, record_id, start_pos, end_pos, seq "
                "FROM cur_feed_tags WHERE kind = 'record' ORDER BY tag_row_id"
            )
            return [tuple(r) for r in rows]


def grouped(events: Sequence[Event]) -> list[list[Event]]:
    """The events of each card the rules make, oldest card first."""
    cards: list[list[Event]] = []
    open_card: OpenCard | None = None
    for event in events:
        action = disposition(open_card, event)
        if action == "close":
            open_card = None
        elif action == "extend" and open_card is not None:
            cards[-1].append(event)
        elif action == "start":
            open_card = (
                None
                if policy_of(event) is not None
                else OpenCard(
                    card_id_for(event.event_id),
                    event.actor,
                    event.event_type,
                    to_us(event.recorded_at),
                    1,
                )
            )
            cards.append([event])
    return cards


def build(db: DbTarget, objects: Path, monkeypatch: pytest.MonkeyPatch) -> Ledger:
    made = Ledger(db)
    ids = made.ids
    world = WalkWorld(db)
    world.people()
    world.editions()
    docs = DocumentsWorld(db, objects)
    with cf.system_view():
        docs.people("u")
        for name, number, cls in (
            ("secret_doc", "ISO-1", "restricted"),
            ("open_doc", "ISO-2", "internal"),
        ):
            docs.register(number, confidentiality=cls)
            docs.create_revision(number)
            docs.attach(number, "A")
            docs.issue(number, "A")
            ids[name] = docs.document(number).id
            ids[f"{name}_rev"] = docs.revision(number, "A").id
        for name in ("iwp", "open_iwp", "secret_iwp"):
            made_iwp = world.call("ada", "CreateIwp", discipline="PIP", title=name)
            ids[name] = str(made_iwp.stream_id)
        # the example of the ticket, and a burst that mixes a hidden and an open event
        world.call("ada", "PinIwpDocument", iwp=ids["iwp"], document=ids["secret_doc"])
        world.call("ada", "PinIwpDocument", iwp=ids["iwp"], document=ids["open_doc"])
        # a state set by hand (a projection write): a week takes only an issued IWP
        with open_uow(db) as uow:
            uow.conn().exec_driver_sql(
                "UPDATE cur_core_record SET status = 'Issued' WHERE type = 'awp.IWP'"
            )
        plan = world.call("ada", "OpenWeeklyPlan", week_start=date(2026, 12, 7)).stream_id
        for name in ("secret_iwp", "open_iwp"):
            version = max(e.stream_version for e in made.events() if e.stream_id == plan)
            world.call(
                "ada",
                "CommitIwpToWeek",
                plan_id=str(plan),
                iwp_id=ids[name],
                committed_hours="4.0",
                expected_version=version,
            )
        ids["plan"] = str(plan)
        for name in ("secret_doc", "open_doc"):
            transmit(db, ids[f"{name}_rev"])
        # a traveler and an assignment on an open and on a secret scope item: their own
        # events make no card, the record event that opens each does
        world.build()
        # a register item of each class: ``Record.Created`` makes its card
        register = ItemWorld(db)
        with use_rules(RULES):
            ids["open_register"] = register.item("L-1", "piping.line")
            ids["secret_register"] = register.item("L-2", "piping.line")
        register.set_class(ids["secret_register"], "restricted")
    # a burst that mixes a hidden and two open pins of one IWP
    made.pin_burst(ids["open_iwp"], [ids["secret_doc"], ids["open_doc"], ids["open_doc"]])
    ids["secret_traveler"] = world.secret_traveler
    ids["secret_assignment"] = world.secret_assignment
    # a class for an IWP (the weekly plan names it) and for a scope item, which governs the
    # secret traveler and its assignment
    types = ("awp.IWP", "awp.ScopeItem")
    with open_uow(db) as uow:
        conn = uow.conn()
        conn.exec_driver_sql("CREATE TABLE s10_class (id TEXT PRIMARY KEY, cls TEXT)")
        conn.exec_driver_sql(
            "INSERT INTO s10_class SELECT id, 'internal' FROM cur_core_record "
            f"WHERE type IN {types}"
        )
        conn.exec_driver_sql(
            "UPDATE s10_class SET cls = 'restricted' "
            f"WHERE id IN ('{ids['secret_iwp']}', '{world.secret_item}')"
        )
    source = ConfidentialSource(
        record_types=frozenset(types), table="s10_class", id_column="id", class_column="cls"
    )
    real = core_modules.confidential_sources
    monkeypatch.setattr(cf, "confidential_sources", lambda: [*real(), source])
    return made


def transmit(db: DbTarget, revision_id: str) -> None:
    from tl_mod_documents.handlers.transmittals import (
        CreateTransmittal,
        handle_create_transmittal,
    )

    cmd = CreateTransmittal(
        actor="user:ada",
        source="test",
        scope=SCOPE,
        subject="For you",
        purpose="for_information",
        recipients=[{"name": "Someone"}],  # type: ignore[list-item]
        revision_ids=[revision_id],
    )
    with open_uow(db) as uow:
        handle_create_transmittal(uow, cmd)


@pytest.fixture
def schemas(tmp_path: Path) -> Iterator[None]:
    with provider(tmp_path):
        yield


@pytest.fixture
def ledger(
    new_db: Callable[[], DbTarget],
    schemas: None,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Ledger:
    db = new_db()
    create_schema(db)
    return build(db, tmp_path / "objects", monkeypatch)


def on_trial(ledger: Ledger) -> list[list[Event]]:
    """The cards the tests judge: all but those of scope items. The class the test gives a scope
    item is no module's declaration, so the card rules do not know to tag its events."""
    return [c for c in grouped(ledger.events()) if c[0].stream_type != "awp.ScopeItem"]


def expected_cards(ledger: Ledger, viewer: str) -> dict[str, tuple[int, bool]]:
    """Per card the reader must get: its count of readable events, and whether it holds an
    event of a scanned stream."""
    readable = ledger.readable(viewer)
    found: dict[str, tuple[int, bool]] = {}
    for card in on_trial(ledger):
        may = [e for e in card if e.event_id in readable]
        if may:
            scanned = any(e.stream_type in cf.SCANNED_STREAM_TYPES for e in card)
            found[card_id_for(may[0].event_id)] = (len(may), scanned)
    return found


@pytest.mark.parametrize("viewer", list(VIEWERS))
def test_every_card_counts_the_events_the_reader_may_read(ledger: Ledger, viewer: str) -> None:
    expected = expected_cards(ledger, viewer)
    apart = {card_id_for(e.event_id) for e in ledger.events() if e.stream_type == "awp.ScopeItem"}
    got = {card.id: card for card in ledger.cards(viewer) if card.id not in apart}
    assert set(got) == set(expected)
    for card_id, (count, scanned) in expected.items():
        if scanned:
            assert got[card_id].event_count == count, got[card_id].summary


def test_the_ledger_has_what_the_invariant_needs(ledger: Ledger) -> None:
    events = ledger.events()
    hidden = {e.event_id for e in events} - ledger.readable("lowest")
    on_cards = [e for card in grouped(events) for e in card]
    carded = {e.stream_type for e in on_cards}
    assert carded & cf.SCANNED_STREAM_TYPES == cf.SCANNED_STREAM_TYPES - set(NO_CARD_STREAMS)
    assert {e.stream_type for e in on_cards if e.event_id in hidden} >= carded & (
        cf.SCANNED_STREAM_TYPES
    )
    assert set(NO_CARD_STREAMS) & {e.stream_type for e in events}
    mixed = [c for c in grouped(events) if 0 < sum(e.event_id in hidden for e in c) < len(c)]
    assert mixed


def test_a_pin_of_a_restricted_document_is_no_card_for_the_lowest_reader(ledger: Ledger) -> None:
    ids = ledger.ids
    pins = [e for e in ledger.events() if e.event_type == "IWP.DocumentPinned"][:2]
    assert [e.event_id in ledger.readable("lowest") for e in pins] == [False, True]
    hidden, shown = (card_id_for(e.event_id) for e in pins)
    lowest = {c.id: c for c in ledger.cards("lowest")}
    assert hidden not in lowest
    assert lowest[shown].summary == "ada pinned a document to an IWP"
    assert lowest[shown].record_ids == (ids["iwp"], ids["open_doc"], ids["open_doc_rev"])
    cleared = {c.id: c for c in ledger.cards("cleared")}
    assert cleared[hidden].record_ids == (ids["iwp"], ids["secret_doc"], ids["secret_doc_rev"])
    # the document's own feed has the pin, for who may read the document
    assert hidden in [c.id for c in ledger.cards("cleared", record_id=ids["secret_doc"])]
    assert ledger.cards("lowest", record_id=ids["secret_doc"]) == []


def test_a_burst_of_pins_counts_the_readable_events(ledger: Ledger) -> None:
    ids = ledger.ids
    (card,) = [c for c in ledger.cards("lowest", record_id=ids["open_iwp"]) if "pin" in c.summary]
    assert (card.event_count, card.summary) == (2, "ada pinned a document to 2 IWPs")
    assert card.record_ids == (ids["open_iwp"], ids["open_doc"])
    (all_of_it,) = [
        c for c in ledger.cards("cleared", record_id=ids["open_iwp"]) if "pin" in c.summary
    ]
    assert (all_of_it.event_count, all_of_it.summary) == (3, "ada pinned a document to 3 IWPs")
    # the stream's record first, then what the events name, in their order
    assert all_of_it.record_ids == (ids["open_iwp"], ids["secret_doc"], ids["open_doc"])


def test_record_ids_hold_only_records_the_reader_may_read(ledger: Ledger) -> None:
    with open_uow(ledger.db, readonly=True) as uow:
        rows = uow.conn().exec_driver_sql("SELECT id FROM cur_core_record")
        records = {r[0] for r in rows}
    for viewer in VIEWERS:
        for card in ledger.cards(viewer):
            assert set(card.record_ids) <= records, card.summary
            if viewer == "lowest":
                secret = {i for name, i in ledger.ids.items() if name.startswith("secret_")}
                assert not secret & set(card.record_ids), card.summary


def test_live_tags_equal_rebuilt_tags(ledger: Ledger) -> None:
    live = ledger.tags()
    shown = {v: ledger.cards(v) for v in VIEWERS}
    rebuild_projections(ledger.db, types=["feed"])
    assert ledger.tags() == live
    rebuild_projections(ledger.db)
    assert ledger.tags() == live
    assert {v: ledger.cards(v) for v in VIEWERS} == shown
