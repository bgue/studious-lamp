"""The export keys of the terminal's register log (P2-KIT-K1): gone, with their hints and help
lines, where the register offers no export here or the person lacks its export word.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from textual.pilot import Pilot
from tl_core.modules import load_modules, use_modules
from tl_testkit.tui.fakes import SCOPE, FakeClient
from tl_testkit.tui.fakes_scaffold import seed_scaffolds
from tl_testkit.tui.helpers import run_pilot, screen_text, settle
from tl_tui.app import TlApp
from tl_tui.widgets.register_log import RegisterLogScreen

WORD = "scaffold.tag.green"


@contextmanager
def scaffold_register(**changes: Any) -> Iterator[None]:
    specs = []
    for spec in load_modules():
        if spec.name == "scaffold":
            assert spec.kit is not None
            first, *rest = spec.kit.records
            spec = replace(spec, kit=replace(spec.kit, records=(replace(first, **changes), *rest)))
        specs.append(spec)
    with use_modules(specs):
        yield


class Holder(FakeClient):
    """The fake whose person holds the roles given in every module."""

    roles: tuple[str, ...] = ()

    def my_roles(self, project: str) -> Any:
        return [
            v.model_copy(update={"roles": list(self.roles), "source": "grant"})
            for v in super().my_roles(project)
        ]


def seen_by(client: FakeClient, tmp_path: Path) -> tuple[str, list[str], list[str], list[str]]:
    """The screen, its key cells, its help keys and the files ``x`` and ``X`` wrote."""
    seed_scaffolds(client)
    found: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any], app: TlApp) -> None:
        screen = RegisterLogScreen(client, "P123", "scaffolds")
        app.push_screen(screen)
        await settle(pilot)
        found["text"] = screen_text(app) + screen.KEY_HINTS
        found["cells"] = list(screen.KEY_CELLS)
        found["help"] = [key for key, _ in screen.help_keys()]
        await pilot.press("x", "X")
        await settle(pilot)

    async def go(pilot: Pilot[Any]) -> None:
        await settle(pilot)
        await steps(pilot, app)

    app = TlApp(client, scope=SCOPE, actor="user:kim")
    run_pilot(app, go, size=(160, 44))
    written = sorted(p.name for p in tmp_path.iterdir())
    return found["text"], found["cells"], found["help"], written


@pytest.fixture(autouse=True)
def here(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)


def assert_offered(seen: tuple[str, list[str], list[str], list[str]]) -> None:
    text, cells, helps, written = seen
    assert "x export" in cells and "X export JSONL" in text
    assert {"x", "X"} <= set(helps)
    assert written == ["scaffolds-P123.csv", "scaffolds-P123.jsonl"]


def assert_absent(seen: tuple[str, list[str], list[str], list[str]]) -> None:
    text, cells, helps, written = seen
    assert "export" not in " ".join(cells) and "export" not in text.lower()
    assert not {"x", "X"} & set(helps)
    assert written == []


def test_a_register_that_says_nothing_keeps_its_export_keys(tmp_path: Path) -> None:
    assert_offered(seen_by(FakeClient(), tmp_path))


@pytest.mark.parametrize("mode", ["cli", "none"])
def test_an_export_that_is_off_has_no_key_for_anyone(tmp_path: Path, mode: str) -> None:
    client = Holder()
    client.roles = ("superuser",)
    with scaffold_register(export=mode):
        assert_absent(seen_by(client, tmp_path))


def test_a_holder_of_the_export_word_has_the_keys(tmp_path: Path) -> None:
    client = Holder()
    client.roles = ("superuser",)
    with scaffold_register(export_word=WORD):
        assert_offered(seen_by(client, tmp_path))


def test_a_person_without_the_export_word_has_no_key(tmp_path: Path) -> None:
    client = Holder()
    client.roles = ("viewer",)
    with scaffold_register(export_word=WORD):
        assert_absent(seen_by(client, tmp_path))
