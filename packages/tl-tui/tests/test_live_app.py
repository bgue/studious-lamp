"""Live updates in the app, driven by a hand-fed feed over the FakeClient (P0-I4).

The feed thread, the worker thread and the UI thread are all real; only the source of events and
the data are fake. What is proved: another client's change marks the row without blocking the UI,
own changes do not, a burst is coalesced, an open record follows its changes, and a lost
connection shows the banner and recovers.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import Any

import pytest
from textual.pilot import Pilot
from textual.widgets import Input
from tl_core.ledger import Event
from tl_core.services.commands import UpdateRecord
from tl_testkit.tui.fakes import SCOPE, FakeClient
from tl_testkit.tui.fakes_live import FakeFeed
from tl_testkit.tui.helpers import run_pilot, screen_text
from tl_tui.app import TlApp
from tl_tui.live import OwnWrites
from tl_tui.messages import RecordChanged
from tl_tui.widgets.connection_banner import ConnectionBanner
from tl_tui.widgets.edit_form import EditForm
from tl_tui.widgets.footer import TlFooter
from tl_tui.widgets.grid import RecordGrid
from tl_tui.widgets.record_view import RecordView


class SlowClient(FakeClient):
    """Reads take ``delay`` seconds, wait while ``gate`` is clear, and remember which thread ran
    them."""

    def __init__(self) -> None:
        super().__init__()
        self.delay = 0.0
        self.gate = threading.Event()
        self.gate.set()
        self.read_threads: list[str] = []

    def list_records(self, scope: str, **kwargs: Any) -> list[dict[str, Any]]:
        self.read_threads.append(threading.current_thread().name)
        time.sleep(self.delay)
        self.gate.wait(20)  # bounded: a read on the UI thread fails the test, not hangs it
        return super().list_records(scope, **kwargs)


def bob_updates(client: FakeClient, key: str, **changes: Any) -> list[Event]:
    record = client.get_record(SCOPE, key)
    assert record is not None
    result = client.update_record(
        UpdateRecord(
            actor="user:bob",
            source="test",
            scope=SCOPE,
            stream_id=record["id"],
            expected_version=record["version"],
            changes=changes,
        )
    )
    return result.events


async def until(pilot: Pilot[Any], predicate: Callable[[], bool], timeout: float = 3.0) -> None:
    deadline = time.monotonic() + timeout
    while not predicate():
        assert time.monotonic() < deadline, "timed out"
        await pilot.pause(0.02)


def build(client: FakeClient | None = None) -> tuple[TlApp, FakeClient, FakeFeed]:
    client = client or FakeClient.with_valve_example()
    feed = FakeFeed()
    return TlApp(client, feed=feed), client, feed


def grid_of(app: TlApp) -> RecordGrid:
    return app.query_one("#grid", RecordGrid)


def row_of(grid: RecordGrid, key: str) -> dict[str, Any]:
    return next(r for r in grid.rows if r["key"] == key)


def test_another_clients_change_marks_the_row_and_says_who() -> None:
    app, client, feed = build()

    async def scenario(pilot: Pilot[Any]) -> None:
        await pilot.pause()
        grid = grid_of(app)
        record_id = row_of(grid, "FV-1002")["id"]
        assert not grid.is_marked(record_id)
        feed.push(*bob_updates(client, "FV-1002", title="Renamed by Bob"))
        await until(pilot, lambda: grid.is_marked(record_id))
        assert row_of(grid, "FV-1002")["title"] == "Renamed by Bob"
        assert not grid.is_marked(row_of(grid, "FV-1001")["id"])
        text = screen_text(app)
        assert "Renamed by Bob" in text and "•" in text
        assert "Record changed by someone" in text and "user:bob" not in text

    run_pilot(app, scenario)


def test_a_new_record_from_elsewhere_appears_marked() -> None:
    app, client, feed = build()

    async def scenario(pilot: Pilot[Any]) -> None:
        await pilot.pause()
        grid = grid_of(app)
        before = len(grid.rows)
        client._seed("FV-9000", "Brand new", "Design")  # pyright: ignore[reportPrivateUsage]
        created = client.history(
            next(r for r in client._records.values() if r["key"] == "FV-9000")["id"]
        )  # pyright: ignore[reportPrivateUsage]
        feed.push(*created)
        await until(pilot, lambda: len(grid.rows) == before + 1)
        assert grid.is_marked(row_of(grid, "FV-9000")["id"])

    run_pilot(app, scenario)


def test_the_ui_stays_responsive_while_the_refresh_reads_in_a_worker() -> None:
    client = SlowClient()
    for n in range(3):
        client._seed(f"S-{n}", f"Row {n}", "Design")  # pyright: ignore[reportPrivateUsage]
    app, _, feed = build(client)

    async def scenario(pilot: Pilot[Any]) -> None:
        await pilot.pause()
        grid = grid_of(app)
        client.read_threads.clear()
        client.gate.clear()  # no clock: a busy machine must not fail this
        feed.push(*bob_updates(client, "S-1", title="slow"))
        await until(pilot, lambda: bool(client.read_threads))
        await pilot.press("down")  # the loop must answer while the worker's read is held
        assert grid.cursor_row == 1
        assert row_of(grid, "S-1")["title"] != "slow"
        client.gate.set()
        assert client.read_threads[0] != threading.main_thread().name
        await until(pilot, lambda: row_of(grid, "S-1")["title"] == "slow")
        assert grid.cursor_row == 1  # the cursor stayed on its row through the refresh

    run_pilot(app, scenario)


def test_own_changes_are_not_marked_and_cause_no_refresh() -> None:
    client = FakeClient.with_valve_example()
    own = OwnWrites()
    setattr(client, "own_writes", own)  # noqa: B010
    app, _, feed = build(client)

    async def scenario(pilot: Pilot[Any]) -> None:
        await pilot.pause()
        grid = grid_of(app)
        events = bob_updates(client, "FV-1002", title="mine")
        client.calls.clear()
        own.note(type("R", (), {"events": events})())  # pyright: ignore
        feed.push(*events)
        await pilot.pause(0.3)
        assert "list_records" not in client.calls
        assert not grid.is_marked(row_of(grid, "FV-1002")["id"])

    run_pilot(app, scenario)


def test_a_burst_of_events_is_coalesced_into_a_few_reads() -> None:
    app, client, feed = build(FakeClient.with_valve_example(extra_rows=5))

    async def scenario(pilot: Pilot[Any]) -> None:
        await pilot.pause()
        grid = grid_of(app)
        client.calls.clear()
        last: list[Event] = []
        for n in range(40):
            last = bob_updates(client, "FV-1003", title=f"burst {n}")
            feed.push(*last)
        await until(pilot, lambda: row_of(grid, "FV-1003")["title"] == "burst 39")
        await pilot.pause(0.2)
        assert client.calls.count("list_records") <= 8

    run_pilot(app, scenario)


def test_the_mark_fades_after_highlight_seconds() -> None:
    app, client, feed = build()

    async def scenario(pilot: Pilot[Any]) -> None:
        await pilot.pause()
        grid = grid_of(app)
        grid.highlight_seconds = 0.4
        feed.push(*bob_updates(client, "FV-1002", title="brief"))
        record_id = row_of(grid, "FV-1002")["id"]
        await until(pilot, lambda: grid.is_marked(record_id))
        await until(pilot, lambda: not grid.is_marked(record_id))
        await until(pilot, lambda: "•" not in screen_text(app))

    run_pilot(app, scenario)


def test_a_result_that_arrives_after_a_sort_is_dropped() -> None:
    client = SlowClient()
    for n in range(3):
        client._seed(f"S-{n}", f"Row {n}", "Design")  # pyright: ignore[reportPrivateUsage]
    app, _, feed = build(client)

    async def scenario(pilot: Pilot[Any]) -> None:
        await pilot.pause()
        grid = grid_of(app)
        client.read_threads.clear()
        client.delay = 0.5
        feed.push(*bob_updates(client, "S-2", title="late"))
        await until(pilot, lambda: bool(client.read_threads))
        client.delay = 0.0
        grid.sort_by("key")
        grid.sort_by("key")  # descending now
        keys_after_sort = [r["key"] for r in grid.rows]
        assert keys_after_sort == sorted(keys_after_sort, reverse=True)
        await pilot.pause(0.8)  # the slow worker finishes; its older answer must not replace rows
        assert [r["key"] for r in grid.rows] == keys_after_sort

    run_pilot(app, scenario)


def test_an_open_record_follows_a_change_made_elsewhere() -> None:
    app, client, feed = build()

    async def scenario(pilot: Pilot[Any]) -> None:
        await pilot.pause()
        await pilot.press("enter")  # opens FV-1001
        await pilot.pause()
        view = app.query_one(RecordView)
        assert view.record is not None and view.record["key"] == "FV-1001"
        version = view.record["version"]
        feed.push(*bob_updates(client, "FV-1001", title="Changed under you"))
        await until(pilot, lambda: view.record is not None and view.record["version"] > version)
        assert view.record["title"] == "Changed under you"
        assert "Changed under you" in screen_text(app)

    run_pilot(app, scenario)


def test_a_change_to_another_record_does_not_reload_the_open_one() -> None:
    app, client, feed = build()

    async def scenario(pilot: Pilot[Any]) -> None:
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause()
        events = bob_updates(client, "FV-1002", title="elsewhere")
        client.calls.clear()
        feed.push(*events)
        await until(pilot, lambda: "list_records" in client.calls)
        await pilot.pause(0.2)
        assert "get_record" not in client.calls

    run_pilot(app, scenario)


def test_the_banner_shows_while_unreachable_and_clears_when_back() -> None:
    app, client, feed = build()

    async def scenario(pilot: Pilot[Any]) -> None:
        await pilot.pause()
        banner = app.query_one("#connection", ConnectionBanner)
        assert not banner.display
        feed.state("unreachable", "connection refused")
        await until(pilot, lambda: banner.display)
        text = screen_text(app)
        assert "Server unreachable" in text and "connection refused" in text
        feed.state("reconnecting", "event stream closed")
        await until(pilot, lambda: banner.state == "reconnecting")
        assert "reconnecting" in screen_text(app)
        client.calls.clear()
        feed.state("live")
        await until(pilot, lambda: not banner.display)
        assert "Connection restored" in screen_text(app)
        await until(pilot, lambda: "list_records" in client.calls)  # rows re-read after the outage

    run_pilot(app, scenario)


def test_a_failed_refresh_keeps_the_rows_and_says_why() -> None:
    import httpx2
    from tl_api.client.base import ApiUnavailableError

    client = FakeClient.with_valve_example()
    app, _, feed = build(client)

    async def scenario(pilot: Pilot[Any]) -> None:
        await pilot.pause()
        grid = grid_of(app)
        keys_before = [r["key"] for r in grid.rows]
        events = bob_updates(client, "FV-1002", title="x")

        def down(*args: Any, **kwargs: Any) -> Any:
            raise ApiUnavailableError(httpx2.ConnectError("refused"))

        client.list_records = down  # type: ignore[method-assign]
        feed.push(*events)
        await until(pilot, lambda: "server unreachable" in screen_text(app))
        assert [r["key"] for r in grid.rows] == keys_before

    run_pilot(app, scenario)


def test_a_failed_read_keeps_the_marks_for_the_next_refresh() -> None:
    import httpx2
    from tl_api.client.base import ApiUnavailableError

    client = FakeClient.with_valve_example()
    app, _, feed = build(client)

    async def scenario(pilot: Pilot[Any]) -> None:
        await pilot.pause()
        grid = grid_of(app)
        record_id = row_of(grid, "FV-1002")["id"]
        events = bob_updates(client, "FV-1002", title="while down")
        original = client.list_records

        def down(*args: Any, **kwargs: Any) -> Any:
            raise ApiUnavailableError(httpx2.ConnectError("refused"))

        client.list_records = down  # type: ignore[method-assign]
        feed.push(*events)
        await until(pilot, lambda: "server unreachable" in screen_text(app))
        assert not grid.is_marked(record_id)
        client.list_records = original  # type: ignore[method-assign]
        grid.refresh_live()  # the next refresh, for any reason, carries the mark that was kept
        await until(pilot, lambda: grid.is_marked(record_id))

    run_pilot(app, scenario)


def failing_reads(client: FakeClient, failures: int) -> list[int]:
    """Make the next ``failures`` reads of the rows time out; count every read."""
    import httpx2
    from tl_api.client.base import ApiUnavailableError

    original = client.list_records
    reads = [0]

    def flaky(*args: Any, **kwargs: Any) -> Any:
        reads[0] += 1
        if reads[0] <= failures:
            raise ApiUnavailableError(httpx2.ReadTimeout("timed out"))
        return original(*args, **kwargs)

    client.list_records = flaky  # type: ignore[method-assign]
    return reads


async def settled(pilot: Pilot[Any], app: TlApp, feed: FakeFeed) -> None:
    """The feed has started and the read it asks for is done: later reads are the test's own."""
    grid = grid_of(app)
    await until(
        pilot,
        lambda: feed.started.is_set() and app._seen_live and not grid._live_running,  # pyright: ignore[reportPrivateUsage]
    )


def error_statuses(app: TlApp, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Every error the footer is told from now on."""
    footer = app.query_one("#footer", TlFooter)
    original = footer.show_status
    seen: list[str] = []

    def spy(text: str, severity: Any = "info") -> None:
        if severity == "error":
            seen.append(text)
        original(text, severity)

    monkeypatch.setattr(footer, "show_status", spy)
    return seen


def test_a_refused_read_is_read_once_and_reported_once(monkeypatch: pytest.MonkeyPatch) -> None:
    from tl_api.errors import ApiError

    monkeypatch.setattr("tl_tui.widgets.grid.LIVE_RETRY_DELAYS_S", (0.05, 0.05))
    client = FakeClient.with_valve_example()
    app, _, feed = build(client)

    async def scenario(pilot: Pilot[Any]) -> None:
        await settled(pilot, app, feed)
        seen = error_statuses(app, monkeypatch)
        reads = [0]

        def refused(*args: Any, **kwargs: Any) -> Any:
            reads[0] += 1
            raise ApiError(403, "forbidden", "not allowed", {})

        client.list_records = refused  # type: ignore[method-assign]
        feed.push(*bob_updates(client, "FV-1002", title="x"))
        await until(pilot, lambda: bool(seen))
        await pilot.pause(0.3)
        assert reads[0] == 1
        assert len(seen) == 1 and "not allowed" in seen[0]

    run_pilot(app, scenario)


def test_a_timed_out_read_is_reported_once_across_its_retries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("tl_tui.widgets.grid.LIVE_RETRY_DELAYS_S", (0.05, 0.05))
    client = FakeClient.with_valve_example()
    app, _, feed = build(client)

    async def scenario(pilot: Pilot[Any]) -> None:
        await settled(pilot, app, feed)
        seen = error_statuses(app, monkeypatch)
        reads = failing_reads(client, 3)
        feed.push(*bob_updates(client, "FV-1002", title="x"))
        await until(pilot, lambda: reads[0] == 3)
        await pilot.pause(0.3)
        assert len(seen) == 1 and "unreachable" in seen[0]
        grid_of(app).refresh_live()  # succeeds, which ends the run of failures
        await until(pilot, lambda: reads[0] == 4 and not grid_of(app)._live_running)  # pyright: ignore[reportPrivateUsage]
        reads = failing_reads(client, 1)
        grid_of(app).refresh_live()
        await until(pilot, lambda: len(seen) == 2)

    run_pilot(app, scenario)


def test_the_server_coming_back_restarts_spent_retries(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("tl_tui.widgets.grid.LIVE_RETRY_DELAYS_S", (0.05,))
    client = FakeClient.with_valve_example()
    app, _, feed = build(client)

    async def scenario(pilot: Pilot[Any]) -> None:
        await settled(pilot, app, feed)
        grid = grid_of(app)
        record_id = row_of(grid, "FV-1002")["id"]
        events = bob_updates(client, "FV-1002", title="while down")
        original = client.list_records
        spent = failing_reads(client, 1000)
        feed.push(*events)
        await until(pilot, lambda: spent[0] == 2)
        await pilot.pause(0.2)
        assert spent[0] == 2
        client.list_records = original  # type: ignore[method-assign]
        reads = failing_reads(client, 1)  # the server is back, but its first answer is too slow
        feed.state("unreachable", "connection refused")
        feed.state("live")
        await until(pilot, lambda: grid.is_marked(record_id))
        assert reads[0] == 2

    run_pilot(app, scenario)


def test_a_refresh_queued_behind_a_failing_read_still_runs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import httpx2
    from tl_api.client.base import ApiUnavailableError

    monkeypatch.setattr("tl_tui.widgets.grid.LIVE_RETRY_DELAYS_S", ())
    client = FakeClient.with_valve_example()
    app, _, feed = build(client)

    async def scenario(pilot: Pilot[Any]) -> None:
        await settled(pilot, app, feed)
        grid = grid_of(app)
        record_id = row_of(grid, "FV-1002")["id"]
        bob_updates(client, "FV-1002", title="x")
        original = client.list_records
        asked, answer = threading.Event(), threading.Event()

        def slow(*args: Any, **kwargs: Any) -> Any:
            if asked.is_set():
                return original(*args, **kwargs)
            asked.set()
            answer.wait(3)
            raise ApiUnavailableError(httpx2.ReadTimeout("timed out"))

        client.list_records = slow  # type: ignore[method-assign]
        grid.refresh_live({record_id})
        await until(pilot, asked.is_set)
        grid.refresh_live()  # asked while the first is still waiting
        answer.set()
        await until(pilot, lambda: grid.is_marked(record_id))

    run_pilot(app, scenario)


def test_a_failed_read_is_tried_again_without_another_event(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """One slow answer must not lose the mark: nothing else may ever ask for a refresh."""
    monkeypatch.setattr("tl_tui.widgets.grid.LIVE_RETRY_DELAYS_S", (0.05, 0.05))
    client = FakeClient.with_valve_example()
    app, _, feed = build(client)

    async def scenario(pilot: Pilot[Any]) -> None:
        await settled(pilot, app, feed)
        grid = grid_of(app)
        record_id = row_of(grid, "FV-1002")["id"]
        events = bob_updates(client, "FV-1002", title="while slow")
        reads = failing_reads(client, 2)
        feed.push(*events)
        await until(pilot, lambda: grid.is_marked(record_id))
        assert row_of(grid, "FV-1002")["title"] == "while slow"
        assert reads[0] == 3

    run_pilot(app, scenario)


def test_the_retries_end_and_a_later_change_gets_new_ones(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("tl_tui.widgets.grid.LIVE_RETRY_DELAYS_S", (0.05, 0.05))
    client = FakeClient.with_valve_example()
    app, _, feed = build(client)

    async def scenario(pilot: Pilot[Any]) -> None:
        await settled(pilot, app, feed)
        reads = failing_reads(client, 1000)
        feed.push(*bob_updates(client, "FV-1002", title="x"))
        await until(pilot, lambda: reads[0] == 3)  # the read and its two retries
        await pilot.pause(0.3)
        assert reads[0] == 3
        feed.push(*bob_updates(client, "FV-1003", title="y"))
        await until(pilot, lambda: reads[0] == 6)

    run_pilot(app, scenario)


def test_a_read_that_succeeds_resets_the_retries(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("tl_tui.widgets.grid.LIVE_RETRY_DELAYS_S", (0.05,))
    client = FakeClient.with_valve_example()
    app, _, feed = build(client)

    async def scenario(pilot: Pilot[Any]) -> None:
        await settled(pilot, app, feed)
        grid = grid_of(app)
        for _ in range(2):  # no new marks: the refresh after an outage, twice
            reads = failing_reads(client, 1)
            grid.refresh_live()
            await until(pilot, lambda seen=reads: seen[0] == 2)
            await until(pilot, lambda: not grid._live_running)  # pyright: ignore[reportPrivateUsage]

    run_pilot(app, scenario)


def test_an_unexpected_error_in_a_refresh_is_reported_and_the_next_one_still_runs() -> None:
    client = FakeClient.with_valve_example()
    app, _, feed = build(client)

    async def scenario(pilot: Pilot[Any]) -> None:
        await pilot.pause()
        grid = grid_of(app)
        original = client.list_records

        def broken(*args: Any, **kwargs: Any) -> Any:
            raise RuntimeError("boom")

        client.list_records = broken  # type: ignore[method-assign]
        feed.push(*bob_updates(client, "FV-1002", title="x"))
        await until(pilot, lambda: "Live refresh failed: boom" in screen_text(app))
        assert not grid._live_running  # pyright: ignore[reportPrivateUsage]
        client.list_records = original  # type: ignore[method-assign]
        feed.push(*bob_updates(client, "FV-1003", title="y"))
        await until(pilot, lambda: row_of(grid, "FV-1003")["title"] == "y")

    run_pilot(app, scenario)


def test_marks_of_a_result_dropped_after_a_sort_land_on_the_rows_now_shown() -> None:
    client = SlowClient()
    for n in range(3):
        client._seed(f"S-{n}", f"Row {n}", "Design")  # pyright: ignore[reportPrivateUsage]
    app, _, feed = build(client)

    async def scenario(pilot: Pilot[Any]) -> None:
        await pilot.pause()
        grid = grid_of(app)
        client.read_threads.clear()
        client.delay = 0.5
        feed.push(*bob_updates(client, "S-2", title="late"))
        await until(pilot, lambda: bool(client.read_threads))
        client.delay = 0.0
        grid.sort_by("key")
        grid.sort_by("key")  # descending: the slow result is now stale
        record_id = row_of(grid, "S-2")["id"]
        await until(pilot, lambda: grid.is_marked(record_id))

    run_pilot(app, scenario)


def test_a_change_made_elsewhere_adds_the_updated_by_line_to_the_open_record() -> None:
    app, client, feed = build()

    async def scenario(pilot: Pilot[Any]) -> None:
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause()
        view = app.query_one(RecordView)
        assert not view.query_one("#rv-banner").display
        feed.push(*bob_updates(client, "FV-1001", title="Bob's title"))
        await until(pilot, lambda: bool(view.query_one("#rv-banner").display))
        text = screen_text(app)
        assert "! Updated by someone at" in text and "user:bob" not in text and "(now v" in text
        # The user's own change takes the notice away.
        view.post_message(RecordChanged(str(view.record["id"])))  # type: ignore[index]
        await until(pilot, lambda: not view.query_one("#rv-banner").display)

    run_pilot(app, scenario)


def test_no_line_for_a_change_this_client_made_itself() -> None:
    client = FakeClient.with_valve_example()
    own = OwnWrites()
    setattr(client, "own_writes", own)  # noqa: B010
    app, _, feed = build(client)

    async def scenario(pilot: Pilot[Any]) -> None:
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause()
        view = app.query_one(RecordView)
        events = bob_updates(client, "FV-1001", title="mine")
        own.note(type("R", (), {"events": events})())  # pyright: ignore
        feed.push(*events)
        await until(pilot, lambda: view.record is not None and view.record["title"] == "mine")
        assert not view.query_one("#rv-banner").display

    run_pilot(app, scenario)


def open_edit_form(app: TlApp) -> EditForm:
    form = app.screen
    assert isinstance(form, EditForm)
    return form


def test_a_change_under_an_open_edit_form_shows_the_conflict_and_blocks_the_save() -> None:
    app, client, feed = build()

    async def scenario(pilot: Pilot[Any]) -> None:
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause()
        await pilot.press("e")
        await pilot.pause()
        form = open_edit_form(app)
        version = form.opened_version
        form.query_one("#f_title Input", Input).value = "Mine"
        feed.push(*bob_updates(client, "FV-1001", title="Bob first"))
        await until(pilot, lambda: form.conflict)
        text = screen_text(app)
        assert "✗ Conflict: someone changed this record" in text and "user:bob" not in text
        assert f"you opened v{version}" in text
        client.calls.clear()
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert "edit_record" not in client.calls  # no silent overwrite
        assert form.query_one("#f_title Input", Input).value == "Mine"

    run_pilot(app, scenario, size=(120, 50))


def test_a_change_to_another_record_does_not_flag_the_open_form() -> None:
    app, client, feed = build()

    async def scenario(pilot: Pilot[Any]) -> None:
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause()
        await pilot.press("e")
        await pilot.pause()
        form = open_edit_form(app)
        feed.push(*bob_updates(client, "FV-1002", title="elsewhere"))
        await pilot.pause(0.5)
        assert not form.conflict

    run_pilot(app, scenario, size=(120, 50))


def test_an_open_feed_shows_a_post_made_elsewhere_as_it_happens() -> None:
    from tl_testkit.tui.fakes_live import make_event
    from tl_tui.widgets.feed_pane import FeedPane

    app, client, feed = build()

    async def scenario(pilot: Pilot[Any]) -> None:
        await pilot.pause()
        await pilot.press("F")
        await pilot.pause()
        pane = app.query_one(FeedPane)
        assert pane.items == []
        client.seed_post("Valve arrived with a cracked flange", actor="user:bob")
        feed.push(make_event(500, "Feed.Posted", stream="P1", actor="user:bob", body="x"))
        await until(pilot, lambda: len(pane.items) == 1)
        assert "cracked flange" in screen_text(app)
        # an event of another project does not read the feed again
        reads = client.calls.count("feed_page")
        other = make_event(501, "Record.Updated", stream="R9")
        feed.push(other.model_copy(update={"scope": "project:OTHER"}))
        await pilot.pause(0.3)
        assert client.calls.count("feed_page") == reads

    run_pilot(app, scenario)
