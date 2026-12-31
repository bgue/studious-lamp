"""The wiring of the route commands (P2-RT1 S3): words, marks, exclusions, no generic command."""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest
from tl_core.auth.access_words import table_word
from tl_core.auth.module_roles import command_index
from tl_core.modules import load_modules, module_commands, module_proposables
from tl_mod_route.module import ROUTE_COMMANDS

REPO = Path(__file__).resolve().parents[4]
EXCLUSIONS = tomllib.loads((REPO / "tests" / "tools" / "proposable_exclusions.toml").read_text())
WORDS = {
    "CreateTraveler": "route.traveler.create",
    "RecordStep": "route.step.record",
    "ConfirmStep": "route.step.confirm",
    "RefuseStep": "route.step.confirm",
    "LiftHold": "route.step.confirm",
    "HoldStep": "route.step.hold",
    "WaiveStep": "route.step.waive",
    "AddStep": "route.step.confirm",
    "VoidTraveler": "route.traveler.void",
    "ReconfigureTraveler": "route.traveler.reconfigure",
    "SetTravelerLocation": "route.step.record",
}
SIGNING = (
    "ConfirmStep",
    "RefuseStep",
    "LiftHold",
    "WaiveStep",
    "AddStep",
    "VoidTraveler",
    "ReconfigureTraveler",
)
#: A field a command takes from the session, never from a body (L-P1-SEC1-1).
RESERVED = {
    "recorded_by",
    "confirmed_by",
    "refused_by",
    "held_by",
    "lifted_by",
    "waived_by",
    "added_by",
    "voided_by",
    "proposal",
    "actor_roles",
    "created_by",
}


def test_every_command_is_there_with_its_word() -> None:
    assert {c.model.__name__: c.access for c in ROUTE_COMMANDS} == WORDS
    mine = {r.name: r for r in module_commands() if r.module == "route"}
    assert set(mine) == set(WORDS)
    index = command_index()
    for name, word in WORDS.items():
        assert index[name] == ("route", table_word(word))


def test_the_word_of_each_confirming_command_is_a_controller_word() -> None:
    for name in SIGNING:
        assert table_word(WORDS[name]) == "controller"
    assert table_word("route.traveler.create") == "user"
    assert table_word("route.step.record") == "user"
    assert table_word("route.step.hold") == "user"


#: P2-RT2A S7b: what an agent may propose; a person with the command's word accepts.
PROPOSED = {"CreateTraveler", "RecordStep", "SetTravelerLocation"}


def test_three_commands_are_proposable_and_open_to_a_user() -> None:
    spec = next(m for m in load_modules() if m.name == "route")
    assert {(p.model.__name__, p.access) for p in spec.proposable} == {
        (n, "user") for n in PROPOSED
    }
    assert {p.model.__name__ for p in module_proposables().values()} & set(WORDS) == PROPOSED


def test_the_signing_commands_carry_an_exclusion_mark_and_every_command_is_listed() -> None:
    rows = {c.model.__name__: c for c in ROUTE_COMMANDS}
    for name in SIGNING:
        assert rows[name].meta["delegation"].startswith("excluded:")
    for name, row in rows.items():
        assert row.meta["delegation"].startswith("excluded:"), name
        if name in PROPOSED:
            assert name not in EXCLUSIONS["commands"], name
            continue
        assert EXCLUSIONS["commands"][name].strip(), name


def test_a_traveler_allows_no_generic_command() -> None:
    spec = next(m for m in load_modules() if m.name == "route")
    assert dict(spec.generic_commands) == {}


@pytest.mark.parametrize("row", ROUTE_COMMANDS, ids=lambda r: r.model.__name__)
def test_a_command_forbids_extra_fields_and_has_no_reserved_one(row: object) -> None:
    model = row.model  # type: ignore[attr-defined]
    assert model.model_config.get("extra") == "forbid"
    assert not RESERVED & set(model.model_fields)
