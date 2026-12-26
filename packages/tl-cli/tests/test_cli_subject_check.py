"""``tl projections rebuild`` and ``tl ledger verify`` run the subject check (P2-HSQL-T)."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from sqlalchemy import text
from tl_adapters.db import DbTarget, open_uow
from tl_cli import ledger
from tl_cli.main import app
from tl_core.projection.subject import SubjectDrift
from typer.testing import CliRunner
from typer.testing import Result as RunResult

AUTO_SIGN_IN = False  # operator commands: no account is involved


def run(target: DbTarget, *args: str) -> RunResult:
    return CliRunner().invoke(app, list(args), env={"TL_DB": str(target), "TL_ENV": "dev"})


@pytest.fixture
def target(new_db: Callable[[], DbTarget]) -> DbTarget:
    db = new_db()
    assert run(db, "init").exit_code == 0
    return db


@pytest.mark.parametrize("args", [["projections", "rebuild"], ["ledger", "verify"]])
def test_a_clean_ledger_reports_no_difference(target: DbTarget, args: list[str]) -> None:
    result = run(target, *args)
    assert result.exit_code == 0, result.output
    assert "subject check: 0 records differ" in result.stdout


def test_verify_lists_at_most_twenty_differences_and_exits_1(target: DbTarget) -> None:
    with open_uow(target) as uow:
        for n in range(25):
            uow.conn().execute(
                text("INSERT INTO cur_core_subject (id) VALUES (:id)"), {"id": f"stray{n:02}"}
            )
    result = run(target, "ledger", "verify")
    assert result.exit_code == 1, result.output
    assert "subject check: 25 records differ" in result.stdout
    shown = [x for x in result.stdout.splitlines() if x.startswith("subject drift: ")]
    assert shown == [f"subject drift: stray{n:02} (no record)" for n in range(20)]


def test_rebuild_exits_1_when_a_difference_is_left(
    target: DbTarget, monkeypatch: pytest.MonkeyPatch
) -> None:
    left = [SubjectDrift("REC1", "quality.PunchItem", None, "OTHER")]
    monkeypatch.setattr(ledger, "subject_drift", lambda conn: left)
    result = run(target, "projections", "rebuild")
    assert result.exit_code == 1, result.output
    assert "subject drift: REC1 quality.PunchItem" in result.stdout
    assert "OTHER" not in result.output  # ids and types of the records only


def test_verify_of_a_ledger_without_the_table_says_what_to_run(target: DbTarget) -> None:
    with open_uow(target) as uow:
        uow.conn().execute(text("DROP TABLE cur_core_subject"))
    result = run(target, "ledger", "verify")
    assert result.exit_code == 1, result.output
    assert "tl init" in result.output and "Traceback" not in result.output
