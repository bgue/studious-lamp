"""The week acts on the web (P2-WEB B-S2): open, commit, done, missed, close.

The week world of ``tl_testkit.awp.progress_world`` is made on a fresh ledger per test. ``bob`` is
the plain user (user acts); ``ctl`` is granted ``superuser``, which holds the word to close.
``site_today`` is held by a patch,
so no date here is compared with the real clock.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass, field
from datetime import date
from html import unescape
from typing import Any
from unittest import mock

import pytest
import uvicorn
from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core import modules as tl_modules
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_grants import GrantModuleRole, grant_module_role
from tl_core.auth.queries import find_account
from tl_core.modules import ConfidentialSource
from tl_testkit.awp import awp_world
from tl_testkit.awp.progress_world import build_week_world
from tl_web.pages import weeks
from tl_web.reads import WebReadClient

P = "/web/p/P123"
PAGE = f"{P}/weeks"
TODAY = date(2026, 11, 18)
NOW = "2026-W47"  # the week of TODAY
FIRST, SECOND = "2026-W45", "2026-W46"
CLASS_TABLE = "p2web_bs2_class"
NAMES = ("ok", "more", "working", "restricted", "spare", "secret_spare", "draft")


@dataclass
class Acts:
    world: Any
    ww: Any
    htmlkit: Any
    iwp: dict[str, str] = field(default_factory=dict)  # name -> record id
    key: dict[str, str] = field(default_factory=dict)  # name -> IWP number
    open_sources: Any = None  # the confidential sources without the test's classes

    def week(self, day: str, *names: str) -> str:
        """An open week with these IWPs committed to it, by the commands (not the web)."""
        plan = self.ww.open(day)
        with mock.patch.object(cf, "confidential_sources", self.open_sources):
            for name in names:  # before anyone was cleared out: also the restricted one
                self.ww.commit(plan, self.iwp[name])
        return str(plan)

    def person(self, name: str) -> Person:
        return Person(self, self.world.web(name))


@dataclass
class Person:
    acts: Acts
    web: Any

    def get(self, url: str) -> Any:
        return self.web.client.get(url)

    def post(self, url: str, data: dict[str, str] | None = None) -> Any:
        return self.web.client.post(url, data=data or {}, headers=self.web.headers())

    def doc(self, url: str) -> Any:
        answer = self.get(url)
        assert answer.status_code == 200, (url, answer.status_code, answer.text)
        return self.acts.htmlkit.parse(answer.text)

    def buttons(self, week: str = "") -> dict[str, str]:
        """``label -> form URL`` of the action bar of the panel of ``week`` (else the page's)."""
        url = f"{PAGE}/panel/{week}" if week else PAGE
        bar = self.doc(url).by_id("log-actions")
        assert bar is not None
        return {b.text().strip(): b.get("hx-get") for b in bar.find_all("button")}

    def open_url(self) -> str:
        found = self.doc(PAGE).root.find_all("button", **{"data-command": "OpenWeeklyPlan"})
        return str(found[0].get("hx-get")) if found else ""

    def form(self, url: str) -> Any:
        form = self.doc(url).root.find("form")
        assert form is not None, url
        return form

    def send(self, form: Any, **typed: str) -> Any:
        """The form as a browser sends it: its hidden fields, then what was typed."""
        data = {i.get("name"): i.get("value") for i in form.find_all("input", type="hidden")}
        return self.post(form.get("hx-post"), data | typed)


def said(answer: Any) -> str:
    return unescape(answer.text)


def options(form: Any, name: str) -> dict[str, str]:
    """``value -> text`` of the picker ``name``, without its empty first entry."""
    select = form.find("select", name=name)
    assert select is not None, name
    return {o.get("value"): o.text() for o in select.find_all("option") if o.get("value")}


def done(answer: Any) -> None:
    assert answer.status_code == 200 and ": done" in answer.text, (answer.status_code, answer.text)
    assert answer.headers["HX-Refresh"] == "true"


@pytest.fixture
def acts(fresh_world: Any, htmlkit: Any, monkeypatch: pytest.MonkeyPatch) -> Acts:
    monkeypatch.setattr(weeks, "site_today", lambda ctx, project: TODAY, raising=False)
    aw = awp_world.World(fresh_world.target)
    aw.people()
    aw.editions()
    out = Acts(fresh_world, build_week_world(aw), htmlkit)
    for name in NAMES:
        state = {"working": "In progress", "draft": "Draft"}.get(name, "Issued")
        out.iwp[name] = out.ww.issued(state)
        out.key[name] = str(
            aw.rows("SELECT key FROM cur_core_record WHERE id = :i", i=out.iwp[name])[0]["key"]
        )
    with open_uow(fresh_world.target) as uow:
        conn = uow.conn()
        ctl = find_account(conn, username="ctl")
        assert ctl is not None
        grant_module_role(
            uow,
            GrantModuleRole(
                actor="user:ada", source="test", scope="company", account_id=ctl.account_id,
                project="project:P123", module="*", role="superuser", reason="test",
            ),
        )  # fmt: skip
        conn.execute(text(f"CREATE TABLE {CLASS_TABLE} (id TEXT PRIMARY KEY, cls TEXT)"))
        for name, record in out.iwp.items():
            cls = "restricted" if name in ("restricted", "secret_spare") else "internal"
            conn.execute(
                text(f"INSERT INTO {CLASS_TABLE} (id, cls) VALUES (:i, :c)"),
                {"i": record, "c": cls},
            )
    source = ConfidentialSource(
        record_types=frozenset({"awp.IWP"}),
        table=CLASS_TABLE,
        id_column="id",
        class_column="cls",
    )
    out.open_sources = original = tl_modules.confidential_sources
    monkeypatch.setattr(cf, "confidential_sources", lambda: [*original(), source])
    return out


def test_a_plain_user_opens_commits_and_judges(acts: Acts) -> None:
    bob = acts.person("bob")
    url = bob.open_url()
    assert url == f"{PAGE}/{NOW}/do/OpenWeeklyPlan/form"
    form = bob.form(url)
    assert f"Open week {NOW}? It cannot be undone." in form.text()
    assert form.find("p").text() == f"Week {NOW}"
    done(bob.send(form))
    row = bob.acts.world.reads("bob").get_weekly_plan("P123", NOW)
    assert (row.week_start, row.commitments) == ("2026-11-16", [])
    assert bob.open_url() == ""
    assert list(bob.buttons(NOW)) == ["Commit"]

    for name, hours in (("ok", "40"), ("working", "8.5")):
        form = bob.form(bob.buttons(NOW)["Commit"])
        assert "A commitment cannot be withdrawn." in form.text()
        offered = options(form, "iwp")
        assert acts.key[name] in offered and offered[acts.key[name]].startswith(acts.key[name])
        assert " · " in offered[acts.key[name]]
        assert not {acts.key["draft"], acts.key["restricted"]} & set(offered)
        assert form.find("input", name="foreman") is not None
        assert "Foreman (user:name; empty: the IWP's own)" in unescape(form.text())
        done(bob.send(form, iwp=acts.key[name], hours=hours, foreman=""))
    again = options(bob.form(bob.buttons(NOW)["Commit"]), "iwp")
    assert not {acts.key["ok"], acts.key["working"]} & set(again)
    assert acts.key["more"] in again

    ok, working = acts.key["ok"], acts.key["working"]
    assert list(bob.buttons(NOW)) == ["Commit", "Done", "Missed"]
    url = bob.buttons(NOW)["Done"]
    assert url.endswith("&outcome=done") and "iwp=" not in url
    form = bob.form(url)
    assert form.find("p").text() == f"Week {NOW}"
    assert options(form, "iwp") == {ok: f"{ok} · Issued", working: f"{working} · In progress"}
    picker = form.find("select", name="iwp").find_all("option")
    assert picker[0].get("value") == "" and all("selected" not in o.attrs for o in picker)
    assert form.find("select", name="reason") is None
    done(bob.send(form, iwp=ok))
    form = bob.form(bob.buttons(NOW)["Missed"])
    assert options(form, "iwp")[ok] == f"{ok} · Done"
    reasons = options(form, "reason")
    assert reasons
    reason = next(iter(reasons))
    done(bob.send(form, iwp=working, reason=reason))
    plan = acts.world.reads("bob").get_weekly_plan("P123", NOW)
    got = {c.iwp_key: (c.outcome, c.miss_reason, c.committed_hours) for c in plan.commitments}
    assert got == {ok: ("done", None, "40.0"), working: ("missed", reason, "8.5")}


def test_a_controller_closes_and_a_plain_user_may_not(acts: Acts) -> None:
    plan = acts.week("2026-11-02", "ok")
    acts.ww.outcome(plan, acts.iwp["ok"], "done")
    bob, ctl = acts.person("bob"), acts.person("ctl")
    assert "Close week" not in bob.buttons(FIRST)
    url = ctl.buttons(FIRST)["Close week"]
    form = ctl.form(url)
    assert f"Close {FIRST}? Its PPC is written and the week is final." in form.text()

    events = acts.world.events()
    refused = bob.send(form)  # the controller's very form, sent by the plain user
    assert refused.status_code == 403 and said(refused).count("!") >= 1, refused.text
    assert acts.world.events() == events

    done(ctl.send(ctl.form(url)))
    closed = ctl.doc(f"{PAGE}/panel/{FIRST}")
    assert "PPC 100.0%" in closed.pre()
    assert ctl.buttons(FIRST) == {}


def test_a_stale_version_and_a_closed_week_write_nothing(acts: Acts) -> None:
    plan = acts.week("2026-11-02", "ok")
    bob, ctl = acts.person("bob"), acts.person("ctl")
    forms = {label: bob.buttons(FIRST)[label] for label in bob.buttons(FIRST)}
    commit = bob.form(forms["Commit"])
    judged = bob.form(forms["Done"])
    close = ctl.form(ctl.buttons(FIRST)["Close week"])
    acts.ww.commit(plan, acts.iwp["more"])  # the week moves on
    events = acts.world.events()

    def stale(answer: Any) -> None:
        assert answer.status_code == 409 and weeks.STALE in said(answer), answer.text

    stale(bob.send(commit, iwp=acts.key["spare"], hours="8"))
    stale(bob.send(judged, iwp=acts.key["ok"]))
    stale(ctl.send(close))
    stale(bob.get(forms["Commit"]))
    bare = forms["Commit"].partition("?")[0]
    for query in ("", "?version=x", "?version=%C2%B2", "?version=-1", "?version=" + "9" * 19):
        stale(bob.get(bare + query))
        stale(bob.post(f"{PAGE}/{FIRST}/do/CloseWeek", {"version": query.partition("=")[2]}))
    assert acts.world.events() == events

    for name in ("ok", "more"):
        acts.ww.outcome(plan, acts.iwp[name], "done")
    current = ctl.buttons(FIRST)
    again = bob.form(bob.buttons(FIRST)["Commit"])
    done(ctl.send(ctl.form(current["Close week"])))
    events = acts.world.events()
    stale(bob.send(again, iwp=acts.key["spare"], hours="8"))
    version = str(acts.world.reads("bob").get_weekly_plan("P123", FIRST).version)
    url = f"{PAGE}/{FIRST}/do/CommitIwpToWeek"
    closed = bob.post(url, {"version": version, "iwp": acts.key["spare"], "hours": "8"})
    assert closed.status_code == 409 and "closed week" in said(closed), closed.text
    assert acts.world.events() == events


def test_open_takes_only_this_week_and_only_when_none_is_open(acts: Acts) -> None:
    bob = acts.person("bob")
    url = bob.open_url()
    events = acts.world.events()
    for week in ("2026-W46", "2026-W48"):
        for answer in (
            bob.post(f"{PAGE}/{week}/do/OpenWeeklyPlan"),
            bob.get(f"{PAGE}/{week}/do/OpenWeeklyPlan/form"),
        ):
            assert answer.status_code == 409 and weeks.LOOK_AGAIN in said(answer), answer.text
    assert acts.world.events() == events

    form = bob.form(url)
    acts.week("2026-11-02")  # someone opened a week since the page was shown
    events = acts.world.events()
    for answer in (bob.send(form), bob.get(url)):
        assert answer.status_code == 409 and weeks.ALREADY_OPEN in said(answer), answer.text
    assert acts.world.events() == events
    assert bob.open_url() == ""


def test_open_at_a_years_end_takes_the_iso_week_of_the_old_year(
    acts: Acts, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(weeks, "site_today", lambda ctx, project: date(2027, 1, 1))
    bob = acts.person("bob")
    url = bob.open_url()
    assert url == f"{PAGE}/2026-W53/do/OpenWeeklyPlan/form"
    done(bob.send(bob.form(url)))
    plan = acts.world.reads("bob").get_weekly_plan("P123", "2026-W53")
    assert plan.week_start == "2026-12-28"


def test_this_week_already_closed_offers_no_open(acts: Acts) -> None:
    bob = acts.person("bob")
    url = bob.open_url()
    form = bob.form(url)
    plan = acts.week("2026-11-16", "ok")
    acts.ww.outcome(plan, acts.iwp["ok"], "done")
    acts.ww.close(plan)
    events = acts.world.events()
    assert bob.open_url() == ""
    for answer in (bob.send(form), bob.get(url)):
        assert answer.status_code == 409 and weeks.THIS_WEEK_CLOSED in said(answer), answer.text
    assert acts.world.events() == events


def test_a_reader_without_the_view_word_gets_the_404_for_every_week(acts: Acts) -> None:
    bob = acts.person("bob")
    unknown = bob.get("/web/nowhere")
    refused = mock.Mock(side_effect=ForbiddenError("no view word"))
    with mock.patch.object(WebReadClient, "list_weekly_plans", refused):
        for week in (NOW, FIRST):
            url = f"{PAGE}/{week}/do/OpenWeeklyPlan"
            for answer in (bob.get(f"{url}/form"), bob.post(url)):
                assert answer.status_code == 404 and answer.content == unknown.content, url


def test_a_close_with_an_unjudged_commitment_is_refused(acts: Acts) -> None:
    acts.week("2026-11-02", "ok")
    ctl = acts.person("ctl")
    form = ctl.form(ctl.buttons(FIRST)["Close week"])
    events = acts.world.events()
    refused = ctl.send(form)
    assert refused.status_code == 422, refused.text
    assert "! weekly plan: outcomes missing" in said(refused)
    assert acts.world.events() == events


def test_a_bad_week_an_unknown_command_and_an_unknown_plan_are_the_one_404(acts: Acts) -> None:
    acts.week("2026-11-02", "ok")
    bob = acts.person("bob")
    unknown = bob.get("/web/nowhere")
    assert unknown.status_code == 404
    events = acts.world.events()
    bad = ("2026-W99", "2026-W00", "0000-W01", "2026-W1", "2026-W4%D9%A5", "x")
    urls = [f"{PAGE}/{week}/do/{c}" for week in bad for c in ("OpenWeeklyPlan", "CloseWeek")]
    urls += [f"{PAGE}/{FIRST}/do/RaiseConstraint", f"{PAGE}/2026-W01/do/CloseWeek"]
    urls += [f"/web/p/P%20X/weeks/{FIRST}/do/CloseWeek"]
    for url in urls:
        for answer in (bob.get(f"{url}/form?version=1"), bob.post(url, {"version": "1"})):
            assert answer.status_code == 404 and answer.content == unknown.content, url
    assert acts.world.events() == events


def test_a_hidden_iwp_key_answers_as_an_unknown_one(acts: Acts) -> None:
    acts.week("2026-11-02", "ok", "restricted")
    bob = acts.person("bob")
    offered = options(bob.form(bob.buttons(FIRST)["Done"]), "iwp")
    assert list(offered) == [acts.key["ok"]]
    version = str(acts.world.reads("bob").get_weekly_plan("P123", FIRST).version)
    events = acts.world.events()
    base = f"{PAGE}/{FIRST}/do"

    def asked(key: str) -> list[Any]:
        judged = {"version": version, "outcome": "done", "iwp": key}
        commit = {"version": version, "iwp": key, "hours": "8"}
        return [
            bob.post(f"{base}/RecordWeekOutcome", judged),
            bob.post(f"{base}/CommitIwpToWeek", commit),
        ]

    never = asked("IWP-NEVER")
    for name in ("restricted", "secret_spare"):
        for hidden, unknown in zip(asked(acts.key[name]), never, strict=True):
            assert hidden.status_code == unknown.status_code == 404
            assert hidden.content == unknown.content
    assert acts.world.events() == events


def test_an_iwp_of_another_week_is_the_404(acts: Acts) -> None:
    acts.week("2026-11-02", "ok")
    acts.week("2026-11-09", "more")
    bob = acts.person("bob")
    version = str(acts.world.reads("bob").get_weekly_plan("P123", FIRST).version)
    events = acts.world.events()
    data = {"version": version, "outcome": "done", "iwp": acts.key["more"]}
    url = f"{PAGE}/{FIRST}/do/RecordWeekOutcome"
    assert bob.post(url, data).status_code == 404
    assert (
        bob.get(
            f"{url}/form",
        ).status_code
        == 409
    )  # no version: nothing is resolved
    query = f"version={version}&outcome=maybe"
    assert bob.get(f"{url}/form?{query}").status_code == 404
    # an IWP already committed to the week is not committed again (it would lose its outcome)
    data = {"version": version, "iwp": acts.key["ok"], "hours": "8"}
    assert bob.post(f"{PAGE}/{FIRST}/do/CommitIwpToWeek", data).status_code == 404
    assert acts.world.events() == events


def test_a_reason_outside_the_list_and_bad_hours_write_nothing(acts: Acts) -> None:
    acts.week("2026-11-02", "ok")
    bob = acts.person("bob")
    missed = bob.form(bob.buttons(FIRST)["Missed"])
    commit = bob.form(bob.buttons(FIRST)["Commit"])
    events = acts.world.events()
    for reason in ("no-such-reason", ""):
        refused = bob.send(missed, iwp=acts.key["ok"], reason=reason)
        assert refused.status_code in (409, 422) and "reason" in said(refused), refused.text
    for hours in ("0", "x", ""):
        refused = bob.send(commit, iwp=acts.key["more"], hours=hours)
        assert refused.status_code == 422 and "!" in said(refused), refused.text
    assert acts.world.events() == events


def test_no_csrf_token_no_act(acts: Acts) -> None:
    bob = acts.person("bob")
    events = acts.world.events()
    url = f"{PAGE}/{NOW}/do/OpenWeeklyPlan"
    answer = bob.web.client.post(url, data={}, headers={"Origin": "http://127.0.0.1"})
    assert answer.status_code == 403 and answer.json()["error"] == "csrf_refused"
    assert acts.world.events() == events


# --- a slow line: no form of one week stands live under another week -----------------------------

_JS = """
const { chromium } = require('playwright');
const [base, token, list, first, second] = process.argv.slice(1);
const row = (week) => `#log-table tr[data-number="${week}"]`;
const judge = '#log-actions button[data-command=RecordWeekOutcome]';  // the first: Done
const sleep = (ms) => new Promise((done) => setTimeout(done, ms));
(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: 390, height: 800 } });
  await context.addCookies([{ name: 'tl_session', value: token, url: base + '/web/' }]);
  const page = await context.newPage();
  const asked = [];
  const posted = [];
  let gone = false;
  page.on('request', (r) => { if (r.method() === 'POST') posted.push(r.url()); });
  await page.route(/\\/panel\\//, async (route) => {
    await sleep(700);
    if (gone) return route.fulfill({ status: 404, body: 'gone' });
    return route.continue();
  });
  await page.route(/RecordWeekOutcome\\/form/, async (route) => {
    asked.push(route.request().url());
    await sleep(1200);
    return route.continue();
  });
  const press = () => page
    .evaluate((s) => document.querySelector(s).getBoundingClientRect(), judge)
    .then((box) => page.mouse.click(box.x + box.width / 2, box.y + box.height / 2));
  const says = (id, words) => page.waitForFunction(
    ([s, text]) => document.querySelector(s).textContent.includes(text), [id, words]);
  const open = async (week) => {
    await page.click(row(week));
    await says('#log-crumb', week);
  };
  const forms = () => page.locator('.tl-action-form').count();
  const inert = () => page.evaluate(() => ['#log-panel', '#log-actions']
    .map((s) => document.querySelector(s).inert));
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
  await page.click(judge);
  await open(second);
  await sleep(1500);
  out.late = [asked.length, await forms()];

  // the second's own form names it; while another row is on its way it takes no input
  await page.click(judge);
  await page.waitForSelector('.tl-action-form');
  out.form = [await page.textContent('.tl-form-about'),
    await page.getAttribute('.tl-action-form', 'hx-post'),
    await page.locator('.tl-action-form [name=iwp] option').allTextContents()];
  await page.selectOption('.tl-action-form [name=iwp]', { index: 1 });
  await page.click(row(first));
  out.pending = await inert();
  const box = await page.locator('.tl-action-form button[type=submit]').boundingBox();
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
  await says('#log-crumb', first);
  out.after = [await forms(), posted.length];

  // a row whose panel does not come leaves no live form behind
  await page.click(judge);
  await page.waitForSelector('.tl-action-form');
  gone = true;
  await page.click(row(second));
  await says('#log-status', 'Not found');
  out.dead = await inert();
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


def in_browser(acts: Acts, script: str, who: str, *argv: str) -> Any:
    """``script`` in Chromium against the app on a real port, signed in as ``who``."""
    token = acts.person(who).web.token
    server = uvicorn.Server(uvicorn.Config(acts.world.app, port=0, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 15
        while not server.started and time.monotonic() < deadline:
            time.sleep(0.05)
        assert server.started
        base = f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
        ran = subprocess.run(
            ["node", "-e", script, base, token, PAGE, *argv],
            env=_NODE_ENV,
            capture_output=True,
            text=True,
            timeout=120,
        )
    finally:
        server.should_exit = True
        thread.join(timeout=10)
    assert ran.returncode == 0, ran.stderr[-2000:]
    return json.loads(ran.stdout)


_browser = pytest.mark.skipif(not _browser_ready(), reason="node, playwright or Chromium missing")


@_browser
def test_on_a_slow_line_no_form_stands_under_another_week(acts: Acts) -> None:
    acts.week("2026-11-02", "ok")
    acts.week("2026-11-09", "more")
    out = in_browser(acts, _JS, "bob", FIRST, SECOND)
    assert out["early"] == 0, out
    assert out["late"] == [1, 0], out
    assert out["form"][0] == f"Week {SECOND}", out
    assert f"/weeks/{SECOND}/do/RecordWeekOutcome" in out["form"][1], out
    assert out["form"][2] == ["Choose", f"{acts.key['more']} · Issued"], out
    assert out["pending"] == [True, True], out
    assert out["after"] == [0, 0], out
    assert out["dead"] == [True, True], out


# --- a phone: a week of many commitments -----------------------------------------------------

_PHONE_JS = """
const { chromium } = require('playwright');
const [base, token, list, first, second] = process.argv.slice(1);
const row = (week) => `#log-table tr[data-number="${week}"]`;
(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: 390, height: 800 } });
  await context.addCookies([{ name: 'tl_session', value: token, url: base + '/web/' }]);
  const page = await context.newPage();
  const says = (id, words) => page.waitForFunction(
    ([s, text]) => document.querySelector(s).textContent.includes(text), [id, words]);
  const seen = (s) => page.evaluate((sel) => {
    const box = document.querySelector(sel).getBoundingClientRect();
    const hit = document.elementFromPoint(box.x + 20, box.y + box.height / 2);
    return box.top >= 0 && box.bottom <= innerHeight && document.querySelector(sel).contains(hit);
  }, s);
  const out = {};
  await page.goto(base + list);
  await page.click(row(second));
  await says('#log-crumb', second);
  out.bar = await page.evaluate(() => document.querySelector('#log-actions').offsetHeight);
  await page.click('#log-actions button[data-command=CloseWeek]');
  await page.waitForSelector('.tl-action-form');
  await page.click('.tl-action-form button[type=submit]');
  await says('#log-status', 'outcomes missing');
  out.seen = [await seen('#log-status'), await seen(row(first))];
  const box = await page.locator(row(first)).boundingBox();
  await page.mouse.click(box.x + 20, box.y + box.height / 2);  // no scrolling to it
  await says('#log-crumb', first);
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((error) => { console.error(error); process.exit(1); });
"""


@_browser
def test_on_a_phone_twelve_commitments_leave_the_refusal_and_the_rows_on_screen(
    acts: Acts,
) -> None:
    acts.week("2026-11-02", "ok")
    plan = acts.week("2026-11-09", "more")
    with mock.patch.object(cf, "confidential_sources", acts.open_sources):
        extra = [acts.ww.issued() for _ in range(11)]
    with open_uow(acts.world.target) as uow:  # an IWP with no class is hidden from everyone
        for record in extra:
            uow.conn().execute(
                text(f"INSERT INTO {CLASS_TABLE} (id, cls) VALUES (:i, 'internal')"), {"i": record}
            )
    with mock.patch.object(cf, "confidential_sources", acts.open_sources):
        for record in extra:
            acts.ww.commit(plan, record, hours="8")
    shown = acts.world.reads("ctl").get_weekly_plan("P123", SECOND).commitments
    assert len(shown) == 12
    out = in_browser(acts, _PHONE_JS, "ctl", FIRST, SECOND)
    assert out["bar"] < 150, out
    assert out["seen"] == [True, True], out


_TWO_BUTTONS = """
const { chromium } = require('playwright');
const [base, token, list, week, width] = process.argv.slice(1);
const sleep = (ms) => new Promise((done) => setTimeout(done, ms));
(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: Number(width), height: 800 } });
  await context.addCookies([{ name: 'tl_session', value: token, url: base + '/web/' }]);
  const page = await context.newPage();
  const asked = [];
  const posted = [];
  page.on('request', (r) => { if (r.method() === 'POST') posted.push(r.url()); });
  await page.route(/CloseWeek\\/form/, async (route) => {
    asked.push(route.request().url());
    await sleep(1200);
    return route.continue().catch(() => {});  // the page may have dropped the request
  });
  await page.goto(base + list + '?sel=' + week);
  await page.click('#log-actions button[data-command=CloseWeek]');
  await page.click('#log-actions button[data-command=RecordWeekOutcome]');  // the first: Done
  await page.waitForSelector('.tl-action-form [name=iwp]');
  const first = await page.getAttribute('.tl-action-form', 'hx-post');
  await sleep(1600);
  const then = await page.getAttribute('.tl-action-form', 'hx-post');
  console.log(JSON.stringify({ asked: asked.length, first, then, posted: posted.length }));
  await browser.close();
})().catch((error) => { console.error(error); process.exit(1); });
"""


@_browser
@pytest.mark.parametrize("width", ["390", "1360"])
def test_a_late_form_never_replaces_the_form_asked_for_after_it(acts: Acts, width: str) -> None:
    """Close week is pressed, its form is slow, then Done is pressed: Done's form stays."""
    plan = acts.week("2026-11-02", "ok")
    acts.ww.outcome(plan, acts.iwp["ok"], "done")
    out = in_browser(acts, _TWO_BUTTONS, "ctl", FIRST, width)
    assert out["asked"] == 1, out  # the slow form was on its way
    assert "RecordWeekOutcome" in out["first"] and out["then"] == out["first"], out
    assert out["posted"] == 0, out


_HEAD = """
const { chromium } = require('playwright');
const [base, token, list, week] = process.argv.slice(1);
const sleep = (ms) => new Promise((done) => setTimeout(done, ms));
(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: 390, height: 800 } });
  await context.addCookies([{ name: 'tl_session', value: token, url: base + '/web/' }]);
  const page = await context.newPage();
  const slow = (what, ms) => page.route(what, async (route) => {
    await sleep(ms);
    return route.continue().catch(() => {});
  });
  const form = () => page.locator('.tl-action-form');
  const inert = () => page.evaluate(() => ['#log-table', '#log-panel', '#log-actions']
    .map((s) => document.querySelector(s).inert));
  const row = `#log-table tr[data-number="${week}"]`;
  const out = {};
"""
_TAIL = """
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((error) => { console.error(error); process.exit(1); });
"""

_OPEN_AND_ROW = """
  await slow(/OpenWeeklyPlan\\/form/, 900);
  await page.goto(base + list);
  const open = 'button[data-command=OpenWeeklyPlan]';
  await page.click(open);
  await page.click(row);
  await sleep(1500);
  out.row = [await form().count(), await page.textContent('#log-crumb'), await inert()];

  await page.unroute(/OpenWeeklyPlan\\/form/);
  await slow(/\\/panel\\//, 900);
  await page.click(row);
  await page.click(open);
  await page.waitForSelector('.tl-action-form');
  out.open = [await form().getAttribute('hx-post'), await inert()];
"""


@_browser
def test_open_this_week_and_a_row_do_not_overtake_each_other(acts: Acts) -> None:
    plan = acts.week("2026-11-02", "ok")
    acts.ww.outcome(plan, acts.iwp["ok"], "done")
    acts.ww.close(plan)  # no open week is left, so the page offers Open
    out = in_browser(acts, _HEAD + _OPEN_AND_ROW + _TAIL, "ctl", FIRST)
    assert out["row"][0] == 0 and FIRST in out["row"][1], out  # the row's panel, not the form
    assert out["row"][2] == [False, False, False], out
    assert "OpenWeeklyPlan" in out["open"][0] and out["open"][1] == [False, False, False], out


_REFUSED = """
  await page.goto(base + list + '?sel=' + week);
  const judge = '#log-actions button[data-command=RecordWeekOutcome]';
  await page.click(judge);
  await page.waitForSelector('.tl-action-form [name=iwp]');
  await page.selectOption('.tl-action-form [name=iwp]', { index: 1 });
  await page.evaluate(() => {  // a stale version: the server refuses
    document.querySelector('.tl-action-form [name=version]').value = '1';
  });
  await slow(/do\\/RecordWeekOutcome$/, 900);
  await page.click('.tl-action-form button[type=submit]');
  out.sent = await inert();
  await page.evaluate((s) => document.querySelectorAll(s)[1].click(), judge);  // Missed, too early
  await sleep(1800);
  out.forms = await form().count();
  out.status = await page.textContent('#log-status');
  out.after = await inert();
"""


@_browser
def test_a_refusal_shows_though_another_button_was_pressed_meanwhile(acts: Acts) -> None:
    acts.week("2026-11-02", "ok", "more")
    out = in_browser(acts, _HEAD + _REFUSED + _TAIL, "ctl", FIRST)
    assert out["sent"] == [True, False, True], out
    assert out["status"].strip().startswith("!") and out["forms"] == 1, out
    assert out["after"] == [False, False, False], out


_OTHER_POST = """
  await page.goto(base + list + '?sel=' + week);
  await page.click('#log-actions button[data-command=CloseWeek]');
  await page.waitForSelector('.tl-action-form');
  await page.evaluate(() => {  // a stale version: the server refuses
    document.querySelector('.tl-action-form [name=version]').value = '1';
  });
  await slow(/do\\/CloseWeek$/, 1500);
  await page.route(/other-post/, async (route) => {
    await sleep(600);
    return route.fulfill({ status: 200, body: '' });
  });
  const answered = page.waitForResponse(/other-post/);
  await page.evaluate(() => {  // as a "New" button pressed just before Yes
    htmx.ajax('POST', '/web/other-post', { source: '#log-filter', swap: 'none' });
  });
  await page.click('.tl-action-form button[type=submit]');
  await answered;
  await sleep(200);
  out.between = await inert();
  await sleep(1200);
  out.status = await page.textContent('#log-status');
  out.after = await inert();
"""


@_browser
def test_another_answer_does_not_release_the_list_while_a_form_is_sent(acts: Acts) -> None:
    plan = acts.week("2026-11-02", "ok")
    acts.ww.outcome(plan, acts.iwp["ok"], "done")
    out = in_browser(acts, _HEAD + _OTHER_POST + _TAIL, "ctl", FIRST)
    assert out["between"] == [True, False, True], out
    assert out["status"].strip().startswith("!") and out["after"] == [False, False, False], out
