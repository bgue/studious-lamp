"""``GET /projects/{project}/people`` as five kinds of reader (P2-UX1-U1b; ADR-0016 pattern).

Readers: a member, a person on another project, a document controller, an admin and an agent.
The answer is ``{actor, display_name}`` and nothing else; a project the reader is not on answers
exactly as a project that does not exist (same status, same body); an agent is refused whichever
project it names; nobody without a token reads it. Runs on every adapter.
"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from tl_api.tokens import add_token
from tl_core import settings
from tl_core.auth import accounts, sessions
from tl_core.auth.module_grants import GrantModuleRole, grant_module_role
from tl_core.auth.password import prepare_password
from tl_testkit.api.harness import Harness

PASSWORD = "correct horse battery"
SECRET_EMAIL = "maria.reyes@example.test"


@pytest.fixture
def harness(parity_harness: Harness) -> Harness:
    return parity_harness


class Cast:
    def __init__(self, harness: Harness) -> None:
        self.harness = harness
        self.ids: dict[str, str] = {}
        self.clients: dict[str, TestClient] = {}
        for name, roles, kind in (
            ("ada", ("admin",), "person"),
            ("maria", ("user",), "person"),
            ("rob", ("user",), "person"),
            ("outsider", ("user",), "person"),
            ("dora", ("user", "document_controller"), "person"),
            ("triage", ("user",), "agent"),
        ):
            self.person(name, roles, kind)
        self.clients["agent"] = self._client(
            add_token(harness.settings.tokens_path, "agent:triage")
        )
        for who, project in (
            ("maria", "project:P1"),
            ("rob", "project:P1"),
            ("triage", "project:P1"),  # an agent's grant never makes it a listed person
            ("outsider", "project:P2"),
        ):
            self.grant(who, project)

    def _client(self, token: str) -> TestClient:
        client = self.harness.client_for(None)
        client.headers.update({"Authorization": f"Bearer {token}"})
        return client

    def person(self, name: str, roles: tuple[str, ...], kind: str) -> None:
        password = None if kind == "agent" else prepare_password(PASSWORD, username=name)
        with self.harness.backend() as uow:
            view = accounts.create_account(
                uow, username=name, display_name=name.title(), kind=kind,  # type: ignore[arg-type]
                roles=list(roles), password=password, by="svc:test",
            )  # fmt: skip
        self.ids[name] = view.account_id
        if kind != "agent":
            _, token = sessions.sign_in(self.harness.backend, username=name, password=PASSWORD)
            self.clients[name] = self._client(token)

    def grant(self, who: str, project: str) -> None:
        with self.harness.backend() as uow:
            grant_module_role(
                uow,
                GrantModuleRole(
                    actor="user:ada", source="test", scope="company",
                    account_id=self.ids[who], project=project, module="*", role="user",
                    reason="test",
                ),
            )  # fmt: skip

    def read(self, who: str, project: str):  # type: ignore[no-untyped-def]
        return self.clients[who].get(f"/projects/{project}/people")


@pytest.fixture
def cast(harness: Harness) -> Cast:
    return Cast(harness)


def names(response) -> list[tuple[str, str]]:  # type: ignore[no-untyped-def]
    return [(p["actor"], p["display_name"]) for p in response.json()]


def test_a_member_reads_the_names_of_the_active_people_on_the_project(cast: Cast) -> None:
    found = cast.read("maria", "P1")
    assert found.status_code == 200, found.text
    assert names(found) == [("user:maria", "Maria"), ("user:rob", "Rob")]


def test_the_answer_holds_an_actor_and_a_name_and_nothing_else(cast: Cast) -> None:
    body = cast.read("maria", "P1").json()
    assert all(set(item) == {"actor", "display_name"} for item in body)
    text = json.dumps(body)
    for word in ("email", "role", "admin", "account_id", "status", "confidential", "kind"):
        assert word not in text


@pytest.mark.parametrize("reader", ["outsider", "dora"])
def test_a_project_the_reader_is_not_on_answers_as_a_missing_one(cast: Cast, reader: str) -> None:
    hidden = cast.read(reader, "P1")
    missing = cast.read(reader, "NOPE")
    assert hidden.status_code == missing.status_code == 200
    assert hidden.json() == missing.json()
    assert hidden.headers["content-type"] == missing.headers["content-type"]
    assert len(hidden.text) == len(missing.text)
    assert [a for a, _ in names(hidden)] == [f"user:{reader}"]  # the caller alone
    for gone in ("Maria", "Rob", "Triage"):
        assert gone not in hidden.text


def test_an_admin_reads_every_project_and_a_missing_one_gives_only_the_admin(cast: Cast) -> None:
    assert names(cast.read("ada", "P1")) == [
        ("user:maria", "Maria"),
        ("user:rob", "Rob"),
        ("user:ada", "Ada"),
    ]
    assert names(cast.read("ada", "NOPE")) == [("user:ada", "Ada")]


def test_an_agent_is_refused_the_same_way_for_a_real_and_a_missing_project(cast: Cast) -> None:
    real, missing = cast.read("agent", "P1"), cast.read("agent", "NOPE")
    assert real.status_code == missing.status_code == 403
    assert real.json() == missing.json()
    assert "Maria" not in real.text and "Rob" not in real.text


def test_a_caller_with_no_token_is_401_and_a_bad_project_id_is_422(
    harness: Harness, cast: Cast
) -> None:
    assert harness.client_for(None).get("/projects/P1/people").status_code == 401
    assert cast.read("maria", "P1;DROP").status_code == 422
    assert cast.read("maria", "a" * 65).status_code == 422


def test_the_route_asks_for_the_people_word_and_no_agent_list_holds_it() -> None:
    from tl_core.auth.provider import AGENT_ACTIONS

    assert "people.read" not in AGENT_ACTIONS


def test_under_the_admin_source_a_member_reads_only_themself_on_the_api(cast: Cast) -> None:
    with cast.harness.backend(False) as uow:
        settings.set_setting(
            uow, key="ui.people_source", layer="company", value="admin", actor="user:ada",
            source="test",
        )  # fmt: skip
    real, missing = cast.read("maria", "P1"), cast.read("maria", "NOPE")
    assert real.status_code == missing.status_code == 200
    assert real.json() == missing.json() == [{"actor": "user:maria", "display_name": "Maria"}]
    assert len(cast.read("ada", "P1").json()) == 3  # an admin still reads the members


# --- U1c: the names of the authors of records the reader can read -----------------------------

FAKE_ID = "01J000000000000000000000"
CLASS_TABLE = "walk_author_class"


class Authored:
    """Records made by a member, an off-project person, a disabled person, an agent and a person
    whose record only a document controller may read; one more by an actor with no account."""

    def __init__(self, cast: Cast, monkeypatch: pytest.MonkeyPatch) -> None:
        from sqlalchemy import text
        from tl_core import confidentiality as cf
        from tl_core import modules as core_modules
        from tl_core.modules import ConfidentialSource
        from tl_core.services.commands import CreateRecord
        from tl_core.services.records import handle_create_record
        from tl_testkit.api.harness import SCOPE

        self.cast = cast
        cast.person("old", ("user",), "person")
        cast.person("hush", ("user",), "person")
        with cast.harness.backend(False) as uow:
            accounts.disable(uow, account_id=cast.ids["old"], by="svc:test", reason="left")
        self.ids: dict[str, str] = {}
        classes: dict[str, str] = {}
        for kind, who, cls in (
            ("member", "user:maria", "internal"),
            ("offproject", "user:outsider", "internal"),
            ("disabled", "user:old", "internal"),
            ("agent", "agent:triage", "internal"),
            ("hidden", "user:hush", "restricted"),
            ("noaccount", "user:seed", "internal"),
        ):
            with cast.harness.backend(False) as uow:
                made = handle_create_record(
                    uow,
                    CreateRecord(
                        actor=who, source="test", scope=SCOPE, record_type="core.Record",
                        title=f"T {kind}", key=f"AU-{kind}",
                    ),
                )  # fmt: skip
            self.ids[kind] = made.stream_id
            classes[made.stream_id] = cls
        with cast.harness.backend(False) as uow:
            conn = uow.conn()
            conn.execute(
                text(f"CREATE TABLE {CLASS_TABLE} (id TEXT PRIMARY KEY, cls TEXT NOT NULL)")
            )
            for rid, cls in classes.items():
                conn.execute(
                    text(f"INSERT INTO {CLASS_TABLE} (id, cls) VALUES (:i, :c)"),
                    {"i": rid, "c": cls},
                )
        source = ConfidentialSource(
            record_types=frozenset({"core.Record"}), table=CLASS_TABLE, id_column="id",
            class_column="cls",
        )  # fmt: skip
        real = core_modules.confidential_sources
        monkeypatch.setattr(cf, "confidential_sources", lambda: [*real(), source])

    def ask(self, who: str, ids: list[str]):  # type: ignore[no-untyped-def]
        return self.cast.clients[who].post("/people/authors", json={"record_ids": ids})


@pytest.fixture
def authored(cast: Cast, monkeypatch: pytest.MonkeyPatch) -> Authored:
    return Authored(cast, monkeypatch)


def everyone(a: Authored) -> list[str]:
    return list(a.ids.values())


@pytest.mark.parametrize("reader", ["maria", "rob", "outsider"])
def test_a_reader_is_told_the_names_of_the_authors_of_the_records_they_can_read(
    authored: Authored, reader: str
) -> None:
    found = authored.ask(reader, everyone(authored))
    assert found.status_code == 200, found.text
    assert sorted(names(found)) == [
        ("agent:triage", "Triage"),
        ("user:maria", "Maria"),
        ("user:old", "Old"),  # a disabled account is named
        ("user:outsider", "Outsider"),  # an off-project author is named
    ]
    assert "Hush" not in found.text and "user:seed" not in found.text


@pytest.mark.parametrize("reader", ["dora", "ada"])
def test_a_document_controller_reads_the_restricted_record_and_its_author_is_named(
    authored: Authored, reader: str
) -> None:
    assert ("user:hush", "Hush") in names(authored.ask(reader, everyone(authored)))


@pytest.mark.parametrize("reader", ["maria", "rob", "outsider"])
def test_a_hidden_id_answers_byte_for_byte_as_a_missing_one(
    authored: Authored, reader: str
) -> None:
    for alone in ([], [authored.ids["member"]]):
        hidden = authored.ask(reader, [*alone, authored.ids["hidden"]])
        missing = authored.ask(reader, [*alone, FAKE_ID])
        assert hidden.status_code == missing.status_code == 200
        assert hidden.content == missing.content
        assert hidden.headers["content-type"] == missing.headers["content-type"]


def test_the_answer_holds_an_actor_and_a_name_and_nothing_else_and_is_unkeyed(
    authored: Authored,
) -> None:
    body = authored.ask("maria", everyone(authored)).json()
    assert isinstance(body, list) and body
    assert all(set(item) == {"actor", "display_name"} for item in body)
    text = json.dumps(body)
    for word in ("email", "role", "admin", "account_id", "status", "kind", *authored.ids.values()):
        assert word not in text


def test_an_actor_id_is_not_a_record_id_and_the_body_takes_no_other_field(
    authored: Authored,
) -> None:
    assert authored.ask("maria", ["user:maria", "agent:triage"]).json() == []
    extra = authored.cast.clients["maria"].post(
        "/people/authors", json={"record_ids": [], "actors": ["user:maria"]}
    )
    assert extra.status_code == 422


def test_at_most_two_hundred_ids_and_an_agent_or_no_token_is_refused(
    authored: Authored, cast: Cast
) -> None:
    assert authored.ask("maria", [FAKE_ID] * 200).status_code == 200
    assert authored.ask("maria", [FAKE_ID] * 201).status_code == 422
    assert cast.clients["agent"].post("/people/authors", json={"record_ids": []}).status_code == 403
    agent = cast.clients["agent"].post("/people/authors", json={"record_ids": everyone(authored)})
    assert agent.status_code == 403 and "Maria" not in agent.text
    bare = cast.harness.client_for(None).post("/people/authors", json={"record_ids": []})
    assert bare.status_code == 401


def test_under_the_admin_source_nobody_is_named(authored: Authored, cast: Cast) -> None:
    with cast.harness.backend(False) as uow:
        settings.set_setting(
            uow, key="ui.people_source", layer="company", value="admin", actor="user:ada",
            source="test",
        )  # fmt: skip
    for reader in ("maria", "ada", "dora"):
        assert authored.ask(reader, everyone(authored)).json() == []


def test_under_the_authors_source_authors_are_named(authored: Authored, cast: Cast) -> None:
    with cast.harness.backend(False) as uow:
        settings.set_setting(
            uow, key="ui.people_source", layer="company", value="authors", actor="user:ada",
            source="test",
        )  # fmt: skip
    assert ("user:maria", "Maria") in names(authored.ask("rob", everyone(authored)))
