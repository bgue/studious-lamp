"""``check_record_subjects``: what a serving process is told about stale stored subjects
(P2-HSQL-S). The entry points that call it are tested in ``tl-cli``."""

from __future__ import annotations

import logging
from collections.abc import Callable

import pytest
from sqlalchemy import text
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_api import startup
from tl_api.startup import StartupRefused, check_record_subjects
from tl_core.projection.subject import SubjectDrift

REBUILD = "`tl --db TARGET projections rebuild --only core_subject`"
FULL = "`tl --db TARGET projections rebuild`"


@pytest.fixture
def target(new_db: Callable[[], DbTarget]) -> DbTarget:
    db = new_db()
    create_schema(db)
    return db


def check(target: DbTarget) -> str:
    """The refusal of a start on ``target``, or an empty string."""
    # as every entry does: the refusal leaves the block, so a failed transaction is rolled back
    # (on Postgres a commit of one raises)
    try:
        with open_uow(target, readonly=True) as uow:
            check_record_subjects(uow.conn())
    except StartupRefused as exc:
        return str(exc)
    return ""


def stray(target: DbTarget, *ids: str) -> None:
    with open_uow(target) as uow:
        for one in ids:
            uow.conn().execute(text("INSERT INTO cur_core_subject (id) VALUES (:id)"), {"id": one})


def test_a_new_empty_ledger_starts(target: DbTarget, caplog: pytest.LogCaptureFixture) -> None:
    assert check(target) == ""
    assert [r for r in caplog.records if r.name == "tl_api"] == []


def test_a_difference_refuses_with_the_count_and_no_id(target: DbTarget) -> None:
    stray(target, "SECRET-ONE", "SECRET-TWO")
    said = check(target)
    assert said.startswith("2 records differ")
    assert REBUILD in said and FULL not in said
    assert "SECRET" not in said


def test_a_difference_that_needs_a_full_rebuild_says_so(
    target: DbTarget, monkeypatch: pytest.MonkeyPatch
) -> None:
    left = [
        SubjectDrift("SECRET-ONE", "quality.PunchItem", None, None),
        SubjectDrift(
            "SECRET-TWO", "route.Traveler", None, None, "no row in t: full rebuild needed"
        ),
    ]
    monkeypatch.setattr(startup, "subject_drift", lambda conn: left)
    said = check(target)
    assert FULL in said and "--only" not in said
    assert "SECRET" not in said and "route.Traveler" not in said


@pytest.mark.parametrize("table", ["cur_core_subject", "cur_core_record"])
def test_a_missing_table_says_init_then_the_full_rebuild(
    target: DbTarget, monkeypatch: pytest.MonkeyPatch, table: str
) -> None:
    class Found:
        def has_table(self, name: str) -> bool:
            return name != table  # Postgres will not drop a table that views read

    monkeypatch.setattr(startup, "inspect", lambda conn: Found())
    said = check(target)
    assert "`tl --db TARGET init`" in said and FULL in said and "--only" not in said


def test_a_check_that_cannot_run_refuses_without_the_drivers_text(
    target: DbTarget, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(conn: object) -> None:
        conn.execute(text("SELECT 1 FROM no_such_SECRET"))  # type: ignore[attr-defined]

    monkeypatch.setattr(startup, "subject_drift", broken)
    said = check(target)
    assert "`tl --db TARGET init`" in said and FULL in said
    assert "SECRET" not in said


@pytest.mark.parametrize("count", [0, 3])
def test_records_left_out_are_a_warning_not_a_refusal(
    target: DbTarget,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    count: int,
) -> None:
    monkeypatch.setattr(startup, "records_left_out", lambda conn: count)
    with caplog.at_level(logging.WARNING, "tl_api"):
        assert check(target) == ""
    said = [r.getMessage() for r in caplog.records if r.name == "tl_api"]
    assert said == (
        ["3 records belong to modules that are not installed: they are hidden from everyone"]
        if count
        else []
    )
