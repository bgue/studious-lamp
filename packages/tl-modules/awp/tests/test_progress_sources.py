"""Progress sources: the registry, the engine hook and the manual refusal (P2-RT1 S5; ADR-0040 d20).

The fake sources here stand in for any module's source. The registry is process-wide: the fixture
saves it, starts every test empty and puts it back, so a later test sees the sources it expects.
"""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from fractions import Fraction

import pytest
from sqlalchemy import Connection
from tl_adapters.db import open_uow
from tl_mod_awp import errors
from tl_mod_awp.handlers.progress import MSG_ITEM_HAS_TRAVELER, owner_iwp
from tl_mod_awp.names import DEFAULT_EDITION
from tl_mod_awp.progress import engine, sources
from tl_mod_awp.progress.engine import ScopeItemRow
from tl_mod_awp.progress.sources import SourceFigure
from tl_testkit.awp.awp_world import World
from tl_testkit.awp.progress_world import ProgressWorld


class Fake:
    """A source that claims the items it has an answer for (by id) and nothing else."""

    def __init__(self, name: str, answers: dict[str, tuple[Fraction, tuple[str, ...]]]) -> None:
        self.name = name
        self.answers = answers
        self.asked: list[str] = []

    def item_fraction(self, conn: Connection, item: ScopeItemRow) -> SourceFigure | None:
        self.asked.append(item.id)
        found = self.answers.get(item.id)
        return None if found is None else SourceFigure(found[0], found[1], self.name)


@pytest.fixture(autouse=True)
def registry() -> Iterator[None]:
    saved = sources.sources()
    sources.clear_sources()
    yield
    sources.clear_sources()
    for source in saved:
        sources.register_source(source)


@pytest.fixture
def pw(world: World) -> ProgressWorld:
    return ProgressWorld(world)


def _figure(pw: ProgressWorld, iwp: str) -> engine.Figure:
    with open_uow(pw.w.db, readonly=True) as uow:
        return engine.figure_of(uow.conn(), iwp)


def _ledger(pw: ProgressWorld) -> int:
    return int(pw.w.scalar("SELECT COUNT(*) FROM events"))


def _by_id(figure: engine.Figure) -> dict[str, engine.ItemEarned]:
    return {i.item_id: i for i in figure.items}


# --- the registry ------------------------------------------------------------------------------


def test_with_no_source_the_rules_of_credit_stand(pw: ProgressWorld) -> None:
    assert sources.sources() == ()
    iwp, (a, b) = pw.package(["10.0", "10.0"])
    pw.move("InstallScopeItem", a)
    assert pw.pct(iwp) == "30.0"  # Installed earns 60 of one of two equal items
    assert _by_id(_figure(pw, iwp))[a].steps == ("Installed",)


def test_sources_keep_the_order_they_registered_in() -> None:
    first, second = Fake("one", {}), Fake("two", {})
    sources.register_source(first)
    sources.register_source(second)
    assert sources.sources() == (first, second)


def test_a_second_source_of_the_same_name_replaces_the_first(pw: ProgressWorld) -> None:
    iwp, (a,) = pw.package(["10.0"])
    old = Fake("same", {a: (Fraction(1, 4), ("old",))})
    new = Fake("same", {a: (Fraction(3, 4), ("new",))})
    other = Fake("other", {})
    sources.register_source(old)
    sources.register_source(other)
    sources.register_source(new)
    assert sources.sources() == (new, other)  # replaced in place
    item = _by_id(_figure(pw, iwp))[a]
    assert (item.pct, item.steps) == (Decimal("75.0"), ("new",))


def test_clear_sources_empties_the_registry() -> None:
    sources.register_source(Fake("one", {}))
    sources.clear_sources()
    assert sources.sources() == ()


# --- the engine hook ---------------------------------------------------------------------------


def test_a_claimed_item_uses_the_fraction_and_the_other_the_rules(pw: ProgressWorld) -> None:
    iwp, (a, b) = pw.package(["10.0", "10.0"])
    pw.move("InstallScopeItem", b)
    sources.register_source(Fake("fake", {a: (Fraction(1, 2), ("Half",))}))
    figure = _figure(pw, iwp)
    items = _by_id(figure)
    assert (items[a].pct, items[a].steps) == (Decimal("50.0"), ("Half",))
    assert (items[b].pct, items[b].steps) == (Decimal("60.0"), ("Installed",))
    assert figure.pct == Decimal("55.0")
    assert figure.edition == DEFAULT_EDITION  # the figure keeps the rules edition


def test_the_first_source_that_claims_an_item_wins(pw: ProgressWorld) -> None:
    iwp, (a, b) = pw.package(["10.0", "10.0"])
    first = Fake("first", {a: (Fraction(1, 5), ("First",))})
    second = Fake("second", {a: (Fraction(4, 5), ("Second",)), b: (Fraction(1), ("Second",))})
    sources.register_source(first)
    sources.register_source(second)
    items = _by_id(_figure(pw, iwp))
    assert items[a].steps == ("First",) and items[a].pct == Decimal("20.0")
    assert items[b].steps == ("Second",) and items[b].pct == Decimal("100.0")
    assert second.asked.count(a) == 0  # a claimed item is not asked of the next source


def test_a_none_answer_falls_back_to_the_rules(pw: ProgressWorld) -> None:
    iwp, (a,) = pw.package(["10.0"])
    pw.move("InstallScopeItem", a)
    declining = Fake("declining", {})
    sources.register_source(declining)
    assert _by_id(_figure(pw, iwp))[a].pct == Decimal("60.0")
    assert declining.asked


def test_a_fraction_outside_zero_to_one_is_clamped(pw: ProgressWorld) -> None:
    iwp, (a, b) = pw.package(["10.0", "10.0"])
    sources.register_source(Fake("wild", {a: (Fraction(3, 2), ()), b: (Fraction(-1, 2), ())}))
    items = _by_id(_figure(pw, iwp))
    assert (items[a].pct, items[b].pct) == (Decimal("100.0"), Decimal("0.0"))


def test_the_whole_is_one_exact_sum_rounded_once(pw: ProgressWorld) -> None:
    iwp, (a, b, c) = pw.package(["10.0", "20.0", "30.0"])
    pw.move("InstallScopeItem", b)  # 60 by the rules
    sources.register_source(Fake("third", {a: (Fraction(1, 3), ("Third",))}))
    figure = _figure(pw, iwp)
    exact = (10 * Fraction(100, 3) + 20 * 60 + 30 * 0) / Fraction(60)
    assert figure.pct == engine.round_half_up(exact) == Decimal("25.6")
    assert _by_id(figure)[a].pct == Decimal("33.3")  # the item shows its own rounding only
    assert _by_id(figure)[c].pct == Decimal("0.0")


def test_a_claimed_item_does_not_set_the_missing_type_note(pw: ProgressWorld) -> None:
    iwp, (a,) = pw.package(["10.0"])
    sources.register_source(Fake("fake", {a: (Fraction(1, 2), ())}))
    assert _figure(pw, iwp).missing_type is False


def test_the_stored_figure_follows_the_source_when_an_item_moves(pw: ProgressWorld) -> None:
    iwp, (a, b) = pw.package(["10.0", "10.0"])
    sources.register_source(Fake("fake", {a: (Fraction(1, 2), ("Half",))}))
    pw.move("InstallScopeItem", b)
    assert pw.pct(iwp) == "55.0"
    with open_uow(pw.w.db, readonly=True) as uow:
        assert owner_iwp(uow, b) == iwp  # the public alias of the owner lookup


# --- one credit path per item ------------------------------------------------------------------


def test_manual_progress_on_a_claimed_item_is_refused(pw: ProgressWorld) -> None:
    iwp, (a, b) = pw.package(["10.0", "10.0"])
    sources.register_source(Fake("fake", {a: (Fraction(1, 2), ("Half",))}))
    events = _ledger(pw)
    with pytest.raises(errors.ProgressRuleError, match=MSG_ITEM_HAS_TRAVELER):
        pw.manual(iwp, a)
    with pytest.raises(errors.ProgressRuleError, match=MSG_ITEM_HAS_TRAVELER):
        pw.manual(iwp, a, done=False)
    assert _ledger(pw) == events and pw.pct(iwp) == "none"
    pw.manual(iwp, b)  # an item no source claims still takes a hand entry
    assert pw.pct(iwp) == "40.0"  # (10 x 50 + 10 x 30) / 20


def test_manual_credit_already_held_for_a_claimed_item_is_ignored(pw: ProgressWorld) -> None:
    iwp, (a,) = pw.package(["10.0"])
    pw.manual(iwp, a)
    assert pw.pct(iwp) == "30.0"
    sources.register_source(Fake("fake", {a: (Fraction(1, 10), ("Tenth",))}))
    figure = _figure(pw, iwp)  # the stored entry stays on the row, the source decides the figure
    assert figure.pct == Decimal("10.0") and _by_id(figure)[a].steps == ("Tenth",)
