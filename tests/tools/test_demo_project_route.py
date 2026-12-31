"""route section of the demo project (P2-RT1-T5a): the route published, two travelers, one offer.

Each run builds a fresh SQLite ledger in a child process (the generator sets ``TL_SCHEMA_DIR`` for
its own process). Runs: the section after the base sections, the same again. The no-item line is
checked in process with a stub world, because the section creates its own concrete items (D37).
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from tl_adapters.db import open_uow

ROOT = Path(__file__).resolve().parents[2]
Runner = Callable[..., subprocess.CompletedProcess[str]]
BASE = "core,engineering,awp,constraints,requisitions"
SECTIONS = f"{BASE},route"
NOTE = "route: no concrete scope items of P200"
STEP_KEYS = ("client-hold", "cure", "embeds", "formwork", "pour", "rebar")  # no cold weather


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


def rows(db: Path, sql: str) -> list[dict[str, Any]]:
    with open_uow(db, readonly=True) as uow:
        return [dict(r) for r in uow.conn().execute(text(sql)).mappings()]


PACKAGE = (
    "SELECT r.key AS key, r.status AS state FROM cur_core_record r "
    "WHERE r.type = 'schemareg.SchemaPackage' AND r.key = 'co.acme.routes@1.0.0'"
)
CONCRETE = (
    "SELECT r.id AS id, r.key AS key FROM cur_core_record r "
    "JOIN cur_awp_scope_item s ON s.id = r.id "
    "WHERE r.type = 'awp.ScopeItem' AND s.commodity = 'concrete' ORDER BY r.key"
)
TRAVELERS = (
    "SELECT r.key AS key, t.id AS id, t.subject_id AS subject, t.route_id AS route, "
    "t.route_version AS version, t.gate_inspections_json AS gates "
    "FROM cur_core_record r JOIN cur_route_traveler t ON t.id = r.id ORDER BY r.key"
)
STEPS = "SELECT traveler_id, step_key FROM cur_route_traveler_step ORDER BY traveler_id, step_key"
ASSIGNMENTS = (
    "SELECT r.status AS state, a.assignee_id AS assignee FROM cur_core_record r "
    "JOIN cur_assign_assignment a ON a.id = r.id WHERE r.type = 'assign.Assignment'"
)
LINES = (
    "SELECT assignment_id, kind, traveler_id, step_key FROM cur_assign_assignment_line "
    "ORDER BY step_key"
)


@pytest.fixture(scope="module")
def runs(tmp_path_factory: pytest.TempPathFactory, demo_world: Runner) -> dict[str, Run]:
    base = tmp_path_factory.mktemp("demo-project-route")
    made = {
        "main": generate(base / "main.db", base / "o-main", SECTIONS, run=demo_world),
        "again": generate(base / "again.db", base / "o-again", SECTIONS),
    }
    for name, run in made.items():
        assert run.returncode == 0, f"{name} failed: {run.stdout[-500:]}"
    return made


def test_the_package_is_published(runs: dict[str, Run]) -> None:
    assert rows(runs["main"].db, PACKAGE) == [{"key": "co.acme.routes@1.0.0", "state": "Published"}]


def test_p200_adopts_the_package_before_the_first_traveler(runs: dict[str, Run]) -> None:
    db = runs["main"].db
    pins = rows(
        db,
        "SELECT project, semver AS version FROM cur_schemareg_adoption "
        "WHERE package = 'co.acme.routes'",
    )
    assert pins == [{"project": "P200", "version": "1.0.0"}]
    adopted = rows(
        db,
        "SELECT seq, actor FROM events WHERE event_type = 'Adoption.Pinned' "
        "AND stream_id IN (SELECT id FROM cur_core_record WHERE key = 'P200/co.acme.routes')",
    )
    first = rows(db, "SELECT MIN(seq) AS seq FROM events WHERE event_type = 'Traveler.Created'")
    author = rows(
        db,
        "SELECT actor FROM events WHERE event_type = 'SchemaPackage.Drafted' "
        "AND stream_id IN (SELECT id FROM cur_core_record WHERE key = 'co.acme.routes@1.0.0')",
    )
    assert len(adopted) == 1 and int(adopted[0]["seq"]) < int(first[0]["seq"])
    assert (adopted[0]["actor"], author[0]["actor"]) == ("user:mokafor", "user:ipetrov")


def test_two_travelers_on_the_first_concrete_items_in_key_order(runs: dict[str, Run]) -> None:
    db = runs["main"].db
    items = rows(db, CONCRETE)
    found = rows(db, TRAVELERS)
    assert len(found) == 2
    assert [str(t["subject"]) for t in found] == [str(i["id"]) for i in items[:2]]
    assert {(t["route"], t["version"]) for t in found} == {("concrete-pour", 1)}


def test_each_traveler_has_the_route_steps_and_a_hold_inspection(runs: dict[str, Run]) -> None:
    db = runs["main"].db
    by_traveler: dict[str, list[str]] = {}
    for step in rows(db, STEPS):
        by_traveler.setdefault(str(step["traveler_id"]), []).append(str(step["step_key"]))
    travelers = rows(db, TRAVELERS)
    assert sorted(by_traveler) == sorted(str(t["id"]) for t in travelers)
    for traveler in travelers:
        assert tuple(sorted(by_traveler[str(traveler["id"])])) == STEP_KEYS
        gates = json.loads(str(traveler["gates"]))
        inspection = rows(
            db,
            "SELECT r.key AS key FROM cur_core_record r "
            f"WHERE r.type = 'quality.Inspection' AND r.id = '{gates['client-hold']}'",
        )
        assert len(inspection) == 1, traveler["key"]


def test_one_assignment_of_three_step_lines_accepted_for_the_foreman(runs: dict[str, Run]) -> None:
    db = runs["main"].db
    assignments = rows(db, ASSIGNMENTS)
    assert [(str(a["state"]), str(a["assignee"])) for a in assignments] == [
        ("Accepted", "user:pnair")
    ]
    lines = rows(db, LINES)
    first = str(rows(db, TRAVELERS)[0]["id"])
    assert len(lines) == 3
    assert {str(line["kind"]) for line in lines} == {"step"}
    assert {str(line["traveler_id"]) for line in lines} == {first}
    assert [str(line["step_key"]) for line in lines] == ["embeds", "formwork", "rebar"]


def test_the_second_traveler_has_no_assignment(runs: dict[str, Run]) -> None:
    db = runs["main"].db
    second = str(rows(db, TRAVELERS)[1]["id"])
    assert all(str(line["traveler_id"]) != second for line in rows(db, LINES))


def test_no_step_is_recorded_here(runs: dict[str, Run]) -> None:
    found = rows(runs["main"].db, "SELECT COUNT(*) AS n FROM events WHERE event_type LIKE 'Step.%'")
    assert int(str(found[0]["n"])) == 0


def test_the_same_run_gives_the_same_ledger_hash(runs: dict[str, Run]) -> None:
    # core accounts and engineering codes are stamped with the wall clock by sections that run
    # before this one (not this section's timeline), so the hash covers every other stream
    def fingerprint(db: Path) -> str:
        found = rows(
            db,
            "SELECT stream_type, stream_version, event_type, actor, recorded_at FROM events "
            "WHERE stream_type NOT LIKE 'core.%' AND stream_type NOT LIKE 'engineering.%' "
            "ORDER BY seq",
        )
        assert found
        return hashlib.sha256(repr(found).encode()).hexdigest()

    assert fingerprint(runs["main"].db) == fingerprint(runs["again"].db)


def test_the_route_section_runs_after_progress() -> None:
    from dev.seed.demo_project.registry import ORDER

    assert ORDER.index("route") > ORDER.index("progress")
    assert ORDER.index("route") < ORDER.index("forms")
    assert ORDER[-4:] == ("models", "channel", "siteforms", "techreg")  # the roster tail


class _StubWorld:
    """A world with no concrete item and no command: the section must print the note only."""

    def rows(self, sql: str, **params: Any) -> list[dict[str, Any]]:
        return []

    def run(self, *args: Any, **kwargs: Any) -> None:
        raise AssertionError("no command may run without a concrete item")


def test_no_concrete_item_says_the_one_line_and_builds_nothing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from dev.seed.demo_project import route

    monkeypatch.setattr(route, "_create_items", lambda world, count: [])
    route.build(_StubWorld(), random.Random(0))  # type: ignore[arg-type]
    assert capsys.readouterr().out.strip() == NOTE
