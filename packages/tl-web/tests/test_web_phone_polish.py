"""The rough spots of the phone and record pages (B-T10).

One Chromium run at 390 px over the inspection log, the feed, the weekly plans (the web world) and
the permits (the permit world), each with a long title: the document is as wide as the window and
no cell is wider than its card; the record page shows no box until a form is asked for. The
``today`` count of active permits is the permit page's.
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
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
import uvicorn
from fastapi.testclient import TestClient
from tl_adapters.backend import open_backend
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_api.app import create_app
from tl_api.routes.route import site_today
from tl_api.settings import ApiSettings
from tl_api.tokens import TokenStore
from tl_core import confidentiality as cf
from tl_core.auth.module_roles import require_command_access
from tl_core.modules import module_commands
from tl_core.schema_provider import use_provider
from tl_core.settings.service import set_setting
from tl_mod_permits import routes as permit_routes
from tl_mod_permits.handlers import common as common_handlers
from tl_mod_permits.handlers import permit as permit_handlers
from tl_testkit.awp import awp_world
from tl_testkit.awp.progress_world import build_week_world
from tl_testkit.permits.permit_world import PASSWORD, World, shared_provider
from tl_testkit.quality.insp_world import QUESTIONS
from tl_web import webroute

P = "/web/p/P123"
OWN = "http://127.0.0.1"
LONG = "A very long subject that must wrap " * 4 + "and-one-unbroken-reference-" * 2


# --- the permit world ----------------------------------------------------------------------------


@dataclass
class Permits:
    app: Any
    world: World

    def token(self, name: str) -> str:
        client = TestClient(self.app, base_url=OWN, follow_redirects=False)
        answer = client.post(
            "/web/sign-in",
            data={"username": name, "password": PASSWORD},
            headers={"Origin": OWN},
        )
        return answer.headers["set-cookie"].split(";")[0].partition("=")[2]

    def get(self, name: str, url: str) -> str:
        client = TestClient(self.app, base_url=OWN, follow_redirects=False)
        client.headers["Cookie"] = f"tl_session={self.token(name)}"
        answer = client.get(url)
        assert answer.status_code == 200, (url, answer.status_code)
        return answer.text


@pytest.fixture
def permits(
    new_db: Callable[[], DbTarget], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Permits]:
    with use_provider(shared_provider()):
        db = new_db()
        create_schema(db)
        world = World(db)
        world.people()
        with open_uow(db) as uow:
            set_setting(
                uow, key="project.time_zone", layer="company", value="UTC",
                actor="user:sue", source="test", reason="test",
            )  # fmt: skip
        for module, name in (
            (permit_handlers, "now"),
            (common_handlers, "now"),
            (permit_routes, "utcnow"),
            (webroute, "page_now"),
        ):
            monkeypatch.setattr(module, name, lambda: world.at)
        factory = open_backend(db)
        tokens = tmp_path / "permit-tokens.json"
        app = create_app(
            factory, settings=ApiSettings(db_path=db, tokens_path=tokens), tokens=TokenStore(tokens)
        )
        try:
            yield Permits(app, world)
        finally:
            factory.close()


def test_today_counts_the_active_permits_as_the_permit_page_does(permits: Permits) -> None:
    world = permits.world
    suspended = world.active()
    world.call("uma", "SuspendPermit", permit=suspended, reason="gas alarm")
    world.active()
    page = permits.get("sue", f"{P}/permits")
    today = permits.get("sue", f"{P}/today")
    active = re.search(r"\b(\d+) Active\b", page)
    assert active is not None and active.group(1) == "1"
    assert f">Live permits: 2 items ({active.group(1)} active)</a>" in today


# --- the browser ---------------------------------------------------------------------------------

#: Opens each path at 390 px and prints how much wider than the window the document is, how many
#: cells of the log's rows reach past their card and how many rows there are. On a record page it
#: prints the height of the panel before a button is pressed, and after its form has arrived.
_JS = """
const { chromium } = require('playwright');
(async () => {
  const [base, token, paths] = process.argv.slice(1);
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
  await context.addCookies([{ name: 'tl_session', value: token, url: base + '/web/' }]);
  const page = await context.newPage();
  const out = [];
  for (const path of JSON.parse(paths)) {
    await page.goto(base + path);
    const got = await page.evaluate(() => {
      const cells = [...document.querySelectorAll('#log-table tbody td')];
      const over = cells.filter((td) => {
        const box = td.getBoundingClientRect();
        const card = td.parentElement.getBoundingClientRect();
        return box.width > 0 && (box.right > card.right + 0.5 || td.scrollWidth > td.clientWidth);
      });
      const panel = document.querySelector('#log-panel');
      const cut = [...document.querySelectorAll('.tl-panel-text')]
        .filter((pre) => pre.scrollWidth > pre.clientWidth);
      const bar = document.querySelector('.tl-record #log-actions');
      const link = [...document.querySelectorAll('#log-actions a.tl-btn')]
        .find((a) => a.textContent === 'Record result');
      return {
        wide: document.documentElement.scrollWidth - innerWidth,
        over: over.length,
        cut: cut.length,
        gap: bar && bar.offsetHeight
          ? document.querySelector('#rec-body').getBoundingClientRect().top
            - bar.getBoundingClientRect().bottom : null,
        rows: document.querySelectorAll('#log-table tbody tr').length,
        posts: document.querySelectorAll('.tl-feed-item').length,
        panel: panel && panel.getBoundingClientRect().height,
        record: link ? link.getBoundingClientRect().height : null,
      };
    });
    const act = await page.$('.tl-record #log-actions button');
    if (act) {
      await act.click();
      await page.waitForSelector('.tl-action-form');
      got.asked = await page.evaluate(
        () => document.querySelector('#log-panel').getBoundingClientRect().height);
    }
    out.push(got);
  }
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


def measure(app: Any, token: str, paths: list[str]) -> list[dict[str, Any]]:
    """``paths`` in Chromium against ``app`` on a real port, with the session ``token``."""
    server = uvicorn.Server(uvicorn.Config(app, port=0, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 15
        while not server.started and time.monotonic() < deadline:
            time.sleep(0.05)
        assert server.started
        base = f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
        ran = subprocess.run(
            ["node", "-e", _JS, base, token, json.dumps(paths)],
            env=_NODE_ENV,
            capture_output=True,
            text=True,
            timeout=120,
        )
    finally:
        server.should_exit = True
        thread.join(timeout=10)
    assert ran.returncode == 0, ran.stderr[-2000:]
    return list(json.loads(ran.stdout))


def run(world: Any, who: str, name: str, **fields: Any) -> str:
    """A command as ``who``: the access word first, then the handler as the actor's viewer."""
    row = {c.name: c for c in module_commands()}[name]
    cmd = row.model(actor=f"user:{who}", source="test", scope="project:P123", **fields)
    with world.backend(False) as uow:
        conn = uow.conn()
        require_command_access(conn, cmd)
        with cf.use_viewer(cf.viewer_for_actor(conn, cmd.actor)):
            return str(row.handler(uow, cmd).stream_id)


@pytest.mark.skipif(not _browser_ready(), reason="node, playwright or Chromium missing")
def test_on_a_phone_nothing_is_wider_than_the_screen_and_no_empty_box_shows(
    fresh_world: Any, permits: Permits
) -> None:
    world = fresh_world
    checklist = run(world, "bob", "CreateChecklist", title="Pre-check", questions=QUESTIONS)
    run(world, "boss", "PublishChecklist", checklist=checklist)
    inspection = run(
        world, "bob", "PlanInspection", subject_id=world.ids["open"], title=LONG, point="hold"
    )
    day = site_today(world.app.state.ctx, "P123") + timedelta(days=1)
    run(
        world, "bob", "ScheduleInspection", inspection=inspection, checklist=checklist,
        scheduled_for=day.isoformat(), inspector="user:bob",
    )  # fmt: skip
    posted = world.api("bob").post(
        "/commands/PostToFeed", json={"scope": "project:P123", "body": LONG.replace(" ", "")}
    )
    assert posted.status_code == 200, posted.text
    weeks = awp_world.World(world.target)
    weeks.people()
    weeks.editions()
    week = build_week_world(weeks)
    week.commit(week.open("2026-11-09"), week.issued())
    bob = world.web("bob")
    log, feed, plans, record = measure(
        world.app,
        bob.token,
        [f"{P}/inspections", f"{P}/feed", f"{P}/weeks", f"{P}/records/{inspection}"],
    )

    with use_provider(shared_provider()):
        permits.world.active(work_description=LONG)
        permit = permits.world.active()
        listing, permit_record = measure(
            permits.app, permits.token("sue"), [f"{P}/permits", f"{P}/records/{permit}"]
        )

    for name, got in (("inspections", log), ("weeks", plans), ("permits", listing)):
        assert got["rows"] >= 1, name
        assert (got["wide"], got["over"], got["cut"]) == (0, 0, 0), (name, got)
    assert permit_record["gap"] >= 8, permit_record  # the buttons do not touch the text below
    assert feed["posts"] >= 1 and feed["wide"] == 0, feed
    assert log["record"] is not None and log["record"] >= 44, log
    assert record["panel"] == 0 and record["wide"] == 0, record
    assert permit_record["panel"] == 0 and permit_record["asked"] > 0, permit_record
