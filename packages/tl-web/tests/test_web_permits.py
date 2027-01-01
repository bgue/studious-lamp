"""The live permits on the web: ``GET /web/p/{project}/permits`` (P2-WEB A-T04).

The board's live permits (Lapsed, Suspended, Active) are the rows; ``?view=all`` is the whole list.
The clock is the permit world's own (``world.at``), patched into the two clocks the page reads:
``tl_web.webroute.page_now`` (the "as of" line) and the permit routes' ``utcnow`` (Lapsed).
``ada`` is the admin, ``dora`` a document controller who reads restricted records, ``uma`` a plain
user, ``rob`` the requester and holder of the permits they ask for, ``bot`` an agent.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tl_adapters.backend import open_backend
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_api.app import create_app
from tl_api.settings import ApiSettings
from tl_api.tokens import TokenStore
from tl_core.auth import accounts, module_roles
from tl_core.auth.errors import ForbiddenError
from tl_core.schema_provider import use_provider
from tl_core.settings.service import set_setting
from tl_mod_permits import routes as permit_routes
from tl_mod_permits.handlers import common as common_handlers
from tl_mod_permits.handlers import permit as permit_handlers
from tl_testkit.permits.permit_world import PASSWORD, World, shared_provider
from tl_web import present, routers, webroute
from tl_web.log import LOGS
from tl_web.pages import permits as pages_permits
from tl_web.reads import WebReadClient

P = "P123"
OWN = "http://127.0.0.1"
PAGE = f"/web/p/{P}/permits"
UNKNOWN = f"{PAGE}/panel/P123-PTW-9999"
READERS = ("ada", "dora", "uma", "rob")


@dataclass
class Person:
    client: TestClient
    htmlkit: Any

    def get(self, url: str, **kwargs: Any) -> Any:
        return self.client.get(url, **kwargs)

    def doc(self, url: str, **kwargs: Any) -> Any:
        answer = self.get(url, **kwargs)
        assert answer.status_code == 200, (url, answer.status_code, answer.text)
        return self.htmlkit.parse(answer.text)

    def panel_text(self, url: str) -> str:
        """The visible text of the panel itself (the status line comes out of band, not here)."""
        doc = self.doc(url)
        return self.htmlkit.visible(doc.by_id("log-panel") or doc.root)

    def hrefs(self, url: str, **kwargs: Any) -> list[str]:
        return [href for href, _ in self.doc(url, **kwargs).links()]


@dataclass
class Site:
    app: Any
    world: World
    htmlkit: Any
    agent_token: str

    def _client(self, cookie: str) -> TestClient:
        client = TestClient(self.app, base_url=OWN, follow_redirects=False)
        client.headers["Cookie"] = f"tl_session={cookie}"
        return client

    def person(self, name: str) -> Person:
        client = TestClient(self.app, base_url=OWN, follow_redirects=False)
        answer = client.post(
            "/web/sign-in",
            data={"username": name, "password": PASSWORD},
            headers={"Origin": OWN},
        )
        token = answer.headers["set-cookie"].split(";")[0].partition("=")[2]
        return Person(self._client(token), self.htmlkit)

    def agent(self) -> Person:
        return Person(self._client(self.agent_token), self.htmlkit)

    def board_keys(self, name: str) -> list[str]:
        """The keys of the board as the JSON route answers them to ``name``."""
        answer = TestClient(self.app, base_url=OWN).post(
            "/auth/sign-in", json={"username": name, "password": PASSWORD}
        )
        assert answer.status_code == 200, answer.text
        api = TestClient(self.app, base_url=OWN)
        api.headers["Authorization"] = f"Bearer {answer.json()['token']}"
        body = api.get("/permits/board", params={"project": P}).json()
        return [row["key"] for area in body["areas"] for row in area["rows"]]

    def key_of(self, record: str) -> str:
        return str(self.world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=record))


@pytest.fixture(autouse=True)
def kinds() -> Iterator[None]:
    with use_provider(shared_provider()):
        yield


@pytest.fixture
def site(
    new_db: Callable[[], DbTarget],
    tmp_path: Path,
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
        made = accounts.create_account(
            uow, username="bot", display_name="Bot", kind="agent", roles=["user"],
            password=None, by="svc:test",
        )  # fmt: skip
    with open_uow(db) as uow:
        _, agent_token = accounts.issue_agent_token(
            uow, account_id=made.account_id, label="permit-tests",
            expires_at=datetime.now(UTC) + timedelta(days=1), by="svc:test",
        )  # fmt: skip
    # the permit world's clock, in every place the page and its reads ask the time
    for module, name in (
        (permit_handlers, "now"),
        (common_handlers, "now"),
        (permit_routes, "utcnow"),
        (webroute, "page_now"),
    ):
        monkeypatch.setattr(module, name, lambda: world.at)
    factory = open_backend(db)
    tokens = tmp_path / "tokens.json"
    app = create_app(
        factory, settings=ApiSettings(db_path=db, tokens_path=tokens), tokens=TokenStore(tokens)
    )
    try:
        yield Site(app, world, htmlkit, agent_token)
    finally:
        factory.close()


def refuse_the_view_word(monkeypatch: pytest.MonkeyPatch, actor: str) -> None:
    """``actor`` holds no ``permits.view`` word (its table word is ``read`` for ``permits``); every
    other word is as it is."""
    real = module_roles.holds_word

    def without_word(conn: Any, holder: Any, **kwargs: Any) -> bool:
        if holder.actor == actor and kwargs.get("module") == "permits":
            if kwargs.get("word") == "read":
                return False
        return real(conn, holder, **kwargs)

    monkeypatch.setattr(module_roles, "holds_word", without_word)


def live(site: Site) -> dict[str, str]:
    """An Active permit, a Suspended one and a Requested one (not live), by name."""
    world = site.world
    suspended = world.active()
    world.call("uma", "SuspendPermit", permit=suspended, reason="gas alarm")
    return {"active": world.active(), "suspended": suspended, "requested": world.request()}


def state_of(doc: Any, number: str) -> str:
    row = next(r for r in doc.log_rows() if r.get("data-number") == number)
    return row.find_all("td")[doc.headers("log-table").index("State")].text().strip()


def test_the_page_is_mounted_and_registered_and_hides_a_refusal(site: Site) -> None:
    assert any(r is pages_permits.router for r in routers.page_routers())
    assert LOGS["permits"].SLUG == "permits"
    assert pages_permits.PermitWebLog.HIDE_FORBIDDEN is True


def test_the_board_lists_the_live_permits_and_no_other(site: Site) -> None:
    got = live(site)
    doc = site.person("sue").doc(PAGE)
    shown = sorted(r.get("data-number") for r in doc.log_rows())
    assert shown == sorted([site.key_of(got["active"]), site.key_of(got["suspended"])])
    assert site.key_of(got["requested"]) not in shown
    assert doc.headers("log-table")[:3] == ["Number", "Subject", "State"]
    assert doc.regions() == list(site.htmlkit.LOG_REGIONS)


def test_a_lapsed_permit_reads_lapsed_in_the_row_and_the_panel(site: Site) -> None:
    world = site.world
    permit = world.active()
    key = site.key_of(permit)
    valid = datetime.fromisoformat(str(world.row(permit)["valid_until"]))
    world.at = valid + timedelta(hours=1)  # the clock is past the permit's validity
    sue = site.person("sue")
    assert state_of(sue.doc(PAGE), key) == "Lapsed"
    doc = sue.doc(f"{PAGE}/panel/{key}")
    states = [n.text() for n in doc.root.descendants()]
    assert "Lapsed · STOP, revalidate" in states, states
    assert not [t for t in states if t.startswith("Active")]


def test_a_filled_page_and_panel_hold_nothing_technical_for_a_plain_reader(site: Site) -> None:
    permit = live(site)["active"]
    site.world.gas_test(permit)
    key = site.key_of(permit)
    uma = site.person("uma")
    for path in (PAGE, f"{PAGE}/panel/{key}"):
        for query in ({}, {"mode": "technical"}):
            text = uma.doc(path, params=query).visible_text()
            assert key in text, path
            assert present.find_technical(text, present.Labels()) == [], (path, query)
            assert permit not in text and "user:" not in text, (path, query)


def test_the_as_of_line_is_the_clock_of_the_page(site: Site) -> None:
    world = site.world
    live(site)
    world.at = world.at + timedelta(minutes=17)
    status = site.person("sue").doc(PAGE).status()
    assert status.startswith("2 permits: ")
    assert status.endswith(f" · as of {world.at:%Y-%m-%d %H:%M} UTC")


def test_the_page_and_the_panel_are_not_cached(site: Site) -> None:
    got = live(site)
    sue = site.person("sue")
    page = sue.get(PAGE)
    panel = sue.get(f"{PAGE}/panel/{site.key_of(got['active'])}")
    assert page.headers["cache-control"] == "no-store"
    assert panel.headers["cache-control"] == "no-store"


def test_view_all_is_the_whole_list_and_the_board_is_not(site: Site) -> None:
    got = live(site)
    sue = site.person("sue")
    board = [r.get("data-number") for r in sue.doc(PAGE).log_rows()]
    whole = [r.get("data-number") for r in sue.doc(PAGE, params={"view": "all"}).log_rows()]
    assert site.key_of(got["requested"]) not in board
    assert site.key_of(got["requested"]) in whole
    assert set(board) <= set(whole)


def test_a_permit_that_is_not_live_opens_from_the_whole_list(site: Site) -> None:
    key = site.key_of(live(site)["requested"])
    sue = site.person("sue")
    page = sue.doc(PAGE, params={"view": "all"})
    (row,) = [r for r in page.log_rows() if r.get("data-number") == key]
    assert row.get("hx-get") == f"{PAGE}/panel/{key}?view=all"
    opened = sue.doc(row.get("hx-get"))
    assert opened.status() == page.status() and "Requested" in opened.root.text()
    assert sue.get(f"{PAGE}/panel/{key}").status_code == 404  # not on the board's own page
    typed = sue.doc(PAGE, params={"view": "every&thing"}).log_rows()
    assert all("?" not in r.get("hx-get") for r in typed)


def test_a_cut_list_says_so_in_the_summary(site: Site, monkeypatch: pytest.MonkeyPatch) -> None:
    live(site)
    monkeypatch.setattr(pages_permits, "LIMIT", 2)
    doc = site.person("sue").doc(PAGE, params={"view": "all"})
    assert len(doc.log_rows()) == 2
    assert doc.status().endswith(" · first 2 shown")


@pytest.mark.parametrize(
    ("params", "read"),
    [({}, "get_permit_board"), ({"view": "all"}, "list_permits")],
)
def test_the_clock_is_read_before_the_permits(
    site: Site, monkeypatch: pytest.MonkeyPatch, params: dict[str, str], read: str
) -> None:
    live(site)
    events: list[str] = []
    real_clock = webroute.page_now
    real_read = getattr(WebReadClient, read)

    def clock() -> datetime:
        events.append("clock")
        return real_clock()

    def permits(self: Any, *args: Any, **kwargs: Any) -> Any:
        events.append("permits")
        return real_read(self, *args, **kwargs)

    monkeypatch.setattr(webroute, "page_now", clock)
    monkeypatch.setattr(WebReadClient, read, permits)
    assert site.person("sue").get(PAGE, params=params).status_code == 200
    assert events.index("clock") < events.index("permits"), events


def test_the_panel_action_urls_carry_the_version_shown(site: Site) -> None:
    permit = site.world.active()
    panel = site.person("sue").doc(f"{PAGE}/panel/{site.key_of(permit)}")
    buttons = {b.get("data-command"): b for b in panel.root.find_all("button")}
    suspend = buttons["SuspendPermit"].get("hx-get")
    assert suspend.endswith(f"/form?version={site.world.version(permit)}"), suspend


def test_the_panel_shows_the_gas_tests_of_the_permit(site: Site) -> None:
    permit = site.world.active()
    site.world.gas_test(permit, result="pass")
    text = site.person("sue").panel_text(f"{PAGE}/panel/{site.key_of(permit)}")
    assert "Gas tests (UTC)" in text
    assert f"Pass {site.world.at:%Y-%m-%d %H:%M} by" in text


def test_the_hand_back_link_only_where_the_form_is_offered(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = site.world
    rob = site.person("rob")  # the requester of the permit: the hand-back form is theirs
    permit = world.active()
    key = site.key_of(permit)
    panel = f"{PAGE}/panel/{key}"
    link = f"/web/forms/for/{key}?project={P}&stage=hand_back"
    assert link in rob.hrefs(panel)
    assert link not in site.person("sue").hrefs(panel)  # not the requester: no form, no link

    with monkeypatch.context() as patch:
        patch.setattr(
            WebReadClient, "get_form_for_record", lambda *a, **k: SimpleNamespace(available=False)
        )
        assert link not in rob.hrefs(panel)

    def forbidden(*args: Any, **kwargs: Any) -> Any:
        raise ForbiddenError("no")

    with monkeypatch.context() as patch:
        patch.setattr(WebReadClient, "get_form_for_record", forbidden)
        assert rob.get(panel).status_code == 200
        assert link not in rob.hrefs(panel)

    world.call("sue", "HandBackPermit", permit=permit, handback_note="safe")
    assert link not in rob.hrefs(panel, params={"view": "all"})  # not live: no link


@pytest.mark.parametrize("reader", READERS)
def test_each_reader_sees_the_rows_the_board_gives_that_reader(site: Site, reader: str) -> None:
    world = site.world
    got = live(site)
    # a permit for a restricted record: the requester reads it, the admin approves and issues it
    secret = world.request("dora", for_record_id=world.hidden_record())
    world.call("ada", "ApprovePermit", permit=secret)
    world.issue(secret, who="ada")
    hidden = site.key_of(secret)

    who = site.person(reader)
    doc = who.doc(PAGE)
    shown = sorted(r.get("data-number") for r in doc.log_rows())
    assert shown == sorted(site.board_keys(reader))
    assert doc.status().startswith(present.permit_text.permit_count(len(shown)) + ": ")
    assert site.key_of(got["requested"]) not in shown
    if reader in ("ada", "dora"):
        assert hidden in shown
    else:
        assert hidden not in shown
        assert who.get(f"{PAGE}/panel/{hidden}").content == who.get(UNKNOWN).content


def test_the_agent_is_refused_with_401(site: Site) -> None:
    assert site.agent().get(PAGE).status_code == 401


def test_without_the_view_word_the_page_and_the_panel_are_the_404(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    permit = site.world.active()
    uma = site.person("uma")
    unknown = uma.get(UNKNOWN)
    refuse_the_view_word(monkeypatch, "user:uma")
    page = uma.get(PAGE)
    assert page.status_code == 404 and page.content == unknown.content
    panel = uma.get(f"{PAGE}/panel/{site.key_of(permit)}")
    assert panel.status_code == 404 and panel.content == unknown.content
