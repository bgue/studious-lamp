"""Checks of the P2-UX1 demo (``dev/demos/P2-UX1.sh``): headless Textual pilots over the ledger in TL_DB.

``clause1``: the punch log and a permit record show people by name. As the admin (who may list the
accounts) the log names Maria Reyes; as Maria herself it names her; as Rob, who cannot list accounts,
Maria reads ``someone``. Plain mode never shows ``user:mreyes`` or ``mreyes``; the admin's technical
mode (Ctrl+D) shows the id.
"""

from __future__ import annotations

import asyncio
import os
import sys
from typing import Any

from textual.widgets import Input
from tl_adapters.backend import open_backend
from tl_adapters.db import as_target
from tl_tui.app import TlApp
from tl_tui.commands import APP_COMMANDS
from tl_tui.embedded import EmbeddedClient
from tl_tui.labels_load import set_signed_in
from tl_tui.widgets.permit_log import PermitLogScreen, PermitScreen
from tl_tui.widgets.punch_log import PunchLogScreen

SCOPE = "project:P123"
SIZE = (170, 44)
NAMES = {"user:ada": "Ada Admin", "user:mreyes": "Maria Reyes", "user:rob": "Rob Lee"}


def check(condition: bool, what: str) -> None:
    if not condition:
        print(f"FAIL {what}", flush=True)
        raise SystemExit(1)
    print(f"ok {what}", flush=True)


async def _settle(pilot: Any) -> None:
    await pilot.pause()
    await pilot.app.workers.wait_for_complete()
    await pilot.pause()
    await pilot.pause()


def _text(app: Any) -> str:
    strips = app.screen._compositor.render_strips()  # pyright: ignore[reportPrivateUsage]
    return "\n".join(strip.text.rstrip() for strip in strips)


async def _open_log(app: Any, pilot: Any, command: str, kind: type, needle: str) -> None:
    label = next(c.label for c in APP_COMMANDS if c.id == command)
    await _settle(pilot)
    await pilot.press("ctrl+p")
    await _settle(pilot)
    app.screen.query_one("#palette-input", Input).value = label
    await _settle(pilot)
    await pilot.press("enter")
    for _ in range(150):
        await _settle(pilot)
        if isinstance(app.screen, kind) and needle in _text(app):
            return
        await pilot.pause(0.1)


def screens_as(actor: str, *, technical: bool = False) -> tuple[str, str]:
    """The punch log text and the permit record text as ``actor`` sees them."""
    backend = open_backend(as_target(os.environ["TL_DB"]))
    client = EmbeddedClient(backend, actor=actor)
    set_signed_in(client, actor, NAMES[actor])  # what a sign-in does
    app = TlApp(client, scope=SCOPE, actor=actor, is_admin=actor == "user:ada")
    seen: dict[str, str] = {}

    async def scenario() -> None:
        async with app.run_test(size=SIZE) as pilot:
            if technical:
                await pilot.press("ctrl+d")
                await _settle(pilot)
            await _open_log(app, pilot, "punch", PunchLogScreen, "Gasket missing")
            seen["punch"] = _text(app)
            await pilot.press("escape")
            await _settle(pilot)
            await _open_log(app, pilot, "permits", PermitLogScreen, "Pump room")
            key = next(r.key for r in app.screen.rows)  # pyright: ignore[reportAttributeAccessIssue]
            app.push_screen(PermitScreen(client, "P123", key))
            for _ in range(60):
                await _settle(pilot)
                if isinstance(app.screen, PermitScreen) and "Pump room" in _text(app):
                    break
                await pilot.pause(0.1)
            seen["permit"] = _text(app)

    asyncio.run(scenario())
    backend.close()
    return seen["punch"], seen["permit"]


def clause1() -> None:
    for actor in ("user:ada", "user:mreyes"):
        punch, permit = screens_as(actor)
        for text in (punch, permit):
            check("user:mreyes" not in text, f"{actor}: plain mode shows no user:mreyes")
        check("Maria Reyes" in punch, f"{actor}: the punch log names Maria Reyes")
    punch, permit = screens_as("user:rob")
    check("someone" in punch, "rob: a person he cannot name reads someone")
    for text in (punch, permit):
        check("mreyes" not in text and "Maria" not in text, "rob: no username, no name")
    punch, _ = screens_as("user:ada", technical=True)
    check("user:mreyes" in punch, "ada: technical mode shows user:mreyes")


def main(argv: list[str]) -> None:
    if argv != ["clause1"]:
        raise SystemExit("usage: p2_ux1_demo.py clause1")
    clause1()


if __name__ == "__main__":
    main(sys.argv[1:])
