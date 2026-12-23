"""P2-REGISTER-S1b: a state no command can reach is asked of no record that no command acts on."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import replace

import pytest
from tl_adapters.db import DbTarget
from tl_core.kit.hooks import KitHooks
from tl_core.kit.module import module_spec
from tl_core.modules import ModuleSpec
from tl_mod_scaffold._kit import KIT
from tl_mod_scaffold.module import spec
from tl_mod_techreg._kit import KIT as KIT_ITEM
from tl_mod_techreg.hooks import HOOKS
from tl_mod_techreg.module import TECHREG_COMMANDS
from tl_mod_techreg.testing import RULES, use_rules
from tl_testkit.kit.conformance import (
    KitCase,
    _installed,  # pyright: ignore[reportPrivateUsage]
    check,
)

from tests.kit.register_before_s6a import BEFORE as CASE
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
    """The item's workflow has Superseded and Void, which no command of this register reaches."""
    check(CASE, rule, new_db())


def creating_only() -> ModuleSpec:
    """The register without its acting command: no command acts on an item."""
    creates = replace(
        KIT_ITEM, commands=tuple(c for c in KIT_ITEM.commands if c.name == "CreateItem")
    )
    hooks = KitHooks(handlers={"CreateItem": HOOKS.handlers["CreateItem"]}, events=HOOKS.events)
    rows = tuple(row for row in TECHREG_COMMANDS if row.model.__name__ == "CreateItem")
    return module_spec(
        creates, rows, commands="tl_mod_techreg.module:TECHREG_COMMANDS", hooks=hooks
    )


@pytest.mark.parametrize("rule", ["offers", "screens"])
def test_a_record_with_no_acting_command_passes_with_its_first_state_only(
    new_db: NewDb, item_rules: None, rule: str
) -> None:
    case = replace(
        CASE,
        spec=creating_only,
        moves={},
        answers={"CreateItem": CASE.answers["CreateItem"]},
    )
    check(case, rule, new_db())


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
