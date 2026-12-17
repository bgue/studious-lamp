"""The scan card of a traveler (P2-RT1 T3): the contract harness, the banners and tones, the lines
and their bounds, the answers ``None`` must give, the five readers of the walk, and the registry.

The world is the walk world of ``test_rt1_walk.py`` (an open scope item and a restricted one, a
traveler on each, an assignment on each), built here in this file."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

import pytest
import yaml
from sqlalchemy import text
from tl_adapters.db import DbTarget, open_uow
from tl_core.ledger import NewEvent
from tl_core.qr.registry import load_scan_cards
from tl_core.qr.types import MAX_BANNER_CHARS, MAX_LABEL_CHARS, MAX_LINES, MAX_VALUE_CHARS, ScanCard
from tl_core.util import new_ulid
from tl_mod_assign.testing import PACKAGE
from tl_mod_assign.testing import provider as route_package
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
#: The instruction of the first step of the fixture route (``co.acme.routes@1.0.0``).
FORMWORK_INSTRUCTION = "Erect the formwork to the drawings, brace it and check line and level."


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


@contextmanager
def formwork_as(
    tmp: Path, *, name: str | None = None, instruction: str | None = None
) -> Iterator[None]:
    """The route package with the first step (formwork) given another name or instruction, as the
    process-wide provider, for the block. A traveler made inside the block pins that package."""
    tmp.mkdir(parents=True)
    with route_package(tmp) as directory:
        path = directory / f"{PACKAGE}.yaml"
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        step = data["routes"][0]["steps"][0]
        assert step["key"] == "formwork"
        if name is not None:
            step["name"] = name
        if instruction is not None:
            step["instruction"] = instruction
        path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
        yield


def blank_title(world: WalkWorld, record_id: str) -> None:
    """The record has no title (the column is not null, so the title is empty)."""
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_core_record SET title = '' WHERE id = :i"), {"i": record_id}
        )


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


def test_a_long_instruction_is_cut_to_the_value_width(world: WalkWorld, tmp_path: Path) -> None:
    instruction = "Brace the formwork to the drawings and check line and level. " * 2
    assert len(instruction) > MAX_VALUE_CHARS and MAX_VALUE_CHARS == 80
    with formwork_as(tmp_path / "instruction", instruction=instruction):
        traveler = world.open_traveler_on_new_item()
        card = card_or_fail(world, traveler)
    value = value_of(card, "Instruction")
    assert value is not None and len(value) == 80
    assert value == instruction[:80]


def test_a_long_step_name_makes_a_banner_of_forty_characters(
    world: WalkWorld, tmp_path: Path
) -> None:
    name = "Formwork to the drawings, braced and checked for line and level"
    with formwork_as(tmp_path / "name", name=name):
        traveler = world.open_traveler_on_new_item()
        card = card_or_fail(world, traveler)
    assert len(card.banner) == MAX_BANNER_CHARS == 40
    assert card.banner.startswith("NEXT: ")
    assert card.banner == f"NEXT: {name}"[:40]
    assert value_of(card, "Next step") == name


def test_the_title_falls_back_to_the_subject_key_without_a_subject_title(
    world: WalkWorld,
) -> None:
    blank_title(world, world.open_item)
    card = card_or_fail(world, world.open_traveler)
    assert card.title == world.key(world.open_item)


def test_the_instruction_of_the_default_step_is_the_route_text(world: WalkWorld) -> None:
    card = card_or_fail(world, world.open_traveler)
    assert value_of(card, "Next step") == "Formwork"
    assert value_of(card, "Instruction") == FORMWORK_INSTRUCTION


def test_the_quantity_line_is_the_planned_amount_and_unit_of_the_next_step(
    world: WalkWorld,
) -> None:
    traveler = world.open_traveler
    for key in ("formwork", "rebar", "embeds"):
        world.step("rob", traveler, key)
    world.verify_gate(traveler)
    card = card_or_fail(world, traveler)
    assert value_of(card, "Next step") == "Pour"
    assert value_of(card, "Quantity") == "12 m3"


def test_no_planned_quantity_leaves_the_quantity_line_out(world: WalkWorld) -> None:
    card = card_or_fail(world, world.open_traveler)
    assert value_of(card, "Next step") == "Formwork"
    assert value_of(card, "Quantity") is None


def test_a_file_id_gives_none(world: WalkWorld) -> None:
    file_id = new_ulid()
    payload = {
        "file_id": file_id, "record_id": world.open_traveler, "slot": "plan", "revision": 1,
        "sha256": "a" * 64, "size": 7, "content_type": "text/plain", "filename": "a.txt",
        "status": "quarantined", "deduplicated": False,
    }  # fmt: skip
    with open_uow(world.db) as uow:
        uow.append(
            stream_id=file_id,
            stream_type="core.File",
            scope=SCOPE,
            expected_version=0,
            events=[NewEvent(event_type="File.Uploaded", payload=payload)],
            actor="user:uma",
            source="test",
            correlation_id=new_ulid(),
        )
    assert card_of(world, file_id) is None
