"""No text a person reads on the register's surfaces holds the code name (plan check F15):
command line help, the web and terminal register pages, and the errors. The code name stands only
inside a command (``tl techreg``), an access word or a record type name (``techreg.<name>``), and
in the platform's refusal of a missing word, which names every module by its code name.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable, Iterator
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from unittest import mock

import pytest
from fastapi.testclient import TestClient
from textual.pilot import Pilot
from tl_adapters.backend import open_backend
from tl_adapters.db import DbTarget, create_schema, is_postgres
from tl_api.app import create_app
from tl_api.settings import ApiSettings
from tl_api.tokens import TokenStore
from tl_cli import session
from tl_cli.main import app as cli_app
from tl_core.auth import sessions
from tl_mod_techreg.testing import RULES, ItemWorld, provider, use_rules
from tl_testkit.quality.punch_world import PASSWORD, SCOPE
from tl_testkit.tui.helpers import run_pilot, screen_text, settle
from tl_tui.app import TlApp
from tl_tui.embedded import EmbeddedClient
from tl_tui.widgets.register_log import RegisterLogScreen
from typer.testing import CliRunner, Result

SLUG = "technical-items"
SET_CLASS = ("set-class", "--item-class", "restricted", "--reason", "held")
LOG = f"/web/p/P123/registers/{SLUG}"
OWN = "http://127.0.0.1"
#: A command, an access word or a record type name, and the platform's word refusal.
ALLOWED = re.compile(r"\btl techreg\b|\btechreg\.[A-Za-z_][A-Za-z0-9_.]*|access word for techreg\b")


def named(shown: str) -> list[str]:
    """Where the code name stands outside what may hold it, each with its surroundings."""
    left = ALLOWED.sub("", " ".join(shown.split()))
    return [left[max(m.start() - 40, 0) : m.end() + 40] for m in re.finditer("(?i)techreg", left)]


class _Text(HTMLParser):
    """The text a person reads: text nodes and the attributes a browser shows."""

    def __init__(self) -> None:
        super().__init__()
        self.found: list[str] = []
        self._quiet = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._quiet += tag in ("script", "style")
        shown = ("title", "aria-label", "placeholder", "alt")
        self.found += [value for name, value in attrs if name in shown and value]

    def handle_endtag(self, tag: str) -> None:
        self._quiet -= tag in ("script", "style")

    def handle_data(self, data: str) -> None:
        if not self._quiet:
            self.found.append(data)


def visible(page: str) -> str:
    parser = _Text()
    parser.feed(page)
    return " ".join(parser.found)


@pytest.fixture
def world(new_db: Callable[[], DbTarget], tmp_path: Path) -> Iterator[ItemWorld]:
    with provider(tmp_path):
        target = new_db()
        create_schema(target)
        made = ItemWorld(target)
        made.people()
        with use_rules(RULES):
            line = made.item("L-1", "piping.line")
            made.item("I-1", "piping.iso", line)
            yield made


def _sign_in(target: DbTarget, who: str, env: dict[str, str]) -> None:
    """A database server takes ``--actor`` only from that person's own session (ADR-0009): sign
    ``who`` in as ``tl login`` would. A ledger file needs none; an agent has no password."""
    name = who.removeprefix("user:")
    if not is_postgres(target) or name == who:
        return
    with mock.patch.dict(os.environ, env):
        principal, token = sessions.sign_in(
            session.open_backend(target), username=name, password=PASSWORD
        )
        session.save(
            session.StoredSession(
                target=session.db_target(target),
                username=name,
                actor=principal.actor,
                expires_at=session.expires_at_from(sessions.SESSION_TTL),
                token=token,
            )
        )


def _cli(world: ItemWorld, tmp: Path, *argv: str, who: str = "user:con") -> Result:
    env = {
        "TL_ENV": "dev",
        "TL_DB": str(world.db),
        "TL_SESSION_FILE": str(tmp / "session.json"),
        "COLUMNS": "200",
    }
    tail = [] if "--help" in argv else ["--project", "P123", "--actor", who]
    if tail:
        _sign_in(world.db, who, env)
    return CliRunner().invoke(cli_app, ["techreg", *argv, *tail], env=env, prog_name="tl")


def test_the_check_itself_finds_the_code_name() -> None:
    assert named("The techreg items") and named("TechReg") and named("for techreg.")
    assert not named("tl techreg list; techreg.export; techreg.Item; access word for techreg on")


def test_the_command_line_help_and_errors(world: ItemWorld, tmp_path: Path) -> None:
    verbs = ("list", "reconfiguration", "show", "export", "create", "set-class")
    for argv in ([], *([verb] for verb in verbs)):
        done = _cli(world, tmp_path, *argv, "--help")
        assert done.exit_code == 0 and "Usage" in done.output, argv
        assert named(done.output) == [], argv
    errors = (
        _cli(world, tmp_path, "show", "NOPE"),
        _cli(world, tmp_path, "list", "--filter", "nope=1"),
        _cli(world, tmp_path, "list", "--filter", "item_type"),
        _cli(world, tmp_path, "export", "--format", "xml"),
        _cli(world, tmp_path, "export", who="user:uma"),
        _cli(world, tmp_path, *SET_CLASS, "NOPE", "--yes"),
        _cli(world, tmp_path, *SET_CLASS, "I-1", "--yes", who="user:uma"),
        _cli(world, tmp_path, *SET_CLASS, "I-1"),
    )
    for done in errors:
        assert done.exit_code != 0, done.output
        assert named(done.output) == [], done.output
    for argv in (["list"], ["show", "I-1"]):
        done = _cli(world, tmp_path, *argv)
        assert done.exit_code == 0 and named(done.output) == [], done.output


def test_the_web_register_pages_and_errors(world: ItemWorld, tmp_path: Path) -> None:
    factory = open_backend(world.db)
    tokens = tmp_path / "tokens.json"
    settings = ApiSettings(db_path=world.db, tokens_path=tokens)  # type: ignore[arg-type]
    app = create_app(factory, settings=settings, tokens=TokenStore(tokens))
    try:
        client = TestClient(app, base_url=OWN, follow_redirects=False)
        answer = client.post(
            "/web/sign-in",
            data={"username": "con", "password": PASSWORD},
            headers={"Origin": OWN},
        )
        client.headers["Cookie"] = answer.headers["set-cookie"].split(";")[0]
        record = f"/web/p/P123/records/{world.item_id('I-1')}"
        for url, code in (
            (LOG, 200),
            (f"{LOG}?list=reconfiguration", 200),
            (f"{LOG}?f_parent_key=NOPE", 200),
            (f"{LOG}/panel/I-1", 200),
            (record, 200),
            (f"{LOG}/panel/NOPE", 404),
            (f"{LOG}/export", 404),
        ):
            page = client.get(url)
            assert page.status_code == code, (url, page.status_code)
            assert named(visible(page.text)) == [], url
        # the plural names the register apart from the company item library
        assert "Technical items" in visible(client.get(LOG).text)
    finally:
        factory.close()


def test_the_terminal_register_pages(world: ItemWorld) -> None:
    factory = open_backend(world.db)
    client = EmbeddedClient(factory, actor="user:con")
    seen: list[str] = []

    async def go(pilot: Pilot[Any]) -> None:
        await settle(pilot)
        screen = RegisterLogScreen(client, "P123", SLUG)
        app.push_screen(screen)
        await settle(pilot)
        seen.append(screen_text(app) + screen.KEY_HINTS)
        seen.extend(label for _, label in screen.help_keys())
        await pilot.press("enter")
        await settle(pilot)
        seen.append(screen_text(app))

    app = TlApp(client, scope=SCOPE, actor="user:con")
    try:
        run_pilot(app, go, size=(160, 44))
    finally:
        factory.close()
    assert "I-1" in seen[0] and "Parent" in seen[-1]
    assert [hit for shown in seen for hit in named(shown)] == []
