"""Commands off the UI thread: one status line, one flight per app (P2-UX1-U2).

Order, never timing: a blocking fake holds the command until the test releases it, and releases it
in ``finally`` so a failing test never hangs the run.
"""

from __future__ import annotations

import threading
from collections.abc import Awaitable, Callable, Sequence
from typing import Any

import pytest
from test_log_screen import Host, HostApp, Probe, settle, status, until
from textual.pilot import Pilot
from textual.widgets import DataTable
from tl_core.services.errors import LockTimeoutError, ServiceError
from tl_testkit.tui.helpers import run_pilot
from tl_tui.busy_text import BUSY_RETRY, BusyState, Phase, failed_text
from tl_tui.widgets import busy
from tl_tui.widgets.busy import busy_of
from tl_tui.widgets.log_screen import LogAction


class Gate:
    def __init__(self) -> None:
        self.event = threading.Event()
        self.started = threading.Event()
        self.sent: list[str] = []
        self.fail: Exception | None = None

    def call(self, name: str) -> Callable[[], None]:
        def run() -> None:
            self.started.set()
            assert self.event.wait(5), "the test never released the command"
            if self.fail is not None:
                raise self.fail
            self.sent.append(name)

        return run


class BusyHost(Host):
    gate: Gate
    reads: list[str]

    def actions_for(self, row: Any) -> Sequence[LogAction]:
        def send(label: str) -> Callable[[], None]:
            def run() -> None:
                self.command(label, self.gate.call(label.lower()))

            return run

        return [LogAction("v", "Verify", send("Verify")), LogAction("w", "Wash", send("Wash"))]

    def load_rows(self) -> Sequence[Any]:
        self.reads.append("load")
        return super().load_rows()


def drive(
    steps: Callable[[Pilot[Any], BusyHost, Gate], Awaitable[None]],
) -> Gate:
    gate = Gate()
    host = BusyHost(Probe())
    host.gate, host.reads = gate, []
    app = HostApp(host)

    async def go(pilot: Pilot[Any]) -> None:
        try:
            await settle(pilot)
            await steps(pilot, host, gate)
        finally:
            gate.event.set()  # a failing test never leaves the thread waiting

    run_pilot(app, go)
    return gate


async def started(pilot: Pilot[Any], gate: Gate) -> None:
    await until(pilot, gate.started.is_set)


def test_state_is_pure_and_single_flight() -> None:
    state = BusyState()
    first = state.begin("Verify PL-0042")
    assert first is not None and state.line == "Working: Verify PL-0042..."
    assert state.begin("Wash") is None and state.label == "Verify PL-0042"
    assert not state.release()  # Working is never dropped by a key
    assert state.done(first) and state.line == "Done: Verify PL-0042"
    assert not state.done(first)  # answered once
    assert state.release() and state.phase is Phase.IDLE and state.line == ""
    second = state.begin("Wash")
    assert second is not None and second != first
    assert not state.failed(first, "late")  # a superseded answer is dropped
    assert not state.done(first) and state.working  # from the earlier command: dropped too
    assert state.failed(second, "no") and state.line == "! Could not wash: no"
    assert failed_text("Verify PL-0042", "x") == "! Could not verify PL-0042: x"


def test_event_order_working_key_scrolls_done_refresh() -> None:
    async def steps(pilot: Pilot[Any], screen: BusyHost, gate: Gate) -> None:
        loads = len(screen.reads)
        await pilot.press("v")
        await started(pilot, gate)
        assert status(screen) == "Working: Verify P123-RFI-0001..."
        table = screen.query_one("#log-table", DataTable)
        await pilot.press("down")  # the list keeps focus and answers keys
        assert table.cursor_row == 1 and screen.focused is table
        assert status(screen).startswith("Working: ")
        assert len(screen.reads) == loads  # nothing read again yet
        gate.event.set()
        await settle(pilot)
        assert gate.sent == ["verify"]
        assert len(screen.reads) == loads + 1  # refresh after Done
        assert status(screen) == "Done: Verify P123-RFI-0001"  # survives the reload
        await pilot.press("down")  # the next key lets go of Done
        await settle(pilot)
        assert status(screen) == "3 of 3 RFIs"

    drive(steps)


def test_a_second_action_answers_still_working_and_does_nothing() -> None:
    async def steps(pilot: Pilot[Any], screen: BusyHost, gate: Gate) -> None:
        await pilot.press("v")
        await started(pilot, gate)
        await pilot.press("w")
        assert status(screen) == "Still working: Verify P123-RFI-0001..."
        gate.event.set()
        await settle(pilot)
        assert gate.sent == ["verify"]  # the second never ran

    drive(steps)


def test_a_failing_command_says_why_and_the_action_works_again() -> None:
    async def steps(pilot: Pilot[Any], screen: BusyHost, gate: Gate) -> None:
        gate.fail = ServiceError("Only the author may verify this.")
        gate.event.set()
        await pilot.press("v")
        await settle(pilot)
        reason = "Only the author may verify this."
        assert status(screen) == f"! Could not verify P123-RFI-0001: {reason}"
        assert not busy_of(pilot.app).working
        gate.fail = None
        await pilot.press("w")
        await settle(pilot)
        assert gate.sent == ["wash"] and status(screen) == "Done: Wash P123-RFI-0001"

    drive(steps)


def test_a_lock_that_stays_busy_reads_busy_try_again() -> None:
    async def steps(pilot: Pilot[Any], screen: BusyHost, gate: Gate) -> None:
        gate.fail = LockTimeoutError("the ledger write lock was busy; retry")
        gate.event.set()
        await pilot.press("v")
        await settle(pilot)
        assert status(screen) == failed_text("Verify P123-RFI-0001", BUSY_RETRY)

    drive(steps)


def test_the_command_commits_after_the_screen_closed_and_the_parent_hears() -> None:
    async def steps(pilot: Pilot[Any], screen: BusyHost, gate: Gate) -> None:
        from textual.screen import Screen  # noqa: PLC0415
        from textual.widgets import Static  # noqa: PLC0415

        class Parent(Screen[None]):
            said: list[str]

            def compose(self) -> Any:
                yield Static("parent")

            def say(self, text: str, *, error: bool = False) -> None:
                self.said.append(text)

        parent = Parent()
        parent.said = []
        await pilot.app.push_screen(parent)
        child = BusyHost(Probe())  # a log opened over a parent that has a status
        child.gate, child.reads = gate, []
        await pilot.app.push_screen(child)
        await settle(pilot)
        await pilot.press("v")
        await started(pilot, gate)
        await pilot.press("escape")  # Esc while busy leaves
        await pilot.pause()
        assert pilot.app.screen is parent
        gate.event.set()
        await settle(pilot)
        assert gate.sent == ["verify"]  # committed although the screen was gone
        assert parent.said == ["Done: Verify P123-RFI-0001"]
        assert not busy_of(pilot.app).working

    drive(steps)


def test_the_flight_is_per_app_not_per_screen() -> None:
    async def steps(pilot: Pilot[Any], screen: BusyHost, gate: Gate) -> None:
        await pilot.press("v")
        await started(pilot, gate)
        other = BusyHost(Probe())
        other.gate, other.reads = Gate(), []
        await pilot.app.push_screen(other)
        await pilot.pause()
        await pilot.press("w")  # a second screen's action meets the same flight
        assert status(other) == "Still working: Verify P123-RFI-0001..."
        assert other.gate.sent == []
        gate.event.set()
        await settle(pilot)

    drive(steps)


def test_an_unexpected_error_never_shows_its_text_on_the_status_line() -> None:
    async def steps(pilot: Pilot[Any], screen: BusyHost, gate: Gate) -> None:
        gate.fail = RuntimeError("INSERT INTO ledger VALUES (/var/lib/tl/secret.db)")
        gate.event.set()
        await pilot.press("v")
        await settle(pilot)
        line = status(screen)
        assert line == "! Could not verify P123-RFI-0001: something went wrong"
        assert "INSERT" not in line and "/var/lib" not in line
        assert not busy_of(pilot.app).working  # and the flight is free again

    drive(steps)


def test_a_failed_read_does_not_overwrite_a_live_working_line() -> None:
    async def steps(pilot: Pilot[Any], screen: BusyHost, gate: Gate) -> None:
        await pilot.press("v")
        await started(pilot, gate)
        screen.probe.fail_actions_for = "r2"  # the read of the next row's actions fails
        await pilot.press("down")
        await pilot.pause()
        await pilot.pause()
        assert status(screen).startswith("Working: ")
        screen.filter_text = "pile"  # a filter key redraws the list
        screen._fill(screen._key())  # pyright: ignore[reportPrivateUsage]
        assert status(screen).startswith("Working: ")
        gate.event.set()
        await settle(pilot)

    drive(steps)


def test_the_release_timer_is_set_even_when_on_done_raises() -> None:
    async def steps(pilot: Pilot[Any], screen: BusyHost, gate: Gate) -> None:
        timers: list[float] = []
        real = pilot.app.set_timer

        def spy(delay: float, callback: Callable[[], None]) -> Any:
            timers.append(delay)
            return real(delay, callback)

        def boom() -> None:
            raise ValueError("on_done broke")

        pilot.app.set_timer = spy  # type: ignore[method-assign,assignment]
        state = busy_of(pilot.app)
        token = state.begin("Wash")
        assert token is not None
        gate.event.set()
        with pytest.raises(ValueError):
            await busy._run(screen, state, token, gate.call("wash"), boom)  # pyright: ignore[reportPrivateUsage]
        assert timers == [busy.HOLD_SECONDS]

    drive(steps)
