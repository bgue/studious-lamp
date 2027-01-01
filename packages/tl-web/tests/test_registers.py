"""The registers of the kit modules on the web: ``/web/p/{project}/registers/{slug}`` (P2-KIT-S10).

Scaffold is the register. The ledger is built with the commands of ``scaffold_world``; the pages are
asked through the app, signed in as a person. ``uma`` raises and works scaffolds, ``sue`` also tags
them green, ``dora`` reads restricted records and ``vera`` views only. Every account reads scaffold,
so "without the word" is a declaration whose view word is the controller's (``gated``).
A second register, declared here over the scaffold requests, shows nothing is scaffold's own.
"""

from __future__ import annotations

import csv
import io
import json
import os
import re
import shutil
import subprocess
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from html import unescape
from pathlib import Path
from typing import Any

import pytest
import uvicorn
from fastapi.testclient import TestClient
from sqlalchemy import text
from tl_adapters.backend import open_backend
from tl_adapters.db import create_schema, open_uow
from tl_api.app import create_app
from tl_api.settings import ApiSettings
from tl_api.tokens import TokenStore
from tl_core.auth import accounts
from tl_core.kit import reads
from tl_core.kit.registry import find_register
from tl_core.modules import load_modules, use_modules
from tl_core.services.commands import Command
from tl_schema.kit.ir import ColumnIR, FilterIR, Hidden, KitModule, ListIR, RecordIR, Term
from tl_testkit.scaffold.scaffold_world import PASSWORD, World
from tl_testkit.subjects import fill_subjects
from tl_tui import kit_ui
from tl_tui.action_ui import ActionUi, FormField
from tl_web import actions as web_actions
from tl_web.pages import registers as page_module
from tl_web.reads import WebReadClient

P = "P123"
LOG = f"/web/p/{P}/registers/scaffolds"
OWN = "http://127.0.0.1"
NOT_OFFERED = web_actions.NOT_OFFERED


@dataclass
class Site:
    app: Any
    world: World
    k: Any
    htmlkit: Any

    def person(self, name: str) -> Person:
        client = TestClient(self.app, base_url=OWN, follow_redirects=False)
        answer = client.post(
            "/web/sign-in",
            data={"username": name, "password": PASSWORD},
            headers={"Origin": OWN},
        )
        token = answer.headers["set-cookie"].split(";")[0].partition("=")[2]
        client.headers["Cookie"] = f"tl_session={token}"
        return Person(client, self.k.expected_csrf(token), self.htmlkit)

    def key(self, record: str) -> str:
        return str(self.world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=record))

    def events(self) -> int:
        return self.world.count()


@dataclass
class Person:
    client: TestClient
    csrf: str
    htmlkit: Any

    def get(self, url: str, **kwargs: Any) -> Any:
        return self.client.get(url, **kwargs)

    def post(self, url: str, data: dict[str, str] | None = None, *, csrf: bool = True) -> Any:
        headers = {"Origin": OWN}
        if csrf:
            headers["X-CSRF-Token"] = self.csrf
        return self.client.post(url, data=data or {}, headers=headers)

    def doc(self, url: str, **kwargs: Any) -> Any:
        answer = self.get(url, **kwargs)
        assert answer.status_code == 200, (url, answer.status_code, answer.text)
        return self.htmlkit.parse(answer.text)


def _site(tmp_path: Path, k: Any, htmlkit: Any) -> Iterator[Site]:
    db = tmp_path / "kit.db"
    create_schema(db)
    world = World(db)
    world.people()
    factory = open_backend(db)
    tokens = tmp_path / "tokens.json"
    app = create_app(
        factory,
        settings=ApiSettings(db_path=db, tokens_path=tokens),
        tokens=TokenStore(tokens),
    )
    try:
        yield Site(app, world, k, htmlkit)
    finally:
        factory.close()


@pytest.fixture
def site(tmp_path: Path, k: Any, htmlkit: Any) -> Iterator[Site]:
    yield from _site(tmp_path, k, htmlkit)


def keys_of(doc: Any) -> list[str]:
    return [r.get("data-number") for r in doc.log_rows()]


def buttons(doc: Any, where: str = "log-actions") -> dict[str, Any]:
    """The action buttons by command."""
    found = doc.root.find(id=where)
    assert found is not None
    return {b.get("data-command"): b for b in found.find_all("button") if b.get("data-command")}


def said(answer: Any) -> str:
    """The words of a status fragment (or of any answer)."""
    return unescape(re.sub(r"<[^>]+>", " ", answer.text)).strip()


def options(doc: Any, name: str) -> list[tuple[str, str]]:
    select = doc.root.find("select", name=name)
    assert select is not None, name
    return [(o.get("value"), o.text()) for o in select.find_all("option")]


def set_due(site: Site, record: str, day: str) -> None:
    with open_uow(site.world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_scaffold_scaffold SET next_due_on = :d WHERE id = :i"),
            {"d": day, "i": record},
        )


def act(person: Person, record: str, command: str, data: dict[str, str] | None = None) -> Any:
    """Press the record page's button of ``command`` and send what its form asks."""
    page = person.doc(f"/web/p/{P}/records/{record}")
    button = buttons(page).get(command)
    assert button is not None, (command, sorted(buttons(page)))
    if button.get("hx-get"):
        form = person.doc(button.get("hx-get"))
        element = form.root.find("form")
        assert element is not None
        return person.post(element.get("hx-post"), data or {})
    return person.post(button.get("hx-post"), data or {})


# --- the log ----------------------------------------------------------------------------------


def test_the_log_has_the_seven_regions_and_the_cells_of_kit_ui(site: Site) -> None:
    first = site.world.register()
    second = site.world.advance(site.world.register(), "In Use")
    doc = site.person("uma").doc(LOG)
    assert doc.regions() == list(site.htmlkit.LOG_REGIONS)
    assert keys_of(doc) == [site.key(first), site.key(second)]
    register = register_of()
    headers = doc.headers("log-table")
    assert headers and set(headers) <= set(kit_ui.columns(register))
    assert "In Use" in doc.rows("log-table")[1]
    assert doc.status() == "2 scaffolds: 1 Requested, 1 In Use"
    assert [a.text() for a in doc.root.find(id="registers").find_all("a")] == [
        "Crews",
        "Systems",
        "Issues",
        "Instruments",
        "Scaffolds",
        "Technical items",
    ]


def register_of() -> Any:
    found = find_register("scaffolds")
    assert found is not None
    return found


def test_each_list_and_filter_narrows_and_stays_in_the_links(site: Site) -> None:
    fresh = site.world.register()
    green = site.world.advance(site.world.register(), "In Use")
    due = site.world.advance(site.world.register(), "In Use")
    set_due(site, due, "2026-01-01")
    uma = site.person("uma")
    everything = [site.key(r) for r in (fresh, green, due)]
    assert keys_of(uma.doc(LOG)) == everything
    assert keys_of(uma.doc(LOG, params={"list": "due"})) == [site.key(due)]
    assert keys_of(uma.doc(LOG, params={"f_state": "In Use"})) == everything[1:]
    assert keys_of(uma.doc(LOG, params={"f_tag": "green"})) == everything[1:]
    assert keys_of(uma.doc(LOG, params={"f_overdue": "true"})) == [site.key(due)]
    # what the declaration does not know is as absent
    for params in ({"list": "nope"}, {"f_state": "nope"}, {"f_overdue": "x"}, {"f_no": "1"}):
        assert keys_of(uma.doc(LOG, params=params)) == everything, params
    narrowed = uma.doc(LOG, params={"f_state": "In Use", "list": "due"})
    assert keys_of(narrowed) == [site.key(due)]
    assert "state In Use" in narrowed.status()
    panel = narrowed.log_rows()[0].get("hx-get")
    assert "list=due" in panel and "f_state=In+Use" in panel
    assert uma.get(panel).status_code == 200
    selected = [o for o in narrowed.root.find_all("option") if "selected" in o.attrs]
    assert [o.get("value") for o in selected] == ["due", "In Use"]
    assert keys_of(uma.doc(LOG, params={"q": site.key(green)})) == [site.key(green)]


def test_the_panel_shows_every_child_row_newest_included(site: Site) -> None:
    made = site.world.advance(site.world.register(), "Erecting")
    for n in range(5):
        site.world.call(
            "uma", "InspectScaffold", scaffold=made, result="conditional", note=f"look {n}"
        )
    doc = site.person("uma").doc(f"{LOG}/panel/{site.key(made)}")
    for n in range(5):
        assert f"look {n}" in doc.root.text()


def test_a_capped_log_and_export_say_so(site: Site, monkeypatch: pytest.MonkeyPatch) -> None:
    assert page_module.CAP == reads.MAX_LIMIT
    site.world.register()
    site.world.register()
    uma = site.person("uma")
    assert "first" not in uma.doc(LOG).root.text()
    monkeypatch.setattr(page_module, "CAP", 1)
    doc = uma.doc(LOG)
    assert len(doc.log_rows()) == 1
    assert doc.status().endswith("(first 1 shown)")
    exports = doc.root.find(id="log-exports")
    assert exports is not None and "Export CSV (first 1 rows)" in exports.text()


def test_the_export_is_the_api_export_of_the_list_and_filters(site: Site) -> None:
    site.world.register()
    used = site.world.advance(site.world.register(), "In Use")
    uma = site.person("uma")
    link = uma.doc(LOG, params={"f_state": "In Use"}).root.find(id="log-exports")
    assert link is not None
    url = link.find_all("a")[0].get("href")
    answer = uma.get(url)
    assert answer.status_code == 200
    assert answer.headers["content-disposition"] == f"attachment; filename=scaffolds-{P}.csv"
    rows = list(csv.DictReader(io.StringIO(answer.text)))
    assert [r["key"] for r in rows] == [site.key(used)]
    jsonl = uma.get(f"{LOG}/export", params={"format": "jsonl"})
    assert len(jsonl.text.splitlines()) == 2
    assert uma.get(f"{LOG}/export", params={"format": "xml"}).status_code == 404


def test_the_web_export_is_the_json_api_export_byte_for_byte(site: Site) -> None:
    site.world.advance(site.world.register(), "In Use")
    sue = site.person("sue")
    bearer = sue.client.headers["Cookie"].partition("=")[2]
    api = TestClient(site.app, base_url=OWN, headers={"Authorization": f"Bearer {bearer}"})
    for fmt in ("csv", "jsonl"):
        query = {"format": fmt, "list": "all", "filter": "state:In Use"}
        sent = api.get(f"/projects/{P}/registers/scaffolds/export", params=query)
        shown = sue.get(f"{LOG}/export", params={"format": fmt, "f_state": "In Use"})
        assert sent.status_code == 200 and shown.content == sent.content, fmt


# --- the record page --------------------------------------------------------------------------


def test_the_record_page_shows_the_declared_fields_and_children(site: Site) -> None:
    made = site.world.advance(site.world.register(), "Inspected")
    doc = site.person("uma").doc(f"/web/p/{P}/records/{made}")
    body = doc.root.find(id="rec-body")
    assert body is not None
    headings = [h.text() for h in body.find_all("h3")]
    assert headings == ["Status", "Where", "Use", "Inspections"]
    assert "C-4" in body.text() and "green" in body.text()
    assert [t.text() for t in body.find_all("th")][0] == "Number"
    assert "ModifyScaffold" in buttons(doc)


def gated() -> list[Any]:
    """Every register with a view word ``uma`` does not hold."""

    def narrowed(spec: Any) -> Any:
        if spec.kit is None:
            return spec
        records = tuple(
            replace(r, view_word="scaffold.tag.green") if r.slug else r for r in spec.kit.records
        )
        return replace(spec, kit=replace(spec.kit, records=records))

    return [narrowed(s) for s in load_modules()]


def test_a_person_without_the_word_sees_no_declared_fields(site: Site) -> None:
    made = site.world.register()
    with use_modules(gated()):
        uma = site.person("uma")
        body = uma.doc(f"/web/p/{P}/records/{made}").root.find(id="rec-body")
        assert body is not None and not body.find_all("h3")
        sue = site.person("sue").doc(f"/web/p/{P}/records/{made}").root.find(id="rec-body")
        assert sue is not None and sue.find_all("h3")


# --- actions ----------------------------------------------------------------------------------


def test_every_scaffold_action_is_offered_and_runs(site: Site) -> None:
    made = site.world.register()
    sue = site.person("sue")
    steps: list[tuple[str, dict[str, str], str]] = [
        ("DesignScaffold", {"note": "drawn"}, "Designed"),
        ("ErectScaffold", {"note": ""}, "Erecting"),
        ("InspectScaffold", {"result": "conditional", "note": "x", "at": ""}, "Erecting"),
        ("TagScaffoldGreen", {"note": "", "at": ""}, "Inspected"),
        ("ReleaseScaffold", {}, "In Use"),
        ("ModifyScaffold", {"reason": "wider"}, "Modify"),
        ("TagScaffoldGreen", {"note": "", "at": ""}, "Inspected"),
        ("DismantleScaffold", {"reason": "done"}, "Dismantle"),
        ("RemoveScaffold", {"reason": ""}, "Removed"),
    ]
    for command, data, state in steps:
        answer = act(sue, made, command, data)
        assert answer.status_code == 200, (command, said(answer))
        assert answer.headers.get("hx-refresh") == "true", command
        assert site.world.state(made) == state, command
    assert buttons(sue.doc(f"/web/p/{P}/records/{made}")) == {}


def test_the_log_offers_the_actions_of_the_selected_row_with_its_version(site: Site) -> None:
    made = site.world.register()
    found = buttons(site.person("sue").doc(LOG))
    version = site.world.version(made)
    assert found["DesignScaffold"].get("hx-get").endswith(f"/form?version={version}")
    assert set(found) == {"DesignScaffold", "RemoveScaffold"}


def test_a_required_choice_starts_empty_and_nothing_chosen_is_refused(site: Site) -> None:
    made = site.world.advance(site.world.register(), "Erecting")
    sue = site.person("sue")
    form = sue.doc(f"/web/p/{P}/records/{made}/do/InspectScaffold/form")
    assert options(form, "result") == [
        ("", "Choose"),
        ("conditional", "conditional"),
        ("fail", "fail"),
    ]
    before = site.events()
    answer = sue.post(
        f"/web/p/{P}/records/{made}/do/InspectScaffold", {"result": "", "note": "", "at": ""}
    )
    assert answer.status_code == 422 and "choose conditional, fail" in said(answer)
    assert site.events() == before


def test_a_command_that_is_not_offered_runs_nothing(site: Site) -> None:
    made = site.world.register()
    sue = site.person("sue")
    before = site.events()
    for url in (
        f"/web/p/{P}/records/{made}/do/ReleaseScaffold",
        f"/web/p/{P}/records/{made}/do/ReleaseScaffold?version={site.world.version(made)}",
    ):
        answer = sue.post(url)
        assert answer.status_code == 409 and said(answer) == f"! {NOT_OFFERED}"
    assert site.events() == before


def test_a_command_with_no_row_is_the_404_page(site: Site) -> None:
    made = site.world.register()
    sue = site.person("sue")
    before = site.events()
    for command in ("SetPsetValues", "NoSuchCommand", "RegisterScaffold"):
        answer = sue.post(f"/web/p/{P}/records/{made}/do/{command}")
        assert answer.status_code == 404, command
    assert site.events() == before


def test_no_csrf_token_runs_nothing(site: Site) -> None:
    made = site.world.register()
    sue = site.person("sue")
    before = site.events()
    url = f"/web/p/{P}/records/{made}/do/DesignScaffold"
    assert sue.post(url, {"note": ""}, csrf=False).status_code == 403
    create = sue.post(f"/web/p/{P}/new/RegisterScaffold", {"title": "x"}, csrf=False)
    assert create.status_code == 403
    assert site.events() == before


def test_a_stale_version_is_refused_in_the_commands_words(site: Site) -> None:
    made = site.world.register()
    sue = site.person("sue")
    url = buttons(sue.doc(LOG))["RemoveScaffold"].get("hx-get").replace("/form?", "?")
    site.world.call("uma", "DesignScaffold", scaffold=made)  # someone else moved it on
    before = site.events()
    answer = sue.post(url, {"reason": ""})
    assert answer.status_code == 409 and said(answer).startswith("! ")
    assert said(answer) != f"! {NOT_OFFERED}" and "changed" in said(answer)
    assert site.events() == before and site.world.state(made) == "Designed"


@pytest.mark.parametrize("digits", [19, 5000])
def test_a_version_too_long_to_be_one_is_refused(site: Site, digits: int) -> None:
    made = site.world.register()
    sue = site.person("sue")
    before = site.events()
    url = f"/web/p/{P}/records/{made}/do/DesignScaffold?version={'9' * digits}"
    answer = sue.post(url, {"note": ""})
    assert answer.status_code == 422 and said(answer) == f"! {web_actions.BAD_VERSION}"
    assert site.events() == before


# --- an act with a record field ---------------------------------------------------------------

#: No scaffold act names a record, so one is given to ``DesignScaffold`` here.
LINK = FormField("link", "Link", kind="record")
UNLISTED = "! Link: choose one of the listed records"


def test_an_act_takes_only_a_listed_record() -> None:
    entry = ActionUi(
        "d", (LINK,), build=lambda *_: Command(actor="", source="test", scope="company")
    )
    listed = {"link": [("R1", "one")]}
    assert web_actions._answers(entry, {"link": "R1"}, listed) == ({"link": "R1"}, None)
    for value, options in (("R2", listed), ("R1", {})):
        problem = web_actions._answers(entry, {"link": value}, options)[1]
        assert problem == UNLISTED.removeprefix("! "), (value, options)


def test_the_acts_form_lists_and_its_run_checks_the_records(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    made = site.world.register()
    real = kit_ui.find_action("DesignScaffold")
    assert real is not None
    sent: list[dict[str, str]] = []

    def build(values: dict[str, str], record_id: str, version: int | None) -> Command:
        sent.append(values)
        return real.build({"note": ""}, record_id, version)

    row = ActionUi(real.key, (LINK,), build=build)
    find = kit_ui.find_action
    monkeypatch.setattr(
        kit_ui, "find_action", lambda name: row if name == "DesignScaffold" else find(name)
    )
    offered = [reads.RecordOption(id="R1", key="K-1", title="One")]
    monkeypatch.setattr(WebReadClient, "register_options", lambda *a, **k: offered)
    sue = site.person("sue")
    url = f"/web/p/{P}/records/{made}/do/DesignScaffold"
    assert options(sue.doc(f"{url}/form"), "link") == [("", "Choose"), ("R1", "K-1 · One")]
    before = site.events()
    refused = sue.post(url, {"link": "R2"})
    assert refused.status_code == 422 and said(refused) == UNLISTED
    assert sent == [] and site.events() == before
    accepted = sue.post(url, {"link": "R1"})
    assert accepted.status_code == 200, said(accepted)
    assert sent == [{"link": "R1"}] and site.world.state(made) == "Designed"


# --- create -----------------------------------------------------------------------------------

NEW = f"/web/p/{P}/new/RegisterScaffold"


def new_buttons(doc: Any) -> list[str]:
    bar = doc.root.find(id="log-actions")
    assert bar is not None
    return [b.get("data-new") for b in bar.find_all("button") if b.get("data-new")]


def test_the_create_button_follows_the_role_and_not_the_records(site: Site) -> None:
    assert new_buttons(site.person("uma").doc(LOG)) == ["RegisterScaffold"]  # an empty register
    assert new_buttons(site.person("vera").doc(LOG)) == []
    site.world.register()
    assert new_buttons(site.person("vera").doc(LOG)) == []


def test_create_picks_an_offered_request_and_registers_it(site: Site) -> None:
    request = site.world.request()
    uma = site.person("uma")
    form = uma.htmlkit.parse(uma.post(f"{NEW}/form", {"variant": ""}).text)
    offered = options(form, "request_id")
    assert offered[0] == ("", "Choose")
    assert [value for value, _ in offered[1:]] == [request]
    assert offered[1][1].startswith(f"{site.key(request)} · ")
    answer = uma.post(NEW, {"request_id": request, "title": "New one", "location_text": ""})
    assert answer.status_code == 200 and answer.headers["hx-refresh"] == "true", said(answer)
    assert len(keys_of(uma.doc(LOG))) == 1


def test_the_picker_narrows_by_what_is_typed(site: Site) -> None:
    one = site.world.request(body={"subject": "Alpha tower"})
    two = site.world.request(body={"subject": "Beta tank"})
    uma = site.person("uma")
    form = uma.htmlkit.parse(uma.post(f"{NEW}/form").text)
    box = form.root.find("input", name="find_request_id")
    assert box is not None
    url = box.get("hx-get")
    assert url == f"{LOG}/options/RegisterScaffold/request_id"
    everything = uma.get(url, params={"find_request_id": ""})
    narrowed = uma.get(url, params={"find_request_id": "beta"})
    assert one in everything.text and two in everything.text
    assert two in narrowed.text and one not in narrowed.text
    answer = uma.post(NEW, {"request_id": two, "title": "B", "find_request_id": "beta"})
    assert answer.status_code == 200, said(answer)


def test_a_forged_hidden_request_is_as_one_that_never_was(site: Site) -> None:
    spare = site.world.request()
    hidden = site.world.request()
    secret = site.world.hidden_record()
    with open_uow(site.world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_requisitions_scaffold_request SET for_record_id = :s WHERE id = :i"),
            {"s": secret, "i": hidden},
        )
        fill_subjects(uow.conn(), [hidden])
    uma = site.person("uma")
    form = uma.post(f"{NEW}/form")
    assert spare in form.text and hidden not in form.text
    before = site.events()
    forged = uma.post(NEW, {"request_id": hidden, "title": "x"})
    never = uma.post(NEW, {"request_id": site.k.NEVER, "title": "x"})
    assert forged.status_code == never.status_code == 422
    assert said(forged) == said(never) == "! Scaffold request: choose one of the listed records"
    assert site.events() == before


# --- hidden, missing word, unknown slug --------------------------------------------------------


def urls_of(key: str) -> list[str]:
    return [
        LOG,
        f"{LOG}/panel/{key}",
        f"{LOG}/export",
        f"{LOG}/options/RegisterScaffold/request_id",
        f"/web/p/{P}/registers",
    ]


def test_without_the_word_and_an_unknown_slug_are_the_one_404(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    made = site.world.register()
    uma = site.person("uma")
    unknown = uma.get(f"/web/p/{P}/registers/nothing")
    assert unknown.status_code == 404
    read: list[str] = []
    for name in ("list_register", "get_register_record", "export_register", "register_options"):
        monkeypatch.setattr(WebReadClient, name, lambda *a, _n=name, **k: read.append(_n))
    with use_modules(gated()):
        for url in urls_of(site.key(made)):
            answer = uma.get(url)
            assert answer.status_code == 404, url
            assert answer.content == unknown.content, url
        assert read == []
        created = uma.post(f"{NEW}/form")
        assert created.status_code == 404 and created.content == unknown.content


def test_a_hidden_scaffold_is_as_one_that_never_was(site: Site) -> None:
    hidden = site.world.request()
    secret = site.world.hidden_record()
    with open_uow(site.world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_requisitions_scaffold_request SET for_record_id = :s WHERE id = :i"),
            {"s": secret, "i": hidden},
        )
        fill_subjects(uow.conn(), [hidden])
    made = site.world.register(hidden, who="dora")
    key = site.key(made)
    assert key in keys_of(site.person("dora").doc(LOG))
    uma = site.person("uma")
    log = uma.doc(LOG)
    assert key not in log.root.text() and log.status() == "0 scaffolds"
    missing = uma.get(f"{LOG}/panel/P123-SCF-9999")
    panel = uma.get(f"{LOG}/panel/{key}")
    assert panel.status_code == missing.status_code == 404 and panel.content == missing.content
    assert key not in uma.get(f"{LOG}/export").text
    assert uma.get(f"/web/p/{P}/records/{made}").status_code == 404
    assert uma.get(f"/web/p/{P}/records/{made}/do/DesignScaffold/form").status_code == 404


def test_the_index_lists_the_registers_the_person_may_view(site: Site) -> None:
    doc = site.person("vera").doc(f"/web/p/{P}/registers")
    assert [a.get("href") for a in doc.root.find(id="registers").find_all("a")] == [
        f"/web/p/{P}/registers/crews",
        f"/web/p/{P}/registers/systems",
        f"/web/p/{P}/registers/issues",
        f"/web/p/{P}/registers/instruments",
        LOG,
        f"/web/p/{P}/registers/technical-items",
    ]


#: reader -> may it read the restricted scaffold. The agent has no web session.
FIVE = {"uma": False, "vera": False, "dora": True, "ada": True, "bot": None}


def test_every_register_route_walked_as_five_kinds_of_reader(site: Site) -> None:
    hidden = site.world.request()
    secret = site.world.hidden_record()
    with open_uow(site.world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_requisitions_scaffold_request SET for_record_id = :s WHERE id = :i"),
            {"s": secret, "i": hidden},
        )
        fill_subjects(uow.conn(), [hidden])
    made = site.world.register(hidden, who="dora")
    key = site.key(made)
    # a second restricted request, not yet used: what the create picker must not offer
    spare = site.world.request(body={"subject": "Unused secret mast"})
    with open_uow(site.world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_requisitions_scaffold_request SET for_record_id = :s WHERE id = :i"),
            {"s": secret, "i": spare},
        )
        fill_subjects(uow.conn(), [spare])
    picker = f"{LOG}/options/RegisterScaffold/request_id"
    with open_uow(site.world.db) as uow:
        agent = accounts.create_account(
            uow, username="bot", display_name="Bot", kind="agent", roles=["user"],
            password=None, by="svc:test",
        )  # fmt: skip
        _, agent_token = accounts.issue_agent_token(
            uow, account_id=agent.account_id, label="t",
            expires_at=datetime.now(UTC) + timedelta(days=1), by="svc:test",
        )  # fmt: skip
    for reader, may in FIVE.items():
        if may is None:  # an agent's token behind the cookie opens nothing
            bot = TestClient(site.app, base_url=OWN, follow_redirects=False)
            bot.headers["Cookie"] = f"tl_session={agent_token}"
            for url in (*urls_of(key), picker, f"/web/p/{P}/records/{made}"):
                answer = bot.get(url)
                assert answer.status_code == 401 and key not in answer.text, url
            continue
        person = site.person(reader)
        picked = person.get(picker)
        if reader == "vera":  # no word to register: no picker at all
            assert picked.status_code == 404, reader
        else:
            assert picked.status_code == 200, reader
            assert (spare in picked.text) is may, reader
            assert ("Unused secret mast" in picked.text) is may, reader
        answers = [
            person.get(url)
            for url in (LOG, f"{LOG}/panel/{key}", f"{LOG}/export", f"/web/p/{P}/records/{made}")
        ]
        if may:
            assert all(a.status_code == 200 and key in a.text for a in answers), reader
        else:
            assert [a.status_code for a in answers] == [200, 404, 200, 404], reader
            assert key not in answers[0].text and key not in answers[2].text, reader
            never = person.get(f"{LOG}/panel/P123-SCF-9999")
            assert answers[1].content == never.content, reader


# --- a second register, declared here ----------------------------------------------------------

REQUESTS = RecordIR(
    name="Request",
    record_type="requisitions.ScaffoldRequest",
    table="cur_requisitions_scaffold_request",
    view="v_requisitions_scaffold_request",
    noun="scaffold request",
    plural="scaffold requests",
    hidden=Hidden(kind="open", reason="a test"),
    slug="scaffold-requests",
    view_word="requisitions.view",
    columns=(
        ColumnIR(name="key", label="Number", source="envelope", column="key"),
        ColumnIR(name="subject", label="Subject", source="envelope", column="title"),
        ColumnIR(name="gridline", label="Gridline", source="typed", column="gridline"),
    ),
    filters=(
        FilterIR(
            name="gridline",
            label="Gridline",
            kind="choice",
            terms=(Term(source="typed", column="gridline", op="eq"),),
        ),
    ),
    lists=(ListIR(name="all", label="Scaffold requests", columns=("key", "subject", "gridline")),),
)


def with_requests() -> list[Any]:
    kit = KitModule(
        name="requisitions",
        projector="requisitions",
        records=(REQUESTS,),
        events=(),
        commands=(),
    )
    return [replace(s, kit=kit) if s.name == "requisitions" else s for s in load_modules()]


def test_a_second_register_is_served_by_the_same_page(site: Site) -> None:
    first = site.world.request()
    second = site.world.request(body={"gridline": "D-1"})
    uma = site.person("uma")
    with use_modules(with_requests()):
        url = f"/web/p/{P}/registers/scaffold-requests"
        doc = uma.doc(url)
        assert keys_of(doc) == [site.key(first), site.key(second)]
        assert doc.status() == "2 scaffold requests"
        assert [value for value, _ in options(doc, "f_gridline")] == ["", "C-4", "D-1"]
        narrowed = uma.doc(url, params={"f_gridline": "D-1"})
        assert keys_of(narrowed) == [site.key(second)]
        assert [value for value, _ in options(narrowed, "f_gridline")] == ["", "C-4", "D-1"]
        assert new_buttons(doc) == []
        assert uma.get(f"{url}/panel/{site.key(first)}").status_code == 200
        record = uma.doc(f"/web/p/{P}/records/{first}").root.find(id="rec-body")
        assert record is not None and "Details" in [h.text() for h in record.find_all("h3")]
        nav = [a.text() for a in doc.root.find(id="registers").find_all("a")]
        assert nav == [
            "Crews",
            "Systems",
            "Issues",
            "Instruments",
            "Scaffold requests",
            "Scaffolds",
            "Technical items",
        ]


# --- a phone -----------------------------------------------------------------------------------

#: Opens each path at 390 px (no trace) and prints, per page, how far the document is wider than
#: the window, and for a log how far its table scrolls and whether every shown cell of its rows is
#: inside it (a log reads as cards on a phone; a hidden column has no box). Then it taps a row of
#: the log and prints whether its panel and buttons are on the screen.
_JS = """
const { chromium } = require('playwright');
(async () => {
  const [base, token, paths] = process.argv.slice(1);
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: 390, height: 800 } });
  await context.addCookies([{ name: 'tl_session', value: token, url: base }]);
  const page = await context.newPage();
  const found = [], tapped = [];
  for (const [path, click] of JSON.parse(paths)) {
    await page.goto(base + path);
    if (click) {
      await page.click(click);
      await page.waitForSelector('.tl-action-form');
    }
    found.push(await page.evaluate(() => {
      const root = document.documentElement;
      const wide = root.scrollWidth - root.clientWidth;
      const card = document.querySelector('#log-table');
      if (!card) return [wide, null, null];
      const over = card.scrollWidth - card.clientWidth;
      const edge = card.getBoundingClientRect();
      const cells = [...card.querySelectorAll('tbody td')]
        .map((td) => td.getBoundingClientRect())
        .filter((box) => box.width > 0);
      const inside = cells.every((box) => box.left >= edge.left - 1 && box.right <= edge.right + 1);
      return [wide, over, cells.length > 1 && inside];
    }));
    if (click || !(await page.$('#log-table'))) continue;
    await page.setViewportSize({ width: 390, height: 420 });  // the row is far below its panel
    await page.evaluate(() => { document.querySelector('#log-panel').textContent = ''; });
    await page.click('#log-table tbody tr:last-child');
    await page.waitForFunction(() => document.querySelector('#log-panel').textContent !== '');
    tapped.push(await page.evaluate(() => {
      const top = document.querySelector('#log-panel').getBoundingClientRect().top;
      const act = document.querySelector('#log-actions button').getBoundingClientRect();
      return [Math.abs(top) < 2, act.top >= 0 && act.bottom <= innerHeight, act.height >= 44];
    }));
    await page.setViewportSize({ width: 390, height: 800 });
  }
  console.log(JSON.stringify({ found, tapped }));
  await browser.close();
})();
"""
_NODE_ENV = {
    **os.environ,
    "NODE_PATH": os.environ.get("NODE_PATH") or "/opt/node-tools/node_modules",
}


def _browser_ready() -> bool:
    if shutil.which("node") is None:
        return False
    probe = (
        "const {chromium}=require('playwright');"
        "process.exit(require('fs').existsSync(chromium.executablePath())?0:1)"
    )
    return subprocess.run(["node", "-e", probe], env=_NODE_ENV, capture_output=True).returncode == 0


@pytest.mark.skipif(not _browser_ready(), reason="node, playwright or Chromium missing")
def test_no_horizontal_scroll_on_a_phone(site: Site) -> None:
    made = site.world.advance(site.world.register(), "In Use")
    site.world.request(body={"subject": "A very long subject " * 5})
    client = TestClient(site.app, base_url=OWN, follow_redirects=False)
    signed = client.post(
        "/web/sign-in", data={"username": "sue", "password": PASSWORD}, headers={"Origin": OWN}
    )
    token = signed.headers["set-cookie"].split(";")[0].partition("=")[2]
    paths = [
        [LOG, ""],
        [LOG, "[data-command=ModifyScaffold]"],
        [LOG, "[data-new=RegisterScaffold]"],
        [f"/web/p/{P}/records/{made}", ""],
        [f"/web/p/{P}/registers", ""],
    ]
    server = uvicorn.Server(uvicorn.Config(site.app, port=0, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 15
        while not server.started and time.monotonic() < deadline:
            time.sleep(0.05)
        assert server.started
        base = f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
        done = subprocess.run(
            ["node", "-e", _JS, base, token, json.dumps(paths)],
            env=_NODE_ENV,
            capture_output=True,
            text=True,
            timeout=120,
        )
    finally:
        server.should_exit = True
        thread.join(timeout=10)
    assert done.returncode == 0, done.stderr[-2000:]
    answer = json.loads(done.stdout)
    found = answer["found"]
    # a tap brings the row's panel and its buttons into view
    assert answer["tapped"] == [[True, True, True]], answer
    assert [wide for wide, _, _ in found] == [0] * len(paths)  # the page never scrolls
    for log in found[:3]:  # the log: nothing of a row is off the screen, and nothing scrolls
        assert log[1] == 0 and log[2] is True, found
    assert [over for _, over, _ in found[3:]] == [None, None]
