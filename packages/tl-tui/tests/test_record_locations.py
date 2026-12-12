"""The Locations section on the record screen (P2-MOD2-T08): the Details tab of FV-1001 with a
loaded body, at 120x40 and 80x24, and a record with nothing loaded.

Create the stored snapshots once with `--snapshot-update`, then run again without it.
"""

from __future__ import annotations

import asyncio
from typing import Any

from textual.pilot import Pilot
from tl_api.routes.locations import LocationHitBody, LocationsBody, OpenLinkBody
from tl_testkit.tui.fakes import FakeClient
from tl_testkit.tui.helpers import screen_text
from tl_tui.app import TlApp
from tl_tui.locations_text import SETTING_KEY

WIDE = (120, 40)
NARROW = (80, 24)
PDF_PATH = "/web/p/P1/files/F1/view?page=1"
NOTICE = "external, access not enforced by the platform"


class _PublicBaseClient(FakeClient):
    """The fake's platform-only setting answers its default; this one answers the address given."""

    def get_setting(self, key: str, *, project: str | None = None, user: str | None = None) -> Any:
        view = super().get_setting(key, project=project, user=user)
        if key != SETTING_KEY:
            return view
        return view.model_copy(
            update={
                "effective": view.effective.model_copy(update={"value": "https://tl.example.com"})
            }
        )


def _client(*, with_locations: bool = True) -> FakeClient:
    client = _PublicBaseClient.with_valve_example()
    if with_locations:
        body = LocationsBody(
            hits=[
                LocationHitBody(
                    kind="model",
                    fragment="m1",
                    label="Plant A",
                    confidence=None,
                    matched_on="tag",
                    notice=None,
                    open=OpenLinkBody(kind="pane"),
                ),
                LocationHitBody(
                    kind="model",
                    fragment="m2",
                    label="Ext B",
                    confidence=0.82,
                    matched_on="name",
                    notice=NOTICE,
                    open=OpenLinkBody(kind="pane"),
                ),
                LocationHitBody(
                    kind="drawing",
                    fragment="d1",
                    label="Sheet 7",
                    confidence=None,
                    matched_on="sheet",
                    notice=None,
                    open=OpenLinkBody(kind="pdf", url=PDF_PATH),
                ),
            ],
            next_cursor=None,
            index_as_of=None,
            offered=True,
        )
        # the screen asks by the record's id (REC...), not its key (FV-1001)
        record_id = str(client.get_record("project:P123", "FV-1001")["id"])  # type: ignore[index]
        client.load_locations(record_id, body)
    return client


def _expect(app: TlApp, *needles: str) -> Any:
    """A `run_before` step: open the record, then fail unless every needle is shown."""

    async def step(pilot: Pilot[Any]) -> None:
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause()
        await pilot.pause()
        text = screen_text(app)
        for needle in needles:
            assert needle in text, f"{needle!r} not on screen:\n{text}"

    return step


def test_locations_section_wide(snap_compare: Any) -> None:
    app = TlApp(_client())
    step = _expect(app, "Locations (3)", NOTICE, "Open Sheet 7: https://tl.example.com/web/p/P1")
    assert snap_compare(app, terminal_size=WIDE, run_before=step)


def test_locations_section_narrow(snap_compare: Any) -> None:
    app = TlApp(_client())
    step = _expect(app, "Locations (3)")
    assert snap_compare(app, terminal_size=NARROW, run_before=step)


def test_a_record_with_nothing_loaded_shows_no_locations_text() -> None:
    app = TlApp(_client(with_locations=False))

    async def check() -> None:
        async with app.run_test(size=WIDE) as pilot:
            await pilot.press("enter")
            await pilot.pause()
            await pilot.pause()
            assert "FV-1001" in screen_text(app)
            assert "Locations" not in screen_text(app)

    asyncio.run(check())
