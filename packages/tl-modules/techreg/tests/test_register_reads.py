"""The item register on every kit surface (P2-REGISTER S2a): its lists, filters, detail and
child lists, and the export the command line alone offers (R19).

``con`` holds the register's export word by a module grant; ``uma`` is a plain user.
"""

from __future__ import annotations

import csv
import io
import json
import os
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from unittest import mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from textual.pilot import Pilot
from tl_adapters.backend import open_backend
from tl_adapters.db import DbTarget, create_schema, is_postgres, open_uow
from tl_api.app import create_app
from tl_api.settings import ApiSettings
from tl_api.tokens import TokenStore
from tl_cli import session
from tl_cli.main import app as cli_app
from tl_core import confidentiality as cf
from tl_core.auth import sessions
from tl_core.kit import reads, registry
from tl_mod_techreg.testing import RULES, ItemWorld, provider, use_rules
from tl_testkit.quality.punch_world import PASSWORD, SCOPE
from tl_testkit.subjects import fill_subjects
from tl_testkit.tui.helpers import run_pilot, screen_text, settle
from tl_tui.app import TlApp
from tl_tui.embedded import EmbeddedClient
from tl_tui.widgets.register_log import RegisterLogScreen
from typer.testing import CliRunner, Result

SLUG = "technical-items"
API = f"/projects/P123/registers/{SLUG}"
LOG = f"/web/p/P123/registers/{SLUG}"
OWN = "http://127.0.0.1"
CON = cf.Viewer(actor="user:con", level=0, account="user:con")
COLUMNS = [
    "key",
    "item_type",
    "state",
    "revision",
    "parent_key",
    "credit_qty",
    "credit_unit",
    "item_class",
    "local_no",
    "pack",
    "source_ref",
    "reconfig_due",
    "superseded_by_key",
]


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


@dataclass
class Rig:
    world: ItemWorld
    target: DbTarget
    tmp: Path
    ids: dict[str, str]

    def cli(self, *argv: str, who: str = "user:con") -> Result:
        env = {
            "TL_ENV": "dev",
            "TL_DB": str(self.target),
            "TL_SESSION_FILE": str(self.tmp / "session.json"),
        }
        _sign_in(self.target, who, env)
        return CliRunner().invoke(
            cli_app, ["techreg", *argv, "--project", "P123", "--actor", who], env=env
        )

    def keys(self, *argv: str) -> list[str]:
        done = self.cli(*argv, "--json")
        assert done.exit_code == 0, done.output
        return [row["key"] for row in json.loads(done.output)["rows"]]


@pytest.fixture
def rig(new_db: Callable[[], DbTarget], tmp_path: Path) -> Iterator[Rig]:
    with provider(tmp_path):
        target = new_db()
        create_schema(target)
        world = ItemWorld(target)
        world.people()
        with use_rules(RULES):
            ids = {"L-1": world.item("L-1", "piping.line")}
            ids["I-1"] = world.item("I-1", "piping.iso", ids["L-1"], revision="C", source_ref="S-7")
            made = world.create(
                "uma",
                item_type="piping.weld",
                pack="co.test.register@1.0.0",
                parent_id=ids["I-1"],
                revision="D",
                credit_qty="4",
                credit_unit="inch-dia",
            )
            ids["weld"] = str(made.stream_id)
            yield Rig(world, target, tmp_path, ids)


def _weld_key(rig: Rig) -> str:
    return str(rig.world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=rig.ids["weld"]))


def _due(rig: Rig, item: str) -> None:
    rig.world.run_sql(
        "UPDATE cur_techreg_item SET reconfig_due = :d WHERE id = :i", d=True, i=rig.ids[item]
    )


def _record() -> Any:
    found = registry.find_register(SLUG)
    assert found is not None
    return found


def test_the_register_is_declared_closed_to_agents_and_exported_by_command_only() -> None:
    record = _record().record
    assert (record.view_word, record.agent_read) == ("techreg.view", False)
    assert (record.export, record.export_word) == ("cli", "techreg.export")
    assert not record.closed and record.plural == "technical items"
    assert [c.name for c in record.columns] == COLUMNS
    assert [(li.name, li.label) for li in record.lists] == [
        ("all", "Technical register"),
        ("reconfiguration", "Reconfiguration due"),
    ]
    assert [(f.name, f.kind) for f in record.filters] == [
        ("item_type", "choice"),
        ("state", "choice"),
        ("revision", "choice"),
        ("parent_key", "ref"),
    ]
    assert [heading for heading, _ in record.sections] == ["Item", "Credit", "Source"]


def test_both_lists_are_ordered_by_key(rig: Rig) -> None:
    weld = _weld_key(rig)
    assert rig.keys("list") == sorted(["I-1", "L-1", weld])
    assert rig.keys("reconfiguration") == []
    _due(rig, "weld")
    _due(rig, "I-1")
    assert rig.keys("reconfiguration") == sorted(["I-1", weld])
    shown = rig.cli("list")
    assert "Type" in shown.output and "Parent" in shown.output


def test_each_filter_narrows(rig: Rig) -> None:
    weld = _weld_key(rig)
    assert rig.keys("list", "--filter", "item_type=piping.iso") == ["I-1"]
    assert rig.keys("list", "--filter", "revision=D") == [weld]
    assert rig.keys("list", "--filter", "state=Active") == sorted(["I-1", "L-1", weld])
    assert rig.keys("list", "--filter", "state=Void") == []
    assert rig.keys("list", "--filter", "parent_key=I-1") == [weld]
    assert rig.keys("list", "--filter", "parent_key=L-1") == ["I-1"]
    assert rig.keys("list", "--filter", "parent_key=NOPE") == []
    both = ("--filter", "item_type=piping.weld", "--filter", "parent_key=I-1")
    assert rig.keys("list", *both) == [weld]


def test_show_has_the_sections_and_both_child_lists(rig: Rig) -> None:
    rig.world.run_sql(
        "INSERT INTO cur_techreg_sample (item_id, exam, lot, reason, selected_by_event) "
        "VALUES (:i, 'rt', 'lot-9', 'random', :e)",
        i=rig.ids["I-1"],
        e=rig.ids["I-1"],
    )
    done = rig.cli("show", "I-1", "--json")
    assert done.exit_code == 0, done.output
    found = json.loads(done.output)
    assert found["row"]["parent_key"] == "L-1" and found["row"]["source_ref"] == "S-7"
    assert found["children"]["items"] == [
        {"key": _weld_key(rig), "item_type": "piping.weld", "revision": "D", "state": "Active"}
    ]
    assert found["children"]["samples"] == [{"exam": "rt", "lot": "lot-9", "reason": "random"}]


def test_the_command_line_exports_every_column_past_one_page(rig: Rig) -> None:
    _copies(rig, reads.MAX_LIMIT + 1)
    done = rig.cli("export")
    assert done.exit_code == 0, done.output
    found = list(csv.DictReader(io.StringIO(done.output)))
    assert list(found[0]) == COLUMNS
    keys = [row["key"] for row in found]
    assert len(keys) == len(set(keys)) == reads.MAX_LIMIT + 4
    weld = next(row for row in found if row["key"] == _weld_key(rig))
    assert (weld["parent_key"], weld["credit_qty"], weld["credit_unit"]) == ("I-1", "4", "inch-dia")


def test_the_export_needs_the_export_word(rig: Rig) -> None:
    refused = rig.cli("export", who="user:uma")
    assert refused.exit_code != 0
    assert "techreg.export needs the controller access word" in refused.output
    assert "I-1" not in refused.output
    assert rig.keys("list") != [] and rig.cli("list", who="user:uma").exit_code == 0


def _copies(rig: Rig, count: int) -> None:
    """``count`` more lines, copied from ``L-1``."""
    with open_uow(rig.target) as uow:
        conn = uow.conn()
        rows = {
            table: dict(
                conn.execute(text(f"SELECT * FROM {table} WHERE id = :i"), {"i": rig.ids["L-1"]})
                .mappings()
                .one()
            )
            for table in ("cur_core_record", "cur_techreg_item")
        }
        for n in range(count):
            for table, row in rows.items():
                copy = {**row, "id": f"{n:026d}"}
                copy["key" if "key" in copy else "item_key"] = f"X-{n:04d}"
                names = ", ".join(copy)
                marks = ", ".join(f":{c}" for c in copy)
                conn.execute(text(f"INSERT INTO {table} ({names}) VALUES ({marks})"), copy)
        fill_subjects(conn, [f"{n:026d}" for n in range(count)])


# --- the API and the web ------------------------------------------------------------------------


@pytest.fixture
def signed_in(rig: Rig) -> Iterator[Callable[[str], TestClient]]:
    factory = open_backend(rig.target)
    tokens = rig.tmp / "tokens.json"
    settings = ApiSettings(db_path=rig.target, tokens_path=tokens)  # type: ignore[arg-type]
    app = create_app(factory, settings=settings, tokens=TokenStore(tokens))

    def person(name: str) -> TestClient:
        client = TestClient(app, base_url=OWN, follow_redirects=False)
        answer = client.post(
            "/web/sign-in",
            data={"username": name, "password": PASSWORD},
            headers={"Origin": OWN},
        )
        cookie = answer.headers["set-cookie"].split(";")[0]
        client.headers["Cookie"] = cookie
        client.headers["Authorization"] = f"Bearer {cookie.partition('=')[2]}"
        return client

    try:
        yield person
    finally:
        factory.close()


@pytest.mark.parametrize("who", ["con", "uma", "ada"])
def test_the_api_lists_and_has_no_export(signed_in: Callable[[str], TestClient], who: str) -> None:
    client = signed_in(who)
    found = client.get(API, params={"filter": "parent_key:L-1"})
    assert found.status_code == 200, found.text
    assert [r["key"] for r in found.json()["rows"]] == ["I-1"]
    assert client.get(f"{API}/records/I-1").status_code == 200
    got = client.get(f"{API}/export")
    unknown = client.get("/projects/P123/registers/nothing/export")
    assert got.status_code == 404 and got.content == unknown.content
    assert got.json()["message"] == "no such register"


@pytest.mark.parametrize("who", ["con", "uma"])
def test_the_web_has_no_export_link_or_route(
    signed_in: Callable[[str], TestClient], who: str
) -> None:
    client = signed_in(who)
    page = client.get(LOG)
    assert page.status_code == 200 and "I-1" in page.text
    assert "Export" not in page.text and "/export" not in page.text
    got = client.get(f"{LOG}/export")
    unknown = client.get("/web/p/P123/registers/nothing/export")
    assert got.status_code == unknown.status_code == 404 and got.text == unknown.text


def test_the_terminal_lists_and_has_no_export_key(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(rig.tmp)
    before = sorted(p.name for p in rig.tmp.iterdir())
    factory = open_backend(rig.target)
    client = EmbeddedClient(factory, actor="user:con")
    seen: dict[str, Any] = {}

    async def go(pilot: Pilot[Any]) -> None:
        await settle(pilot)
        screen = RegisterLogScreen(client, "P123", SLUG)
        app.push_screen(screen)
        await settle(pilot)
        seen["text"] = screen_text(app) + screen.KEY_HINTS
        seen["cells"] = " ".join(screen.KEY_CELLS)
        seen["help"] = [key for key, _ in screen.help_keys()]
        await pilot.press("x", "X")
        await settle(pilot)

    app = TlApp(client, scope=SCOPE, actor="user:con")
    try:
        run_pilot(app, go, size=(160, 44))
    finally:
        factory.close()
    assert "I-1" in seen["text"]
    assert "export" not in seen["text"].lower() + seen["cells"]
    assert not {"x", "X"} & set(seen["help"])
    assert sorted(p.name for p in rig.tmp.iterdir()) == before
