"""P2-REGISTER-S5: ``KitCase.moves``, for a state no command of the kit reaches. Each refusal."""

from __future__ import annotations

import importlib.util
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from sqlalchemy import text
from tl_adapters.db import DbTarget, open_uow
from tl_mod_techreg.testing import RULES, use_rules
from tl_testkit.kit.conformance import KitCase, check
from tl_testkit.kit.world import KitWorld

from tests.kit.register_before_s6a import BEFORE as CASE

NewDb = Callable[[], DbTarget]
SCAFFOLD_TESTS = (
    Path(__file__).resolve().parents[2] / "packages/tl-modules/scaffold/tests/test_conformance.py"
)


@pytest.fixture(autouse=True)
def item_rules() -> Iterator[None]:
    with use_rules(RULES):
        yield


def refused(case: KitCase, new_db: NewDb, says: str) -> None:
    with pytest.raises(AssertionError) as caught:
        check(case, "commands_work", new_db())
    message = str(caught.value)
    assert message.startswith("rule commands_work: ") and says in message, message


def nothing(world: KitWorld, record_id: str) -> None:
    del world, record_id


def test_a_move_for_a_state_the_record_has_not_fails(new_db: NewDb) -> None:
    case = replace(CASE, moves={**CASE.moves, "Lost": nothing})
    refused(case, new_db, "moves names 'Lost', which is no state of a item")


def test_a_move_for_the_first_state_is_never_used_and_fails(new_db: NewDb) -> None:
    case = replace(CASE, paths={}, moves={**CASE.moves, "Active": nothing})
    refused(case, new_db, "moves['Active'] is not used: make gives a record in that state")


def test_a_state_in_paths_and_in_moves_fails(new_db: NewDb) -> None:
    case = replace(CASE, paths={**CASE.paths, "Void": ()})
    refused(case, new_db, "'Void' is in paths and in moves; keep the paths entry")


def test_a_move_that_does_not_arrive_fails(new_db: NewDb) -> None:
    case = replace(CASE, moves={**CASE.moves, "Superseded": nothing})
    refused(case, new_db, "moves['Superseded'] reaches the state 'Active'")


def test_a_move_that_writes_the_row_fails(new_db: NewDb) -> None:
    def row_write(world: KitWorld, record_id: str) -> None:
        with open_uow(world.db) as uow:
            uow.conn().execute(
                text("UPDATE cur_core_record SET status = 'Superseded' WHERE id = :i"),
                {"i": record_id},
            )

    case = replace(CASE, moves={**CASE.moves, "Superseded": row_write})
    refused(case, new_db, "moves['Superseded'] set the state without a workflow transition")


def test_a_move_for_a_state_a_command_reaches_fails(new_db: NewDb) -> None:
    found = importlib.util.spec_from_file_location("scaffold_case", SCAFFOLD_TESTS)
    assert found is not None and found.loader is not None
    scaffold = importlib.util.module_from_spec(found)
    found.loader.exec_module(scaffold)

    def design(world: KitWorld, record_id: str) -> None:
        world.call("DesignScaffold", scaffold=record_id, note="SD-12")

    paths = {k: v for k, v in scaffold.CASE.paths.items() if k != "Designed"}
    case = replace(scaffold.CASE, paths=paths, moves={"Designed": design})
    refused(
        case,
        new_db,
        "moves['Designed'] is not needed: DesignScaffold reaches that state; name it in paths",
    )
