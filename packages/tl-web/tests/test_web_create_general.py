"""The general requisition form on the web (P2-VP1-T01c): ``RaiseRequisition``, ``variant=general``.

The row is the real ``CREATE_UI`` entry (``("RaiseRequisition", "general")``); nothing here
monkeypatches the table. The helpers (``send``, ``raised``, ``json_message``, ``req_world``) are
copies of the ones in ``test_web_create.py``, kept here so this file imports no other test module.
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from tl_tui.create_ui import CREATE_UI, CreateUi

P = "/web/p/P123"
NEW = f"{P}/new/RaiseRequisition"
LABEL = "Raise a general requisition"
RAISED = "Requisition.Raised"
SUBJECT = "Crane for the rack"
TYPES = ("crane_lift", "hot_work_support", "other")


@pytest.fixture
def req_world(req_world_ro: Any) -> Any:
    """One world for the module: every test counts events relative to its own start."""
    return req_world_ro


@pytest.fixture
def general() -> CreateUi:
    """The real row; asserting it is present keeps the tests honest about what they exercise."""
    row = CREATE_UI[("RaiseRequisition", "general")]
    assert row.label == LABEL
    return row


def good(rw: Any, **more: str) -> dict[str, str]:
    """What the general form posts."""
    return {
        "variant": "general", "subject": SUBJECT, "general_type": "hot_work_support",
        "need_by": "", "priority": "normal", "for_record_id": rw.iwp_key["open"], **more,
    }  # fmt: skip


def send(web: Any, path: str, data: dict[str, str] | None, **headers: str) -> Any:
    return web.client.post(path, data=data, headers=web.headers(**headers))


def raised(w: Any) -> list[dict[str, Any]]:
    return w.corr.rows("SELECT * FROM events WHERE event_type = :t ORDER BY seq", t=RAISED)


def json_message(rw: Any, who: str, body: dict[str, Any]) -> tuple[int, str]:
    """The JSON route's answer for the same body: status and ``message``."""
    sent = rw.world.api(who).post(
        "/commands/RaiseRequisition", json={"scope": "project:P123", **body}
    )
    return sent.status_code, str(sent.json().get("message", ""))


def general_body(rw: Any, **more: Any) -> dict[str, Any]:
    requisition = {
        "kind": "general", "subject": SUBJECT, "general_type": "hot_work_support",
        "need_by": None, "priority": "normal", **more,
    }  # fmt: skip
    return {"requisition": requisition, "for_record_id": rw.iwp["open"]}


# --- the form ---------------------------------------------------------------------------------


def test_the_form_shows_each_field_the_variant_and_the_hidden_csrf(
    req_world: Any, general: CreateUi, htmlkit: Any
) -> None:
    web = req_world.world.web("uma")
    response = send(web, f"{NEW}/form", {"variant": "general"})
    assert response.status_code == 200
    doc = htmlkit.parse(response.text)
    names = {"subject", "general_type", "need_by", "priority", "for_record_id"}
    assert set(doc.field_names()) == names | {"variant", "csrf"}
    assert {f.name for f in general.fields} == names
    for ident in ("f-subject", "f-general_type", "f-need_by", "f-priority", "f-for_record_id"):
        assert doc.by_id(ident) is not None, ident
    by_name = {n.attrs["name"]: n for n in doc.all() if n.attrs.get("name")}
    assert by_name["csrf"].attrs["value"] == web.csrf and by_name["csrf"].attrs["type"] == "hidden"
    assert by_name["variant"].attrs["value"] == "general"
    assert doc.by_id("f-need_by").attrs["type"] == "date"  # type: ignore[union-attr]
    assert doc.status() == ""  # a form, not a refusal


def test_the_type_choice_lists_exactly_the_three_codes_after_the_blank(
    req_world: Any, htmlkit: Any
) -> None:
    text = send(req_world.world.web("uma"), f"{NEW}/form", {"variant": "general"}).text
    select = htmlkit.parse(text).by_id("f-general_type")
    assert select is not None
    assert [o.attrs["value"] for o in select.find_all("option")] == ["", *TYPES]


# --- the happy path ---------------------------------------------------------------------------


def test_a_good_submit_writes_one_event_as_the_actor_and_asks_for_a_refresh(
    req_world: Any, general: CreateUi, htmlkit: Any
) -> None:
    w = req_world.world
    before = len(raised(w))
    response = send(w.web("uma"), NEW, good(req_world))
    assert response.status_code == 200 and response.headers["HX-Refresh"] == "true"
    assert htmlkit.parse(response.text).status() == f"{LABEL}: done"
    made = raised(w)[before:]
    assert len(made) == 1
    event = made[0]
    assert event["actor"] == "user:uma" and event["scope"] == "project:P123"
    assert '"requester":"user:uma"' in event["payload"]
    assert "hot_work_support" in event["payload"]
    assert req_world.iwp["open"] in event["payload"]  # the IWP's id, not its key


def test_a_posted_requester_changes_nothing(req_world: Any, general: CreateUi) -> None:
    w = req_world.world
    before = len(raised(w))
    response = send(w.web("uma"), NEW, good(req_world, requester="user:rob"))
    assert response.status_code == 200
    made = raised(w)[before:]
    assert len(made) == 1
    assert made[0]["actor"] == "user:uma"
    assert '"requester":"user:uma"' in made[0]["payload"]
    assert "user:rob" not in made[0]["payload"]


# --- refusals ---------------------------------------------------------------------------------


def test_a_type_that_is_not_a_choice_is_a_422_status_line_and_writes_nothing(
    req_world: Any, general: CreateUi, htmlkit: Any
) -> None:
    w = req_world.world
    before, events = len(raised(w)), w.events()
    response = send(w.web("uma"), NEW, good(req_world, general_type="nope"))
    assert response.status_code == 422
    assert htmlkit.parse(response.text).status().startswith("! ")
    assert response.headers["HX-Retarget"] == "#log-status"
    assert len(raised(w)) == before and w.events() == events


def test_a_missing_type_is_a_422_required(req_world: Any, general: CreateUi, htmlkit: Any) -> None:
    w = req_world.world
    before, events = len(raised(w)), w.events()
    data = good(req_world)
    del data["general_type"]
    response = send(w.web("uma"), NEW, data)
    assert response.status_code == 422
    assert htmlkit.parse(response.text).status() == "! Type is required"
    assert len(raised(w)) == before and w.events() == events


def test_a_bad_need_by_shows_the_json_routes_text_and_writes_nothing(
    req_world: Any, general: CreateUi, htmlkit: Any
) -> None:
    w = req_world.world
    before, events = len(raised(w)), w.events()
    shown = htmlkit.parse(send(w.web("uma"), NEW, good(req_world, need_by="02/11/2026")).text)
    status, message = json_message(req_world, "uma", general_body(req_world, need_by="02/11/2026"))
    assert status == 422 and message
    assert shown.status() == f"! {message.replace('body.', '')}"
    assert len(raised(w)) == before and w.events() == events


# --- the log -----------------------------------------------------------------------------------


def test_the_log_shows_the_new_subject_and_offers_the_general_button(
    req_world: Any, general: CreateUi, htmlkit: Any
) -> None:
    w = req_world.world
    web = w.web("uma")
    assert send(web, NEW, good(req_world, subject=SUBJECT + " (log)")).status_code == 200
    page = htmlkit.parse(web.client.get(f"{P}/requisitions").text)
    assert SUBJECT + " (log)" in page.visible_text()
    buttons = [n for n in page.all() if n.tag == "button" and "data-new" in n.attrs]
    general_buttons = [
        b for b in buttons if json.loads(b.attrs.get("hx-vals") or "{}") == {"variant": "general"}
    ]
    assert len(general_buttons) == 1
    button = general_buttons[0]
    assert button.within("log-actions") and button.attrs["data-new"] == "RaiseRequisition"
    assert button.text() == f"New {LABEL}"
    assert button.attrs["hx-post"] == f"{NEW}/form"
