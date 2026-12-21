"""Async test helpers for Textual apps without an async pytest plugin."""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Awaitable, Callable
from typing import Any

from textual.app import App
from textual.pilot import Pilot


def run_pilot(
    app: App[Any],
    scenario: Callable[[Pilot[Any]], Awaitable[None]],
    *,
    size: tuple[int, int] = (120, 40),
) -> None:
    """Run ``app`` headless at ``size`` and await ``scenario(pilot)``."""

    async def main() -> None:
        async with app.run_test(size=size) as pilot:
            await scenario(pilot)

    asyncio.run(main())


def screen_text(app: App[Any]) -> str:
    """The rendered screen as plain text, one line per terminal row (for assertions)."""
    strips = app.screen._compositor.render_strips()  # pyright: ignore[reportPrivateUsage]
    return "\n".join(strip.text.rstrip() for strip in strips)


WORKER_WAIT = 5.0  # seconds a settle waits for the workers before it goes on
POLL_DEADLINE = 5.0  # seconds a ``wait_until`` waits for its condition
POLL_STEP = 0.05


async def settle(pilot: Pilot[Any]) -> None:
    """Let a pending key press finish, including the workers a ``LogScreen`` starts to read its
    rows and the actions of the highlighted row (P1-UX2-S3).

    The wait for the workers is bounded: a worker that never ends (a follow or feed thread)
    must not hang a test, so a timeout is ignored and the caller's own check decides.
    """
    await pilot.pause()
    with contextlib.suppress(asyncio.TimeoutError):
        await asyncio.wait_for(pilot.app.workers.wait_for_complete(), WORKER_WAIT)
    await pilot.pause()
    await pilot.pause()


async def wait_until(
    pilot: Pilot[Any],
    ready: Callable[[], bool],
    *,
    deadline: float = POLL_DEADLINE,
    step: float = POLL_STEP,
) -> bool:
    """Poll ``ready()`` (settling between tries) until it is true or ``deadline`` seconds pass.

    Returns the last value of ``ready()``, so the caller still asserts it: a slow runner passes
    without a fixed sleep, and the fast path costs one settle.
    """
    loop = asyncio.get_running_loop()
    end = loop.time() + deadline
    await settle(pilot)
    while not ready():
        if loop.time() >= end:
            return False
        await pilot.pause(step)
        await settle(pilot)
    return True


def panel_of(screen: Any) -> str:
    """The text of a log's panel (``#log-panel-text``) in full, not only the part in view."""
    from textual.widgets import Static  # noqa: PLC0415

    return str(screen.query_one("#log-panel-text", Static).content)


def static_of(screen: Any, selector: str) -> str:
    """The text of one ``Static`` (a part of a panel) in full, not only the part in view."""
    from textual.widgets import Static  # noqa: PLC0415

    return str(screen.query_one(selector, Static).content)
