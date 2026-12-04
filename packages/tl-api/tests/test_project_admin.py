"""Project administrators (P2-UX2-PA1, owner D1 and D7): five readers x the cells of the rule.

Readers: a platform admin, the admin of P1 (``project_admin`` on P1, module ``*``), a member of P1,
a member of P2 only, and an agent. A project admin may grant and revoke module roles on its own
project (``project_admin`` itself included) and write its project-layer settings; never a lock,
never company, never another project, never an agent account. A refused reader reads today's text,
and a project it cannot see answers exactly as one that does not exist.
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from tl_core.auth import accounts, sessions
from tl_core.auth.module_grants import GrantModuleRole, grant_module_role
from tl_core.auth.password import prepare_password
from tl_core.settings.permission import REFUSED
from tl_testkit.api.harness import Harness

PASSWORD = "correct horse battery"
KEY = "feed.reactions.enabled"
READERS = ("boss", "pa1", "member", "other", "triage")
ROLE_REFUSAL = "admin.accounts.module_roles needs the admin role"
CORE_REFUSAL = "only an active admin may grant or revoke module roles"
LIST_REFUSAL = "admin.accounts.list needs the admin role"


@pytest.fixture
def world(harness: Harness) -> dict[str, Any]:
    ids: dict[str, str] = {}
    with harness.backend(False) as uow:
        for name, roles, kind in (
            ("boss", ["admin"], "person"),
            ("pa1", ["user"], "person"),
            ("member", ["user"], "person"),
            ("other", ["user"], "person"),
            ("carol", ["user"], "person"),
            ("dee@example.com", ["user"], "person"),
            ("triage", ["user"], "agent"),
            ("bot", ["user"], "agent"),
        ):
            view = accounts.create_account(
                uow, username=name, display_name=name, kind=kind, roles=roles,  # type: ignore[arg-type]
                password=None if kind == "agent" else prepare_password(PASSWORD), by="svc:test",
            )  # fmt: skip
            ids[name] = view.account_id
        for name, project, module, role in (
            ("pa1", "project:P1", "*", "project_admin"),
            ("member", "project:P1", "documents", "user"),
            ("other", "project:P2", "documents", "user"),
        ):
            grant_module_role(
                uow,
                GrantModuleRole(
                    actor="user:boss", source="test", scope="company", account_id=ids[name],
                    project=project, module=module, role=role, reason="test",
                ),
            )  # fmt: skip
        _, agent_token = accounts.issue_agent_token(
            uow, account_id=ids["triage"], label="t", expires_at=None, by="svc:test"
        )
    clients: dict[str, TestClient] = {}
    for name in ("boss", "pa1", "member", "other"):
        _, token = sessions.sign_in(harness.backend, username=name, password=PASSWORD)
        clients[name] = _client(harness, token)
    clients["triage"] = _client(harness, agent_token)
    return {"ids": ids, "clients": clients, "harness": harness}


def _client(harness: Harness, token: str) -> TestClient:
    client = TestClient(harness.app, raise_server_exceptions=False)
    client.headers.update({"Authorization": f"Bearer {token}"})
    return client


def _body(project: str, module: str = "documents", role: str = "user") -> dict[str, str]:
    return {"project": project, "module": module, "role": role, "reason": "test"}


def _grant(w: dict[str, Any], who: str, target: str, body: dict[str, str]) -> Any:
    return w["clients"][who].post(f"/admin/accounts/{w['ids'][target]}/module-roles", json=body)


def _revoke(w: dict[str, Any], who: str, target: str, body: dict[str, str]) -> Any:
    return w["clients"][who].post(
        f"/admin/accounts/{w['ids'][target]}/module-roles/revoke", json=body
    )


def _allowed(who: str, project: str) -> bool:
    return who == "boss" or (who == "pa1" and project == "project:P1")


@pytest.mark.parametrize("who", READERS)
@pytest.mark.parametrize("project", ["project:P1", "project:P2", "project:NO-SUCH"])
def test_grant_and_revoke_by_reader_and_project(
    world: dict[str, Any], who: str, project: str
) -> None:
    got = _grant(world, who, "carol", _body(project))
    if _allowed(who, project):
        assert got.status_code == 201, got.text
        assert _revoke(world, who, "carol", _body(project)).status_code == 200
    else:
        assert got.status_code == 403 and got.json()["message"] == ROLE_REFUSAL, got.text
        gone = _revoke(world, who, "carol", _body(project))
        assert gone.status_code == 403 and gone.json()["message"] == ROLE_REFUSAL


@pytest.mark.parametrize("who", ["pa1", "member", "other", "triage"])
def test_company_grants_are_the_platform_admins(world: dict[str, Any], who: str) -> None:
    for module in ("documents", "*"):
        got = _grant(world, who, "carol", _body("company", module))
        assert got.status_code == 403 and got.json()["message"] == ROLE_REFUSAL, got.text


def test_refusal_text_is_the_same_for_hidden_missing_and_unknown_targets(
    world: dict[str, Any],
) -> None:
    texts = {
        _grant(world, "member", "carol", _body("project:P1")).text,
        _grant(world, "member", "carol", _body("project:P2")).text,
        _grant(world, "member", "carol", _body("project:NO-SUCH")).text,
        world["clients"]["member"]
        .post("/admin/accounts/no-such-id/module-roles", json=_body("project:P1"))
        .text,
        world["clients"]["member"]
        .post("/admin/accounts/no-such-id/module-roles/revoke", json=_body("project:P2"))
        .text,
    }
    assert len(texts) == 1


def test_authorize_before_lookup_no_404_leak(world: dict[str, Any]) -> None:
    c = world["clients"]
    for who in ("member", "other"):
        no_account = c[who].post("/admin/accounts/no-such/module-roles", json=_body("project:P1"))
        no_grant = _revoke(world, who, "carol", _body("project:P1"))
        for got in (no_account, no_grant):
            assert got.status_code == 403, got.text
    # the project's own admin may learn that a grant is not held
    held = _revoke(world, "pa1", "carol", _body("project:P1"))
    assert held.status_code == 404 and held.json()["error"] == "no_such_grant"
    missing = c["pa1"].post("/admin/accounts/no-such/module-roles", json=_body("project:P1"))
    assert missing.status_code == 403  # a project admin learns nothing of other accounts


def test_project_admin_is_granted_only_on_a_project_for_every_module(
    world: dict[str, Any],
) -> None:
    ok = _grant(world, "pa1", "carol", _body("project:P1", "*", "project_admin"))
    assert ok.status_code == 201, ok.text
    for who in ("boss", "pa1"):
        narrow = _grant(world, who, "carol", _body("project:P1", "documents", "project_admin"))
        assert narrow.status_code == 422 and narrow.json()["error"] == "invalid_account"
    wide = _grant(world, "boss", "carol", _body("company", "*", "project_admin"))
    assert wide.status_code == 422
    other = _grant(world, "pa1", "carol", _body("project:P2", "*", "project_admin"))
    assert other.status_code == 403
    assert (
        _revoke(world, "pa1", "carol", _body("project:P1", "*", "project_admin")).status_code == 200
    )


def test_a_new_project_admin_acts_at_once_and_superuser_is_grantable(
    world: dict[str, Any],
) -> None:
    _grant(world, "pa1", "carol", _body("project:P1", "*", "project_admin"))
    _, token = sessions.sign_in(world["harness"].backend, username="carol", password=PASSWORD)
    carol = _client(world["harness"], token)
    got = carol.post(
        f"/admin/accounts/{world['ids']['member']}/module-roles",
        json=_body("project:P1", "*", "superuser"),
    )
    assert got.status_code == 201, got.text  # superuser to anyone is intended by the rule


def test_an_agent_target_is_refused_to_a_project_admin_not_to_a_platform_admin(
    world: dict[str, Any],
) -> None:
    for target in ("bot", "triage"):
        got = _grant(world, "pa1", target, _body("project:P1"))
        assert got.status_code == 403 and got.json()["message"] == CORE_REFUSAL, got.text
    assert _grant(world, "boss", "bot", _body("project:P1")).status_code == 201
    bad = _grant(world, "boss", "bot", _body("project:P1", "*", "project_admin"))
    assert bad.status_code == 422  # an agent holds only the agent roles
    assert _revoke(world, "pa1", "bot", _body("project:P1")).status_code == 403


@pytest.mark.parametrize("who", READERS)
@pytest.mark.parametrize("project", ["project:P1", "project:P2", "company", None])
def test_list_by_reader_and_project(world: dict[str, Any], who: str, project: str | None) -> None:
    params = {} if project is None else {"project": project}
    got = world["clients"][who].get("/admin/module-roles", params=params)
    if who == "boss" or (who == "pa1" and project == "project:P1"):
        assert got.status_code == 200, got.text
        if project == "project:P1":
            assert {g["project"] for g in got.json()} == {"project:P1"}
    else:
        assert got.status_code == 403 and got.json()["message"] == LIST_REFUSAL, got.text


@pytest.mark.parametrize("who", READERS)
@pytest.mark.parametrize("project", ["P1", "P2", "NO-SUCH"])
def test_project_settings_by_reader(world: dict[str, Any], who: str, project: str) -> None:
    got = world["clients"][who].put(
        f"/settings/{KEY}", json={"layer": f"project:{project}", "value": False}
    )
    if who == "triage":
        assert got.status_code == 403 and got.json()["error"] == "agent_must_propose"
    elif _allowed(who, f"project:{project}"):
        assert got.status_code == 200, got.text
    else:
        assert got.status_code == 403 and got.json()["message"] == REFUSED


@pytest.mark.parametrize("who", ["pa1", "member", "other"])
def test_company_settings_and_locks_are_never_a_project_admins(
    world: dict[str, Any], who: str
) -> None:
    c = world["clients"][who]
    company = c.put(f"/settings/{KEY}", json={"layer": "company", "value": False})
    lock = c.post(f"/settings/{KEY}/lock", json={"locked": True, "reason": "x"})
    doc = c.post("/settings/import", json={"layer": "company", "document": "settings: {}\n"})
    for got in (company, lock, doc):
        assert got.status_code == 403 and got.json()["message"] == REFUSED, got.text
    assert (
        world["clients"]["boss"]
        .post(f"/settings/{KEY}/lock", json={"locked": True, "reason": "freeze"})
        .status_code
        == 200
    )


def test_a_company_lock_still_binds_a_project_admin(world: dict[str, Any]) -> None:
    boss = world["clients"]["boss"]
    boss.put(f"/settings/{KEY}", json={"layer": "company", "value": True})
    boss.post(f"/settings/{KEY}/lock", json={"locked": True, "reason": "freeze"})
    got = world["clients"]["pa1"].put(
        f"/settings/{KEY}", json={"layer": "project:P1", "value": False}
    )
    assert got.status_code >= 400, got.text


@pytest.mark.parametrize("who", READERS)
@pytest.mark.parametrize("key", ["carol", "dee@example.com", "DEE@Example.com"])
def test_find_a_person_by_exact_username_or_email(
    world: dict[str, Any], who: str, key: str
) -> None:
    got = world["clients"][who].get(
        "/admin/people/find", params={"project": "project:P1", "username": key}
    )
    if who in ("boss", "pa1"):
        assert got.status_code == 200, got.text
        assert got.json()["account_id"] == world["ids"][key.lower()]
        assert set(got.json()) == {"account_id", "username", "display_name"}
    else:
        assert got.status_code == 403 and got.json()["message"] == LIST_REFUSAL


def test_an_unknown_name_answers_one_fixed_refusal_and_there_is_no_search(
    world: dict[str, Any],
) -> None:
    pa1 = world["clients"]["pa1"]

    def ask(name: str, project: str = "project:P1") -> Any:
        return pa1.get("/admin/people/find", params={"project": project, "username": name})

    answers = {ask(n).text for n in ("nobody", "car", "carol*", "%", "dee", "bot", "triage")}
    assert len(answers) == 1
    got = ask("nobody")
    assert got.status_code == 404 and got.json()["error"] == "account_not_found"
    assert ask("carol", "project:P2").status_code == 403  # not its project: the grant refusal
    assert pa1.get("/admin/accounts").status_code == 403  # no account list
    assert ask("carol", "company").status_code == 403


@pytest.mark.parametrize("who", READERS)
def test_the_capability_read(world: dict[str, Any], who: str) -> None:
    def can(project: str) -> Any:
        return world["clients"][who].get("/admin/module-roles/can", params={"project": project})

    if who == "triage":
        assert can("project:P1").status_code == 403
        return
    for project in ("project:P1", "project:P2", "company"):
        assert can(project).json() == {"project": project, "may_grant": _allowed(who, project)}


def test_a_holder_of_only_project_admin_keeps_the_derived_user_role(world: dict[str, Any]) -> None:
    got = world["clients"]["boss"].get(
        f"/admin/accounts/{world['ids']['pa1']}/effective-roles", params={"project": "project:P1"}
    )
    assert got.status_code == 200
    by_module = {v["module"]: v for v in got.json()}
    assert by_module
    for view in by_module.values():
        assert view["source"] == "derived" and "user" in view["roles"], view
        assert "project_admin" not in view["roles"]
