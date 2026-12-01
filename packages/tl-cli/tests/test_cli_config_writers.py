"""`tl config` writes follow the layer rule of owner ruling D5 (P2-TOOLS-SW1).

With no session on a dev ledger file the caller is the file's owner (not checked); with a session
the account's role decides: an admin writes the company layer and locks, everyone else only their
own user layer. One refusal text.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Literal

import pytest
from tl_adapters.db import DbTarget, open_uow
from tl_cli import settings_gate
from tl_cli.main import app
from tl_core.auth import accounts
from tl_core.auth.types import Principal
from tl_core.settings.permission import REFUSED
from typer.testing import CliRunner

runner = CliRunner()
KEY = "feed.reactions.enabled"


@pytest.fixture
def env(new_db: Callable[[], DbTarget]) -> Iterator[dict[str, str]]:
    values = {"TL_DB": str(new_db()), "TL_ENV": "dev"}
    assert runner.invoke(app, ["init"], env=values).exit_code == 0
    with open_uow(values["TL_DB"]) as uow:
        for name, roles in (("boss", ["admin"]), ("pat", ["user"])):
            accounts.create_account(
                uow, username=name, display_name=name, kind="person", roles=roles,
                password=None, by="svc:test",
            )  # fmt: skip
    yield values


def signed_in(monkeypatch: pytest.MonkeyPatch, name: str, role: Literal["admin", "user"]) -> None:
    who = Principal(
        actor=f"user:{name}",
        account_id=f"a-{name}",
        kind="person",
        roles=[role],
        via="session",
    )
    monkeypatch.setattr(settings_gate, "current_principal", lambda db: who)


def run_as(env: dict[str, str], name: str, *args: str) -> tuple[int, str]:
    out = runner.invoke(app, ["config", *args, "--actor", f"user:{name}"], env=env)
    return out.exit_code, out.stderr


@pytest.mark.parametrize(
    "args",
    [
        ["set", KEY, "false", "--company"],
        ["set", KEY, "false", "--project", "P1"],
        ["reset", KEY, "--company"],
        ["lock", KEY, "--reason", "r"],
        ["revert", KEY, "--layer", "project:P1", "--seq", "1"],
    ],
)
def test_a_signed_in_non_admin_is_refused_with_one_text(
    env: dict[str, str], monkeypatch: pytest.MonkeyPatch, args: list[str]
) -> None:
    signed_in(monkeypatch, "pat", "user")
    code, err = run_as(env, "pat", *args)
    assert code == 1 and err.strip() == f"error: {REFUSED}"


def test_a_signed_in_non_admin_writes_only_their_own_user_layer(
    env: dict[str, str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    signed_in(monkeypatch, "pat", "user")
    assert run_as(env, "pat", "set", "ui.tui.keymap", "vim", "--user", "pat")[0] == 0
    code, err = run_as(env, "pat", "set", "ui.tui.keymap", "vim", "--user", "boss")
    assert code == 1 and REFUSED in err
    document = tmp_path / "in.yaml"
    document.write_text("settings: {}\n", encoding="utf-8")
    code, err = run_as(env, "pat", "import", str(document), "--company")
    assert code == 1 and REFUSED in err


def test_a_signed_in_admin_writes_company_and_project_and_locks(
    env: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    signed_in(monkeypatch, "boss", "admin")
    assert run_as(env, "boss", "set", KEY, "false", "--company")[0] == 0
    assert run_as(env, "boss", "set", KEY, "false", "--project", "P1")[0] == 0
    assert run_as(env, "boss", "lock", KEY, "--reason", "freeze")[0] == 0


def test_no_session_on_a_database_server_is_not_the_owner(
    env: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings_gate, "is_postgres", lambda db: True)
    monkeypatch.setattr(settings_gate, "current_principal", lambda db: None)
    # the gate itself is exercised through its own entry point: nobody is admin without a session
    with open_uow(env["TL_DB"]) as uow, pytest.raises(Exception, match=REFUSED):
        settings_gate.require_layer(env["TL_DB"], uow, "user:boss", "company")


@pytest.mark.parametrize("tl_env", ["", "prod", "production"])
def test_a_file_ledger_with_no_session_is_the_owner_only_in_dev_test_ci(
    env: dict[str, str], monkeypatch: pytest.MonkeyPatch, tl_env: str
) -> None:
    """Unset or prod TL_ENV: no session on a file ledger is nobody, so the write is refused."""
    monkeypatch.setattr(settings_gate, "current_principal", lambda db: None)
    monkeypatch.setenv("TL_ENV", tl_env)
    with open_uow(env["TL_DB"]) as uow, pytest.raises(Exception, match=REFUSED):
        settings_gate.require_layer(env["TL_DB"], uow, "user:dev", "company")
    with open_uow(env["TL_DB"]) as uow, pytest.raises(Exception, match=REFUSED):
        settings_gate.require_lock(env["TL_DB"], uow, "user:dev")
    monkeypatch.setenv("TL_ENV", "dev")  # and in dev the file's owner passes
    with open_uow(env["TL_DB"]) as uow:
        settings_gate.require_layer(env["TL_DB"], uow, "user:dev", "company")
