"""The reference filter in the terminal (P2-KIT-K1, G1): its key asks for a record's key, again
clears it, and the summary shows what was typed.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from typing import Any

import pytest
from textual.pilot import Pilot
from textual.widgets import Input
from tl_core.kit import reads
from tl_core.modules import load_modules, use_modules
from tl_schema.kit.ir import FilterIR, Term
from tl_testkit.tui.fakes import SCOPE, FakeClient
from tl_testkit.tui.fakes_scaffold import seed_scaffolds
from tl_testkit.tui.helpers import run_pilot, screen_text, settle
from tl_tui.app import TlApp
from tl_tui.widgets.register_log import RegisterLogScreen


@contextmanager
def by_reference() -> Iterator[None]:
    specs = []
    for spec in load_modules():
        if spec.name == "scaffold":
            assert spec.kit is not None
            first, *rest = spec.kit.records
            more = (FilterIR("for_key", "For", "ref", (Term("typed", "for_record_id", "eq"),)),)
            first = replace(first, filters=(*first.filters, *more))
            spec = replace(spec, kit=replace(spec.kit, records=(first, *rest)))
        specs.append(spec)
    with use_modules(specs):
        yield


def test_the_key_asks_narrows_and_clears() -> None:
    client = FakeClient()
    seed_scaffolds(client)
    held = client._scaffold["P123"]  # pyright: ignore[reportPrivateUsage]
    held[0] = replace(held[0], for_key="IWP-1")
    seen: dict[str, Any] = {}

    async def go(pilot: Pilot[Any]) -> None:
        await settle(pilot)
        screen = RegisterLogScreen(client, "P123", "scaffolds")
        pilot.app.push_screen(screen)
        await settle(pilot)
        seen["help"] = dict(screen.help_keys())
        await pilot.press("f")
        await settle(pilot)
        seen["form"] = type(pilot.app.screen).__name__
        await pilot.press(*"IWP-1", "enter")
        await settle(pilot)
        seen["narrowed"] = (screen.total, screen.summary, screen.chips(), dict(screen.filters))
        await pilot.press("f")
        await settle(pilot)
        seen["cleared"] = (screen.total, dict(screen.filters), pilot.app.screen is screen)
        await pilot.press("f", "escape")
        await settle(pilot)
        seen["cancelled"] = (screen.total, dict(screen.filters), pilot.app.screen is screen)

    with by_reference():
        run_pilot(TlApp(client, scope=SCOPE, actor="user:kim"), go, size=(160, 44))
    assert seen["help"]["f"] == "Type a for key to show its scaffolds (again: all)"
    assert seen["form"] == "RegisterFormScreen"
    total, summary, chips, filters = seen["narrowed"]
    assert total == 1 and summary.endswith(", for IWP-1")
    assert ("f", "for IWP-1") in chips and filters == {"for_key": "IWP-1"}
    assert seen["cleared"] == (5, {}, True) == seen["cancelled"]


@pytest.mark.parametrize("pasted", ["IWP\x001", "IWP\ud8001"], ids=["nul", "surrogate"])
def test_a_key_the_read_cannot_store_is_refused_on_the_status_line(pasted: str) -> None:
    client = FakeClient()
    seed_scaffolds(client)
    seen: dict[str, Any] = {}

    async def go(pilot: Pilot[Any]) -> None:
        await settle(pilot)
        screen = RegisterLogScreen(client, "P123", "scaffolds")
        pilot.app.push_screen(screen)
        await settle(pilot)
        await pilot.press("f")
        await settle(pilot)
        pilot.app.screen.query_one(Input).value = pasted  # as a paste puts it there
        await pilot.press("enter")
        await settle(pilot)
        seen["after"] = (dict(screen.filters), screen.total, pilot.app.screen is screen)
        seen["text"] = screen_text(pilot.app)

    with by_reference():
        run_pilot(TlApp(client, scope=SCOPE, actor="user:kim"), go, size=(160, 44))
    assert seen["after"] == ({}, 5, True)
    assert reads.MSG_CHOICE in seen["text"]
