"""The channel section of the demo project (P2-FIELD-T06): the roster, the module roles and the two
stop-work permits in the area "crane zone B", built through the real commands.

Each run builds a fresh SQLite ledger in a child process (the generator sets ``TL_SCHEMA_DIR`` for
its own process). Runs: the section alone after core, the same again, and the section after the
permits section.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import text
from tl_adapters.db import open_uow

ROOT = Path(__file__).resolve().parents[2]
Runner = Callable[..., subprocess.CompletedProcess[str]]
LINE = "channel 5 people 2 permits"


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


ACCOUNTS = "SELECT username, kind FROM cur_account WHERE username IN ('rgarcia', 'lchen')"
GRANTS = (
    "SELECT a.username AS username, g.module AS module, g.role AS role "
    "FROM cur_account_module_role g JOIN cur_account a ON a.account_id = g.account_id "
    "WHERE g.module IN ('channel', 'permits') ORDER BY a.username, g.module, g.role"
)
PERMITS = (
    "SELECT p.area AS area, r.status AS state, p.issued_by AS issued_by, p.holder AS holder "
    "FROM cur_permits_permit p JOIN cur_core_record r ON r.id = p.id "
    "WHERE p.area = 'crane zone B' ORDER BY p.holder, p.issued_by"
)
BINDINGS = "SELECT COUNT(*) AS n FROM cur_core_record WHERE type = 'channel.Binding'"
CHANNEL_EVENTS = (
    "SELECT COUNT(*) AS n FROM events WHERE stream_type LIKE 'channel.%' "
    "OR event_type LIKE 'Channel.%'"
)


def _ledger_rows(run: Run) -> list[tuple[str, str, str, str]]:
    return [
        (str(p["area"]), str(p["state"]), str(p["issued_by"]), str(p["holder"]))
        for p in rows(run.db, PERMITS)
    ]


def _run_section(db: Path, objects: Path, sections: str, build: Runner = subprocess.run) -> Run:
    run = generate(db, objects, sections, run=build)
    assert run.returncode == 0, f"{sections} failed: {run.stdout[-500:]}"
    return run


def test_section_alone_builds_its_two_permits(tmp_path: Path, demo_world: Runner) -> None:
    run = _run_section(tmp_path / "main.db", tmp_path / "o-main", "core,channel", demo_world)
    assert LINE in run.stdout.splitlines()

    people = {str(r["username"]): str(r["kind"]) for r in rows(run.db, ACCOUNTS)}
    assert people == {"rgarcia": "person", "lchen": "person"}

    grants = [(str(g["username"]), str(g["module"]), str(g["role"])) for g in rows(run.db, GRANTS)]
    channel_roles: dict[str, set[str]] = {}
    for username, module, role in grants:
        if module == "channel":
            channel_roles.setdefault(username, set()).add(role)
    assert channel_roles == {
        "rgarcia": {"user"},
        "lchen": {"user"},
        "pnair": {"user"},
        "mokafor": {"user"},
        "hsato": {"user", "superuser"},
    }
    assert ("lchen", "permits", "user") in grants
    assert [g for g in grants if g[1] == "permits" and g[0] == "lchen"] == [
        ("lchen", "permits", "user")
    ]

    permits = _ledger_rows(run)
    assert len(permits) == 2
    assert [p[1] for p in permits] == ["Active", "Active"]
    assert [p[2] for p in permits] == ["user:mokafor", "user:mokafor"]


def test_no_binding_and_no_channel_event(tmp_path: Path, demo_world: Runner) -> None:
    run = _run_section(
        tmp_path / "bindings.db", tmp_path / "o-bindings", "core,channel", demo_world
    )
    assert int(str(rows(run.db, BINDINGS)[0]["n"])) == 0
    assert int(str(rows(run.db, CHANNEL_EVENTS)[0]["n"])) == 0


def test_a_second_run_gives_the_same_permits(tmp_path: Path, demo_world: Runner) -> None:
    first = _run_section(tmp_path / "first.db", tmp_path / "o-first", "core,channel", demo_world)
    second = _run_section(tmp_path / "second.db", tmp_path / "o-second", "core,channel")
    assert _ledger_rows(first) == _ledger_rows(second)
    assert len(_ledger_rows(second)) == 2


def test_after_the_permits_section_the_area_still_has_two(
    tmp_path: Path, demo_world: Runner
) -> None:
    run = _run_section(
        tmp_path / "full.db", tmp_path / "o-full", "core,permits,channel", demo_world
    )
    assert LINE in run.stdout.splitlines()
    assert len(_ledger_rows(run)) == 2
