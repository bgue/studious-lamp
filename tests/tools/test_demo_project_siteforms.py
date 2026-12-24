"""The siteforms section of the demo project: the form author ``jdoe`` and the ``forms`` controller
grant of ``lhartmann``, built through the real account and grant services.

Each run builds a fresh SQLite ledger in a child process (the generator sets ``TL_SCHEMA_DIR`` for
its own process), as ``test_demo_project_channel.py`` does. Runs: the section alone after core,
the same again in a fresh ledger, and the section against core alone for the record counts.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import text
from tl_adapters.db import open_uow

from dev.seed.demo_project import ORDER, SECTIONS

ROOT = Path(__file__).resolve().parents[2]
Runner = Callable[..., subprocess.CompletedProcess[str]]
LINE = "siteforms 1 person 1 grant"
NOT_WRITTEN = ("forms.Template", "forms.Submission", "permits.Permit")


@dataclass(frozen=True)
class Run:
    db: Path
    stdout: str
    returncode: int


def generate(db: Path, objects: Path, sections: str, run: Runner = subprocess.run) -> Run:
    env = {**os.environ, "TL_ENV": "dev", "PYTHONPATH": str(ROOT)}
    done = run(
        [
            sys.executable,
            "-m",
            "dev.seed.demo_project",
            "--db",
            str(db),
            "--objects",
            str(objects),
            "--sections",
            sections,
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=900,
    )
    return Run(db, done.stdout, done.returncode)


def rows(db: Path, sql: str) -> list[dict[str, object]]:
    with open_uow(db, readonly=True) as uow:
        return [dict(r) for r in uow.conn().execute(text(sql)).mappings()]


def _run_section(db: Path, objects: Path, sections: str, build: Runner = subprocess.run) -> Run:
    run = generate(db, objects, sections, run=build)
    assert run.returncode == 0, f"{sections} failed: {run.stdout[-500:]}"
    return run


ACCOUNTS = "SELECT username, kind, roles_json FROM cur_account WHERE username IN ('jdoe')"
FORMS_GRANTS = (
    "SELECT a.username AS username, g.module AS module, g.role AS role "
    "FROM cur_account_module_role g JOIN cur_account a ON a.account_id = g.account_id "
    "WHERE g.module = 'forms' ORDER BY a.username, g.role"
)
COUNTS = (
    "SELECT type AS type, COUNT(*) AS n FROM cur_core_record "
    "WHERE type IN ('forms.Template', 'forms.Submission', 'permits.Permit') GROUP BY type"
)


def _counts(run: Run) -> dict[str, int]:
    found = {str(r["type"]): int(str(r["n"])) for r in rows(run.db, COUNTS)}
    return {name: found.get(name, 0) for name in NOT_WRITTEN}


def test_the_section_is_last_and_needs_the_forms_template() -> None:
    assert ORDER[-2:] == ("siteforms", "techreg")
    assert SECTIONS["siteforms"].needs == ("forms.Template",)


def test_section_alone_makes_jdoe_and_the_controller_grant(
    tmp_path: Path, demo_world: Runner
) -> None:
    run = _run_section(tmp_path / "main.db", tmp_path / "o-main", "core,siteforms", demo_world)
    assert LINE in run.stdout.splitlines()

    people = rows(run.db, ACCOUNTS)
    assert [(str(p["username"]), str(p["kind"])) for p in people] == [("jdoe", "person")]
    assert json.loads(str(people[0]["roles_json"])) == ["user"]

    grants = [(str(g["username"]), str(g["role"])) for g in rows(run.db, FORMS_GRANTS)]
    assert ("lhartmann", "superuser") in grants
    assert all(user != "jdoe" for user, _ in grants)


def test_the_section_writes_no_template_submission_or_permit(
    tmp_path: Path, demo_world: Runner
) -> None:
    base = _run_section(tmp_path / "base.db", tmp_path / "o-base", "core", demo_world)
    with_section = _run_section(
        tmp_path / "with.db", tmp_path / "o-with", "core,siteforms", demo_world
    )
    assert _counts(with_section) == _counts(base)
    assert _counts(with_section) == dict.fromkeys(NOT_WRITTEN, 0)


def test_a_second_run_gives_the_same_people_and_grants(tmp_path: Path, demo_world: Runner) -> None:
    first = _run_section(tmp_path / "first.db", tmp_path / "o-first", "core,siteforms", demo_world)
    second = _run_section(tmp_path / "second.db", tmp_path / "o-second", "core,siteforms")
    assert rows(first.db, ACCOUNTS) == rows(second.db, ACCOUNTS)
    assert rows(first.db, FORMS_GRANTS) == rows(second.db, FORMS_GRANTS)
