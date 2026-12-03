"""The record pages walk: a hidden record reads exactly like a missing one (P2-UX1-U3a; ADR-0016).

For each row and each of five readers (nobody, an agent, a viewer, a user, a controller): the whole
rendered screen and the action and key bars of a hidden record equal those of a missing one, no
command key answers on either, no command is sent, and every row says the same one not-found text.
A row is data: U3b adds one ``WalkRow`` (its screen, how to hide a record, its command keys) and
touches nothing else in this file.

The hidden record is made by the fakes (``hide_*``): they answer as the server does, with the one
not-found text of a missing record. What this walk pins is the screen: it must not put the
requested key, a label, a bar or any other word of its own where a hidden record and a missing one
could differ. The server's own five-reader walks are the module and API tests (H1 for the offers).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pytest
from textual.pilot import Pilot
from textual.screen import Screen
from tl_testkit.tui.fakes import SCOPE, FakeClient
from tl_testkit.tui.fakes_insp import seed_inspections
from tl_testkit.tui.fakes_iwp import seed_iwp
from tl_testkit.tui.fakes_permits import seed_permits
from tl_testkit.tui.fakes_punch import seed_punch
from tl_testkit.tui.fakes_requisitions import seed_requisitions
from tl_testkit.tui.helpers import run_pilot, screen_text, settle, static_of
from tl_tui.app import TlApp
from tl_tui.record_page_text import NOT_READ
from tl_tui.widgets.inspection_log import InspectionScreen
from tl_tui.widgets.iwp_register import IwpScreen
from tl_tui.widgets.permit_log import PermitScreen
from tl_tui.widgets.punch_log import PunchScreen
from tl_tui.widgets.requisition_register import RequisitionScreen


@dataclass(frozen=True)
class WalkRow:
    name: str
    screen: Callable[[TlApp, str], Screen[Any]]  # the record page for a key, in this app
    seen_key: str  # a key the fake holds
    hide: Callable[[FakeClient, str], None]  # make that key one the viewer may not read
    command_keys: tuple[str, ...]  # every key that runs a command on this screen
    door: str  # the client method that sends the command: it must never be called


@dataclass(frozen=True)
class Reader:
    name: str
    actor: str
    levels: tuple[str, ...]  # the module words the reader holds


READERS = (
    Reader("nobody", "user:nobody", ()),
    Reader("agent", "agent:bot", ()),
    Reader("viewer", "user:vera", ()),
    Reader("user", "user:uma", ("user",)),
    Reader("controller", "user:sue", ("user", "controller")),
)
MISSING_KEY = "P123-XXX-9999"

ROWS = (
    WalkRow(
        "punch",
        lambda app, key: PunchScreen(app.client, "P123", key),
        "P123-PUN-0001",
        lambda client, key: client.hide_punch_item(key),  # type: ignore[attr-defined]
        ("c", "v", "o", "e"),
        "quality_command",
    ),
    WalkRow(
        "permit",
        lambda app, key: PermitScreen(app.client, "P123", key),
        "P123-PTW-0001",
        lambda client, key: client.hide_permit(key),  # type: ignore[attr-defined]
        ("a", "x", "i", "s", "r", "v", "h", "c", "n"),
        "permit_command",
    ),
    WalkRow(
        "inspection",
        lambda app, key: InspectionScreen(app.client, "P123", key),
        "P123-INS-0003",
        lambda client, key: client.hide_inspection(key),  # type: ignore[attr-defined]
        ("v", "r", "x"),
        "quality_command",
    ),
    WalkRow(
        "iwp",
        lambda app, key: IwpScreen(app.client, "P123", key),
        "P123-IWP-PIP-0001",
        lambda client, key: client.hide_iwp(key),  # type: ignore[attr-defined]
        ("r", "c"),  # navigation keys: a hidden record must not open readiness or constraints
        "quality_command",  # no IWP command is sent by this screen at all
    ),
    WalkRow(
        "requisition",
        lambda app, key: RequisitionScreen(app.client, "P123", key),
        "P123-REQ-0001",
        lambda client, key: client.hide_requisition(key),  # type: ignore[attr-defined]
        ("w",),
        "quality_command",
    ),
)


def walk(
    row: WalkRow, reader: Reader, key: str, *, hidden: bool, presses: tuple[str, ...] = ()
) -> dict[str, Any]:
    """Open the row's page for ``key`` as ``reader`` (hiding it when ``hidden``), press ``presses``
    and return what is on screen and what was sent."""
    client = FakeClient()
    seed_punch(client, levels=reader.levels)
    seed_permits(client)
    client.permit_levels = reader.levels
    seed_inspections(client)
    client.inspection_levels = reader.levels
    seed_iwp(client)
    seed_requisitions(client)
    for iwp in client._iwps["P123"]:  # an IWP and a requisition offer one command (fake data)
        client.set_actions(iwp.id, ("EditIwp", "Edit"))
    for req in client._requisitions["P123"]:
        client.set_actions(req.row.id, ("EditRequisition", "Edit"))
    sent: list[str] = []
    setattr(client, row.door, lambda name, cmd: sent.append(name))
    if hidden:
        row.hide(client, key)
    app = TlApp(client, scope=SCOPE, actor=reader.actor)
    seen: dict[str, Any] = {}

    async def go(pilot: Pilot[Any]) -> None:
        await settle(pilot)
        app.push_screen(row.screen(app, key))
        await settle(pilot)
        for press in presses:
            await pilot.press(press)
            await settle(pilot)
        page = app.screen
        seen["text"] = screen_text(app)
        seen["actions"] = static_of(page, "#rp-actions")
        seen["keys"] = static_of(page, "#rp-keys")
        seen["page"] = static_of(page, "#rp-page")
        seen["status"] = static_of(page, "#rp-status")
        seen["crumb"] = static_of(page, "#rp-crumb")
        seen["still_the_page"] = type(page) is type(row.screen(app, key))
        seen["sent"] = sent

    run_pilot(app, go, size=(80, 40))
    return seen


@pytest.mark.parametrize("reader", READERS, ids=lambda r: r.name)
@pytest.mark.parametrize("row", ROWS, ids=lambda r: r.name)
def test_a_hidden_record_reads_like_a_missing_one_whole_screen_and_bars(
    row: WalkRow, reader: Reader
) -> None:
    hidden = walk(row, reader, row.seen_key, hidden=True)
    missing = walk(row, reader, MISSING_KEY, hidden=False)
    assert hidden["text"] == missing["text"]
    for part in ("actions", "keys", "page", "status", "crumb"):
        assert hidden[part] == missing[part], part
    assert hidden["page"] == NOT_READ
    assert hidden["actions"] == ""  # no action is named for a record that is not read
    assert hidden["keys"] == "F5 reload  Esc back"
    assert row.seen_key not in hidden["text"]  # the requested key is not echoed anywhere
    assert MISSING_KEY not in missing["text"]


@pytest.mark.parametrize("reader", READERS, ids=lambda r: r.name)
@pytest.mark.parametrize("row", ROWS, ids=lambda r: r.name)
def test_no_command_key_answers_on_a_hidden_or_a_missing_record(
    row: WalkRow, reader: Reader
) -> None:
    for key, hidden in ((row.seen_key, True), (MISSING_KEY, False)):
        seen = walk(row, reader, key, hidden=hidden, presses=row.command_keys)
        assert seen["sent"] == []
        assert seen["still_the_page"]  # no form opened over it
        assert seen["status"] == ""  # and nothing said on the status line


@pytest.mark.parametrize("reader", READERS, ids=lambda r: r.name)
def test_every_row_says_the_same_one_not_found_text(reader: Reader) -> None:
    pages = {row.name: walk(row, reader, row.seen_key, hidden=True)["page"] for row in ROWS}
    assert set(pages.values()) == {NOT_READ}, pages


@pytest.mark.parametrize("row", ROWS, ids=lambda r: r.name)
def test_the_control_record_is_read_by_the_reader_who_may_see_it(row: WalkRow) -> None:
    """The walk is not vacuous: the same key, not hidden, shows the record and its bar."""
    seen = walk(row, READERS[-1], row.seen_key, hidden=False)
    assert seen["page"] != NOT_READ
    assert row.seen_key in seen["text"]
    assert seen["actions"] != ""


def test_the_walk_has_all_five_records_and_each_holds_a_key_or_a_navigation_key() -> None:
    assert [row.name for row in ROWS] == ["punch", "permit", "inspection", "iwp", "requisition"]
    assert all(row.command_keys for row in ROWS)
