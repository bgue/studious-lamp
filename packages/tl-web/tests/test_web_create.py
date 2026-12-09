"""The create routes: ``POST /web/p/{project}/new/{command}[/form]`` (P2-VP1-S1).

The table holds the labour form of ``RaiseRequisition`` (T01a), ``labour_row`` in ``conftest.py``,
shared with the walk: the real row of ``CREATE_UI``. The ``labour`` fixture is
``monkeypatch.setitem(present.CREATE_UI, ("RaiseRequisition", "labor"), row)``, the one table the
routes and the log buttons read.

Order of refusals (module docstring of ``tl_web.create``): CSRF, then the one 404 page for a
command that is not a row (or a variant that is not, or a project id that is not one), then the
same 404 page for a person who holds no ``requisitions.view`` on the project, then the field
problems (422), then ``run_command``'s own refusals shown as the API's text.
"""

from __future__ import annotations

from typing import Any
from unittest import mock

import pytest
from tl_core.auth import module_roles
from tl_tui.create_ui import CreateUi
from tl_web import create, present
from tl_web.reads import WebReadClient

P = "/web/p/P123"
NEW = f"{P}/new/RaiseRequisition"
LABEL = "Raise a labour requisition"
RAISED = "Requisition.Raised"


@pytest.fixture
def req_world(req_world_ro: Any) -> Any:
    """One world for the module: every test counts events relative to its own start."""
    return req_world_ro


def good(rw: Any, **more: str) -> dict[str, str]:
    """What the labour form posts."""
    return {
        "variant": "labor", "subject": "Six pipefitters", "craft": "Pipefitter",
        "headcount": "6", "start_date": "2026-11-02", "end_date": "2026-11-13",
        "priority": "normal", "for_record_id": rw.iwp_key["open"], **more,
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


def labour_body(rw: Any, **more: Any) -> dict[str, Any]:
    requisition = {
        "kind": "labor", "subject": "Six pipefitters", "craft": "Pipefitter", "headcount": 6,
        "start_date": "2026-11-02", "end_date": "2026-11-13", "priority": "normal", **more,
    }  # fmt: skip
    return {"requisition": requisition, "for_record_id": rw.iwp["open"]}


# --- the form ---------------------------------------------------------------------------------


def test_the_form_shows_each_field_the_variant_and_the_hidden_csrf(
    req_world: Any, labour: CreateUi, htmlkit: Any
) -> None:
    w = req_world.world
    web = w.web("uma")
    response = send(web, f"{NEW}/form", {"variant": "labor"})
    assert response.status_code == 200
    doc = htmlkit.parse(response.text)
    # the hidden ``idempotency_key`` is new (P2-VP2 S9): one key per render, so a double submit
    # writes once
    assert set(doc.field_names()) == {f.name for f in labour.fields} | {
        "variant",
        "csrf",
        "idempotency_key",
    }
    by_name = {n.attrs["name"]: n for n in doc.all() if n.attrs.get("name")}
    assert by_name["idempotency_key"].attrs["type"] == "hidden"
    assert 1 <= len(by_name["idempotency_key"].attrs["value"]) <= 128
    assert by_name["csrf"].attrs["value"] == web.csrf and by_name["csrf"].attrs["type"] == "hidden"
    assert by_name["variant"].attrs["value"] == "labor"
    assert doc.by_id("f-headcount").attrs["inputmode"] == "decimal"  # type: ignore[union-attr]
    assert doc.by_id("f-headcount").attrs["type"] == "text"  # type: ignore[union-attr]  # not number
    assert doc.by_id("f-start_date").attrs["type"] == "date"  # type: ignore[union-attr]
    assert doc.by_id("f-end_date").attrs["type"] == "date"  # type: ignore[union-attr]
    assert doc.status() == ""  # a form, not a refusal
    form = next(n for n in doc.all() if n.tag == "form")
    assert form.attrs["hx-post"] == NEW and form.attrs["action"] == NEW


def test_the_record_field_offers_the_iwps_this_reader_may_read_as_key_dot_title(
    req_world: Any, labour: CreateUi, htmlkit: Any
) -> None:
    w = req_world.world
    for who, hidden_too in (("uma", False), ("ctl", True), ("boss", True)):
        doc = htmlkit.parse(send(w.web(who), f"{NEW}/form", {"variant": "labor"}).text)
        select = doc.by_id("f-for_record_id")
        options = [(o.attrs["value"], o.text()) for o in select.find_all("option")]  # type: ignore[union-attr]
        want = [("", "Choose")]
        for name in ("open", "other", *(("hidden",) if hidden_too else ())):
            want.append((req_world.iwp_key[name], f"{req_world.iwp_key[name]} · IWP {name}"))
        assert options == want, who


def test_the_priority_choice_starts_on_its_default(
    req_world: Any, labour: CreateUi, htmlkit: Any
) -> None:
    doc = htmlkit.parse(send(req_world.world.web("uma"), f"{NEW}/form", {"variant": "labor"}).text)
    chosen = [
        o.attrs["value"]
        for o in doc.by_id("f-priority").find_all("option")
        if "selected" in o.attrs
    ]  # type: ignore[union-attr]
    assert chosen == ["normal"]


# --- the happy path ---------------------------------------------------------------------------


def test_a_good_submit_writes_one_event_as_the_actor_and_asks_for_a_refresh(
    req_world: Any, labour: CreateUi, htmlkit: Any
) -> None:
    w = req_world.world
    before = len(raised(w))
    web = w.web("uma")
    response = send(web, NEW, good(req_world))
    assert response.status_code == 200 and response.headers["HX-Refresh"] == "true"
    assert htmlkit.parse(response.text).status() == f"{LABEL}: done"  # not a refusal: no "! "
    made = raised(w)[before:]
    assert len(made) == 1
    event = made[0]
    assert event["actor"] == "user:uma" and event["scope"] == "project:P123"
    assert '"requester":"user:uma"' in event["payload"]
    assert req_world.iwp["open"] in event["payload"]  # the record's id, not its key


def test_a_blank_optional_record_is_a_requisition_for_nothing(
    req_world: Any, labour: CreateUi
) -> None:
    w = req_world.world
    before = len(raised(w))
    response = send(w.web("uma"), NEW, good(req_world, for_record_id=""))
    assert response.status_code == 200 and len(raised(w)) == before + 1
    assert '"for_record_id":null' in raised(w)[-1]["payload"]


def test_a_posted_requester_or_any_name_not_in_the_row_changes_nothing(
    req_world: Any, labour: CreateUi
) -> None:
    w = req_world.world
    before = len(raised(w))
    extras = {
        "requester": "user:rob", "actor": "user:rob", "source": "api", "scope": "company",
        "stream_id": "01J000000000000000000000", "idempotency_key": "k", "intent": "x",
        "expected_version": "9", "hash": "00",
    }  # fmt: skip
    response = send(w.web("uma"), NEW, good(req_world, **extras))
    assert response.status_code == 200
    made = raised(w)[before:]
    assert len(made) == 1
    assert made[0]["actor"] == "user:uma" and made[0]["scope"] == "project:P123"
    assert '"requester":"user:uma"' in made[0]["payload"]
    assert "user:rob" not in made[0]["payload"]


def test_a_double_submit_with_one_key_makes_one_requisition_and_two_keys_make_two(
    req_world: Any, labour: CreateUi
) -> None:
    """P2-VP2 S9 flips the old pin (the route offered no key): the same key is one write, the
    header wins over the hidden field, and a second key is a second record."""
    w = req_world.world
    before = len(raised(w))
    web = w.web("uma")
    for _ in range(2):
        response = send(web, NEW, good(req_world, idempotency_key="same"))
        assert response.status_code == 200 and response.headers["HX-Refresh"] == "true"
    assert len(raised(w)) == before + 1
    send(web, NEW, good(req_world, idempotency_key="same"), **{"Idempotency-Key": "other"})
    assert len(raised(w)) == before + 2  # the header won: a new key, a new record
    send(web, NEW, good(req_world, idempotency_key="other"))
    assert len(raised(w)) == before + 2  # and it is remembered


# --- refusals: (d) field problems and (e) the command's own -----------------------------------


@pytest.mark.parametrize(
    ("change", "text"),
    [
        ({"subject": ""}, "Subject is required"),
        ({"craft": "  "}, "Craft is required"),
        ({"headcount": ""}, "Headcount is required"),
        ({"start_date": ""}, "Start date is required"),
        ({"start_date": "02/11/2026"}, "Start date: write the date as YYYY-MM-DD"),
        ({"end_date": "2026-13-45"}, "End date: write the date as YYYY-MM-DD"),
        ({"end_date": "20261113"}, "End date: write the date as YYYY-MM-DD"),
        ({"priority": "asap"}, "Priority: choose low, normal, high, urgent"),
        ({"for_record_id": "P123-IWP-PIP-9999"}, "For: choose one of the listed records"),
    ],
)
def test_a_field_problem_is_a_422_status_line_and_writes_nothing(
    req_world: Any, labour: CreateUi, htmlkit: Any, change: dict[str, str], text: str
) -> None:
    w = req_world.world
    before, events = len(raised(w)), w.events()
    response = send(w.web("uma"), NEW, good(req_world, **change))
    assert response.status_code == 422
    assert htmlkit.parse(response.text).status() == f"! {text}"
    assert response.headers["HX-Retarget"] == "#log-status"
    assert len(raised(w)) == before and w.events() == events


def test_a_posted_priority_is_the_default_when_left_out(req_world: Any, labour: CreateUi) -> None:
    w = req_world.world
    data = good(req_world)
    del data["priority"]
    response = send(w.web("uma"), NEW, data)
    assert response.status_code == 200
    assert '"priority":"normal"' in raised(w)[-1]["payload"]


def test_a_command_model_refusal_shows_the_text_the_json_route_gives(
    req_world: Any, labour: CreateUi, htmlkit: Any
) -> None:
    """Headcount 0: the model's own bound. The text is ``tl_api.errors.body_for``'s; FastAPI adds
    the location prefix ``body.`` on the JSON route only, so the compared text drops that."""
    w = req_world.world
    before = len(raised(w))
    web = w.web("uma")
    shown = htmlkit.parse(send(web, NEW, good(req_world, headcount="0")).text).status()
    status, message = json_message(req_world, "uma", labour_body(req_world, headcount=0))
    assert status == 422 and shown.startswith("! ")
    assert shown[2:] == message.replace("body.", "") != ""
    assert "headcount" in shown and "greater than or equal to 1" in shown
    assert len(raised(w)) == before


@pytest.mark.parametrize("headcount", ["6,5", "six", "6 people", "-1", "501", "6.5"])
def test_a_number_is_never_trusted_from_the_browser_the_model_refuses_it(
    req_world: Any, labour: CreateUi, htmlkit: Any, headcount: str
) -> None:
    w = req_world.world
    before = len(raised(w))
    response = send(w.web("uma"), NEW, good(req_world, headcount=headcount))
    assert response.status_code == 422
    assert htmlkit.parse(response.text).status().startswith("! requisition.labor.headcount:")
    assert len(raised(w)) == before


def test_the_end_before_the_start_is_the_commands_own_refusal_not_a_422_of_the_route(
    req_world: Any, labour: CreateUi, htmlkit: Any
) -> None:
    w = req_world.world
    before = len(raised(w))
    web = w.web("uma")
    shown = send(web, NEW, good(req_world, start_date="2026-11-13", end_date="2026-11-02"))
    status, message = json_message(
        req_world, "uma", labour_body(req_world, start_date="2026-11-13", end_date="2026-11-02")
    )
    assert shown.status_code == status and status >= 400
    assert htmlkit.parse(shown.text).status() == f"! {message}"
    assert len(raised(w)) == before


# --- (b) one 404 page, (c) the same one -------------------------------------------------------


def not_found(web: Any) -> Any:
    return web.client.post(f"{P}/new/NoSuchCommand", headers=web.headers())


BAD_B = [
    ("unknown command", f"{P}/new/NoSuchCommand", {"variant": "labor"}),
    ("a command not in the table", f"{P}/new/ApproveRequisition", {"variant": "labor"}),
    ("a command that is not one", f"{P}/new/not-a-command", {"variant": "labor"}),
    ("unknown variant", NEW, {"variant": "material"}),
    ("no variant", NEW, {}),
    ("bad project id", "/web/p/-bad/new/RaiseRequisition", {"variant": "labor"}),
    ("bad project id (dot)", "/web/p/.x/new/RaiseRequisition", {"variant": "labor"}),
]


@pytest.mark.parametrize("suffix", ["", "/form"])
def test_b_everything_that_is_not_a_row_is_the_one_404_page_byte_for_byte(
    req_world: Any, labour: CreateUi, htmlkit: Any, suffix: str
) -> None:
    w = req_world.world
    web = w.web("uma")
    events = w.events()
    answers = [send(web, f"{path}{suffix}", data) for _, path, data in BAD_B]
    assert {a.status_code for a in answers} == {404}
    assert (
        len({a.content for a in answers}) == 1
        and len({tuple(sorted(a.headers.items())) for a in answers}) == 1
    )
    page = htmlkit.parse(answers[0].text)
    assert "Not found" in page.visible_text() and "HX-Retarget" not in answers[0].headers
    assert w.events() == events


def test_b_the_404_of_a_row_less_command_is_the_generic_404_of_the_web(
    req_world: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(present, "CREATE_UI", {})  # no row at all
    w = req_world.world
    web = w.web("uma")
    bare = send(web, f"{P}/new/RaiseRequisition", {"variant": "labor"})
    generic = web.client.get(f"{P}/nowhere")
    assert bare.status_code == generic.status_code == 404
    assert bare.content == generic.content


def test_a_command_the_table_names_but_no_module_declares_is_the_404_page(
    req_world: Any, monkeypatch: pytest.MonkeyPatch, labour_row: CreateUi
) -> None:
    row = labour_row
    ghost = CreateUi(**{**row.__dict__, "command": "GhostCommand"})
    monkeypatch.setitem(present.CREATE_UI, ("GhostCommand", ""), ghost)  # type: ignore[arg-type]
    w = req_world.world
    web = w.web("uma")
    for suffix in ("", "/form"):
        answer = web.client.post(f"{P}/new/GhostCommand{suffix}", headers=web.headers())
        assert answer.status_code == 404
        assert answer.content == web.client.get(f"{P}/nowhere").content


@pytest.fixture
def vic_has_no_word(monkeypatch: pytest.MonkeyPatch) -> None:
    """``vic`` holds no ``requisitions.view`` (every account role derives ``user``; the API walk
    does the same, ``test_api_requisitions``): the word check says no for him only."""
    real = module_roles.holds_word

    def without_word(conn: Any, holder: Any, **kwargs: Any) -> bool:
        return False if holder.actor == "user:vic" else real(conn, holder, **kwargs)

    monkeypatch.setattr(module_roles, "holds_word", without_word)


@pytest.mark.parametrize("suffix", ["", "/form"])
def test_c_a_person_without_the_view_word_gets_the_same_404_page_and_no_read_is_made(
    req_world: Any, labour: CreateUi, vic_has_no_word: None, suffix: str
) -> None:
    w = req_world.world
    vic, uma = w.web("vic"), w.web("uma")
    events = w.events()
    boom = mock.Mock(side_effect=AssertionError("a read ran for a person without the word"))
    with (
        mock.patch.object(WebReadClient, "list_iwps", boom),
        mock.patch.object(WebReadClient, "list_cwps", boom),
    ):
        refused = send(vic, f"{NEW}{suffix}", good(req_world))
    missing = send(
        vic, f"{P}/new/NoSuchCommand{suffix}", good(req_world)
    )  # same session: same token
    assert refused.status_code == missing.status_code == 404
    assert refused.content == missing.content
    ignore = {"date", "set-cookie"}
    assert {k: v for k, v in refused.headers.items() if k not in ignore} == {
        k: v for k, v in missing.headers.items() if k not in ignore
    }
    assert not boom.called and w.events() == events
    # the word is the only difference: uma runs the same request
    assert send(uma, f"{NEW}{suffix}", good(req_world)).status_code == 200


def test_view_but_not_raise_may_open_the_form_and_the_submit_shows_the_apis_403_text(
    req_world: Any, labour: CreateUi, htmlkit: Any
) -> None:
    """Pinned: the form route holds the view word only, the command's own word is checked by
    ``run_command`` when it runs. A reader (``vera``: ``viewer`` by a grant) sees the form, and a
    submit is the API's 403 text, with nothing written."""
    w = req_world.world
    vera = w.web("vera")
    form = send(vera, f"{NEW}/form", {"variant": "labor"})
    assert form.status_code == 200 and "f-subject" in form.text
    before, events = len(raised(w)), w.events()
    shown = send(vera, NEW, good(req_world))
    status, message = json_message(req_world, "vera", labour_body(req_world))
    assert status == 403 and shown.status_code == 403
    assert htmlkit.parse(shown.text).status() == f"! {message}"
    assert "requisitions" in message and "access word" in message
    assert len(raised(w)) == before and w.events() == events


# --- CSRF on both routes ----------------------------------------------------------------------


@pytest.mark.parametrize("suffix", ["", "/form"])
def test_csrf_refuses_with_one_body_and_writes_nothing(
    req_world: Any, labour: CreateUi, k: Any, suffix: str
) -> None:
    w = req_world.world
    me, other = w.web("uma"), w.web("rob")
    events = w.events()
    own = {"Origin": k.OWN}
    data = good(req_world)
    attempts = {
        "no token": dict(headers=own, data=data),
        "wrong token": dict(headers=own, data={**data, "csrf": "nope"}),
        "wrong header token": dict(headers={**own, "X-CSRF-Token": "nope"}, data=data),
        "another session": dict(headers=own, data={**data, "csrf": other.csrf}),
        "another session, header": dict(headers={**own, "X-CSRF-Token": other.csrf}, data=data),
        "foreign Origin": dict(
            headers={"Origin": "http://evil.example", "X-CSRF-Token": me.csrf}, data=data
        ),
        "null Origin": dict(headers={"Origin": "null", "X-CSRF-Token": me.csrf}, data=data),
        "no Origin, no Referer": dict(headers={"X-CSRF-Token": me.csrf}, data=data),
    }
    bodies = set()
    for what, kwargs in attempts.items():
        response = me.client.post(f"{NEW}{suffix}", **kwargs)
        assert response.status_code == 403, what
        assert response.json()["error"] == "csrf_refused", what
        bodies.add(response.content)
    assert len(bodies) == 1
    assert w.events() == events
    # the right token and own origin: the route answers (200 for both routes)
    assert me.client.post(f"{NEW}{suffix}", data=data, headers=me.headers()).status_code == 200


def test_the_csrf_check_comes_before_the_404(req_world: Any, k: Any) -> None:
    """A command that is not a row: with no token it is 403, with the token it is 404."""
    web = req_world.world.web("uma")
    bare = web.client.post(f"{P}/new/NoSuchCommand", headers={"Origin": k.OWN})
    assert bare.status_code == 403 and bare.json()["error"] == "csrf_refused"
    assert web.client.post(f"{P}/new/NoSuchCommand", headers=web.headers()).status_code == 404


def test_both_routes_are_post_only(req_world: Any, labour: CreateUi) -> None:
    web = req_world.world.web("uma")
    for path in (NEW, f"{NEW}/form"):
        assert web.client.get(path).status_code in (404, 405)


# --- the log pages offer the form -------------------------------------------------------------


def test_the_requisition_log_offers_a_button_inside_log_actions_and_the_regions_do_not_move(
    req_world: Any, labour: CreateUi, htmlkit: Any
) -> None:
    w = req_world.world
    web = w.web("uma")
    page = htmlkit.parse(web.client.get(f"{P}/requisitions").text)
    assert page.regions() == list(htmlkit.LOG_REGIONS)
    buttons = [n for n in page.all() if n.tag == "button" and "data-new" in n.attrs]
    assert len(buttons) == 1
    button = buttons[0]
    assert button.within("log-actions") and button.attrs["data-new"] == "RaiseRequisition"
    assert button.text() == f"New {LABEL}"
    assert button.attrs["hx-post"] == f"{NEW}/form"
    assert button.attrs["hx-target"] == "#log-panel"
    import json

    assert json.loads(button.attrs["hx-vals"]) == {"variant": "labor"}
    assert page.commands() == []  # the bar's own buttons are the row actions: none here
    # the panel partial puts the bar back out of band: the button stays when a row is picked
    panel = htmlkit.parse(web.client.get(f"{P}/requisitions/panel/{req_world.req['open']}").text)
    bar = panel.by_id("log-actions")
    assert bar is not None and bar.find("button", **{"data-new": "RaiseRequisition"}) is not None


def test_other_logs_and_an_empty_table_offer_no_button(
    req_world: Any, labour: CreateUi, htmlkit: Any
) -> None:
    web = req_world.world.web("uma")
    for slug in ("rfis", "work-orders", "iwps"):
        page = htmlkit.parse(web.client.get(f"{P}/{slug}").text)
        assert [n for n in page.all() if "data-new" in n.attrs] == [], slug


def test_with_no_row_the_requisition_log_has_no_button(
    req_world: Any, htmlkit: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(present, "CREATE_UI", {})  # no row at all
    page = htmlkit.parse(req_world.world.web("uma").client.get(f"{P}/requisitions").text)
    assert [n for n in page.all() if "data-new" in n.attrs] == []
    assert page.regions() == list(htmlkit.LOG_REGIONS)


def test_every_record_type_of_a_row_has_an_option_read(labour_row: CreateUi) -> None:
    types = {
        t
        for row in {**present.CREATE_UI, ("RaiseRequisition", "labor"): labour_row}.values()
        for f in row.fields
        for t in f.record_types
    }
    assert types and types <= set(create.OPTION_READS)
    for read in create.OPTION_READS.values():
        assert callable(getattr(WebReadClient, read))
