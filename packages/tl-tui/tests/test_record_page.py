"""The record page base on punch and permit, through the Textual pilot (P2-UX1-U3a).

Pure text first (the bar, the keys, the clash check), then a pilot per screen: breadcrumb, the bar
equals the offers, F5, Esc, the busy line, and the keys the base keeps for itself.
"""

from __future__ import annotations

import threading
from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from textual.pilot import Pilot
from tl_core.actions import ActionOffer
from tl_mod_permits.commands import CancelPermit
from tl_mod_quality.commands import ClearPunchItem
from tl_testkit.tui.fakes import SCOPE, FakeClient
from tl_testkit.tui.fakes_permits import seed_permits
from tl_testkit.tui.fakes_punch import seed_punch
from tl_testkit.tui.helpers import run_pilot, screen_text, settle, static_of
from tl_tui.app import TlApp
from tl_tui.details import DetailRow
from tl_tui.record_page_text import (
    NOT_READ,
    RESERVED_KEYS,
    action_bar,
    check_keys,
    collapse_empty,
    key_bar,
)
from tl_tui.widgets.inspection_log import InspectionScreen
from tl_tui.widgets.iwp_register import IwpScreen
from tl_tui.widgets.permit_log import PermitScreen
from tl_tui.widgets.punch_log import PunchScreen
from tl_tui.widgets.record_page import RecordPage
from tl_tui.widgets.requisition_register import RequisitionScreen

Step = Callable[[Pilot[Any], TlApp, FakeClient], Awaitable[None]]
PUNCH_OPEN, PUNCH_CLEARED, PUNCH_VERIFIED, PUNCH_VOID = (f"P123-PUN-000{n}" for n in (1, 4, 5, 6))
PTW = {  # the seeded permits by state
    "Requested": "P123-PTW-0001",
    "Approved": "P123-PTW-0002",
    "Active": "P123-PTW-0003",
    "Lapsed": "P123-PTW-0004",
    "Suspended": "P123-PTW-0005",
    "Handed back": "P123-PTW-0006",
}


def offer(command: str, label: str) -> ActionOffer:
    return ActionOffer(command=command, label=label)


def run(
    steps: Step,
    *,
    size: tuple[int, int] = (80, 40),
    levels: tuple[str, ...] = ("user", "controller"),
) -> FakeClient:
    client = FakeClient()
    seed_punch(client, levels=levels)
    seed_permits(client)
    client.permit_levels = levels
    app = TlApp(client, scope=SCOPE, actor="user:kim")

    async def go(pilot: Pilot[Any]) -> None:
        await settle(pilot)
        await steps(pilot, app, client)

    run_pilot(app, go, size=size)
    return client


def bars_of(screen: Any) -> tuple[str, str]:
    return static_of(screen, "#rp-actions"), static_of(screen, "#rp-keys")


def shown(open_it: Callable[[TlApp], None], **kwargs: Any) -> dict[str, str]:
    seen: dict[str, str] = {}

    async def steps(pilot: Pilot[Any], app: TlApp, client: FakeClient) -> None:
        open_it(app)
        await settle(pilot)
        seen["actions"], seen["keys"] = bars_of(app.screen)
        seen["crumb"] = static_of(app.screen, "#rp-crumb")
        seen["text"] = screen_text(app)

    run(steps, **kwargs)
    return seen


def punch(key: str) -> Callable[[TlApp], None]:
    def open_it(app: TlApp) -> None:
        app.push_screen(PunchScreen(app.client, "P123", key))

    return open_it


def permit(key: str) -> Callable[[TlApp], None]:
    def open_it(app: TlApp) -> None:
        app.push_screen(PermitScreen(app.client, "P123", key))

    return open_it


# --- the words ---------------------------------------------------------------------------------


def test_the_bar_names_the_offers_in_server_order_with_the_unbound_ones_after_cli() -> None:
    offers = [offer("Edit", "Edit"), offer("Clear", "Clear"), offer("Void", "Void")]
    assert action_bar(offers, {"Clear": "c"}) == "c Clear   CLI: Edit, Void"
    assert action_bar(offers, {"Clear": "c", "Edit": "e"}) == "e Edit   c Clear   CLI: Void"
    assert action_bar([], {"Clear": "c"}) == ""  # absent stays absent: no placeholder, no reason


def test_an_unoffered_command_is_not_on_the_bar_even_when_it_has_a_key() -> None:
    assert action_bar([offer("Verify", "Verify")], {"Clear": "c", "Verify": "v"}) == "v Verify"


def test_the_key_bar_is_f5_and_esc() -> None:
    assert key_bar() == "F5 reload  Esc back"
    assert key_bar("x more") == "x more  F5 reload  Esc back"


@pytest.mark.parametrize("key", sorted(RESERVED_KEYS))
def test_a_reserved_key_cannot_be_given_to_a_command(key: str) -> None:
    with pytest.raises(ValueError, match="reserved"):
        check_keys({"Anything": key})


def test_two_commands_cannot_share_a_key() -> None:
    with pytest.raises(ValueError, match="share"):
        check_keys({"A": "c", "B": "c"})


def test_the_reserved_keys_are_f5_escape_and_p() -> None:
    assert RESERVED_KEYS == {"f5", "escape", "p"}


@pytest.mark.parametrize("key", sorted(RESERVED_KEYS))
def test_a_screen_class_that_takes_a_reserved_key_fails_when_it_is_defined(key: str) -> None:
    with pytest.raises(ValueError, match="reserved"):

        class Clash(RecordPage[int]):
            KEYS = {"Anything": key}  # noqa: RUF012


@pytest.mark.parametrize("key", ["f5", "escape", "p"])
def test_the_three_named_keys_are_refused_to_a_command_by_name(key: str) -> None:
    with pytest.raises(ValueError, match="reserved"):
        check_keys({"Anything": key})


def test_every_record_page_in_the_app_keeps_clear_of_the_reserved_keys() -> None:
    found = {PunchScreen, PermitScreen, InspectionScreen, IwpScreen, RequisitionScreen}
    pending = list(RecordPage.__subclasses__())
    while pending:
        cls = pending.pop()
        found.add(cls)
        pending.extend(cls.__subclasses__())
    for cls in (c for c in found if c.__module__.startswith("tl_tui")):
        assert not set(cls.KEYS.values()) & RESERVED_KEYS, cls
        assert len(set(cls.KEYS.values())) == len(cls.KEYS), cls
        assert not set(cls.NAV) & RESERVED_KEYS, cls
        assert not set(cls.NAV) & set(cls.KEYS.values()), cls


def test_a_section_of_only_dashes_becomes_one_line_and_a_section_with_a_value_stays() -> None:
    rows = [
        DetailRow("Area", "—", section="Where"),
        DetailRow("System", "—", section="Where"),
        DetailRow("Assignee", "Ferrari", section="Work"),
        DetailRow("Cleared by", "—", section="Work"),
    ]
    out = collapse_empty(rows, {"Where": "No area.", "Work": "Nothing."})
    assert [(r.label, r.value, r.section) for r in out] == [
        ("", "No area.", "Where"),
        ("Assignee", "Ferrari", "Work"),
        ("Cleared by", "—", "Work"),
    ]


# --- the punch page ----------------------------------------------------------------------------


def test_the_punch_page_has_the_breadcrumb_the_identity_line_and_the_state_line() -> None:
    seen = shown(punch(PUNCH_OPEN))
    assert seen["crumb"] == "P123 › Punch › P123-PUN-0001: Punch item 1"
    lines = seen["text"].splitlines()
    assert lines[0].strip() == seen["crumb"]
    assert lines[1].strip() == "P123-PUN-0001 · Punch item 1"
    assert lines[2].strip().startswith("Open · category A")
    assert all(len(line) <= 80 for line in lines)


@pytest.mark.parametrize(
    ("key", "bar"),
    [
        (PUNCH_OPEN, "c Clear   CLI: Edit, Void"),
        (PUNCH_CLEARED, "v Verify   o Reopen   CLI: Void"),
        (PUNCH_VERIFIED, "o Reopen"),
        (PUNCH_VOID, ""),
    ],
)
def test_the_punch_bar_equals_the_offers_of_the_state(key: str, bar: str) -> None:
    seen = shown(punch(key))
    assert seen["actions"] == bar
    assert seen["keys"] == "F5 reload  Esc back"


def test_a_reader_who_holds_only_the_user_word_sees_only_the_offers_that_word_allows() -> None:
    assert shown(punch(PUNCH_OPEN), levels=("user",))["actions"] == "c Clear   CLI: Edit"
    assert shown(punch(PUNCH_CLEARED), levels=("user",))["actions"] == ""
    assert shown(punch(PUNCH_OPEN), levels=())["actions"] == ""  # a viewer: nothing offered


def test_a_key_the_server_did_not_offer_does_nothing_even_for_a_mapped_command() -> None:
    seen: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any], app: TlApp, client: FakeClient) -> None:
        app.push_screen(PunchScreen(app.client, "P123", PUNCH_OPEN))
        await settle(pilot)
        await pilot.press("v", "o")  # mapped, but not offered for an Open item
        await settle(pilot)
        seen["screen"] = app.screen

    client = run(steps)
    assert isinstance(seen["screen"], PunchScreen)
    assert client.punch_commands == []


def test_the_item_and_its_offers_come_in_one_read_per_load() -> None:
    seen: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any], app: TlApp, client: FakeClient) -> None:
        client.calls.clear()  # type: ignore[attr-defined]
        app.push_screen(PunchScreen(app.client, "P123", PUNCH_OPEN))
        await settle(pilot)
        seen["calls"] = list(client.calls)  # type: ignore[attr-defined]

    run(steps)
    assert seen["calls"].count("allowed_actions") == 1


def test_f5_reads_the_punch_item_again_and_esc_goes_back() -> None:
    seen: dict[str, Any] = {"reads": 0}

    async def steps(pilot: Pilot[Any], app: TlApp, client: FakeClient) -> None:
        real = client.get_punch_item

        def counted(project: str, key: str) -> Any:
            seen["reads"] += 1
            return real(project, key)

        client.get_punch_item = counted  # type: ignore[method-assign]
        app.push_screen(PunchScreen(app.client, "P123", PUNCH_OPEN))
        await settle(pilot)
        first = seen["reads"]
        await pilot.press("f5")
        await settle(pilot)
        seen["again"] = seen["reads"] - first
        await pilot.press("escape")
        await settle(pilot)
        seen["after"] = app.screen

    run(steps)
    assert seen["again"] == 1
    assert not isinstance(seen["after"], PunchScreen)


def test_a_command_shows_working_then_done_and_the_page_reads_again() -> None:
    seen: dict[str, Any] = {}
    gate = threading.Event()

    async def steps(pilot: Pilot[Any], app: TlApp, client: FakeClient) -> None:
        real = client.quality_command

        def slow(name: str, cmd: Any) -> Any:
            gate.wait(5)
            return real(name, cmd)

        client.quality_command = slow  # type: ignore[method-assign]
        app.push_screen(PunchScreen(app.client, "P123", PUNCH_OPEN))
        await settle(pilot)
        await pilot.press("c")
        await settle(pilot)
        await pilot.press(*"Fixed")
        await pilot.press("enter")
        await pilot.pause()
        await pilot.pause()
        seen["working"] = static_of(app.screen, "#rp-status")
        seen["still_there"] = isinstance(app.screen, PunchScreen)
        gate.set()
        await settle(pilot)
        seen["done"] = static_of(app.screen, "#rp-status")

    client = run(steps)
    assert seen["working"] == "Working: Clear P123-PUN-0001..."
    assert seen["still_there"]
    assert seen["done"] == "Done: Clear P123-PUN-0001"
    (cmd,) = client.punch_commands
    assert isinstance(cmd, ClearPunchItem)


def test_the_command_is_not_run_on_the_ui_thread() -> None:
    seen: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any], app: TlApp, client: FakeClient) -> None:
        real = client.quality_command

        def spy(name: str, cmd: Any) -> Any:
            seen["thread"] = threading.current_thread() is threading.main_thread()
            return real(name, cmd)

        client.quality_command = spy  # type: ignore[method-assign]
        app.push_screen(PunchScreen(app.client, "P123", PUNCH_OPEN))
        await settle(pilot)
        await pilot.press("c")
        await settle(pilot)
        await pilot.press(*"x")
        await pilot.press("enter")
        await settle(pilot)

    run(steps)
    assert seen["thread"] is False


# --- the permit page ---------------------------------------------------------------------------


def test_the_permit_page_has_the_breadcrumb_and_the_identity_line() -> None:
    seen = shown(permit(PTW["Active"]))
    assert seen["crumb"].startswith("P123 › Permit › P123-PTW-0003: ")
    assert seen["text"].splitlines()[1].strip().startswith("P123-PTW-0003 · ")


@pytest.mark.parametrize(
    ("state", "bar"),
    [
        ("Requested", "a Approve   x Reject   n Cancel"),
        ("Approved", "i Issue   n Cancel"),
        ("Active", "v Revalidate   s Suspend   h Hand back"),
        ("Lapsed", "v Revalidate   s Suspend   h Hand back"),
        ("Suspended", "r Resume   h Hand back"),
        ("Handed back", "c Close"),
    ],
)
def test_the_permit_bar_equals_the_offers_of_the_state_and_names_issue_and_cancel(
    state: str, bar: str
) -> None:
    seen = shown(permit(PTW[state]))
    assert seen["actions"] == bar
    assert "CLI" not in seen["actions"]  # every offer has a form: none is left to the CLI
    assert seen["keys"] == "F5 reload  Esc back"


def test_a_permit_reader_without_the_controller_word_is_offered_the_user_commands_only() -> None:
    assert shown(permit(PTW["Requested"]), levels=("user",))["actions"] == ""
    assert shown(permit(PTW["Active"]), levels=("user",))["actions"] == (
        "v Revalidate   s Suspend   h Hand back"
    )
    assert shown(permit(PTW["Active"]), levels=())["actions"] == ""


def test_f5_and_esc_on_the_permit_page() -> None:
    seen: dict[str, Any] = {"reads": 0}

    async def steps(pilot: Pilot[Any], app: TlApp, client: FakeClient) -> None:
        real = client.get_permit

        def counted(project: str, key: str) -> Any:
            seen["reads"] += 1
            return real(project, key)

        client.get_permit = counted  # type: ignore[method-assign]
        app.push_screen(PermitScreen(app.client, "P123", PTW["Active"]))
        await settle(pilot)
        first = seen["reads"]
        await pilot.press("f5")
        await settle(pilot)
        seen["again"] = seen["reads"] - first
        await pilot.press("escape")
        await settle(pilot)
        seen["after"] = app.screen

    run(steps)
    assert seen["again"] == 1
    assert not isinstance(seen["after"], PermitScreen)


def test_a_permit_command_is_refused_for_a_party_reason_in_the_commands_words() -> None:
    seen: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any], app: TlApp, client: FakeClient) -> None:
        from tl_core.services.errors import ServiceError  # noqa: PLC0415

        def refuse(name: str, cmd: object) -> None:
            raise ServiceError("You requested this permit, so someone else must approve it.")

        client.permit_command = refuse  # type: ignore[method-assign]
        app.push_screen(PermitScreen(app.client, "P123", PTW["Requested"]))
        await settle(pilot)
        await pilot.press("a")
        await settle(pilot)
        await pilot.press("y")
        await settle(pilot)
        seen["status"] = static_of(app.screen, "#rp-status")

    run(steps)
    assert seen["status"] == (
        "! Could not approve P123-PTW-0001: You requested this permit, so someone else must "
        "approve it."
    )


def test_cancel_goes_through_the_busy_line_too() -> None:
    seen: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any], app: TlApp, client: FakeClient) -> None:
        app.push_screen(PermitScreen(app.client, "P123", PTW["Requested"]))
        await settle(pilot)
        await pilot.press("n")
        await settle(pilot)
        await pilot.press(*"Dup")
        await pilot.press("enter")
        await settle(pilot)
        seen["status"] = static_of(app.screen, "#rp-status")

    client = run(steps)
    assert seen["status"] == "Done: Cancel P123-PTW-0001"
    assert isinstance(client.punch_commands[0], CancelPermit)


def test_the_one_not_found_text_is_the_shared_constant() -> None:
    assert NOT_READ == "This record could not be read."


def test_a_good_read_clears_the_note_of_a_failed_read_but_not_a_held_done() -> None:
    from tl_core.services.errors import ServiceError  # noqa: PLC0415

    seen: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any], app: TlApp, client: FakeClient) -> None:
        real = client.get_punch_item
        fail = {"on": True}

        def flaky(project: str, key: str) -> Any:
            if fail["on"]:
                raise ServiceError("server unreachable")
            return real(project, key)

        client.get_punch_item = flaky  # type: ignore[method-assign]
        app.push_screen(PunchScreen(app.client, "P123", PUNCH_OPEN))
        await settle(pilot)
        seen["error"] = static_of(app.screen, "#rp-status")
        fail["on"] = False
        await pilot.press("f5")
        await settle(pilot)
        seen["cleared"] = static_of(app.screen, "#rp-status")
        await pilot.press("c")
        await settle(pilot)
        await pilot.press(*"x")
        await pilot.press("enter")
        await settle(pilot)  # the command ends with Done, then the page reads again
        seen["done"] = static_of(app.screen, "#rp-status")

    run(steps)
    assert seen["error"] == "! server unreachable"
    assert seen["cleared"] == ""
    assert seen["done"] == "Done: Clear P123-PUN-0001"
