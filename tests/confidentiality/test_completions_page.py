"""The three tables of a subsystem's page, through the API, the web, ``tl`` and the terminal's
client, as five kinds of reader (P2-COMPLETIONS S4b; ADR-0016, ADR-0090 d9): a read-only person, a
user, the document controller, the administrator and an agent.

Two member tags become restricted by a ``ConfidentialSource``: one taken out after the signature and
one put in after it. No lower reader finds a number of either, and what holds the certificate is
said to every reader in the same words.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable, Iterator
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any
from unittest import mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from tl_adapters.backend import open_backend
from tl_adapters.db import DbTarget, create_schema, is_postgres, open_uow
from tl_api.app import create_app
from tl_api.client import ApiClient
from tl_api.settings import ApiSettings
from tl_api.tokens import TokenStore, add_token
from tl_cli import session
from tl_cli.main import app as cli_app
from tl_core import confidentiality as cf
from tl_core.auth import accounts, queries, sessions
from tl_core.modules import ConfidentialSource
from tl_mod_completions import traveler_subject
from tl_mod_completions.testing import PACKAGE_FILE, STANDARDS
from tl_mod_engineering.document import load_standards_file
from tl_mod_engineering.handlers.tags import CreateTag, handle_create_tag
from tl_mod_engineering.loader import load_standards
from tl_mod_route.errors import MSG_LINKED, RouteStateError
from tl_mod_route.views import traveler_detail
from tl_mod_schemareg.handlers.adoption import AdoptSchemaPackage
from tl_mod_schemareg.handlers.packages import (
    AnalyseSchemaPackage,
    ApproveSchemaPackage,
    DraftSchemaPackage,
    PublishSchemaPackage,
    SubmitSchemaPackage,
)
from tl_mod_schemareg.testing import ADMIN, RegistryWorld
from tl_testkit.forms.forms_world import World as Forms
from tl_testkit.forms.forms_world import answer
from tl_testkit.kit.world import LEAD, READER, SCOPE, WORKER, KitWorld
from tl_tui.embedded import EmbeddedClient
from typer.testing import CliRunner

PASSWORD = "correct horse battery"  # KitWorld's
OWN = "http://127.0.0.1"
LOW_PEOPLE = (f"user:{READER}", f"user:{WORKER}")
CLEARED = ("user:dora", "user:ada")
AGENT = "agent:bot"
LOW = (*LOW_PEOPLE, AGENT)
SUB = "200-01"
PUMP = "47-P-0001"
OUT_OPEN, OUT_HELD = "47-V-0002", "47-V-9002"  # taken out after the signature
IN_OPEN, IN_HELD = "47-V-0003", "47-V-9001"  # put in after it
Page = dict[str, list[list[str]]]  # section name to its rows
COVERED = ("Tags covered", "ITR steps verified", "ITR steps waived", "Records covered")


class World(KitWorld):
    tags: dict[str, str]
    sub: str

    def build(self) -> None:
        """A subsystem, signed, then changed."""
        self.people()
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
        with open_uow(self.db) as uow:
            load_standards(uow, load_standards_file(STANDARDS), actor="user:seed", source="test")
        self.tags = {}
        for number in (PUMP, OUT_OPEN, OUT_HELD, IN_OPEN, IN_HELD):
            cmd = CreateTag(
                actor=f"user:{LEAD}",
                source="test",
                scope=SCOPE,
                number=number,
                class_code="Pump" if number == PUMP else "Vessel",
            )
            with open_uow(self.db) as uow:
                self.tags[number] = str(handle_create_tag(uow, cmd).stream_id)
        system = self.call("CreateSystem", kind="system", key="200", title="Water").stream_id
        made = self.call("CreateSystem", kind="subsystem", key=SUB, title="Pumps", parent_id=system)
        self.sub = str(made.stream_id)
        self.assign(PUMP, OUT_OPEN, OUT_HELD)
        self.call("GenerateItrs", system=self.sub)
        self.sign()
        self.assign(IN_OPEN, IN_HELD)
        self.call("RemoveMembers", system=self.sub, tags=f"{OUT_OPEN}\n{OUT_HELD}", reason="moved")

    def assign(self, *numbers: str) -> None:
        self.call("AssignMembers", system=self.sub, tags="\n".join(numbers))

    def traveler_of(self, subject: str) -> str:
        return str(
            self.scalar("SELECT id FROM cur_route_traveler WHERE subject_id = :s", s=subject)
        )

    def sign(self) -> None:
        pump = self.traveler_of(self.tags[PUMP])
        raw = self.scalar("SELECT steps_json FROM cur_route_traveler WHERE id = :i", i=pump)
        for step in json.loads(raw) if isinstance(raw, str) else raw:
            if step["included"]:
                self.call(
                    "WaiveStep", traveler_id=pump, step_key=step["key"], attempt=1, reason="n/a"
                )
        mc = self.traveler_of(self.sub)
        template = self.scalar(
            "SELECT id FROM cur_forms_template WHERE form_code = :c", c="mc-walkdown"
        )
        sheet = Forms(self.db).call(
            WORKER,
            "SubmitForm",
            template_id=str(template),
            subject_id=mc,
            answers=[answer("boundary_checked", "yes")],
        )
        done = self.call(
            "RecordStep",
            who=WORKER,
            traveler_id=mc,
            step_key="mc",
            evidence={"submission_id": str(sheet.stream_id)},
        )
        self.call(
            "ConfirmStep",
            traveler_id=mc,
            step_key="mc",
            attempt=1,
            seen_fact_event_ids=[str(done.events[0].event_id)],
            attest_hash=self.code(mc),
        )

    def code(self, traveler: str) -> str:
        """The sign code the traveler shows for ``mc``."""
        key = self.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=traveler)
        with open_uow(self.db, readonly=True) as uow:
            found = traveler_detail(uow.conn(), SCOPE, str(key))
        assert found is not None
        (step,) = [s for s in found.steps if s.step_key == "mc"]
        assert step.attest is not None
        return step.attest.hash

    def punch(self, number: str) -> str:
        made = self.call(
            "RaisePunchItem", subject="Guard", category="A", from_record_id=self.tags[number]
        )
        return str(self.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=made.stream_id))

    def restrict(self, *numbers: str) -> None:
        for number in numbers:
            with open_uow(self.db) as uow:
                uow.conn().execute(
                    text("UPDATE t_tag_class SET cls = 'restricted' WHERE id = :i"),
                    {"i": self.tags[number]},
                )


@pytest.fixture
def world(new_db: Callable[[], DbTarget], monkeypatch: pytest.MonkeyPatch) -> Iterator[World]:
    target = new_db()
    create_schema(target)
    registry = RegistryWorld(target)
    with registry.installed():
        made = World(target, "completions")
        content = PACKAGE_FILE.read_text(encoding="utf-8")
        package = registry.do(DraftSchemaPackage, content=content).stream_id
        registry.do(AnalyseSchemaPackage, package_id=package)
        registry.do(SubmitSchemaPackage, package_id=package)
        registry.do(ApproveSchemaPackage, ADMIN, package_id=package)
        registry.do(PublishSchemaPackage, ADMIN, package_id=package, auto_adopt=False)
        registry.do(
            AdoptSchemaPackage,
            ADMIN,
            project=SCOPE.removeprefix("project:"),
            package="co.acme.completions",
            version="1.0.0",
        )
        made.build()
        # from here the tags have a class of their own
        with open_uow(target) as uow:
            conn = uow.conn()
            conn.execute(text("CREATE TABLE t_tag_class (id TEXT PRIMARY KEY, cls TEXT NOT NULL)"))
            for tag in made.tags.values():
                conn.execute(text("INSERT INTO t_tag_class VALUES (:i, 'internal')"), {"i": tag})
        sources = cf.confidential_sources  # pyright: ignore[reportPrivateImportUsage]
        source = ConfidentialSource(
            record_types=frozenset({"engineering.Tag"}),
            table="t_tag_class",
            id_column="id",
            class_column="cls",
        )
        monkeypatch.setattr(cf, "confidential_sources", lambda: [*sources(), source])
        try:
            yield made
        finally:
            made.close()


class Doors:
    def __init__(self, world: World, tmp: Path) -> None:
        self.world, self.tmp = world, tmp
        self.factory = open_backend(world.db)
        tokens = tmp / "tokens.json"
        self.tokens = {AGENT: add_token(tokens, AGENT)}
        for who in (*LOW_PEOPLE, *CLEARED):
            _, self.tokens[who] = sessions.sign_in(
                self.factory, username=who.removeprefix("user:"), password=PASSWORD
            )
        settings = ApiSettings(db_path=world.db, tokens_path=tokens)  # type: ignore[arg-type]
        self.app = create_app(self.factory, settings=settings, tokens=TokenStore(tokens))

    def close(self) -> None:
        self.factory.close()

    def api(self, who: str) -> Page:
        with TestClient(self.app) as client:
            found = client.get(
                f"/projects/P123/registers/systems/records/{SUB}",
                headers={"Authorization": f"Bearer {self.tokens[who]}"},
            )
        assert found.status_code == 200, (who, found.text)
        return _rows(found.json()["sections"])

    def cli(self, who: str) -> Page:
        env = {
            "TL_ENV": "dev",
            "TL_DB": str(self.world.db),
            "TL_SESSION_FILE": str(self.tmp / "session.json"),
        }
        if is_postgres(self.world.db):  # ADR-0009: that reader's own session or token
            self._save_session(who, env)
        args = ["completions", "show", SUB, "--json", "--project", "P123", "--actor", who]
        done = CliRunner().invoke(cli_app, args, env=env)
        assert done.exit_code == 0, (who, done.output)
        return _rows(json.loads(done.output).get("sections", []))

    def _save_session(self, who: str, env: dict[str, str]) -> None:
        name = who.partition(":")[2]
        with mock.patch.dict(os.environ, env):
            actor = who
            if who == AGENT:
                with open_uow(self.world.db) as uow:
                    found = queries.find_account(uow.conn(), username=name)
                    assert found is not None
                    _, token = accounts.issue_agent_token(
                        uow, account_id=found.account_id, label="t", expires_at=None, by="svc:test"
                    )
            else:
                principal, token = sessions.sign_in(
                    session.open_backend(self.world.db), username=name, password=PASSWORD
                )
                actor = principal.actor
            session.save(
                session.StoredSession(
                    target=session.db_target(self.world.db),
                    username=name,
                    actor=actor,
                    expires_at=session.expires_at_from(sessions.SESSION_TTL),
                    token=token,
                )
            )

    def terminal(self, who: str) -> Page:
        """The terminal's client: embedded for a person, remote for an agent."""
        client: EmbeddedClient | ApiClient
        if who == AGENT:
            http = TestClient(self.app, raise_server_exceptions=False)
            client = ApiClient("http://testserver", self.tokens[who], http=http)
        else:
            client = EmbeddedClient(self.factory, actor=who)
        found = client.get_register_record("P123", "systems", SUB)
        return _rows([asdict(s) for s in found.sections])

    def web(self, who: str, path: str) -> tuple[int, str]:
        with TestClient(self.app, base_url=OWN, follow_redirects=False) as client:
            headers: dict[str, str] = {}
            if who == AGENT:
                headers["Authorization"] = f"Bearer {self.tokens[who]}"
            else:
                signed = client.post(
                    "/web/sign-in",
                    data={"username": who.removeprefix("user:"), "password": PASSWORD},
                    headers={"Origin": OWN},
                )
                client.headers["Cookie"] = signed.headers["set-cookie"].split(";")[0]
            page = client.get(f"/web/p/P123/{path}", headers=headers)
        return page.status_code, page.text


def _rows(sections: list[dict[str, Any]]) -> Page:
    return {s["name"]: [list(row) for row in s["rows"]] for s in sections}


def _words(page: str) -> str:
    return " ".join(re.sub(r"<[^>]*>", " ", page).split())


@pytest.fixture
def doors(world: World, tmp_path: Path) -> Iterator[Doors]:
    made = Doors(world, tmp_path)
    yield made
    made.close()


def read(doors: Doors, who: str) -> tuple[Page, str]:
    """The tables, the same at the three record doors, and all that those and the web page said."""
    said = [door(who) for door in (doors.api, doors.cli, doors.terminal)]
    assert said[0] == said[1] == said[2], who
    text_of = json.dumps(said[0])
    status, page = doors.web(who, f"records/{doors.world.sub}")
    if who == AGENT:  # agents have no web session
        assert status == 401
    else:
        assert status == 200 and "Before mechanical completion" in page, who
        text_of += _words(page)
    return said[0], text_of


def changed(found: Page) -> str:
    (value,) = [row[2] for row in found["certificate"] if row[1] == "Changed since signing"]
    return value


def covered(found: Page) -> list[str]:
    """The values of the four rows of what the signature covered."""
    return [row[2] for row in found["certificate"] if row[1] in COVERED]


def test_no_lower_reader_finds_a_restricted_member(world: World, doors: Doors) -> None:
    item = world.punch(IN_HELD)
    everyone = (*LOW, *CLEARED)
    for who in everyone:  # the control: before the class is set each reader is told every name
        found, said = read(doors, who)
        assert changed(found) == f"added: {IN_OPEN}, {IN_HELD}; removed: {OUT_OPEN}, {OUT_HELD}"
        assert item in said and IN_HELD in said, who
        assert covered(found) == ["3", "0", "2", "changed since signing"], who

    world.restrict(OUT_HELD)  # not a member: it holds nothing
    for who in LOW:
        found, said = read(doors, who)
        assert changed(found) == f"added: {IN_OPEN}, {IN_HELD}; removed: {OUT_OPEN}", who
        assert OUT_HELD not in said, who
    for who in CLEARED:
        assert OUT_HELD in changed(read(doors, who)[0]), who

    world.restrict(IN_HELD)  # a member: it holds, and nothing says which
    told: list[list[list[str]]] = []
    for who in everyone:
        found, said = read(doors, who)
        told.append(found["before-mc"])
        assert covered(found) == ["n/a"] * 4, who
        listed = [row[0] for row in found["tags"]]
        if who in LOW:
            assert listed == [PUMP, IN_OPEN], who
            assert changed(found) == f"added: {IN_OPEN}; removed: {OUT_OPEN}", who
            assert not [n for n in (IN_HELD, OUT_HELD, item) if n in said], who
        else:
            assert listed == [PUMP, IN_OPEN, IN_HELD], who
            assert OUT_HELD in changed(found), who
    assert all(rows == told[0] for rows in told)
    assert told[0][0] == ["Every tag and item can be checked", "blocked", "n/a", ""]
    assert {(row[2], row[3]) for row in told[0]} == {("n/a", "")}
    for who in (*LOW_PEOPLE, *CLEARED):  # the list and the side panel have no table
        for path in ("registers/systems", f"registers/systems/panel/{SUB}"):
            status, page = doors.web(who, path)
            assert status == 200 and SUB in page, (who, path)
            assert "Before mechanical completion" not in page and IN_HELD not in page, (who, path)


def test_a_restricted_subsystem_holds_its_own_traveler_for_a_cleared_reader(
    world: World, doors: Doors, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The lists answer a reader who reads it, its certificate step waits and is not confirmed; a
    reader without clearance finds nothing of it (P2-COMPLETIONS-S6)."""
    parent = str(world.scalar("SELECT id FROM cur_core_record WHERE key = '200'"))
    made = world.call(
        "CreateSystem", kind="subsystem", key="200-07", title="Zebra pumps", parent_id=parent
    )
    sub = str(made.stream_id)
    tag = CreateTag(
        actor=f"user:{LEAD}", source="test", scope=SCOPE, number="47-P-0007", class_code="Pump"
    )
    with open_uow(world.db) as uow:
        pump_id = str(handle_create_tag(uow, tag).stream_id)
        uow.conn().execute(text("INSERT INTO t_tag_class VALUES (:i, 'internal')"), {"i": pump_id})
    world.call("AssignMembers", system=sub, tags="47-P-0007")
    world.call("GenerateItrs", system=sub)
    pump = world.traveler_of(pump_id)
    for step in ("a-install", "a-align"):
        world.call("WaiveStep", traveler_id=pump, step_key=step, attempt=1, reason="n/a")
    mc = world.traveler_of(sub)
    for module in ("route", "completions", "assign"):
        world._grant("dora", module, "superuser")  # pyright: ignore[reportPrivateUsage]
    line = {"kind": "step", "traveler_id": mc, "step_key": "mc"}
    # an assignment of the signed step is made only while the subject declares no ``attest``
    with monkeypatch.context() as earlier:
        entry = replace(traveler_subject.SYSTEM_SUBJECT, attest=None)
        earlier.setattr(traveler_subject, "SYSTEM_SUBJECT", entry)
        offered = world.call(
            "OfferAssignment",
            assignee_id="user:dora",
            window_start="2026-12-02",
            window_end="2027-01-30",
            lines=[line],
        )
    world.call("AcceptAssignment", who="dora", assignment_id=offered.stream_id)
    sheet = Forms(world.db).call(
        WORKER,
        "SubmitForm",
        template_id=str(
            world.scalar("SELECT id FROM cur_forms_template WHERE form_code = 'mc-walkdown'")
        ),
        subject_id=mc,
        answers=[answer("boundary_checked", "yes")],
    )
    done = world.call(
        "RecordStep",
        who=WORKER,
        traveler_id=mc,
        step_key="mc",
        evidence={"submission_id": str(sheet.stream_id)},
    )
    key = "SELECT key FROM cur_core_record WHERE id = :i"
    mc_key = str(world.scalar(key, i=mc))
    assignment_key = str(world.scalar(key, i=offered.stream_id))
    with open_uow(world.db) as uow:
        conn = uow.conn()
        conn.execute(text("CREATE TABLE t_sys_class (id TEXT PRIMARY KEY, cls TEXT NOT NULL)"))
        conn.execute(
            text(
                "INSERT INTO t_sys_class SELECT id, CASE WHEN id = :i THEN 'restricted' "
                "ELSE 'internal' END FROM cur_completions_system"
            ),
            {"i": sub},
        )
    sources = cf.confidential_sources  # pyright: ignore[reportPrivateImportUsage]
    source = ConfidentialSource(
        record_types=frozenset({"completions.System"}),
        table="t_sys_class",
        id_column="id",
        class_column="cls",
    )
    monkeypatch.setattr(cf, "confidential_sources", lambda: [*sources(), source])

    paths = (
        "travelers",
        f"travelers/{mc_key}",
        f"assignments/{assignment_key}",
        "my-work",
    )
    with TestClient(doors.app, raise_server_exceptions=False) as client:
        for who in (*LOW, *CLEARED):
            headers = {"Authorization": f"Bearer {doors.tokens[who]}"}
            for path in paths:
                found = client.get(f"/projects/P123/{path}", headers=headers)
                if who in CLEARED:
                    assert found.status_code == 200, (who, path, found.text)
                else:
                    assert found.status_code < 500, (who, path, found.text)
                    assert "200-07" not in found.text and sub not in found.text, (who, path)
                    if path in ("travelers", "my-work"):
                        assert mc_key not in found.text, (who, path)
        headers = {"Authorization": f"Bearer {doors.tokens['user:dora']}"}
        shown = client.get(f"/projects/P123/travelers/{mc_key}", headers=headers).json()
    assert [s["state"] for s in shown["steps"]] == ["done"]
    events = world.scalar("SELECT count(*) FROM events")
    with pytest.raises(RouteStateError) as caught:
        world.call(
            "ConfirmStep",
            who="dora",
            traveler_id=mc,
            step_key="mc",
            attempt=1,
            seen_fact_event_ids=[str(done.events[0].event_id)],
        )
    assert str(caught.value) == MSG_LINKED
    assert world.scalar("SELECT count(*) FROM events") == events
