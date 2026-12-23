"""P2-REGISTER-S1b: a state no command can reach is asked of no record that no command acts on."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import replace

import pytest
from tl_adapters.db import DbTarget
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
    """The item's workflow has Superseded and Void, and no command acts on an item yet."""
    check(CASE, rule, new_db())


@pytest.mark.parametrize("rule", ["offers", "screens"])
def test_a_named_path_that_does_not_arrive_still_fails(
    new_db: NewDb, item_rules: None, rule: str
) -> None:
    wrong = replace(CASE, paths={"Active": (), "Superseded": ()})
    with pytest.raises(AssertionError, match=r"paths\['Superseded'\] reaches the state 'Active'"):
        check(wrong, rule, new_db())


def test_a_record_with_an_acting_command_needs_a_way_to_every_state(new_db: NewDb) -> None:
    case = KitCase(spec=spec, make=registered, answers={}, paths={"Requested": ()})
    with _installed(case, new_db(), ledger=True, partial=False) as s:
        assert s.states() == KIT.record("Scaffold").states
    with pytest.raises(AssertionError, match="paths has no way to the state 'Designed'"):
        check(case, "offers", new_db())
