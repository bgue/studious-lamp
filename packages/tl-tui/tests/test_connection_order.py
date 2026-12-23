"""The banner shows the last state the remote client decided, whichever thread delivers it.

Both orders are forced with events and joins, never with sleeps.
"""

from __future__ import annotations

import threading
from typing import Any

import httpx2
import pytest
from textual.pilot import Pilot
from tl_api.client.base import ApiUnavailableError
from tl_testkit.tui.fakes import SCOPE, FakeClient
from tl_testkit.tui.helpers import run_pilot
from tl_tui.app import TlApp
from tl_tui.messages import ConnectionState
from tl_tui.remote import RemoteClient
from tl_tui.widgets.connection_banner import ConnectionBanner

DOWN = "down-worker"


class SplitClient(FakeClient):
    """``count_records`` cannot reach the server on the thread named ``DOWN``."""

    def count_records(self, *args: Any, **kwargs: Any) -> int:
        if threading.current_thread().name == DOWN:
            raise ApiUnavailableError(httpx2.ConnectError("refused"))
        return super().count_records(*args, **kwargs)


def build() -> tuple[RemoteClient, SplitClient]:
    api = SplitClient()
    api.__dict__.update(FakeClient.with_valve_example().__dict__)
    return RemoteClient(api), api  # type: ignore[arg-type]  # delegates by name; the fake has them


def failing_worker(remote: RemoteClient) -> threading.Thread:
    def call() -> None:
        with pytest.raises(ApiUnavailableError):
            remote.as_client().count_records(SCOPE, "")

    thread = threading.Thread(target=call, name=DOWN, daemon=True)
    thread.start()
    return thread


def good_call(remote: RemoteClient) -> None:
    remote.as_client().count_records(SCOPE, "")


def test_a_state_decided_later_is_not_overtaken_by_a_delayed_delivery() -> None:
    remote, _ = build()
    told: list[ConnectionState] = []
    delivering, release = threading.Event(), threading.Event()

    def listener(state: ConnectionState, detail: str) -> None:
        if state == "unreachable":
            delivering.set()
            assert release.wait(10)
        told.append(state)

    remote.connection_listener = listener
    worker = failing_worker(remote)
    assert delivering.wait(10)  # decided "unreachable", not yet delivered
    good_call(remote)  # decides "live"; must not wait for the worker
    release.set()
    worker.join(10)
    assert not worker.is_alive()
    assert told == ["unreachable", "live"]


def test_a_listener_attached_during_an_outage_is_told_it_once() -> None:
    remote, _ = build()
    failing_worker(remote).join(10)
    told: list[ConnectionState] = []
    remote.connection_listener = lambda state, detail: told.append(state)
    assert told == ["unreachable"]
    good_call(remote)
    assert told == ["unreachable", "live"]


def test_a_listener_that_raises_does_not_stop_later_deliveries() -> None:
    remote, _ = build()
    told: list[ConnectionState] = []

    def listener(state: ConnectionState, detail: str) -> None:
        told.append(state)
        if state == "unreachable":
            raise RuntimeError("broken listener")

    remote.connection_listener = listener
    with pytest.raises(RuntimeError):
        remote._report("unreachable", "")  # pyright: ignore[reportPrivateUsage]
    good_call(remote)
    assert told == ["unreachable", "live"]


def test_the_ui_threads_live_is_not_overtaken_by_a_workers_earlier_unreachable() -> None:
    remote, api = build()
    app = TlApp(remote.as_client())
    said: list[str] = []

    async def scenario(pilot: Pilot[Any]) -> None:
        await pilot.pause()
        say = app._say  # pyright: ignore[reportPrivateUsage]

        def record(text: str, severity: Any) -> None:
            said.append(text)
            say(text, severity)

        app._say = record  # pyright: ignore
        api.calls.clear()
        # No await between the two calls: the UI thread is busy while the worker reports.
        failing_worker(remote).join(10)
        good_call(remote)
        await pilot.pause()
        await app.workers.wait_for_complete()
        await pilot.pause()
        banner = app.query_one("#connection", ConnectionBanner)
        assert (banner.state, banner.display) == ("live", False)
        assert said.count("Connection restored") == 1
        assert api.calls.count("list_records") == 1

    run_pilot(app, scenario)
