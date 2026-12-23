"""``default_registry``: a fresh registry over projector instances built once per module set."""

from __future__ import annotations

import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from tl_core.modules import ModuleSpec, load_modules, use_modules
from tl_core.projection import defaults
from tl_core.projection.defaults import default_registry
from tl_core.projection.registry import InMemoryRegistry
from tl_core.projection.testing import CounterProjector
from tl_core.projection.types import Projector


class Named(CounterProjector):
    def __init__(self, name: str) -> None:
        super().__init__()
        self.name = name


def spec(name: str, projectors: Callable[[], list[Projector]]) -> ModuleSpec:
    return ModuleSpec(name=name, record_types=frozenset(), projectors=projectors)


def shape(registry: InMemoryRegistry) -> list[tuple[type, str, frozenset[str]]]:
    return [(type(p), p.name, p.handles) for p in registry.all()]


def same(one: list[Any], other: list[Any]) -> bool:
    return len(one) == len(other) and all(a is b for a, b in zip(one, other, strict=True))


def fresh() -> InMemoryRegistry:
    return InMemoryRegistry(defaults._build(load_modules()))  # pyright: ignore[reportPrivateUsage]


def test_the_shared_registry_has_the_projectors_and_order_of_a_fresh_build() -> None:
    assert shape(default_registry()) == shape(fresh())


def test_the_instances_are_shared_and_the_registry_is_not() -> None:
    one, two = default_registry(), default_registry()
    assert one is not two
    assert same(one.all(), two.all())
    assert not any(a is b for a, b in zip(one.all(), fresh().all(), strict=True))


def test_registering_in_one_registry_does_not_show_in_the_next() -> None:
    before = shape(default_registry())
    one = default_registry()
    one.register(Named("only_here"))
    assert [p.name for p in one.all()][-1] == "only_here"
    assert shape(default_registry()) == before


def test_use_modules_has_its_own_set_inside_the_block_and_the_old_one_after() -> None:
    before = default_registry().all()
    built: list[str] = []

    def one() -> list[Projector]:
        built.append("one")
        return [Named("only_in_the_block")]

    only = spec("block", one)
    with use_modules([only]):
        inside = default_registry().all()
        assert same(inside, default_registry().all())
    with use_modules([only]):
        assert same(inside, default_registry().all())
    assert built == ["one"]
    names = [p.name for p in inside]
    assert "only_in_the_block" in names and names[-1] == "outbox"
    assert not {p.name for p in inside} & {"techreg_item", "awp_wbs"}
    assert not any(p in before for p in inside)
    assert same(default_registry().all(), before)


def test_two_equal_specs_that_are_two_objects_do_not_share_a_set() -> None:
    def factory() -> list[Projector]:
        return [Named("twin")]

    first, second = spec("twin", factory), spec("twin", factory)
    assert first == second and first is not second
    with use_modules([first]):
        one = default_registry().named(["twin"])[0]
    with use_modules([second]):
        assert default_registry().named(["twin"])[0] is not one


def test_only_a_few_sets_are_kept() -> None:
    built: list[int] = []

    def numbered(n: int) -> ModuleSpec:
        def factory() -> list[Projector]:
            built.append(n)
            return [Named("few")]

        return spec("few", factory)

    most = defaults._MAX_SETS  # pyright: ignore[reportPrivateUsage]
    specs = [numbered(n) for n in range(most + 1)]
    for one in [*specs, specs[1], specs[0], specs[1]]:
        with use_modules([one]):
            default_registry()
    # the first was dropped for the last; the one just used outlived that rebuild
    assert built == [*range(most + 1), 0]


def test_threads_that_meet_a_new_set_get_one_build() -> None:
    built: list[int] = []

    def slow() -> list[Projector]:
        built.append(1)
        time.sleep(0.05)
        return [Named("slow")]

    with use_modules([spec("slow", slow)]), ThreadPoolExecutor(8) as pool:
        got = list(pool.map(lambda _: default_registry().named(["slow"])[0], range(8)))
    assert built == [1]
    assert all(p is got[0] for p in got)
