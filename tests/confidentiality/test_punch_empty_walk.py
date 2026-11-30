"""P2-UX1-U6 walk: the punch log of the terminal app, all records hidden or none existing.

Two worlds, built the same except for the data: A holds two punch items raised from a restricted
record (hidden from the plain readers), B holds nothing. For a plain user and a viewer the WHOLE
rendered screen is equal in the two worlds: the empty text, the summary count, with a filter typed
and with a server-side chip set. A reader who may read the record (``dora``) does see the
items in A, so the equality is not a world with nothing in it.
"""

from __future__ import annotations

import asyncio
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from harness import Harness
from textual.pilot import Pilot
from tl_tui.app import TlApp
from tl_tui.embedded import EmbeddedClient
from tl_tui.widgets.punch_log import PunchLogScreen

_ROOT = Path(__file__).resolve().parents[2] / "packages"
for _tests in (_ROOT / "tl-modules/quality/tests", _ROOT / "tl-tui/tests"):
    if str(_tests) not in sys.path:
        sys.path.insert(0, str(_tests))

from helpers import screen_text, settle  # noqa: E402
from punch_world import SCOPE, World  # noqa: E402

SIZE = (100, 40)
PLAIN = ("uma", "vera")


@pytest.fixture(scope="module")
def worlds(tmp_path_factory: pytest.TempPathFactory) -> Iterator[dict[str, tuple[Harness, World]]]:
    made: dict[str, tuple[Harness, World]] = {}
    for name in ("hidden", "missing"):
        h = Harness.build(tmp_path_factory.mktemp(f"punch-empty-{name}"))
        world = World(h.target or h.db)
        world.people()
        if name == "hidden":
            secret = world.hidden_record()
            for subject in ("From secret one", "From secret two"):
                world.call("dora", "RaisePunchItem", subject=subject, from_record_id=secret)
        made[name] = (h, world)
    yield made
    for h, _ in made.values():
        h.close()


def observe(h: Harness, who: str) -> dict[str, str]:
    """The whole screen of the punch log as ``who``: plain, with a filter typed, with a chip."""
    out: dict[str, str] = {}
    app = TlApp(EmbeddedClient(h.backend, actor=f"user:{who}"), scope=SCOPE, actor=f"user:{who}")

    async def go() -> None:
        async with app.run_test(size=SIZE) as pilot:
            await settle(pilot)
            await _walk(pilot, app, out)

    asyncio.run(go())
    return out


async def _walk(pilot: Pilot[Any], app: TlApp, out: dict[str, str]) -> None:
    app.action_punch()
    await settle(pilot)
    assert isinstance(app.screen, PunchLogScreen)
    out["plain"] = screen_text(app)
    await pilot.press("slash", *"secret")
    await settle(pilot)
    out["filter"] = screen_text(app)
    await pilot.press("escape")  # clears the text
    await settle(pilot)
    await pilot.press("s")  # the first state chip: Open
    await settle(pilot)
    out["chip"] = screen_text(app)
    await pilot.press("slash", *"secret")
    await settle(pilot)
    out["chip_and_filter"] = screen_text(app)


@pytest.mark.parametrize("who", PLAIN)
def test_the_whole_screen_is_equal_for_hidden_and_missing_records(
    worlds: dict[str, tuple[Harness, World]], who: str
) -> None:
    hidden = observe(worlds["hidden"][0], who)
    missing = observe(worlds["missing"][0], who)
    assert hidden == missing
    assert "No punch items yet." in hidden["plain"]
    assert "0 punch items" in hidden["plain"]  # the summary count is the same one
    assert 'Nothing matches "secret". Esc clears the filter.' in hidden["filter"]
    assert "Nothing matches state Open. s changes it." in hidden["chip"]
    assert "secret" not in hidden["plain"].lower().replace('"secret"', "")


def test_a_reader_who_may_read_the_record_sees_the_items(
    worlds: dict[str, tuple[Harness, World]],
) -> None:
    seen = observe(worlds["hidden"][0], "dora")
    assert "From secret one" in seen["plain"] and "No punch items yet." not in seen["plain"]
