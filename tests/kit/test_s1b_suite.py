"""P2-REGISTER-S1b: a state no command can reach is asked of no record that no command acts on."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import replace

import pytest
from tl_adapters.db import DbTarget, create_schema
from tl_core.modules import ModuleSpec
from tl_mod_scaffold._kit import KIT
from tl_mod_scaffold.module import spec
from tl_mod_techreg.testing import CASE, RULES, use_rules
from tl_testkit.kit.conformance import (
    KitCase,
    _installed,  # pyright: ignore[reportPrivateUsage]
    check,
)

from tests.kit.test_s13_suite import registered

NewDb = Callable[[], DbTarget]


@pytest.fixture
def item_rules() -> Iterator[None]:
    with use_rules(RULES):
        yield


@pytest.mark.parametrize("rule", ["offers", "screens"])
def test_a_record_no_command_acts_on_needs_no_way_to_its_later_states(
    new_db: NewDb, item_rules: None, rule: str
) -> None:
    """The item's workflow has Superseded and Void, which no command reaches yet."""
    check(CASE, rule, new_db())


def test_a_record_with_no_acting_command_has_its_first_state_only(
    new_db: NewDb, item_rules: None
) -> None:
    kit = CASE.spec().kit
    assert kit is not None
    creates = tuple(c for c in kit.commands if not c.target)

    def creating_only() -> ModuleSpec:
        return replace(CASE.spec(), kit=replace(kit, commands=creates))

    case = replace(CASE, spec=creating_only, moves={})
    with _installed(case, new_db(), ledger=False, partial=False) as s:
        create_schema(s.world.db)
        s.world.people()
        assert s.states() == ("Active",)


@pytest.mark.parametrize("rule", ["offers", "screens"])
def test_a_named_path_that_does_not_arrive_still_fails(
    new_db: NewDb, item_rules: None, rule: str
) -> None:
    moves = {k: v for k, v in CASE.moves.items() if k != "Superseded"}
    wrong = replace(CASE, paths={"Active": (), "Superseded": ()}, moves=moves)
    with pytest.raises(AssertionError, match=r"paths\['Superseded'\] reaches the state 'Active'"):
        check(wrong, rule, new_db())


def test_a_record_with_an_acting_command_needs_a_way_to_every_state(new_db: NewDb) -> None:
    case = KitCase(spec=spec, make=registered, answers={}, paths={"Requested": ()})
    with _installed(case, new_db(), ledger=True, partial=False) as s:
        assert s.states() == KIT.record("Scaffold").states
    with pytest.raises(AssertionError, match="paths has no way to the state 'Designed'"):
        check(case, "offers", new_db())
