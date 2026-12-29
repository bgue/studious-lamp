"""P2-QUAL-Q2: what the suite needed to run over a module that is partly hand-written. The case is
the issue of the quality module, beside punch items, checklists and inspections (and, since U4a, the
instrument, a case of its own, so this one is run as one of several)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from tl_adapters.db import DbTarget
from tl_mod_quality.testing import CASE, provider
from tl_testkit.kit import conformance
from tl_testkit.kit.conformance import (
    _installed,  # pyright: ignore[reportPrivateUsage]
    check,
)
from tl_testkit.scaffold.case import CASE as SCAFFOLD_CASE

NewDb = Callable[[], DbTarget]
WRONG_TYPE = "RaiseIssue.about_id wrong type"


@pytest.fixture(autouse=True)
def test_routes(tmp_path: Path) -> Iterator[None]:
    with provider(tmp_path):
        yield


def test_the_events_of_a_hand_written_record_are_not_asked_of_kit_yaml(new_db: NewDb) -> None:
    check(CASE, "events_declared", new_db())


@pytest.mark.parametrize("stray", ["Stray.Happened", "Issue.Stray"])
def test_an_event_of_no_record_or_of_a_declared_one_is_still_asked(
    new_db: NewDb, monkeypatch: pytest.MonkeyPatch, stray: str
) -> None:
    real = conformance.load_module

    def with_stray(*args: Any) -> Any:
        source = real(*args)
        return replace(source, events={**source.events, stray: next(iter(source.events.values()))})

    monkeypatch.setattr(conformance, "load_module", with_stray)
    with pytest.raises(AssertionError, match=f"events in kit.yaml for {stray}:"):
        check(CASE, "events_declared", new_db())


@pytest.mark.parametrize("exempt", [{}, {WRONG_TYPE: " "}], ids=["none", "blank"])
def test_without_the_exemption_the_wrong_type_is_tried_and_found(
    new_db: NewDb, exempt: dict[str, str]
) -> None:
    """The picker list holds ``awp.IWP`` and ``engineering.Tag``; a third type stands in for one
    that is off the list, which the handler takes."""
    with pytest.raises(AssertionError, match="answers a wrong type Raised against"):
        check(replace(CASE, exempt=exempt), "not_found", new_db(), partial=True)


def test_an_exemption_from_the_wrong_type_that_is_not_needed_fails(new_db: NewDb) -> None:
    """The scaffold kit answers a wrong type as a missing id, so it has nothing to be excused."""
    leg = "RegisterScaffold.request_id wrong type"
    excused = replace(SCAFFOLD_CASE, exempt={**SCAFFOLD_CASE.exempt, leg: "not tried"})
    with pytest.raises(AssertionError, match=f"exempt names {leg}: .* not needed"):
        check(excused, "not_found", new_db())


def test_the_exemption_names_a_record_input(new_db: NewDb) -> None:
    check(CASE, "not_found", new_db(), partial=True)
    stray = replace(CASE, exempt={**CASE.exempt, "RaiseIssue.title wrong type": "no record"})
    with pytest.raises(AssertionError, match="exempt names no record input"):
        check(stray, "commands_work", new_db(), partial=True)


def test_a_record_with_a_class_of_its_own_and_a_subject_is_hidden_by_its_subject(
    new_db: NewDb,
) -> None:
    """A traveler has a class row, which the join does not read once it has a subject."""
    with _installed(CASE, new_db(), ledger=True, partial=False) as suite:
        issue = suite.make()
        traveler = str(
            suite.world.scalar("SELECT traveler_id FROM cur_quality_issue WHERE id = :i", i=issue)
        )
        assert suite.world.hide(traveler)
        assert not suite.world.readable(traveler) and not suite.world.readable(issue)
