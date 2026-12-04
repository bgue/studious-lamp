"""Who may write which settings layer (owner ruling D5, P2-TOOLS-SW1): five readers x the layers.

Readers: a platform admin, a person with the strongest module role on P1 (the nearest thing to a
project administrator the access model has; it is NOT one, and the rule is pinned so), a plain
person on P1, a person on P2 only, and an agent. Layers: the platform default (nobody writes it at
run time), company, project P1, project P2 and the reader's own user layer.
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from tl_core.auth import accounts, sessions
from tl_core.auth.module_grants import GrantModuleRole, grant_module_role
from tl_core.auth.password import prepare_password
from tl_core.settings.permission import REFUSED, may_administer_project
from tl_testkit.api.harness import Harness

PASSWORD = "correct horse battery"
KEY = "feed.reactions.enabled"
UI = "ui.tui.keymap"
READERS = ("boss", "padmin", "plain", "other", "triage")


@pytest.fixture
def clients(harness: Harness) -> dict[str, TestClient]:
    with harness.backend(False) as uow:
        made: dict[str, str] = {}
        for name, roles in (
            ("boss", ["admin"]),
            ("padmin", ["user"]),
            ("plain", ["user"]),
            ("other", ["user"]),
        ):
            view = accounts.create_account(
                uow, username=name, display_name=name, kind="person", roles=roles,
                password=prepare_password(PASSWORD), by="svc:test",
            )  # fmt: skip
            made[name] = view.account_id
        bot = accounts.create_account(
            uow, username="triage", display_name="triage", kind="agent", roles=["user"],
            password=None, by="svc:test",
        )  # fmt: skip
        grants = (
            ("padmin", "project:P1", "superuser"),
            ("plain", "project:P1", "user"),
            ("other", "project:P2", "user"),
        )
        for name, project, role in grants:
            grant_module_role(
                uow,
                GrantModuleRole(
                    actor="user:boss", source="test", scope="company", account_id=made[name],
                    project=project, module="documents", role=role, reason="test",
                ),
            )  # fmt: skip
        _, agent_token = accounts.issue_agent_token(
            uow, account_id=bot.account_id, label="t", expires_at=None, by="svc:test"
        )
    out: dict[str, TestClient] = {}
    for name in ("boss", "padmin", "plain", "other"):
        _, token = sessions.sign_in(harness.backend, username=name, password=PASSWORD)
        out[name] = _client(harness, token)
    out["triage"] = _client(harness, agent_token)
    return out


def _client(harness: Harness, token: str) -> TestClient:
    client = TestClient(harness.app, raise_server_exceptions=False)
    client.headers.update({"Authorization": f"Bearer {token}"})
    return client


def _put(client: TestClient, key: str, layer: str, value: Any) -> Any:
    return client.put(f"/settings/{key}", json={"layer": layer, "value": value})


def _may(who: str, layer: str) -> bool:
    """The ruling, as a table (project admin: none exists, so P1 is a platform admin's)."""
    if layer == "company" or layer.startswith("project:"):
        return who == "boss"
    return layer == f"user:{who}" and who != "triage"


@pytest.mark.parametrize("who", READERS)
@pytest.mark.parametrize("layer", ["company", "project:P1", "project:P2"])
def test_company_and_project_layers_by_reader(
    clients: dict[str, TestClient], who: str, layer: str
) -> None:
    got = _put(clients[who], KEY, layer, False)
    if who == "triage":
        assert got.status_code == 403 and got.json()["error"] == "agent_must_propose"
    elif _may(who, layer):
        assert got.status_code == 200, got.text
    else:
        assert got.status_code == 403 and got.json()["error"] == "forbidden"
        assert got.json()["message"] == REFUSED


@pytest.mark.parametrize("who", READERS)
def test_user_layer_is_the_persons_own(clients: dict[str, TestClient], who: str) -> None:
    mine = _put(clients[who], UI, f"user:{who}", "vim")
    if who == "triage":
        assert mine.status_code == 403
    else:
        assert mine.status_code == 200, mine.text
        theirs = _put(clients[who], UI, "user:someone-else", "vim")
        assert theirs.status_code == 403 and theirs.json()["message"] == REFUSED


@pytest.mark.parametrize("who", READERS)
def test_the_platform_default_is_written_by_nobody(
    clients: dict[str, TestClient], who: str
) -> None:
    got = _put(clients[who], KEY, "default", False)
    assert got.status_code in (403, 422)
    if who == "boss":
        assert got.status_code == 422 and got.json()["error"] == "setting_scope"


@pytest.mark.parametrize("who", ["padmin", "plain", "other"])
def test_reset_revert_lock_and_import_follow_the_same_rule(
    clients: dict[str, TestClient], who: str
) -> None:
    c = clients[who]
    reset = c.post(f"/settings/{KEY}/reset", json={"layer": "project:P1"})
    revert = c.post(f"/settings/{KEY}/revert", json={"layer": "company", "seq": 1})
    lock = c.post(f"/settings/{KEY}/lock", json={"locked": True, "reason": "x"})
    doc = c.post("/settings/import", json={"layer": "company", "document": "settings: {}\n"})
    for got in (reset, revert, lock, doc):
        assert got.status_code == 403 and got.json()["message"] == REFUSED, got.text


def test_the_refusal_is_the_same_whatever_the_key_or_project(
    clients: dict[str, TestClient],
) -> None:
    texts = set()
    for key in (KEY, "no.such.key", "feed.signal_tags"):
        for layer in ("company", "project:P1", "project:P2", "project:NO-SUCH"):
            got = _put(clients["plain"], key, layer, False)
            assert got.status_code == 403
            texts.add(got.text)
    assert len(texts) == 1  # a hidden project answers like a missing one


def test_an_admin_lock_and_unlock_work(clients: dict[str, TestClient]) -> None:
    boss = clients["boss"]
    on = boss.post(f"/settings/{KEY}/lock", json={"locked": True, "reason": "freeze"})
    assert on.status_code == 200, on.text
    off = boss.post(f"/settings/{KEY}/lock", json={"locked": False, "reason": "thaw"})
    assert off.status_code == 200, off.text


def test_the_server_says_which_layers_a_person_may_write(
    clients: dict[str, TestClient],
) -> None:
    def ask(who: str) -> dict[str, Any]:
        return clients[who].get("/settings/writable", params={"project": "P1"}).json()

    assert ask("boss") == {"company": True, "project": True, "user": "user:boss", "lock": True}
    for who in ("padmin", "plain", "other"):
        assert ask(who) == {
            "company": False,
            "project": False,
            "user": f"user:{who}",
            "lock": False,
        }
    assert ask("triage")["company"] is False


def test_project_admin_rule_is_one_function_and_pinned(harness: Harness) -> None:
    """No project-administrator role exists: only a platform admin administers a project."""
    with harness.backend(True) as uow:
        conn = uow.conn()
        assert may_administer_project(conn, "user:boss", "P1", admin=True)
        assert not may_administer_project(conn, "user:padmin", "P1", admin=False)


def test_the_change_setting_command_route_follows_the_same_rule(
    clients: dict[str, TestClient],
) -> None:
    body = {"scope": "company", "key": KEY, "layer": "company", "value": False}
    plain = clients["plain"].post("/commands/ChangeSetting", json=body)
    assert plain.status_code == 403, plain.text
    assert clients["boss"].post("/commands/ChangeSetting", json=body).status_code == 200
