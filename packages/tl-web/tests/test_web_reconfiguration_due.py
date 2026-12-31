"""The travelers whose route or values moved, on the web (P2-RT2A W6c): the page
``pages/step_confirm`` serves at ``/web/p/{project}/reconfiguration-due``.

Each row links to the reconfigure preview of W6a. The world and the sign-ins are those of the
reconfigure tests (``test_web_reconfigure.py``, loaded by path). ``dora`` is the superuser who reads
every traveler, including the restricted one; ``rob`` does not see that one; ``bot`` is the agent.
"""

from __future__ import annotations

import html
import importlib.util
import re
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from tl_adapters.db import DbTarget, create_schema
from tl_mod_assign.testing import PACKAGE, provider
from tl_mod_assign.walk_world import WalkWorld
from tl_mod_route.reconfigure_reads import DuePage
from tl_web.pages import step_confirm
from tl_web.reads import WebReadClient


def _reconfigure() -> Any:
    """The W6a reconfigure tests, loaded by path (test modules are not importable by name)."""
    name = "w6c_web_reconfigure"
    if name not in sys.modules:
        path = Path(__file__).with_name("test_web_reconfigure.py")
        spec = importlib.util.spec_from_file_location(name, path)
        assert spec is not None and spec.loader is not None
        sys.modules[name] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules[name])
    return sys.modules[name]


R = _reconfigure()
P = R.P
PROJECT = R.PROJECT
Site = R.Site
publish = R.publish
DUE = f"{P}/reconfiguration-due"
PACKAGE_V2 = "co.acme.routes@1.1.0"
LINK = re.compile(rf'href="{P}/travelers/[^"]+/reconfiguration">([^<]+)</a>')
MORE = re.compile(r'<a href="([^"]+)">More</a>')
EMPTY = "No traveler is due."
NEWER = "a newer route version"
CHANGED = "the item changed"
UNREADABLE = "cannot be read now"


# --- fixtures (the reconfigure tests' world) ------------------------------------------------------


@pytest.fixture
def schema_dir(tmp_path: Path) -> Iterator[Path]:
    with provider(tmp_path) as directory:
        yield directory


@pytest.fixture
def world(
    new_db: Callable[[], DbTarget], schema_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> WalkWorld:
    db = new_db()
    create_schema(db)
    built = WalkWorld(db)
    built.people()
    built.editions()
    built.build()
    built.classify(monkeypatch)
    return built


@pytest.fixture
def site(world: WalkWorld, tmp_path: Path) -> Any:
    return Site(world, tmp_path)


# --- helpers --------------------------------------------------------------------------------------


def keys_on(text: str) -> list[str]:
    return LINK.findall(text)


def walk(person: Any) -> tuple[list[str], list[str]]:
    """The keys of every page in order, and the ``after`` of each More link followed."""
    keys: list[str] = []
    afters: list[str] = []
    url = DUE
    for _ in range(100):  # a bound: the walk ends long before
        text = person.get(url).text
        keys += keys_on(text)
        more = MORE.search(text)
        if more is None:
            return keys, afters
        url = html.unescape(more.group(1))
        afters.append(parse_qs(urlsplit(url).query)["after"][0])
    raise AssertionError("the walk did not end")


# --- the rows -------------------------------------------------------------------------------------


def test_each_due_traveler_has_its_preview_link_item_version_and_why(
    site: Any, world: WalkWorld, schema_dir: Path
) -> None:
    last = world.open_traveler_on_new_item()
    publish(schema_dir, 2)
    text = site.who("dora").get(DUE).text
    for traveler in (world.open_traveler, world.secret_traveler, last):
        key = world.key(traveler)
        assert f'href="{P}/travelers/{key}/reconfiguration">{key}</a>' in text
    assert world.key(world.open_item) in text  # the item key, from the subject
    assert NEWER in text and "<td>1</td>" in text


def test_a_hidden_traveler_is_absent_for_a_lower_reader(
    site: Any, world: WalkWorld, schema_dir: Path
) -> None:
    last = world.open_traveler_on_new_item()
    publish(schema_dir, 2)
    secret = world.key(world.secret_traveler)
    readable = [world.key(world.open_traveler), world.key(last)]
    seen = site.who("rob").get(DUE).text
    assert keys_on(seen) == readable
    assert secret not in seen  # no row, no text
    everyone = keys_on(site.who("dora").get(DUE).text)
    assert secret in everyone and everyone == sorted(everyone)


def test_more_walks_every_due_traveler_once_at_one_a_page(
    site: Any, world: WalkWorld, schema_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    last = world.open_traveler_on_new_item()
    publish(schema_dir, 2)
    monkeypatch.setattr(step_confirm, "DUE_LIMIT", 1)
    keys, afters = walk(site.who("dora"))
    assert keys == [world.key(t) for t in (world.open_traveler, world.secret_traveler, last)]
    assert len(afters) == len(keys) - 1 and keys[0] == afters[0]
    hidden_keys, hidden_afters = walk(site.who("rob"))
    secret = world.key(world.secret_traveler)
    assert hidden_keys == [world.key(world.open_traveler), world.key(last)]
    assert secret not in hidden_afters  # a lower reader never gets its key as next


def test_an_empty_page_with_a_next_still_offers_more(
    site: Any, world: WalkWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        WebReadClient, "list_reconfiguration_due", lambda *_a, **_k: DuePage([], "P123-TRV-0002")
    )
    text = site.who("dora").get(DUE).text
    assert EMPTY not in text
    assert MORE.search(text) is not None


# --- the three words ------------------------------------------------------------------------------


def test_a_newer_version_and_a_changed_value_are_said_in_words(
    site: Any, world: WalkWorld, schema_dir: Path
) -> None:
    publish(schema_dir, 2)
    item = world.scope_item()
    world.set_class(item, "internal")  # a new item is hidden from everyone until it has a class
    on_two = world.traveler("uma", item, route_package="co.acme.routes", route_version=2)
    world.set_psets(item, {"site": {"cold_weather": True}})  # the cold step is now part of it
    text = site.who("dora").get(DUE).text
    assert f">{world.key(on_two)}</a>" in text and CHANGED in text
    assert f">{world.key(world.open_traveler)}</a>" in text and NEWER in text


def test_a_route_that_cannot_be_read_is_said_in_words(
    site: Any, world: WalkWorld, schema_dir: Path
) -> None:
    publish(schema_dir, 2)
    (schema_dir / f"{PACKAGE}.yaml").unlink()  # the pinned version 1 is gone
    text = site.who("dora").get(DUE).text
    assert f">{world.key(world.open_traveler)}</a>" in text and UNREADABLE in text


# --- the closed doors and the fixed texts ---------------------------------------------


def test_an_after_over_200_characters_answers_the_fixed_text(site: Any, world: WalkWorld) -> None:
    con = site.who("dora")
    long = con.get(f"{DUE}?after={'x' * 201}")
    assert long.status_code == 422 and "longer than 200 characters" in long.text
    ok = con.get(f"{DUE}?after={'x' * 200}")
    assert ok.status_code == 200 and EMPTY in ok.text


def test_a_null_character_in_after_starts_no_page(site: Any, world: WalkWorld) -> None:
    answer = site.who("dora").get(f"{DUE}?after=%00")
    assert answer.status_code == 200 and EMPTY in answer.text


def test_no_due_traveler_says_so(site: Any, world: WalkWorld) -> None:
    text = site.who("dora").get(DUE).text
    assert EMPTY in text and MORE.search(text) is None


def test_the_agent_and_a_plain_user_get_no_row(
    site: Any, world: WalkWorld, schema_dir: Path
) -> None:
    publish(schema_dir, 2)
    bot = site.who("bot").get(DUE)
    uma = site.who("uma").get(DUE)  # a plain user reads the route, so the list opens
    assert bot.status_code == 401
    assert uma.status_code == 200 and world.key(world.secret_traveler) not in uma.text


def test_the_more_link_escapes_its_after_value(
    site: Any, world: WalkWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tl_mod_route.reconfigure_reads import DueRow

    odd = 'a"<b>&c'
    page = DuePage([DueRow("P123-TRV-0001", None, 1, "version")], odd)
    monkeypatch.setattr(WebReadClient, "list_reconfiguration_due", lambda *_a, **_k: page)
    text = site.who("dora").get(DUE).text
    assert "<b>" not in text and "&lt;b&gt;" not in text.split("More")[0]
    href = MORE.search(text)
    assert href is not None
    assert parse_qs(urlsplit(html.unescape(href.group(1))).query)["after"] == [odd]
    assert "total" not in text.lower()  # no count
