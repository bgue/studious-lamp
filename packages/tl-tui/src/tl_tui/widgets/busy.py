"""Run a command off the UI thread and say so on the status line (P2-UX1-U2).

``run_command(screen, label, call, on_done)`` works for any screen with ``say(text, error=)``
(no ``LogScreen`` import). Only ``call`` (the client call) runs in a thread, through
``asyncio.to_thread`` in a worker of the APP: the worker is not ``exclusive`` and is not tied to
the screen, so Esc leaves at once while the write still finishes and is reported on whichever
screen is then on top. One command at a time for the whole app (``BusyState``).
"""

from __future__ import annotations

import asyncio
import logging
import weakref
from collections.abc import Callable
from typing import Any, Protocol

from textual.app import App
from textual.screen import Screen

from tl_tui.busy_text import UNEXPECTED, BusyState, reason_of, still_working_text
from tl_tui.errors import CLIENT_ERRORS, describe_error

log = logging.getLogger(__name__)
HOLD_SECONDS = 4.0  # a Done or a failure stays on the line this long, or until the next key

_STATES: weakref.WeakKeyDictionary[App[Any], BusyState] = weakref.WeakKeyDictionary()


class StatusScreen(Protocol):
    def say(self, text: str, *, error: bool = False) -> None: ...


def busy_of(app: App[Any]) -> BusyState:
    """The one ``BusyState`` of ``app``."""
    state = _STATES.get(app)
    if state is None:
        state = _STATES[app] = BusyState()
    return state


def _alive(screen: Screen[Any]) -> bool:
    return screen.is_attached and screen in screen.app.screen_stack


def _announce(app: App[Any], text: str, *, error: bool) -> None:
    """Say ``text`` on the screen now on top, or as a notice when that screen has no status."""
    say = getattr(app.screen, "say", None)
    if callable(say):
        say(text, error=False)  # the text already carries its own ``! `` mark
    else:
        app.notify(text, severity="error" if error else "information")


def run_command(
    screen: Screen[Any],
    label: str,
    call: Callable[[], object],
    on_done: Callable[[], None] | None = None,
) -> bool:
    """Start ``call`` in a thread; ``False`` (it answers ``Still working: ...``) if one runs.

    Call it on the UI thread. ``on_done`` runs on the UI thread after a success, when ``screen``
    is still open (a reload, usually). The status line is not written by anything else while the
    command works; a Done or a failure is held until the next key or ``HOLD_SECONDS``.
    """
    app = screen.app
    state = busy_of(app)
    token = state.begin(label)
    if token is None:
        say = getattr(screen, "say", None)
        if callable(say):
            say(still_working_text(state.label))
        return False
    _show(screen, state)
    app.run_worker(_run(screen, state, token, call, on_done), group="busy-command")
    return True


def _show(screen: Screen[Any], state: BusyState) -> None:
    say = getattr(screen, "say", None)
    if callable(say):
        say(state.line)


async def _run(
    screen: Screen[Any],
    state: BusyState,
    token: int,
    call: Callable[[], object],
    on_done: Callable[[], None] | None,
) -> None:
    app = screen.app
    error: str | None = None
    try:
        await asyncio.to_thread(call)
    except CLIENT_ERRORS as exc:
        error = reason_of(exc, describe_error(exc))
    except Exception:  # noqa: BLE001 - the single flight must be freed whatever happened
        log.exception("command %s failed", state.label)  # the detail goes to the log, not the line
        error = UNEXPECTED
    if error is None:
        settled = state.done(token)
    else:
        settled = state.failed(token, error)
    if not settled:
        return
    if _alive(screen):
        try:
            _show(screen, state)
            if error is None and on_done is not None:
                on_done()
        finally:
            app.set_timer(HOLD_SECONDS, lambda: _expire(screen, state, token))
    else:  # Esc left while it worked: the parent says how it went
        _announce(app, state.line, error=error is not None)
        state.release()


def _expire(screen: Screen[Any], state: BusyState, token: int) -> None:
    if token == state.token and state.release() and _alive(screen):
        refresh = getattr(screen, "status_released", None)
        if callable(refresh):
            refresh()
