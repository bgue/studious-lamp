"""P2-MOD2 S2: the locator registry: the entry-point group, TL_LOCATOR, the default none."""

from __future__ import annotations

from collections.abc import Iterator
from importlib.metadata import entry_points
from typing import Any

import pytest
from tl_core.confidentiality import LOWEST
from tl_core.locators import (
    FakeLocator,
    LocatorConfigError,
    LocatorPage,
    LocatorQuery,
    build_locator,
    locator_offered,
    use_locators,
)
from tl_core.locators import registry as reg
from tl_core.locators.fake import build_fake_locator

QUERY = LocatorQuery("R1", frozenset({"model", "drawing"}))
CONN: Any = object()  # the registry only passes the connection on


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.delenv("TL_LOCATOR", raising=False)
    yield


def test_none_is_the_default_it_answers_no_hits_and_is_not_offered() -> None:
    assert not locator_offered()
    page = build_locator(CONN).locate(QUERY, LOWEST, limit=20, cursor=None)
    assert page == LocatorPage(hits=(), index_as_of=None, next_cursor=None)


@pytest.mark.parametrize("value", ["", "  ", "none"])
def test_an_empty_or_none_setting_is_none(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv("TL_LOCATOR", value)
    assert not locator_offered()
    assert isinstance(build_locator(CONN), reg.NoLocator)


def test_fake_is_found_by_entry_point(monkeypatch: pytest.MonkeyPatch) -> None:
    points = {e.name: e for e in entry_points(group="throughline.locators")}
    assert points["fake"].value == "tl_core.locators.fake:build_fake_locator"
    monkeypatch.setenv("TL_LOCATOR", "fake")
    assert locator_offered()
    assert reg._table()["fake"] is build_fake_locator
    assert isinstance(build_locator(CONN), FakeLocator)


def test_an_unknown_name_raises_when_first_asked_and_says_nothing_of_the_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TL_LOCATOR", "nosuch")
    assert locator_offered()  # how the server is set up; asking is what fails
    with pytest.raises(LocatorConfigError) as caught:
        build_locator(CONN)
    assert "nosuch" not in str(caught.value)


def test_use_locators_swaps_the_table_and_restores_it(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TL_LOCATOR", "mine")
    empty = FakeLocator.from_hits({})
    with use_locators({"mine": lambda conn: empty}):
        assert build_locator(CONN) is empty
        monkeypatch.setenv("TL_LOCATOR", "fake")
        with pytest.raises(LocatorConfigError):  # the table is swapped, not extended
            build_locator(CONN)
    monkeypatch.setenv("TL_LOCATOR", "mine")
    with pytest.raises(LocatorConfigError):
        build_locator(CONN)
    monkeypatch.setenv("TL_LOCATOR", "fake")
    assert isinstance(build_locator(CONN), FakeLocator)


def test_a_factory_that_fails_or_returns_no_locator_fails_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def boom(conn: Any) -> Any:
        raise RuntimeError("secret detail")

    monkeypatch.setenv("TL_LOCATOR", "bad")
    factories: list[Any] = [boom, lambda conn: object()]
    for factory in factories:
        with use_locators({"bad": factory}), pytest.raises(LocatorConfigError) as caught:
            build_locator(CONN)
        assert "secret" not in str(caught.value)


def test_the_entry_points_are_read_once_per_process() -> None:
    first = reg._table()
    assert reg._table() is first
