"""The scan card of a traveler (P2-RT1 T3): the contract harness, the banners and tones, the lines
and their bounds, the answers ``None`` must give, the five readers of the walk, and the registry.

The world is the walk world of ``test_rt1_walk.py`` (an open scope item and a restricted one, a
traveler on each, an assignment on each), built here in this file."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from sqlalchemy import text
from tl_adapters.db import DbTarget, open_uow
from tl_core.qr.registry import load_scan_cards
from tl_core.qr.types import MAX_LABEL_CHARS, MAX_LINES, MAX_VALUE_CHARS, ScanCard
from tl_mod_assign.walk_world import (
    MAY_READ_SECRET,
    MISSING_ID,
    READERS,
    SECRET_WORD,
    Answer,
    WalkWorld,
    assert_hidden_equals_missing,
)
from tl_mod_route.names import CLOSED, COMPLETE, TRAVELER, VOID
from tl_mod_route.scan_card import TravelerScanCard, provider
from tl_testkit.contract.scan_card_harness import check_scan_card_contract
from tl_testkit.quality.punch_world import SCOPE

NOW = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)
#: The order the lines come in (a line is left out when its value is missing).
LINE_ORDER = ["Route", "Item", "Steps", "Next step", "Instruction", "Quantity", "Place", "Held"]
OTHER_TYPE_ASSIGNMENT = "assign.Assignment"
#: The readers that may not read the restricted traveler, by name.
OUTSIDE = sorted(set(READERS) - MAY_READ_SECRET)


@pytest.fixture
def world(db: DbTarget, monkeypatch: pytest.MonkeyPatch) -> WalkWorld:
    """The walk world: an open line of work and a restricted one, classed by the real filter."""
    w = WalkWorld(db)
    w.people()
    w.editions()
    w.build()
    w.classify(monkeypatch)
    return w


def card_of(world: WalkWorld, record_id: str, reader: str = "user") -> ScanCard | None:
    with open_uow(world.db, readonly=True) as uow:
        return TravelerScanCard().card(uow.conn(), record_id, READERS[reader], NOW)


def card_or_fail(world: WalkWorld, record_id: str, reader: str = "user") -> ScanCard:
    card = card_of(world, record_id, reader)
    assert card is not None
    return card


def set_status(world: WalkWorld, record_id: str, status: str) -> None:
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_core_record SET status = :s WHERE id = :i"),
            {"s": status, "i": record_id},
        )


def void(world: WalkWorld, record_id: str) -> None:
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_core_record SET voided = :v WHERE id = :i"),
            {"v": True, "i": record_id},
        )


def answer_of(card: ScanCard | None) -> Answer:
    """What a surface would say: a card, or the one answer a hidden or missing record gets."""
    if card is None:
        return Answer(404, "")
    return Answer(200, card.model_dump_json())


def value_of(card: ScanCard, label: str) -> str | None:
    found = [line.value for line in card.lines if line.label == label]
    return found[0] if found else None


def test_the_provider_keeps_the_scan_card_contract(world: WalkWorld) -> None:
    with open_uow(world.db, readonly=True) as uow:
        card = check_scan_card_contract(
            provider(),
            uow.conn(),
            visible_id=world.open_traveler,
            hidden_id=world.secret_traveler,
            privileged=READERS["controller"],
            now=NOW,
        )
    assert card.record_type == TRAVELER
    assert card.banner.startswith("NEXT: ")
    assert card.tone == "go"


def test_a_new_traveler_shows_the_next_ready_step_in_go(world: WalkWorld) -> None:
    card = card_or_fail(world, world.open_traveler)
    next_step = value_of(card, "Next step")
    assert next_step is not None
    assert card.banner == f"NEXT: {next_step}"
    assert card.tone == "go"
    steps = value_of(card, "Steps")
    assert steps is not None and steps.startswith("0 of ")


def test_a_held_step_shows_held_in_stop_and_names_the_reason(world: WalkWorld) -> None:
    traveler = world.open_traveler
    world.step("rob", traveler, "formwork")
    world.call("con", "HoldStep", traveler_id=traveler, step_key="formwork", reason="Check forms")
    card = card_or_fail(world, traveler)
    assert (card.banner, card.tone) == ("HELD", "stop")
    held = value_of(card, "Held")
    assert held is not None and held.endswith(": Check forms")


def test_a_step_done_with_nothing_ready_waits_for_confirm(world: WalkWorld) -> None:
    traveler = world.open_traveler
    world.step("rob", traveler, "formwork")
    world.block(traveler)
    card = card_or_fail(world, traveler)
    assert (card.banner, card.tone) == ("WAITING FOR CONFIRM", "caution")


def test_no_step_ready_with_nothing_done_is_caution(world: WalkWorld) -> None:
    traveler = world.open_traveler
    world.block(traveler)
    card = card_or_fail(world, traveler)
    assert (card.banner, card.tone) == ("NO STEP READY", "caution")


@pytest.mark.parametrize(
    ("status", "banner", "tone"),
    [
        (COMPLETE, "COMPLETE", "go"),
        (CLOSED, "CLOSED", "neutral"),
        (VOID, "VOID", "neutral"),
    ],
)
def test_a_workflow_state_sets_the_banner(
    world: WalkWorld, status: str, banner: str, tone: str
) -> None:
    set_status(world, world.open_traveler, status)
    card = card_or_fail(world, world.open_traveler)
    assert (card.banner, card.tone) == (banner, tone)


def test_a_complete_traveler_with_a_held_step_still_shows_complete(world: WalkWorld) -> None:
    traveler = world.open_traveler
    world.step("rob", traveler, "formwork")
    world.call("con", "HoldStep", traveler_id=traveler, step_key="formwork", reason="Check forms")
    set_status(world, traveler, COMPLETE)
    card = card_or_fail(world, traveler)
    assert (card.banner, card.tone) == ("COMPLETE", "go")


def test_lines_stay_in_bounds_and_in_their_order(world: WalkWorld) -> None:
    card = card_or_fail(world, world.open_traveler)
    assert len(card.lines) <= MAX_LINES
    labels = [line.label for line in card.lines]
    assert labels == [label for label in LINE_ORDER if label in labels]
    for line in card.lines:
        assert len(line.label) <= MAX_LABEL_CHARS
        assert len(line.value) <= MAX_VALUE_CHARS
        assert line.value and "None" not in line.value


def test_the_route_and_item_lines_name_the_pinned_route_and_the_item(world: WalkWorld) -> None:
    card = card_or_fail(world, world.open_traveler)
    assert value_of(card, "Route") == "concrete-pour v1"
    assert value_of(card, "Item") == world.key(world.open_item)


def test_a_missing_place_leaves_its_line_out_and_a_set_place_shows(world: WalkWorld) -> None:
    traveler = world.open_traveler
    assert value_of(card_or_fail(world, traveler), "Place") is None
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_route_traveler SET location_ref = :p WHERE id = :i"),
            {"p": "Bay 3", "i": traveler},
        )
    assert value_of(card_or_fail(world, traveler), "Place") == "Bay 3"


def test_the_held_line_is_left_out_while_nothing_is_held(world: WalkWorld) -> None:
    assert value_of(card_or_fail(world, world.open_traveler), "Held") is None


def test_the_title_is_the_subject_title(world: WalkWorld) -> None:
    card = card_or_fail(world, world.open_traveler)
    assert card.title == "Slab pour"
    assert card.key == world.key(world.open_traveler)
    assert card.valid_until is None


def test_open_path_is_the_traveler_page_of_the_project(world: WalkWorld) -> None:
    card = card_or_fail(world, world.open_traveler)
    project = SCOPE.removeprefix("project:")
    assert card.open_path == f"/web/p/{project}/travelers/{card.key}"


def test_a_traveler_outside_a_project_scope_has_no_open_path(world: WalkWorld) -> None:
    traveler = world.open_traveler
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_core_record SET scope = :s WHERE id = :i"),
            {"s": "company", "i": traveler},
        )
    card = card_or_fail(world, traveler)
    assert card.open_path is None


def test_an_assignment_id_a_missing_id_and_another_type_give_none(world: WalkWorld) -> None:
    assert card_of(world, world.open_assignment) is None
    assert card_of(world, world.open_item) is None
    assert card_of(world, MISSING_ID) is None


def test_a_voided_traveler_gives_none(world: WalkWorld) -> None:
    traveler = world.open_traveler
    assert card_of(world, traveler) is not None
    void(world, traveler)
    assert card_of(world, traveler) is None
    assert card_of(world, traveler, "controller") is None


def test_the_five_readers_get_what_the_walk_allows(world: WalkWorld) -> None:
    for reader in READERS:
        assert card_of(world, world.open_traveler, reader) is not None
        restricted = card_of(world, world.secret_traveler, reader)
        if reader in MAY_READ_SECRET:
            assert restricted is not None
            assert SECRET_WORD in restricted.title
        else:
            assert_hidden_equals_missing(
                answer_of(restricted), answer_of(card_of(world, MISSING_ID, reader))
            )


def test_no_card_text_holds_the_secret_word_for_an_outside_reader(world: WalkWorld) -> None:
    for reader in OUTSIDE:
        for record in (world.open_traveler, world.secret_traveler):
            card = card_of(world, record, reader)
            if card is not None:
                assert SECRET_WORD not in card.model_dump_json()


def test_the_registry_holds_a_traveler_card_and_no_assignment_card() -> None:
    providers = load_scan_cards()
    assert TRAVELER in providers
    assert OTHER_TYPE_ASSIGNMENT not in providers
    assert isinstance(providers[TRAVELER], TravelerScanCard)
    assert providers[TRAVELER].view_word == "route.view"
