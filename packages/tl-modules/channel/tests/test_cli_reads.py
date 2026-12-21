"""`tl channel bindings` and `tl channel status` (P2-FIELD T11): the reads, the refusals, no leaks.

The ledger is the channel harness's (``db``, ``run``, ``bind``, ``clock``); the CLI runs through the
CliRunner against that ledger file. The clock of the harness is 2026-03-02, so the month is 2026-03.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
from channel_support import CHAT_A, PASSWORD, SMS_A, SMS_B
from sqlalchemy import text
from tl_adapters.db import DbTarget, open_uow
from tl_cli.main import app
from tl_core.modules import load_modules
from tl_core.settings.service import set_setting
from tl_mod_channel import report
from tl_mod_channel.handlers import texts
from tl_mod_channel.handlers.purge import purge_due
from tl_mod_channel.module import spec
from typer.testing import CliRunner

ULID = re.compile(r"\b[0-9A-HJKMNP-TV-Z]{26}\b")
PI_KEY = re.compile(r"\bPI-[0-9A-Z-]+")
HEX_HASH = re.compile(r"\b[0-9a-f]{32,}\b")
GROUP = ("tl_mod_channel.cli:channel_app",)


def sign_in(db: DbTarget, tmp_path: Path, actor: str) -> dict[str, str]:
    """The environment of a signed-in ``tl`` as ``actor`` (``user:name``): its own session file.

    A database server is never a file the caller owns, so on Postgres ``--actor`` alone is refused
    (ADR-0009 sec. 7) and a session is required; the harness signs in the way a person does, on
    every adapter, so the same command runs the same way on both.
    """
    username = actor.split(":", 1)[1]
    env = {"TL_ENV": "dev", "TL_SESSION_FILE": str(tmp_path / f"session-{username}.json")}
    done = CliRunner().invoke(
        app, ["--db", str(db), "login", username, "--password-stdin"], env=env, input=PASSWORD
    )
    assert done.exit_code == 0, done.output
    return env


def cli(db: DbTarget, tmp_path: Path, *argv: str) -> Any:
    """``tl --db DB channel ...`` through the CliRunner, signed in as the ``--actor`` it names."""
    actor = argv[argv.index("--actor") + 1]
    result = CliRunner().invoke(
        app, ["--db", str(db), "channel", *argv], env=sign_in(db, tmp_path, actor)
    )
    assert "Traceback" not in result.output, result.output
    assert_clean(result.output)
    return result


def assert_clean(output: str) -> None:
    """No address, no code, no hash, no binding id, no record id, no record key in any output."""
    assert not ULID.search(output), output
    assert not PI_KEY.search(output), output
    assert not HEX_HASH.search(output), output
    assert "4165550101" not in output and "+1" not in output, output


def seed(db: DbTarget, binding: str) -> None:
    """Notices and meter rows of March and February 2026, inserted by the test."""
    notice = (
        "INSERT INTO ch_notice (notice_id, binding_id, record_id, record_key, template_id, "
        '"class", kind, state, units, created_at) VALUES (:nid, :bid, :rid, :rk, :tpl, :cls, '
        ":kind, :state, 1, :created)"
    )
    notices = [
        ("N1", "blocking", "sent", "2026-03-02T09:00:00.000000Z"),
        ("N2", "blocking", "sent", "2026-03-02T10:00:00.000000Z"),
        ("N3", "fyi", "queued", "2026-03-03T10:00:00.000000Z"),
        ("N4", "blocking", "sent", "2026-02-28T23:00:00.000000Z"),
    ]
    meters = [
        ("P1", "2026-03", "sms", 5, 1500000),
        ("P2", "2026-03", "sms", 3, 500000),
        ("P1", "2026-03", "chat_direct", 4, 0),
        ("P1", "2026-02", "sms", 99, 9000000),
    ]
    with open_uow(db) as uow:
        conn = uow.conn()
        for nid, cls, state, created in notices:
            conn.execute(
                text(notice),
                {
                    "nid": nid,
                    "bid": binding,
                    "rid": "01HZX0000000000000000000RC",
                    "rk": "PI-0001",
                    "tpl": "tpl.test",
                    "cls": cls,
                    "kind": "sms",
                    "state": state,
                    "created": created,
                },
            )
        for project, month, kind, units, usd in meters:
            conn.execute(
                text(
                    "INSERT INTO ch_meter (project, month, kind, units, usd_micro) "
                    "VALUES (:p, :m, :k, :u, :d)"
                ),
                {"p": project, "m": month, "k": kind, "u": units, "d": usd},
            )


def test_own_bindings_list_only_the_callers_own(
    db: DbTarget, tmp_path: Path, bind: Any, sms: Any, chat: Any
) -> None:
    mine = bind("rgarcia", sms, SMS_A)
    bind("rgarcia", chat, CHAT_A)
    bind("lchen", sms, SMS_B)
    result = cli(db, tmp_path, "bindings", "--actor", "user:rgarcia")
    lines = result.output.splitlines()
    assert result.exit_code == 0
    assert lines[0] == "bindings: 2" and len(lines) == 3, result.output
    assert "lchen" not in result.output and "user:" not in result.output
    assert mine not in result.output
    assert lines[1].split("  ")[1:] == ["phone_e164", "…01", "active", "opted_in", "relay off"]
    assert lines[2].split("  ")[1:] == ["chat_user_id", "…01", "active", "opted_in", "relay off"]


def test_an_ended_binding_shows_ended(
    db: DbTarget, tmp_path: Path, bind: Any, run: Any, sms: Any
) -> None:
    mine = bind("rgarcia", sms, SMS_A)
    run("rgarcia", "EndBinding", binding_id=mine)
    result = cli(db, tmp_path, "bindings", "--actor", "user:rgarcia")
    assert result.output.splitlines()[0] == "bindings: 1"
    assert "  ended  " in result.output, result.output


def test_an_empty_list_prints_zero(db: DbTarget, tmp_path: Path, people: dict[str, str]) -> None:
    result = cli(db, tmp_path, "bindings", "--actor", people["pnair"])
    assert result.exit_code == 0
    assert result.output == "bindings: 0\n"


def test_all_lists_every_binding_with_the_account_first(
    db: DbTarget, tmp_path: Path, bind: Any, sms: Any
) -> None:
    bind("rgarcia", sms, SMS_A)
    bind("pnair", sms, SMS_B)
    result = cli(db, tmp_path, "bindings", "--all", "--actor", "user:ada")
    lines = result.output.splitlines()
    assert result.exit_code == 0
    assert lines[0] == "bindings: 2"
    assert lines[1].startswith("user:rgarcia  ") and lines[2].startswith("user:pnair  ")


def test_all_is_refused_to_a_worker(db: DbTarget, tmp_path: Path, bind: Any, sms: Any) -> None:
    bind("rgarcia", sms, SMS_A)
    result = cli(db, tmp_path, "bindings", "--all", "--actor", "user:rgarcia")
    assert result.exit_code == 1
    assert f"error: forbidden: {texts.MSG_WHO}" in result.output, result.output


def test_status_counts_the_month_of_the_clock(
    db: DbTarget, tmp_path: Path, bind: Any, sms: Any
) -> None:
    mine = bind("rgarcia", sms, SMS_A)
    seed(db, mine)
    result = cli(db, tmp_path, "status", "--actor", "user:ada")
    assert result.exit_code == 0, result.output
    assert result.output.splitlines() == [
        "month: 2026-03",
        "bindings: active 1  notices_only 0  pending 0  ended 0",
        "notices this month: 3",
        "  blocking sent 2",
        "  fyi queued 1",
        "chat_direct: 4 units",
        "sms: 8 units",
        "volume cap: 2000 units",
        "spend this month: $2.00 of $100.00",
    ]


def test_status_follows_the_setting_and_the_clock(
    db: DbTarget, tmp_path: Path, bind: Any, sms: Any, clock: Any
) -> None:
    mine = bind("rgarcia", sms, SMS_A)
    seed(db, mine)
    with open_uow(db) as uow:
        set_setting(
            uow,
            key="channel.volume.monthly_cap_units",
            layer="company",
            value=500,
            actor="user:ada",
            source="test",
        )
    assert "volume cap: 500 units" in cli(db, tmp_path, "status", "--actor", "user:ada").output
    clock.advance(days=31)
    result = cli(db, tmp_path, "status", "--actor", "user:ada")
    assert "month: 2026-04" in result.output.splitlines()
    assert "notices this month: 0" in result.output.splitlines()
    assert "sms:" not in result.output and "spend this month: $0.00 of $100.00" in result.output


def test_status_without_a_spend_cap_says_no_cap(
    db: DbTarget, tmp_path: Path, bind: Any, sms: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    mine = bind("rgarcia", sms, SMS_A)
    seed(db, mine)
    real = report._cap

    def no_spend_cap(conn: Any, key: str) -> Any:
        return None if key == report.SPEND_CAP_KEY else real(conn, key)

    monkeypatch.setattr(report, "_cap", no_spend_cap)
    result = cli(db, tmp_path, "status", "--actor", "user:ada")
    assert result.output.splitlines()[-1] == "spend this month: $2.00 of no cap"


def test_status_is_refused_to_a_worker(db: DbTarget, tmp_path: Path, bind: Any, sms: Any) -> None:
    bind("rgarcia", sms, SMS_A)
    result = cli(db, tmp_path, "status", "--actor", "user:rgarcia")
    assert result.exit_code == 1
    assert f"error: forbidden: {texts.MSG_WHO}" in result.output, result.output


def test_a_purged_address_prints_a_dash(
    db: DbTarget, tmp_path: Path, bind: Any, run: Any, sms: Any, clock: Any
) -> None:
    mine = bind("rgarcia", sms, SMS_A)
    run("rgarcia", "EndBinding", binding_id=mine)
    clock.advance(days=31)
    with open_uow(db) as uow:
        purge_due(uow.conn(), clock())
    result = cli(db, tmp_path, "bindings", "--actor", "user:rgarcia")
    assert "  -  ended  " in result.output, result.output


def test_the_status_sql_names_neither_a_record_id_nor_a_record_key() -> None:
    statements = [getattr(report, name) for name in vars(report) if name.endswith("_SQL")]
    assert statements
    for sql in statements:
        assert "record_id" not in sql and "record_key" not in sql, sql


def test_the_hook_lists_the_group_and_help_shows_both_verbs(db: DbTarget, tmp_path: Path) -> None:
    channel = next(m for m in load_modules() if m.name == "channel")
    assert channel.cli_groups == GROUP
    assert spec().cli_groups == GROUP
    result = CliRunner().invoke(app, ["channel", "--help"])
    assert result.exit_code == 0
    assert "bindings" in result.output and "status" in result.output
