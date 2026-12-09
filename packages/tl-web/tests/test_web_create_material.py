"""The material requisition form on the web (P2-VP1-T01b): the real ``CREATE_UI`` row, one line.

No test here touches the table: the row ``("RaiseRequisition", "material")`` is read as it ships.
The helpers are copied from ``test_web_create.py`` (a test module cannot import a sibling).
"""

from __future__ import annotations

import json
from typing import Any

import pytest

P = "/web/p/P123"
NEW = f"{P}/new/RaiseRequisition"
LABEL = "Raise a material requisition"
RAISED = "Requisition.Raised"
SUBJECT = "Pipe, 2 in"


@pytest.fixture
def req_world(req_world_ro: Any) -> Any:
    """One world for the module: every test counts events relative to its own start."""
    return req_world_ro


@pytest.fixture(scope="module")
def item_id(req_world_ro: Any) -> str:
    """A project item the handler accepts (made once: the key is unique in the module's world)."""
    return str(req_world_ro.reqs.record("materials.ProjectItem", "ITEM-WEB-1"))


def good(item: str, **more: str) -> dict[str, str]:
    """What the material form posts."""
    return {
        "variant": "material", "subject": SUBJECT, "item_id": item, "qty": "2.5", "uom": "m",
        "need_by": "", "priority": "normal", "for_record_id": "", **more,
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


def material_body(item: str, **more: Any) -> dict[str, Any]:
    requisition = {
        "kind": "material", "subject": SUBJECT, "priority": "normal",
        "lines": [{"item_id": item, "qty": "2.5", "uom": "m"}], **more,
    }  # fmt: skip
    return {"requisition": requisition, "for_record_id": None}


# --- the form ---------------------------------------------------------------------------------


def test_the_form_shows_each_field_the_variant_and_the_hidden_csrf(
    req_world: Any, htmlkit: Any
) -> None:
    web = req_world.world.web("uma")
    response = send(web, f"{NEW}/form", {"variant": "material"})
    assert response.status_code == 200
    doc = htmlkit.parse(response.text)
    names = {"subject", "item_id", "qty", "uom", "need_by", "priority", "for_record_id"}
    assert set(doc.field_names()) == names | {
        "variant",
        "csrf",
        "idempotency_key",
    }  # P2-VP2 S9: the hidden key
    by_name = {n.attrs["name"]: n for n in doc.all() if n.attrs.get("name")}
    assert by_name["csrf"].attrs["value"] == web.csrf and by_name["csrf"].attrs["type"] == "hidden"
    assert by_name["variant"].attrs["value"] == "material"
    assert doc.by_id("f-qty").attrs["inputmode"] == "decimal"  # type: ignore[union-attr]
    assert doc.by_id("f-qty").attrs["type"] == "text"  # type: ignore[union-attr]  # not number
    assert doc.by_id("f-need_by").attrs["type"] == "date"  # type: ignore[union-attr]
    assert doc.status() == ""  # a form, not a refusal


# --- the happy path ---------------------------------------------------------------------------


def test_a_good_submit_writes_one_event_as_the_actor_and_asks_for_a_refresh(
    req_world: Any, item_id: str, htmlkit: Any
) -> None:
    w = req_world.world
    before = len(raised(w))
    web = w.web("uma")
    response = send(web, NEW, good(item_id))
    assert response.status_code == 200 and response.headers["HX-Refresh"] == "true"
    assert htmlkit.parse(response.text).status() == f"{LABEL}: done"  # not a refusal: no "! "
    made = raised(w)[before:]
    assert len(made) == 1
    event = made[0]
    assert event["actor"] == "user:uma" and event["scope"] == "project:P123"
    payload = event["payload"]
    assert '"requester":"user:uma"' in payload
    assert item_id in payload and '"2.5"' in payload and '"m"' in payload


def test_a_posted_requester_changes_nothing(req_world: Any, item_id: str) -> None:
    w = req_world.world
    before = len(raised(w))
    response = send(w.web("uma"), NEW, good(item_id, requester="user:rob", actor="user:rob"))
    assert response.status_code == 200
    made = raised(w)[before:]
    assert len(made) == 1
    assert made[0]["actor"] == "user:uma"
    assert '"requester":"user:uma"' in made[0]["payload"]
    assert "user:rob" not in made[0]["payload"]


# --- refusals ---------------------------------------------------------------------------------


def test_an_item_id_that_does_not_exist_is_the_json_routes_text_and_writes_nothing(
    req_world: Any, htmlkit: Any
) -> None:
    w = req_world.world
    before = len(raised(w))
    missing = "ITEM-MISSING-9999"
    shown = htmlkit.parse(send(w.web("uma"), NEW, good(missing)).text).status()
    status, message = json_message(req_world, "uma", material_body(missing))
    assert status == 422 and shown.startswith("! ")
    assert shown[2:] == message.replace("body.", "") != ""
    assert len(raised(w)) == before


@pytest.mark.parametrize(
    ("change", "text"),
    [
        ({"qty": "2,5"}, "! "),
        ({"qty": "-1"}, "! "),
        ({"uom": ""}, "! Unit is required"),
        ({"subject": ""}, "! Subject is required"),
    ],
)
def test_a_bad_quantity_unit_or_subject_is_a_refusal_line_and_writes_nothing(
    req_world: Any, item_id: str, htmlkit: Any, change: dict[str, str], text: str
) -> None:
    w = req_world.world
    before, events = len(raised(w)), w.events()
    response = send(w.web("uma"), NEW, good(item_id, **change))
    assert response.status_code == 422
    status_line = htmlkit.parse(response.text).status()
    assert status_line.startswith(text) and status_line.startswith("! ")
    assert len(raised(w)) == before and w.events() == events


# --- the log offers the form ------------------------------------------------------------------


def test_the_log_shows_the_new_subject_and_offers_the_material_button(
    req_world: Any, item_id: str, htmlkit: Any
) -> None:
    w = req_world.world
    web = w.web("uma")
    assert send(web, NEW, good(item_id, subject="Valve, 4 in")).status_code == 200
    page = htmlkit.parse(web.client.get(f"{P}/requisitions").text)
    assert "Valve, 4 in" in web.client.get(f"{P}/requisitions").text
    buttons = [
        n for n in page.all()
        if n.tag == "button" and n.attrs.get("data-new") == "RaiseRequisition"
        and json.loads(n.attrs.get("hx-vals", "{}")) == {"variant": "material"}
    ]  # fmt: skip
    assert len(buttons) == 1
    button = buttons[0]
    assert button.within("log-actions")
    assert button.text() == f"New {LABEL}"
