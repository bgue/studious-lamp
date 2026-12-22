"""Empty logs and tabs say what happened and what to do, where the rows would be (P2-UX1-U6)."""

from __future__ import annotations

import threading
from typing import Any

from textual.pilot import Pilot
from tl_core.services.errors import ServiceError
from tl_testkit.tui.fakes import SCOPE, FakeClient
from tl_testkit.tui.fakes_punch import seed_punch
from tl_testkit.tui.helpers import run_pilot, screen_text, settle, static_of
from tl_tui.app import TlApp
from tl_tui.widgets.admin_screen import AdminScreen
from tl_tui.widgets.module_roles_log import ModuleRolesLog
from tl_tui.widgets.punch_log import PunchLogScreen


def empty_of(screen: Any) -> str:
    return static_of(screen, "#log-empty")


def punch_run(steps: Any, *, seed: bool = True) -> None:
    client = FakeClient()
    if seed:
        seed_punch(client)
    app = TlApp(client, scope=SCOPE, actor="user:kim")

    async def go(pilot: Pilot[Any]) -> None:
        await settle(pilot)
        app.action_punch()
        await settle(pilot)
        assert isinstance(app.screen, PunchLogScreen)
        await steps(pilot, app)

    run_pilot(app, go, size=(100, 40))


def test_a_log_with_no_records_says_so_and_offers_no_key_it_does_not_have() -> None:
    seen: dict[str, str] = {}

    async def steps(pilot: Pilot[Any], app: TlApp) -> None:
        seen["empty"] = empty_of(app.screen)
        seen["text"] = screen_text(app)

    punch_run(steps, seed=False)
    assert seen["empty"] == "No punch items yet."  # the punch log binds no key to add
    assert "No punch items yet." in seen["text"]


def test_a_typed_filter_that_matches_nothing_is_named_and_esc_clears_it() -> None:
    seen: list[str] = []

    async def steps(pilot: Pilot[Any], app: TlApp) -> None:
        await pilot.press("slash", *"zzzz")
        await settle(pilot)
        seen.append(empty_of(app.screen))
        await pilot.press("escape")  # clears the text
        await settle(pilot)
        seen.append(empty_of(app.screen))

    punch_run(steps)
    assert seen[0] == 'Nothing matches "zzzz". Esc clears the filter.'
    assert seen[1] == ""  # the rows are back


def test_server_side_chips_that_match_nothing_are_named_with_their_keys() -> None:
    seen: list[str] = []

    async def steps(pilot: Pilot[Any], app: TlApp) -> None:
        await pilot.press("s", "s", "s", "s")  # all, Open, Cleared, Verified, Void: stop on Void
        await settle(pilot)
        await pilot.press("m")  # mine: the fake's items have other assignees
        await settle(pilot)
        screen = app.screen
        assert isinstance(screen, PunchLogScreen)
        seen.append(empty_of(screen) if not screen.shown else "rows")
        await pilot.press("slash", *"zzzz")
        await settle(pilot)
        seen.append(empty_of(app.screen))  # the typed text comes first
        await pilot.press("escape")  # Esc clears the text, never a chip
        await settle(pilot)
        seen.append(empty_of(app.screen))

    punch_run(steps)
    assert seen[0].startswith("Nothing matches state ") and seen[0].endswith(
        ", mine. s or m changes it."
    )
    assert seen[1].startswith('Nothing matches "zzzz"')
    assert seen[2] == seen[0]  # the chips are still set after Esc


def test_the_empty_text_is_the_same_whether_records_are_missing_or_were_all_filtered_out() -> None:
    """The text reads what was typed and the chips only: never the records."""
    seen: dict[str, str] = {}

    async def typed(pilot: Pilot[Any], app: TlApp) -> None:
        await pilot.press("slash", *"zzzz")
        await settle(pilot)
        seen["with_rows"] = empty_of(app.screen)

    async def typed_none(pilot: Pilot[Any], app: TlApp) -> None:
        await pilot.press("slash", *"zzzz")
        await settle(pilot)
        seen["no_rows"] = empty_of(app.screen)

    punch_run(typed)
    punch_run(typed_none, seed=False)
    assert seen["with_rows"] == seen["no_rows"]


def grants_run(*, admin: bool) -> str:
    client = FakeClient()
    boss = client.seed_account("boss", roles=["admin", "user"], display_name="Boss B")
    client.me_account_id = boss.account_id
    app = TlApp(client, scope=SCOPE, actor="user:boss", is_admin=admin)
    out: list[str] = []

    async def go(pilot: Pilot[Any]) -> None:
        await settle(pilot)
        log = ModuleRolesLog(client, SCOPE, "user:boss")
        app.push_screen(log)
        await settle(pilot)
        assert not isinstance(app.screen, AdminScreen)
        out.append(empty_of(app.screen))

    run_pilot(app, go, size=(100, 40))
    return out[0]


def test_only_the_module_roles_log_names_a_key_and_only_to_an_admin() -> None:
    assert grants_run(admin=True) == "No module role grants yet. Press n to add one."
    assert grants_run(admin=False) == "No module role grants yet."


def test_nothing_is_said_before_the_rows_are_read() -> None:
    gate = threading.Event()
    client = FakeClient()
    real = client.list_punch_items

    def slow(*args: Any, **kwargs: Any) -> Any:
        gate.wait(10)
        return real(*args, **kwargs)

    client.list_punch_items = slow  # type: ignore[method-assign]
    app = TlApp(client, scope=SCOPE, actor="user:kim")
    seen: list[tuple[str, bool]] = []

    async def go(pilot: Pilot[Any]) -> None:
        await settle_short(pilot)
        app.action_punch()
        await pilot.pause()
        box = app.screen.query_one("#log-empty")
        seen.append((empty_of(app.screen), box.display))  # still reading
        gate.set()
        await settle(pilot)
        seen.append((empty_of(app.screen), box.display))

    run_pilot(app, go, size=(100, 40))
    assert seen[0] == ("", False)
    assert seen[1] == ("No punch items yet.", True)


async def settle_short(pilot: Pilot[Any]) -> None:
    await pilot.pause()


def test_the_other_logs_name_their_chips_with_the_key_that_changes_each() -> None:
    from tl_tui.widgets.intake_log import IntakeLogScreen
    from tl_tui.widgets.iwp_register import IwpRegisterScreen
    from tl_tui.widgets.package_log import PackageLogScreen
    from tl_tui.widgets.permit_log import PermitLogScreen
    from tl_tui.widgets.requisition_register import RequisitionLogScreen

    permit = object.__new__(PermitLogScreen)
    permit.state_filter, permit.type_filter, permit.area_filter, permit.mine = (
        "Open",
        None,
        "A1",
        True,
    )
    assert PermitLogScreen.chips(permit) == [("s", "state Open"), ("a", "area A1"), ("m", "mine")]
    iwp = object.__new__(IwpRegisterScreen)
    iwp.state_filter, iwp.discipline_filter, iwp.mine = None, "Civil", False
    assert IwpRegisterScreen.chips(iwp) == [("d", "discipline Civil")]
    req = object.__new__(RequisitionLogScreen)
    req.kind_filter, req.state_filter, req.mine = None, None, True
    assert RequisitionLogScreen.chips(req) == [("m", "mine")]
    intake = object.__new__(IntakeLogScreen)
    intake.state_filter = "New"
    assert IntakeLogScreen.chips(intake) == [("s", "state New")]
    package = object.__new__(PackageLogScreen)
    package.kind, package.constraints_only = "EWP", True
    assert PackageLogScreen.chips(package) == [("t", "type EWP"), ("c", "constraint sources")]


def test_a_failed_read_never_says_no_x_yet() -> None:
    client = FakeClient()
    seed_punch(client)
    real = client.list_punch_items
    fail = {"on": True}

    def maybe(*args: Any, **kwargs: Any) -> Any:
        if fail["on"]:
            raise ServiceError("down")
        return real(*args, **kwargs)

    client.list_punch_items = maybe  # type: ignore[method-assign]
    app = TlApp(client, scope=SCOPE, actor="user:kim")
    seen: list[str] = []

    async def go(pilot: Pilot[Any]) -> None:
        await settle(pilot)
        app.action_punch()
        await settle(pilot)
        seen.append(empty_of(app.screen))
        await pilot.press("slash", *"ab")  # a filter key refills the list: still not "empty"
        await settle(pilot)
        await pilot.press("escape")
        await settle(pilot)
        await pilot.press("ctrl+d")  # the display mode refills it too
        await settle(pilot)
        seen.append(empty_of(app.screen))
        seen.append(screen_text(app))
        fail["on"] = False
        await pilot.press("f5")
        await settle(pilot)
        seen.append(empty_of(app.screen))
        fail["on"] = True  # a reload failing after a good read says so too
        await pilot.press("f5")
        await settle(pilot)
        seen.append(empty_of(app.screen))

    run_pilot(app, go, size=(100, 40))
    assert seen[0] == seen[1] == "Could not read punch items. F5 retries."
    assert "No punch items yet" not in seen[2]
    assert seen[3] == ""
    assert seen[4] == "Could not read punch items. F5 retries."


def test_review_queue_chip_and_log_chips_are_named() -> None:
    from tl_tui.widgets.cwp_register import CwpRegisterScreen
    from tl_tui.widgets.receipt_log import ReceiptLogScreen
    from tl_tui.widgets.review_queue import ReviewQueueScreen
    from tl_tui.widgets.scaffold_register import ScaffoldLogScreen
    from tl_tui.widgets.tag_register import TagRegisterScreen
    from tl_tui.widgets.work_order_backlog import WorkOrderBacklogScreen

    wo = object.__new__(WorkOrderBacklogScreen)
    wo.state_filter, wo.mine = "Open", True
    assert WorkOrderBacklogScreen.chips(wo) == [("s", "state Open"), ("m", "mine")]
    sc = object.__new__(ScaffoldLogScreen)
    sc.state_filter, sc.overdue = None, True
    assert ScaffoldLogScreen.chips(sc) == [("o", "overdue")]
    cwp = object.__new__(CwpRegisterScreen)
    cwp.discipline_filter, cwp.state_filter = "Civil", None
    assert CwpRegisterScreen.chips(cwp) == [("d", "discipline Civil")]
    tag = object.__new__(TagRegisterScreen)
    tag.class_code, tag.violations_only = None, True
    assert TagRegisterScreen.chips(tag) == [("v", "violations only")]
    rec = object.__new__(ReceiptLogScreen)
    rec.open_only, rec.missing_mtr = True, True
    assert ReceiptLogScreen.chips(rec) == [("o", "open only"), ("m", "missing MTR")]
    rq = object.__new__(ReviewQueueScreen)
    rq.show_all = False
    assert ReviewQueueScreen.chips(rq) == [("s", "waiting for review")]


def test_domain_chips_and_things_follow_the_mode() -> None:
    from tl_tui.widgets.correspondence_screen import CorrespondenceScreen
    from tl_tui.widgets.domain_screen import DomainScreen

    dom = object.__new__(DomainScreen)
    dom.mode, dom.only_open, dom.narrow, dom.impact = "rfi", True, True, True
    assert DomainScreen.chips(dom) == [("o", "open only"), ("v", "overdue"), ("i", "impact")]
    dom.mode = "commercial"
    assert DomainScreen.chips(dom) == [("o", "open only"), ("v", "running or late")]
    dom.mode = "evidence"
    assert DomainScreen.chips(dom) == []
    client = FakeClient()
    app = TlApp(client, scope=SCOPE, actor="user:kim")

    async def go(pilot: Pilot[Any]) -> None:
        await settle(pilot)
        screen = CorrespondenceScreen(client, "P123", "user:kim", mode="register")
        app.push_screen(screen)
        await settle(pilot)
        screen.action_mode("clocks")
        assert screen.THINGS == "response clocks"  # set on the mode change, not on the empty text
        await settle(pilot)  # the reload the mode change started ends before the app does

    run_pilot(app, go, size=(100, 40))
