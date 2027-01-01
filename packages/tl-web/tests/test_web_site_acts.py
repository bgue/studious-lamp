"""Suspend and resume a permit on the web (P2-WEB A-S4).

The record page offers ``SuspendPermit`` and ``ResumePermit`` when the server does, and sends the
version the person was shown. ``uma`` is a user (may suspend, may not resume), ``sue`` and ``pam``
are permits superusers (both), ``vera`` views only (neither). Every account reads permits.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from html import unescape
from pathlib import Path
from typing import Any

import pytest
import uvicorn
from fastapi.testclient import TestClient
from tl_adapters.backend import open_backend
from tl_adapters.db import DbTarget, create_schema, make_uow_factory, open_uow
from tl_api.app import create_app
from tl_api.settings import ApiSettings
from tl_api.tokens import TokenStore
from tl_core.auth.errors import ForbiddenError
from tl_core.schema_provider import use_provider
from tl_core.settings.service import set_setting
from tl_mod_permits import lapse
from tl_mod_permits.handlers import common as common_handlers
from tl_mod_permits.handlers import permit as permit_handlers
from tl_testkit.permits.permit_world import PASSWORD, World, shared_provider, stage_pin
from tl_tui.action_ui import ACTION_UI, WEB_ACTION_UI
from tl_web import actions as web_actions
from tl_web.reads import WebReadClient

P = "P123"
OWN = "http://127.0.0.1"
ACTS = ("SuspendPermit", "ResumePermit")
REASON = {"reason": "wind"}


@dataclass
class Person:
    client: TestClient
    csrf: str
    htmlkit: Any

    def get(self, url: str) -> Any:
        return self.client.get(url)

    def post(self, url: str, data: dict[str, str] | None = None) -> Any:
        headers = {"Origin": OWN, "X-CSRF-Token": self.csrf}
        return self.client.post(url, data=data or {}, headers=headers)

    def doc(self, url: str) -> Any:
        answer = self.get(url)
        assert answer.status_code == 200, (url, answer.status_code, answer.text)
        return self.htmlkit.parse(answer.text)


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


@pytest.fixture(autouse=True)
def kinds() -> Iterator[None]:
    with use_provider(shared_provider()):
        yield


@pytest.fixture
def site(
    new_db: Callable[[], DbTarget],
    tmp_path: Path,
    k: Any,
    htmlkit: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[Site]:
    db = new_db()
    create_schema(db)
    world = World(db)
    world.people()
    with open_uow(db) as uow:
        set_setting(
            uow, key="project.time_zone", layer="company", value="UTC",
            actor="user:sue", source="test", reason="test",
        )  # fmt: skip
    monkeypatch.setattr(permit_handlers, "now", lambda: world.at)
    monkeypatch.setattr(common_handlers, "now", lambda: world.at)
    factory = open_backend(db)
    tokens = tmp_path / "tokens.json"
    app = create_app(
        factory, settings=ApiSettings(db_path=db, tokens_path=tokens), tokens=TokenStore(tokens)
    )
    try:
        yield Site(app, world, k, htmlkit)
    finally:
        factory.close()


def page(record: str) -> str:
    return f"/web/p/{P}/records/{record}"


def do(record: str, command: str) -> str:
    return f"{page(record)}/do/{command}"


def buttons(person: Person, record: str) -> dict[str, Any]:
    """The action buttons of the record page by command."""
    found = person.doc(page(record)).root.find(id="log-actions")
    assert found is not None
    return {b.get("data-command"): b for b in found.find_all("button") if b.get("data-command")}


def key_of(site: Site, record: str) -> str:
    return str(site.world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=record))


def about(form: Any) -> str:
    """The first line of an action form: the record it acts on."""
    return str(form.find("p").text())


def form_of(person: Person, record: str, command: str) -> Any:
    """The question form behind the page's button of ``command``: ``(form element, its URL)``."""
    button = buttons(person, record)[command]
    url = button.get("hx-get")
    assert url, command
    form = person.doc(url).root.find("form")
    assert form is not None
    return form, url


def said(answer: Any) -> str:
    return unescape(re.sub(r"<[^>]+>", " ", answer.text)).strip()


def suspended(site: Site) -> str:
    permit = site.world.active()
    site.world.call("uma", "SuspendPermit", permit=permit, reason="gas alarm")
    return permit


def test_the_web_table_is_apart_from_the_terminal_table() -> None:
    assert sorted(WEB_ACTION_UI) == sorted(ACTS)
    assert set(WEB_ACTION_UI) & set(ACTION_UI) == set()
    assert [entry.key for entry in WEB_ACTION_UI.values()] == ["", ""]
    assert [f.name for f in WEB_ACTION_UI["SuspendPermit"].fields] == ["reason"]
    assert WEB_ACTION_UI["ResumePermit"].fields == ()
    assert WEB_ACTION_UI["ResumePermit"].confirm == "Resume this permit?"


def test_the_acts_are_offered_only_in_the_states_that_take_them(site: Site) -> None:
    world = site.world
    sue = site.person("sue")

    def offered(permit: str) -> list[str]:
        found = buttons(sue, permit)
        labels = {b.text().strip() for b in found.values()}
        assert not labels & {"Approve", "Issue", "Revalidate"}, labels
        return sorted(set(found) & set(ACTS))

    permit = world.request()
    assert offered(permit) == []
    world.call("sue", "ApprovePermit", permit=permit)
    assert offered(permit) == []
    world.issue(permit)
    assert offered(permit) == ["SuspendPermit"]
    world.call("uma", "SuspendPermit", permit=permit, reason="wind")
    assert offered(permit) == ["ResumePermit"]
    world.call("sue", "HandBackPermit", permit=permit, handback_note="safe")
    assert offered(permit) == []


def test_both_forms_open_with_the_shown_version_and_run(site: Site) -> None:
    permit = site.world.active()
    sue = site.person("sue")

    shown = site.world.version(permit)
    form, url = form_of(sue, permit, "SuspendPermit")
    assert url == f"{do(permit, 'SuspendPermit')}/form?version={shown}"
    assert form.get("hx-post") == f"{do(permit, 'SuspendPermit')}?version={shown}"
    assert form.find("input", name="reason") is not None
    assert about(form).startswith(f"{key_of(site, permit)} · ")
    done = sue.post(form.get("hx-post"), {"reason": "high wind"})
    assert done.status_code == 200 and "Suspend: done" in said(done)
    assert site.world.state(permit) == "Suspended"

    shown = site.world.version(permit)
    form, url = form_of(sue, permit, "ResumePermit")
    assert url == f"{do(permit, 'ResumePermit')}/form?version={shown}"
    assert form.get("hx-post") == f"{do(permit, 'ResumePermit')}?version={shown}&gas=none"
    assert "Resume this permit?" in sue.get(url).text
    assert form.find("input", name="reason") is None
    assert about(form).startswith(f"{key_of(site, permit)} · ")
    done = sue.post(form.get("hx-post"))
    assert done.status_code == 200 and "Resume: done" in said(done)
    assert site.world.state(permit) == "Active"


def test_a_stale_resume_is_refused(site: Site) -> None:
    world = site.world
    permit = suspended(site)
    sue = site.person("sue")
    old = form_of(sue, permit, "ResumePermit")[0].get("hx-post")

    world.call("pam", "ResumePermit", permit=permit)
    world.call("uma", "SuspendPermit", permit=permit, reason="a newer danger")
    events = world.count()

    stale = sue.post(old)
    assert stale.status_code == 409, stale.text
    assert said(stale).startswith("!")
    assert (world.count(), world.state(permit)) == (events, "Suspended")

    bare = old.partition("?")[0]
    assert bare != old
    unreadable = ("", "version=", "version=x", "version=-1", "version=1.0", "version=%C2%B2")
    for query in (*unreadable, "version=" + "9" * 19):
        refused = sue.post(f"{bare}?{query}&gas=none")
        assert refused.status_code == 422, (query, refused.text)
        assert web_actions.BAD_VERSION in said(refused), query
        assert (world.count(), world.state(permit)) == (events, "Suspended"), query
    zero = sue.post(bare + "?version=0&gas=none")
    assert zero.status_code == 422 and said(zero).startswith("!")
    current = f"{bare}?version={world.version(permit)}"
    for url in (current, current + "&gas="):
        refused = sue.post(url)
        assert refused.status_code == 422 and said(refused).startswith("!"), url
    assert (world.count(), world.state(permit)) == (events, "Suspended")


def test_the_resume_form_shows_what_it_lifts(site: Site) -> None:
    world = site.world
    permit = world.active(location_text="Pump <i>room</i>")
    world.call("uma", "SuspendPermit", permit=permit, reason="gas <b>alarm</b>")
    sue = site.person("sue")
    form, url = form_of(sue, permit, "ResumePermit")
    assert "Gas test (UTC): none taken" in form.text()
    assert form.get("hx-post").endswith("&gas=none")

    world.gas_test(permit, result="fail", at=world.at - timedelta(hours=1))
    world.gas_test(permit, result="pass")
    form = sue.doc(url).root.find("form")
    shown = [li.text() for li in form.find_all("li")]
    until = datetime.fromisoformat(str(world.row(permit)["valid_until"]))
    assert shown == [
        "Suspend reason: gas <b>alarm</b>",
        "Holder: Rob",
        "Location: Pump <i>room</i>",
        f"Valid until: {until:%Y-%m-%d %H:%M} UTC",
        # the day is on each line: an old Pass must not read as today's (no member to name)
        f"Gas test (UTC): Pass {world.at:%Y-%m-%d %H:%M} by someone",
        f"Gas test (UTC): Fail {world.at - timedelta(hours=1):%Y-%m-%d %H:%M} by someone",
        "Valid to the end of this shift at most",
    ]
    assert "<b>alarm" not in sue.get(url).text and "<i>room" not in sue.get(url).text
    assert not form.get("hx-post").endswith("&gas=none")
    done = sue.post(form.get("hx-post"))
    assert done.status_code == 200 and world.state(permit) == "Active"


def test_a_gas_test_since_the_form_was_shown_stops_the_resume(site: Site) -> None:
    world = site.world
    permit = suspended(site)
    sue = site.person("sue")
    for _ in range(2):  # from no test, then from an earlier one
        old = form_of(sue, permit, "ResumePermit")[0].get("hx-post")
        world.at += timedelta(minutes=1)
        world.gas_test(permit, result="fail")
        events = world.count()
        refused = sue.post(old)
        assert refused.status_code == 409 and web_actions.NEW_GAS_TEST in said(refused)
        assert (world.count(), world.state(permit)) == (events, "Suspended")


def test_a_failed_test_recorded_late_with_an_earlier_time_stops_the_resume(site: Site) -> None:
    world = site.world
    permit = suspended(site)
    world.gas_test(permit, result="pass")
    sue = site.person("sue")
    old = form_of(sue, permit, "ResumePermit")[0].get("hx-post")
    world.gas_test(permit, result="fail", at=world.at - timedelta(minutes=5))  # not the newest
    events = world.count()
    refused = sue.post(old)
    assert refused.status_code == 409 and web_actions.NEW_GAS_TEST in said(refused)
    assert (world.count(), world.state(permit)) == (events, "Suspended")
    assert "Fail" in form_of(sue, permit, "ResumePermit")[0].text()  # the new form shows it


def test_no_resume_form_for_an_old_version_or_a_refused_read(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = site.world
    permit = suspended(site)
    sue = site.person("sue")
    url = buttons(sue, permit)["ResumePermit"].get("hx-get")

    def no_form(at: str, words: str) -> None:
        answer = sue.get(at)
        assert answer.status_code == 409 and words in said(answer), (at, answer.text)
        assert "<form" not in answer.text

    for read in ("get_permit", "list_gas_tests"):
        with monkeypatch.context() as patch:
            patch.setattr(WebReadClient, read, refuse)
            no_form(url, web_actions.NOT_SHOWN)
    no_form(url.partition("?")[0], web_actions.STALE_PERMIT)
    world.call("pam", "ResumePermit", permit=permit)
    world.call("uma", "SuspendPermit", permit=permit, reason="again")
    no_form(url, web_actions.STALE_PERMIT)


def refuse(*args: Any, **kwargs: Any) -> Any:
    raise ForbiddenError("no")


def test_a_suspend_without_a_version_goes_through(site: Site) -> None:
    sue = site.person("sue")
    for query in ("", "?version=x", "?version=1", "?version=" + "9" * 19):
        permit = site.world.active()
        done = sue.post(do(permit, "SuspendPermit") + query, REASON)
        assert done.status_code == 200 and "Suspend: done" in said(done), (query, done.text)
        assert site.world.state(permit) == "Suspended"


def test_stop_work_wins_over_a_stale_page(site: Site) -> None:
    world = site.world
    sue = site.person("sue")

    signed = world.active()
    old = form_of(sue, signed, "SuspendPermit")[0].get("hx-post")
    pin = stage_pin(world.provider, "sign_on", "general")
    world.call("uma", "SignOnPermit", permit=signed, form_pin=pin, answers=[])
    assert old.endswith(f"?version={world.version(signed) - 1}")
    assert sue.post(old, REASON).status_code == 200
    assert world.state(signed) == "Suspended"

    lapsed = world.active()
    old = form_of(sue, lapsed, "SuspendPermit")[0].get("hx-post")
    shown = world.version(lapsed)
    world.at += timedelta(days=1)
    factory = make_uow_factory(world.db)
    try:
        assert lapse.run_once(factory, P, world.at) >= 1
    finally:
        factory.dispose()
    assert world.version(lapsed) > shown
    assert sue.post(old, REASON).status_code == 200
    assert world.state(lapsed) == "Suspended"

    # a Suspend that no longer applies is still refused
    events = world.count()
    again = sue.post(old, REASON)
    assert again.status_code == 409 and web_actions.NOT_OFFERED in said(again)
    assert world.count() == events


def test_the_record_page_reads_the_version_before_the_state(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = site.world
    permit = suspended(site)
    sue = site.person("sue")
    shown = world.version(permit)
    real = WebReadClient.get_permit

    def changed_then_read(client: WebReadClient, project: str, key: str) -> Any:
        monkeypatch.setattr(WebReadClient, "get_permit", real)
        world.call("pam", "ResumePermit", permit=permit)
        world.call("uma", "SuspendPermit", permit=permit, reason="a newer danger")
        return real(client, project, key)

    monkeypatch.setattr(WebReadClient, "get_permit", changed_then_read)
    url = buttons(sue, permit)["ResumePermit"].get("hx-get")
    assert world.version(permit) > shown
    assert url == f"{do(permit, 'ResumePermit')}/form?version={shown}"
    events = world.count()
    assert sue.get(url).status_code == 409
    refused = sue.post(f"{do(permit, 'ResumePermit')}?version={shown}&gas=none")
    assert refused.status_code == 409 and said(refused).startswith("!")
    assert (world.count(), world.state(permit)) == (events, "Suspended")


def test_without_the_word_none_is_offered_and_a_forged_post_writes_nothing(site: Site) -> None:
    world = site.world
    active = world.active()
    held = suspended(site)
    # vera views only; uma may suspend (permits.suspend) and may not resume (permits.resume)
    for name, record, command in (
        ("vera", active, "SuspendPermit"),
        ("vera", held, "ResumePermit"),
        ("uma", held, "ResumePermit"),
    ):
        person = site.person(name)
        assert command not in buttons(person, record), (name, command)
        events = world.count()
        url = f"{do(record, command)}?version={world.version(record)}"
        forged = person.post(url, REASON)
        assert forged.status_code == 409 and web_actions.NOT_OFFERED in said(forged), name
        form = person.get(f"{do(record, command)}/form?version={world.version(record)}")
        assert form.status_code == 409 and web_actions.NOT_OFFERED in said(form), name
        assert world.count() == events, (name, command)
    assert (world.state(active), world.state(held)) == ("Active", "Suspended")
    assert "SuspendPermit" in buttons(site.person("uma"), active)


def test_a_hidden_record_is_the_one_404(site: Site) -> None:
    world = site.world
    world.person("dot", ("user", "document_controller"), grant="superuser")
    permit = world.request("dora", for_record_id=world.hidden_record())
    world.call("dot", "ApprovePermit", permit=permit)
    world.issue(permit, who="dot")
    assert "SuspendPermit" in buttons(site.person("dora"), permit)

    uma = site.person("uma")
    unknown = uma.get("/web/nowhere")
    assert unknown.status_code == 404
    events = world.count()
    version = world.version(permit)
    for command in ACTS:
        url = do(permit, command)
        for answer in (
            uma.get(f"{url}/form?version={version}"),
            uma.post(f"{url}?version={version}", REASON),
        ):
            assert answer.status_code == 404 and answer.content == unknown.content, command
    assert world.count() == events


# --- the list: a form never stands under another permit's number ---------------------------------

_JS = """
const { chromium } = require('playwright');
const [base, token, list, first, second] = process.argv.slice(1);
const row = (key) => `#log-table tr[data-number="${key}"]`;
const suspend = '#log-actions button[data-command=SuspendPermit]';
const sleep = (ms) => new Promise((done) => setTimeout(done, ms));
(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: 390, height: 800 } });
  await context.addCookies([{ name: 'tl_session', value: token, url: base + '/web/' }]);
  const page = await context.newPage();
  const asked = [];
  let gone = false;
  await page.route(/\\/panel\\//, async (route) => {
    await sleep(500);
    if (gone) return route.fulfill({ status: 404, body: 'gone' });
    return route.continue();
  });
  await page.route(/SuspendPermit\\/form/, async (route) => {
    asked.push(route.request().url());
    await sleep(1000);
    return route.continue();
  });
  const crumb = () => page.textContent('#log-crumb');
  const press = () => page
    .evaluate((s) => document.querySelector(s).getBoundingClientRect(), suspend)
    .then((box) => page.mouse.click(box.x + box.width / 2, box.y + box.height / 2));
  const says = (id, words) => page.waitForFunction(
    ([s, text]) => document.querySelector(s).textContent.includes(text), [id, words]);
  const open = async (key) => {
    await page.click(row(key));
    await says('#log-crumb', key);
  };
  const out = {};
  await page.goto(base + list);
  await open(first);

  // a button pressed after the tap and before the panel: nothing is asked
  await page.click(row(second));
  await page.evaluate(() => scrollTo(0, 0));
  await press();
  await says('#log-crumb', second);
  out.early = asked.length;

  // a form asked for the first, then a tap on the second: the late form is dropped
  await open(first);
  await page.click(suspend);
  await open(second);
  await sleep(1300);
  out.late = [asked.length, await page.locator('.tl-action-form').count(), await crumb()];

  // the second's own form names it
  await page.click(suspend);
  await page.waitForSelector('.tl-action-form');
  out.form = [await page.textContent('.tl-form-about'),
    await page.getAttribute('.tl-action-form', 'hx-post')];

  // an act that is refused while another row is tapped: the row, the form and the refusal stay
  out.refused = [];
  for (const wait of [1200, 50]) {  // the answer after, then before, a panel would have come
    await page.route(/SuspendPermit\\?/, async (route) => {
      await sleep(wait);
      return route.fulfill({
        status: 409,
        headers: { 'HX-Retarget': '#log-status', 'HX-Reswap': 'outerHTML' },
        contentType: 'text/html',
        body: `<div id="log-status">! refused after ${wait}</div>`,
      });
    });
    await page.fill('.tl-action-form [name=reason]', 'wind');
    await page.click('.tl-action-form button[type=submit]');
    const box = await page.locator(row(first)).boundingBox();
    await page.mouse.click(box.x + 20, box.y + 10);
    await page.keyboard.press('ArrowUp');
    await sleep(1900);
    out.refused.push([await page.textContent('#log-status'), (await crumb()).includes(second),
      await page.locator('.tl-action-form').count(),
      await page.getAttribute(row(second), 'aria-selected')]);
    await page.unroute(/SuspendPermit\\?/);
  }

  // a row whose panel does not come leaves no live button behind
  gone = true;
  await page.click(row(first));
  await says('#log-status', 'Not found');
  out.dead = await page.evaluate(() => ['#log-panel', '#log-actions']
    .map((s) => document.querySelector(s).inert));
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((error) => { console.error(error); process.exit(1); });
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
def test_on_a_slow_line_no_form_stands_under_another_permits_number(site: Site) -> None:
    permits = [site.world.active(), site.world.active()]
    first, second = (key_of(site, permit) for permit in permits)
    token = site.person("sue").client.headers["Cookie"].partition("=")[2]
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
            ["node", "-e", _JS, base, token, f"/web/p/{P}/permits?view=all", first, second],
            env=_NODE_ENV,
            capture_output=True,
            text=True,
            timeout=120,
        )
    finally:
        server.should_exit = True
        thread.join(timeout=10)
    assert done.returncode == 0, done.stderr[-2000:]
    out = json.loads(done.stdout)
    assert out["early"] == 0, out
    assert out["late"][:2] == [1, 0] and second in out["late"][2], out
    assert out["form"][0].startswith(f"{second} · ") and permits[1] in out["form"][1], out
    stays = [True, 1, "true"]
    assert out["refused"] == [[f"! refused after {ms}", *stays] for ms in (1200, 50)], out
    assert out["dead"] == [True, True], out
