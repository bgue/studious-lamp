"""The wiring of the assign commands (P2-RT1 S3): words, marks, exclusions, no generic command."""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest
from tl_core.auth.access_words import table_word
from tl_core.auth.module_roles import command_index
from tl_core.modules import load_modules, module_commands, module_proposables
from tl_mod_assign.module import ASSIGN_COMMANDS
from tl_mod_route.module import ROUTE_COMMANDS

REPO = Path(__file__).resolve().parents[4]
EXCLUSIONS = tomllib.loads((REPO / "tests" / "tools" / "proposable_exclusions.toml").read_text())
WORDS = {
    "OfferAssignment": "assign.offer",
    "AcceptAssignment": "assign.accept",
    "DeclineAssignment": "assign.accept",
    "CounterAssignment": "assign.accept",
    "AnswerCounter": "assign.offer",
    "MarkOnTheWay": "assign.accept",
    "MarkOnSite": "assign.accept",
    "MarkMissed": "assign.offer",
    "MarkAssignmentDone": "assign.accept",
    "ConfirmAssignment": "assign.confirm",
    "CancelAssignment": "assign.offer",
    "FormCrew": "assign.crew.manage",
    "AddCrewMember": "assign.crew.manage",
    "EndCrewMember": "assign.crew.manage",
    "SetForeman": "assign.crew.manage",
    "DisbandCrew": "assign.crew.manage",
}
RESERVED = {
    "offered_by",
    "accepted_by",
    "done_by",
    "confirmed_by",
    "cancelled_by",
    "actor_roles",
    "recorded_by",
    "proposal",
}


def test_every_command_is_there_with_its_word() -> None:
    assert {c.model.__name__: c.access for c in ASSIGN_COMMANDS} == WORDS
    mine = {r.name for r in module_commands() if r.module == "assign"}
    assert mine == set(WORDS)
    index = command_index()
    for name, word in WORDS.items():
        assert index[name] == ("assign", table_word(word))
    assert table_word("assign.confirm") == "controller"


def test_all_twenty_seven_commands_are_excluded_from_delegation_and_four_are_proposable() -> None:
    names = {c.model.__name__ for c in (*ROUTE_COMMANDS, *ASSIGN_COMMANDS)}
    assert len(names) == 27
    # P2-RT2A S7b: a person accepts each of these; every other one keeps its exclusion row
    proposed = {"CreateTraveler", "RecordStep", "SetTravelerLocation", "OfferAssignment"}
    assert names - set(EXCLUSIONS["commands"]) == proposed
    assert names & {p.model.__name__ for p in module_proposables().values()} == proposed
    for spec in load_modules():
        if spec.name == "assign":
            assert [(p.model.__name__, p.access) for p in spec.proposable] == [
                ("OfferAssignment", "user")
            ]


def test_the_signing_commands_carry_an_exclusion_mark() -> None:
    signing = {"ConfirmStep", "RefuseStep", "LiftHold", "ConfirmAssignment"}
    rows = {c.model.__name__: c for c in (*ROUTE_COMMANDS, *ASSIGN_COMMANDS)}
    assert signing <= set(rows)
    for name in signing:
        assert rows[name].meta["delegation"].startswith("excluded:")
    for row in rows.values():
        assert row.meta["delegation"].startswith("excluded:")


def test_no_generic_command_is_allowed_for_either_type() -> None:
    for spec in load_modules():
        if spec.name in ("route", "assign"):
            assert dict(spec.generic_commands) == {}


@pytest.mark.parametrize("row", ASSIGN_COMMANDS, ids=lambda r: r.model.__name__)
def test_a_command_forbids_extra_fields_and_has_no_reserved_one(row: object) -> None:
    model = row.model  # type: ignore[attr-defined]
    assert model.model_config.get("extra") == "forbid"
    assert not RESERVED & set(model.model_fields)
