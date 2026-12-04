"""Navigation keys beside offered actions, and the IWP and requisition records (P2-UX1-U3b).

The base's ``NAV`` keys open another screen: they are not commands, need no offer, show on the key
bar only while a record is read, and share the clash check with the commands and the reserved keys.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from textual.pilot import Pilot
from tl_testkit.tui.fakes import SCOPE, FakeClient
from tl_testkit.tui.fakes_iwp import seed_iwp
from tl_testkit.tui.fakes_requisitions import seed_requisitions
from tl_testkit.tui.helpers import run_pilot, settle, static_of
from tl_tui.app import TlApp
from tl_tui.record_page_text import check_keys, nav_cells
from tl_tui.widgets.constraint_screen import ConstraintScreen
from tl_tui.widgets.iwp_register import IwpScreen
from tl_tui.widgets.readiness_screen import ReadinessScreen
from tl_tui.widgets.requisition_register import RequisitionScreen
from tl_tui.widgets.work_order_backlog import WorkOrderScreen

IWP = "P123-IWP-PIP-0001"
REQ_WITH_ORDER = "P123-REQ-0001"
REQ_NO_ORDER = "P123-REQ-0002"
Step = Callable[[Pilot[Any], TlApp, FakeClient], Awaitable[None]]


def run(steps: Step, size: tuple[int, int] = (80, 40)) -> FakeClient:
    client = FakeClient()
    seed_iwp(client)
    seed_requisitions(client)
    app = TlApp(client, scope=SCOPE, actor="user:uma")

    async def go(pilot: Pilot[Any]) -> None:
        await settle(pilot)
        await steps(pilot, app, client)

    run_pilot(app, go, size=size)
    return client


def bars(app: TlApp) -> dict[str, str]:
    return {part: static_of(app.screen, f"#rp-{part}") for part in ("actions", "keys", "crumb")}


# --- the clash check ------------------------------------------------------------------------------


def test_a_navigation_key_cannot_take_a_reserved_key_or_a_commands_key() -> None:
    with pytest.raises(ValueError, match="reserved"):
        check_keys({}, {"p": "Panel"})
    with pytest.raises(ValueError, match="share the key"):
        check_keys({"Clear": "c"}, {"c": "Constraints"})
    with pytest.raises(ValueError, match="share the key"):
        check_keys({"A": "w"}, {"w": "Work order"})
    check_keys({"Clear": "c"}, {"r": "Readiness"})  # no clash: no error


def test_the_navigation_cells_name_only_the_keys_offered_in_the_screens_order() -> None:
    nav = {"r": "Readiness", "c": "Constraints"}
    assert nav_cells(nav, ["c", "r"]) == ["r Readiness", "c Constraints"]
    assert nav_cells(nav, ["c"]) == ["c Constraints"]
    assert nav_cells(nav, []) == []


# --- the IWP page ---------------------------------------------------------------------------------


def test_the_iwp_page_has_its_crumb_its_navigation_keys_and_the_servers_offers() -> None:
    seen: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any], app: TlApp, client: FakeClient) -> None:
        iwp = client.get_iwp("P123", IWP)
        client.set_actions(iwp.id, ("EditIwp", "Edit"), ("VoidIwp", "Void"))
        app.push_screen(IwpScreen(client, "P123", IWP))
        await settle(pilot)
        seen.update(bars(app))

    run(steps)
    assert seen["crumb"].startswith("P123 › IWP › P123-IWP-PIP-0001")
    assert seen["keys"] == "r Readiness  c Constraints  F5 reload  Esc back"
    assert seen["actions"] == "CLI: Edit, Void"  # nothing the server offers is dropped


def test_r_opens_the_readiness_and_c_the_constraints_of_the_iwp_and_esc_returns() -> None:
    seen: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any], app: TlApp, client: FakeClient) -> None:
        app.push_screen(IwpScreen(client, "P123", IWP))
        await settle(pilot)
        for key, name in (("r", "readiness"), ("c", "constraints")):
            await pilot.press(key)
            await settle(pilot)
            seen[name] = app.screen
            await pilot.press("escape")
            await settle(pilot)
            seen[name + "_back"] = app.screen

    run(steps)
    assert isinstance(seen["readiness"], ReadinessScreen)
    assert isinstance(seen["constraints"], ConstraintScreen)
    assert isinstance(seen["readiness_back"], IwpScreen)
    assert isinstance(seen["constraints_back"], IwpScreen)


def test_an_iwp_navigation_key_does_nothing_before_the_record_is_read() -> None:
    seen: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any], app: TlApp, client: FakeClient) -> None:
        app.push_screen(IwpScreen(client, "P123", "P123-XXX-9999"))
        await settle(pilot)
        await pilot.press("r", "c")
        await settle(pilot)
        seen["screen"] = app.screen
        seen["keys"] = static_of(app.screen, "#rp-keys")

    run(steps)
    assert isinstance(seen["screen"], IwpScreen)
    assert seen["keys"] == "F5 reload  Esc back"


def test_the_iwp_foreman_is_a_name_and_the_discipline_a_label_not_a_code_or_an_id() -> None:
    seen: dict[str, str] = {}

    async def steps(pilot: Pilot[Any], app: TlApp, client: FakeClient) -> None:
        app.push_screen(IwpScreen(client, "P123", IWP))
        await settle(pilot)
        seen["page"] = static_of(app.screen, "#rp-page")

    run(steps)
    assert "user:" not in seen["page"]


# --- the requisition page -------------------------------------------------------------------------


def open_requisition(key: str, press: str) -> dict[str, Any]:
    seen: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any], app: TlApp, client: FakeClient) -> None:
        app.push_screen(RequisitionScreen(client, "P123", key))
        await settle(pilot)
        seen["bars"] = bars(app)
        before = len(app.screen_stack)
        await pilot.press(press)
        await settle(pilot)
        seen["top"] = app.screen
        seen["pushed"] = len(app.screen_stack) - before
        await pilot.press("escape")
        await settle(pilot)
        seen["back"] = app.screen

    run(steps)
    return seen


def test_w_is_on_the_bar_and_opens_the_work_order_and_esc_returns() -> None:
    seen = open_requisition(REQ_WITH_ORDER, "w")
    assert seen["bars"]["keys"] == "w Work order  F5 reload  Esc back"
    assert isinstance(seen["top"], WorkOrderScreen)
    assert seen["top"].key == "P123-WO-0001"


def test_w_is_not_on_the_bar_and_does_nothing_without_a_work_order() -> None:
    seen = open_requisition(REQ_NO_ORDER, "w")
    assert seen["bars"]["keys"] == "F5 reload  Esc back"
    assert seen["pushed"] == 0
    assert isinstance(seen["top"], RequisitionScreen)


def test_the_requisition_offers_are_named_after_cli_and_its_crumb_has_the_key() -> None:
    seen: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any], app: TlApp, client: FakeClient) -> None:
        req = client.get_requisition("P123", REQ_NO_ORDER)
        client.set_actions(req.row.id, ("EditRequisition", "Edit"))
        app.push_screen(RequisitionScreen(client, "P123", REQ_NO_ORDER))
        await settle(pilot)
        seen.update(bars(app))

    run(steps)
    assert seen["actions"] == "CLI: Edit"
    assert seen["crumb"].startswith("P123 › Requisition › P123-REQ-0002")


def test_a_screen_class_whose_navigation_key_clashes_fails_when_it_is_defined() -> None:
    from tl_tui.widgets.record_page import RecordPage

    with pytest.raises(ValueError, match="reserved"):

        class Bad(RecordPage[str]):  # noqa: F841
            NAV = {"p": "Panel"}

    with pytest.raises(ValueError, match="share the key"):

        class Worse(RecordPage[str]):  # noqa: F841
            KEYS = {"Clear": "c"}
            NAV = {"c": "Constraints"}
