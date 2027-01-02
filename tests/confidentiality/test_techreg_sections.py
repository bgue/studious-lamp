"""The roll-up and the inspection and test plan on an item's page, every door, as five kinds of
reader (P2-REGISTER T05; ADR-0016): a viewer and a register controller without clearance, the
document controller, the administrator and an agent. What is under a hidden item is counted for
those who may read it and is, for the others, as if it had never been made.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from unittest import mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.engine import Engine
from textual.pilot import Pilot
from tl_adapters.backend import open_backend
from tl_adapters.db import DbTarget, create_schema, is_postgres, open_uow
from tl_api.app import create_app
from tl_api.client import ApiClient
from tl_api.routes.registers import MSG_AGENT
from tl_api.settings import ApiSettings
from tl_api.tokens import TokenStore, add_token
from tl_cli import session
from tl_cli.main import app as cli_app
from tl_core.auth import accounts, module_roles, queries, sessions
from tl_core.kit import reads
from tl_core.util import new_ulid
from tl_mod_schemareg.handlers.adoption import AdoptSchemaPackage
from tl_mod_schemareg.handlers.packages import (
    AnalyseSchemaPackage,
    ApproveSchemaPackage,
    DraftSchemaPackage,
    PublishSchemaPackage,
    SubmitSchemaPackage,
)
from tl_mod_schemareg.testing import ADMIN, RegistryWorld
from tl_testkit.kit.world import SCOPE, KitWorld
from tl_testkit.tui.helpers import run_pilot, screen_text, settle
from tl_tui.app import TlApp
from tl_tui.client import ClientInterface
from tl_tui.embedded import EmbeddedClient
from tl_tui.errors import CLIENT_ERRORS, describe_error
from tl_tui.remote import RemoteClient
from tl_tui.widgets.register_log import RegisterLogScreen
from tl_tui.widgets.register_page import RegisterPage
from typer.testing import CliRunner, Result

REPO = Path(__file__).resolve().parents[2]
NAME = "co.acme.techreg.piping"
PACK = f"{NAME}@1.1.0"
NO_FORM = "        evidence: {form: weld-fitup-record, version: 1}\n"
PASSWORD = "correct horse battery"  # KitWorld's
SLUG = "technical-items"
OWN = "http://127.0.0.1"
LOW_READERS = ("user:vera", "user:con")
CLEARED_READERS = ("user:dora", "user:ada")
AGENT = "agent:bot"
AGENT_ON_WEB = "agents have no web session"
#: What a page holds that differs between two requests.
_PER_REQUEST = r'(name="csrf-token" content=|name="csrf" value=|nonce=)"[^"]*"'
TRAVELER_READ = "FROM cur_route_traveler t "  # how the roll-up asks for its travelers


class World(KitWorld):
    def readers(self) -> None:
        self.people()
        self._person("vera", ("user",))
        self._grant("vera", "*", "viewer")
        self._person("con", ("user",))
        self._grant("con", "techreg", "superuser")
        with open_uow(self.db) as uow:
            accounts.create_account(
                uow,
                username="bot",
                display_name="Bot",
                kind="agent",
                roles=["user"],
                password=None,
                by="svc:test",
            )

    def item(self, item_type: str, **fields: Any) -> str:
        return str(self.call("CreateItem", item_type=item_type, pack=PACK, **fields).stream_id)

    def line(self) -> str:
        data = {"class": "A1A", "size": 6, "service": "Crude feed", "fluid_code": "P"}
        return self.item("piping.line", key=f"L-{new_ulid()[-12:]}", values={"piping_line": data})

    def weld(self, parent: str) -> str:
        data = {"size_in": 6, "weld_type": "BW", "shop_or_field": "field", "pwht_required": False}
        return self.item("piping.weld", parent_id=parent, values={"weld": data})

    def confirmed_weld(self, iso: str) -> str:
        weld = self.weld(iso)
        made = self.call(
            "CreateTraveler",
            subject_id=weld,
            route_package=NAME,
            route_id="cs-butt-weld",
            route_version=1,
        )
        traveler = str(made.stream_id)
        done = self.call("RecordStep", traveler_id=traveler, step_key="fitup")
        self.call(
            "ConfirmStep",
            who="ada",
            traveler_id=traveler,
            step_key="fitup",
            attempt=1,
            seen_fact_event_ids=[str(done.events[0].event_id)],
        )
        return weld

    def restrict(self, item: str) -> None:
        self.call("SetItemClass", who="ada", item=item, item_class="restricted", reason="held")

    def key_of(self, item: str) -> str:
        return str(self.scalar("SELECT item_key FROM cur_techreg_item WHERE id = :i", i=item))


@contextmanager
def built(target: DbTarget) -> Iterator[World]:
    create_schema(target)
    registry = RegistryWorld(target)
    with registry.installed():
        world = World(target, "techreg")
        world.readers()
        content = (REPO / "dev" / "seed" / "demo_project" / "data" / f"{PACK}.yaml").read_text()
        assert NO_FORM in content
        made = registry.do(DraftSchemaPackage, content=content.replace(NO_FORM, "")).stream_id
        registry.do(AnalyseSchemaPackage, package_id=made)
        registry.do(SubmitSchemaPackage, package_id=made)
        registry.do(ApproveSchemaPackage, ADMIN, package_id=made)
        registry.do(PublishSchemaPackage, ADMIN, package_id=made, auto_adopt=False)
        registry.do(
            AdoptSchemaPackage,
            ADMIN,
            project=SCOPE.removeprefix("project:"),
            package=NAME,
            version="1.1.0",
        )
        try:
            yield world
        finally:
            world.close()


@pytest.fixture
def world(new_db: Callable[[], DbTarget]) -> Iterator[World]:
    with built(new_db()) as made:
        yield made


# --- the four doors -----------------------------------------------------------------------------

Sections = list[dict[str, Any]]


@dataclass
class Answer:
    """What a door said: the sections of a record it showed, else its refusal (``said``)."""

    sections: Any = None
    said: str = ""


class Doors:
    def __init__(self, world: World, tmp: Path) -> None:
        self.world, self.tmp = world, tmp
        self.factory = open_backend(world.db)
        tokens = tmp / "tokens.json"
        self.tokens = {AGENT: add_token(tokens, AGENT)}
        for who in (*LOW_READERS, *CLEARED_READERS):  # a session: the person's own clearance
            _, self.tokens[who] = sessions.sign_in(
                self.factory, username=who.removeprefix("user:"), password=PASSWORD
            )
        settings = ApiSettings(db_path=world.db, tokens_path=tokens)  # type: ignore[arg-type]
        self.app = create_app(self.factory, settings=settings, tokens=TokenStore(tokens))

    def close(self) -> None:
        self.factory.close()

    def api(self, who: str, key: str) -> Answer:
        with TestClient(self.app) as client:
            found = client.get(
                f"/projects/P123/registers/{SLUG}/records/{key}",
                headers={"Authorization": f"Bearer {self.tokens[who]}"},
            )
        if found.status_code != 200:
            body = found.json()
            return Answer(said=f"{found.status_code} {body['error']} {body['message']}")
        return Answer(sections=found.json()["sections"])

    def cli(self, who: str, key: str) -> Answer:
        done = self._cli(who, "show", key, "--json")
        if done.exit_code != 0:
            return Answer(said=f"{done.exit_code} {done.output.strip()}")
        return Answer(sections=json.loads(done.output).get("sections", []))

    def _cli(self, who: str, *argv: str) -> Result:
        env = {
            "TL_ENV": "dev",
            "TL_DB": str(self.world.db),
            "TL_SESSION_FILE": str(self.tmp / "session.json"),
        }
        name = who.removeprefix("user:")
        if is_postgres(self.world.db) and name != who:  # ADR-0009: that person's own session
            with mock.patch.dict(os.environ, env):
                principal, token = sessions.sign_in(
                    session.open_backend(self.world.db), username=name, password=PASSWORD
                )
                session.save(
                    session.StoredSession(
                        target=session.db_target(self.world.db),
                        username=name,
                        actor=principal.actor,
                        expires_at=session.expires_at_from(sessions.SESSION_TTL),
                        token=token,
                    )
                )
        if is_postgres(self.world.db) and who == AGENT:  # likewise, with an agent token
            self._sign_in_agent(env)
        args = ["techreg", *argv, "--project", "P123", "--actor", who]
        return CliRunner().invoke(cli_app, args, env=env)

    def _sign_in_agent(self, env: dict[str, str]) -> None:
        with open_uow(self.world.db) as uow:
            found = queries.find_account(uow.conn(), username="bot")
            assert found is not None
            _, token = accounts.issue_agent_token(
                uow, account_id=found.account_id, label="test", expires_at=None, by="svc:test"
            )
        with mock.patch.dict(os.environ, env):
            session.save(
                session.StoredSession(
                    target=session.db_target(self.world.db),
                    username="bot",
                    actor=AGENT,
                    expires_at=session.expires_at_from(sessions.SESSION_TTL),
                    token=token,
                )
            )

    def terminal(self, who: str, key: str) -> Answer:
        """The terminal's client: embedded for a person, remote for an agent (the embedded one is
        refused to an agent before any read)."""
        client: EmbeddedClient | ApiClient
        if who == AGENT:
            http = TestClient(self.app, raise_server_exceptions=False)
            client = ApiClient("http://testserver", self.tokens[who], http=http)
        else:
            client = EmbeddedClient(self.factory, actor=who)
        try:
            found = client.get_register_record("P123", SLUG, key)
        except CLIENT_ERRORS as exc:
            return Answer(said=describe_error(exc))
        return Answer(sections=json.loads(json.dumps([asdict(s) for s in found.sections])))

    def web(self, who: str, path: str) -> tuple[int, str]:
        """The page a signed-in person gets (an agent: by its token), without what names the
        request."""
        with TestClient(self.app, base_url=OWN, follow_redirects=False) as client:
            headers: dict[str, str] = {}
            if who == AGENT:
                headers["Authorization"] = f"Bearer {self.tokens[who]}"
            else:
                answer = client.post(
                    "/web/sign-in",
                    data={"username": who.removeprefix("user:"), "password": PASSWORD},
                    headers={"Origin": OWN},
                )
                client.headers["Cookie"] = answer.headers["set-cookie"].split(";")[0]
            page = client.get(f"/web/p/P123/{path}", headers=headers)
        body = re.sub(
            r'(name="csrf-token" content=|name="csrf" value=|nonce=)"[^"]*"', r'\1""', page.text
        )
        return page.status_code, body


@pytest.fixture
def doors(world: World, tmp_path: Path) -> Iterator[Doors]:
    made = Doors(world, tmp_path)
    yield made
    made.close()


def web_tables(page: str) -> str:
    """The computed tables of a record page, as text."""
    found = page[page.find("Progress under this item") :] if "Progress under" in page else ""
    return " ".join(re.sub(r"<[^>]*>", " ", found[: found.find("</main>")]).split())


def read(doors: Doors, who: str, line: str) -> tuple[Sections, str]:
    """The line's sections, the same at the three record doors, and as the web page draws them."""
    key = doors.world.key_of(line)
    said = [door(who, key) for door in (doors.api, doors.cli, doors.terminal)]
    assert [a.said for a in said] == ["", "", ""], who
    assert said[0].sections == said[1].sections == said[2].sections, who
    status, page = doors.web(who, f"records/{line}")
    assert status == 200, (who, status, " ".join(re.sub(r"<[^>]*>", " ", page).split())[:600])
    return said[0].sections, web_tables(page)


def figures(sections: Sections) -> dict[str, str]:
    (rollup,) = [s for s in sections if s["name"] == "rollup"]
    return {row[3]: row[4] for row in rollup["rows"]}


def test_what_is_under_a_hidden_iso_is_as_if_never_made(world: World, doors: Doors) -> None:
    line = world.line()
    open_iso = world.item("piping.iso", key="I-OPEN", parent_id=line)
    world.confirmed_weld(open_iso)
    world.weld(open_iso)
    before = {who: read(doors, who, line) for who in (*LOW_READERS, *CLEARED_READERS)}

    held = world.item("piping.iso", key="I-HELD", parent_id=line)
    for _ in range(3):
        world.confirmed_weld(held)
    world.restrict(held)

    for who in LOW_READERS:
        assert read(doors, who, line) == before[who], who
        assert figures(before[who][0])["Fit-up"] == "1 of 2", who
        assert "1 of 2" in before[who][1], who
    for who in CLEARED_READERS:
        sections, page = read(doors, who, line)
        assert figures(sections)["Fit-up"] == "4 of 5", who
        assert "4 of 5" in page, who


def test_a_restricted_line_answers_as_a_key_that_never_was(world: World, doors: Doors) -> None:
    line = world.line()
    iso = world.item("piping.iso", key="I-1", parent_id=line)
    world.confirmed_weld(iso)
    key = world.key_of(line)
    world.restrict(line)
    ghost, ghost_id = "L-NEVER-WAS", new_ulid()
    for who in LOW_READERS:
        for door in (doors.api, doors.cli, doors.terminal):
            answer = door(who, key)
            assert answer.sections is None and answer == door(who, ghost), who
            assert reads.MSG_NOT_FOUND in answer.said, who
        for hidden, missing in (
            (f"records/{line}", f"records/{ghost_id}"),
            (f"registers/{SLUG}/panel/{key}", f"registers/{SLUG}/panel/{ghost}"),
        ):
            got, never = doors.web(who, hidden), doors.web(who, missing)
            assert got[0] == never[0] == 404, (who, hidden, got[0], never[0])
            assert got[1].replace(line, "X").replace(key, "X") == never[1].replace(
                ghost_id, "X"
            ).replace(ghost, "X"), (who, hidden)
    for who in CLEARED_READERS:
        assert figures(read(doors, who, line)[0])["Fit-up"] == "1 of 1", who


def test_an_agent_is_refused_at_every_door(world: World, doors: Doors) -> None:
    line = world.line()
    iso = world.item("piping.iso", key="I-1", parent_id=line)
    world.confirmed_weld(iso)
    for key in (world.key_of(line), "L-NEVER-WAS"):
        for door in (doors.api, doors.cli, doors.terminal):
            answer = door(AGENT, key)
            assert answer.sections is None, key
            assert MSG_AGENT in answer.said, (key, answer.said)
    for path in (f"records/{line}", f"registers/{SLUG}/panel/{world.key_of(line)}"):
        status, page = doors.web(AGENT, path)
        assert status == 401, (path, status, page)
        assert json.loads(page) == {"error": "unauthorized", "message": AGENT_ON_WEB}, path


@contextmanager
def statements() -> Iterator[list[str]]:
    seen: list[str] = []

    def record(_c: Any, _cur: Any, statement: str, *_rest: Any) -> None:
        seen.append(statement)

    event.listen(Engine, "before_cursor_execute", record)
    try:
        yield seen
    finally:
        event.remove(Engine, "before_cursor_execute", record)


def travelled(seen: list[str]) -> bool:
    return any(TRAVELER_READ in s for s in seen)


def a_line_with_a_weld(world: World) -> tuple[str, str]:
    line = world.line()
    world.confirmed_weld(world.item("piping.iso", key="I-1", parent_id=line))
    return line, world.key_of(line)


@pytest.mark.parametrize("mode", ["embedded", "remote"])
def test_the_terminal_side_panel_asks_for_no_table_and_the_page_has_them(
    world: World, doors: Doors, mode: str
) -> None:
    a_line_with_a_weld(world)
    who = "user:dora"
    client: ClientInterface = EmbeddedClient(doors.factory, actor=who)
    if mode == "remote":
        http = TestClient(doors.app, raise_server_exceptions=False)
        api = ApiClient("http://testserver", doors.tokens[who], http=http)
        client = RemoteClient(api).as_client()
    app = TlApp(client, scope=SCOPE, actor=who, mode=mode)
    shown: dict[str, str] = {}

    async def scenario(pilot: Pilot[Any]) -> None:
        await settle(pilot)
        with statements() as seen:
            app.push_screen(RegisterLogScreen(client, "P123", SLUG))
            await settle(pilot)
            shown["list"] = screen_text(app)
        assert seen and not travelled(seen)
        with statements() as seen:
            app.push_screen(RegisterPage(client, "P123", "I-1", SLUG))
            await settle(pilot)
            shown["page"] = screen_text(app)
        assert travelled(seen)

    run_pilot(app, scenario, size=(200, 100))
    assert "Reconfiguration due" in shown["list"]  # the panel is drawn, of the first row, the iso
    assert "Progress under this item" not in shown["list"]
    assert "Progress under this item" in shown["page"]


def test_the_web_side_panel_and_the_api_asked_without_read_no_traveler(
    world: World, doors: Doors
) -> None:
    line, key = a_line_with_a_weld(world)
    who = "user:dora"
    with statements() as seen:
        status, panel = doors.web(who, f"registers/{SLUG}/panel/{key}")
    assert status == 200 and key in panel and "Progress under this item" not in panel
    assert seen and not travelled(seen)
    with statements() as seen:
        with TestClient(doors.app) as client:
            found = client.get(
                f"/projects/P123/registers/{SLUG}/records/{key}?sections=false",
                headers={"Authorization": f"Bearer {doors.tokens[who]}"},
            )
    assert found.status_code == 200 and found.json()["sections"] == []
    assert not travelled(seen)
    with statements() as seen:
        status, page = doors.web(who, f"records/{line}")
    assert status == 200 and "Progress under this item" in page and travelled(seen)
    assert doors.api(who, key).sections


def test_without_the_view_word_no_traveler_is_asked_for(world: World, doors: Doors) -> None:
    """Every account role reads the register, so the word is withheld from one person here."""
    line = world.line()
    iso = world.item("piping.iso", key="I-1", parent_id=line)
    world.confirmed_weld(iso)
    key = world.key_of(line)
    held = module_roles.holds_word

    def withheld(conn: Any, holder: Any, *, scope: str, module: str, word: str) -> bool:
        if module == "techreg" and holder.actor == "user:vera":
            return False
        return held(conn, holder, scope=scope, module=module, word=word)

    seen: list[str] = []

    def record(_c: Any, _cur: Any, statement: str, *_rest: Any) -> None:
        seen.append(statement)

    event.listen(Engine, "before_cursor_execute", record)
    try:
        with mock.patch.object(module_roles, "holds_word", withheld):
            for door in (doors.api, doors.cli, doors.terminal):
                answer = door("user:vera", key)
                assert answer.sections is None and "techreg.view" in answer.said, answer.said
            # the record page keeps its generic rows; the register's part of it is not drawn
            status, page = doors.web("user:vera", f"records/{line}")
            assert status == 200 and "Progress under this item" not in page
        refused = list(seen)
        del seen[:]
        assert doors.api("user:vera", key).sections
    finally:
        event.remove(Engine, "before_cursor_execute", record)
    assert refused and not [s for s in refused if TRAVELER_READ in s]
    assert [s for s in seen if TRAVELER_READ in s]  # the same watch sees the read
