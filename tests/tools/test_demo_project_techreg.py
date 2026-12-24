"""The techreg section of the demo project (P2-REGISTER T04): the piping pack adopted through the
registry, 10 lines, 100 isos and 2,000 welds, one iso restricted with its welds.

Each run builds a fresh SQLite ledger in a child process. The set is the smallest that holds an IWP
for the weld scope items: ``core``, ``engineering``, ``awp``, ``constraints`` and ``techreg``. The
second run is a real build, so the two can be compared.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest
from sqlalchemy import text
from tl_adapters.db import open_uow

from dev.seed.demo_project import ORDER

ROOT = Path(__file__).resolve().parents[2]
Runner = Callable[..., subprocess.CompletedProcess[str]]
SECTION_SET = "core,engineering,awp,constraints,techreg"
LINE = "techreg 10 lines 100 isos 2000 welds, 1 restricted iso"


def generate(db: Path, objects: Path, run: Runner = subprocess.run) -> str:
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
            SECTION_SET,
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=600,
    )
    assert done.returncode == 0, done.stderr[-2000:]
    return done.stdout


def rows(db: Path, sql: str) -> list[tuple[object, ...]]:
    with open_uow(db, readonly=True) as uow:
        return [tuple(r) for r in uow.conn().execute(text(sql))]


@pytest.fixture(scope="module")
def runs(tmp_path_factory: pytest.TempPathFactory, demo_world: Runner) -> tuple[Path, Path, str]:
    base = tmp_path_factory.mktemp("demo-techreg")
    out = generate(base / "a.db", base / "objects-a", run=demo_world)
    generate(base / "b.db", base / "objects-b")
    return base / "a.db", base / "b.db", out


def test_the_section_runs_last_and_prints_its_line(runs: tuple[Path, Path, str]) -> None:
    assert ORDER[-1] == "techreg"
    assert LINE in runs[2].splitlines()


def test_the_items_by_type(runs: tuple[Path, Path, str]) -> None:
    found = rows(
        runs[0],
        "SELECT item_type, COUNT(*), COUNT(DISTINCT credit_unit), MIN(credit_unit), "
        "SUM(CASE WHEN key_status = 'ok' THEN 0 ELSE 1 END) "
        "FROM cur_techreg_item GROUP BY item_type ORDER BY item_type",
    )
    assert found == [
        ("piping.iso", 100, 1, "count", 0),
        ("piping.line", 10, 1, "count", 0),
        ("piping.weld", 2000, 1, "inch-dia", 0),
    ]
    each = rows(
        runs[0],
        "SELECT DISTINCT COUNT(*) FROM cur_techreg_item WHERE item_type = 'piping.weld' "
        "GROUP BY parent_id",
    )
    assert each == [(20,)]


def test_one_iso_and_its_welds_are_restricted(runs: tuple[Path, Path, str]) -> None:
    found = rows(
        runs[0],
        "SELECT item_type, COUNT(*) FROM cur_techreg_item WHERE class = 'restricted' "
        "GROUP BY item_type ORDER BY item_type",
    )
    assert found == [("piping.iso", 1), ("piping.weld", 20)]


def test_the_pack_is_adopted_by_p200(runs: tuple[Path, Path, str]) -> None:
    found = rows(
        runs[0],
        "SELECT project, semver FROM cur_schemareg_adoption "
        "WHERE package = 'co.acme.techreg.piping'",
    )
    assert found == [("P200", "1.0.0")]


def test_about_one_weld_in_ten_needs_heat_treatment(runs: tuple[Path, Path, str]) -> None:
    found = rows(
        runs[0],
        "SELECT COUNT(*) FROM cur_techreg_item t JOIN cur_core_record r ON r.id = t.id "
        "WHERE t.item_type = 'piping.weld' AND r.psets_json LIKE '%\"pwht_required\"%true%'",
    )
    assert found == [(200,)]


def test_every_weld_is_linked_to_a_scope_item_of_one_iwp(runs: tuple[Path, Path, str]) -> None:
    linked = rows(
        runs[0],
        "SELECT COUNT(DISTINCT w.from_id), COUNT(DISTINCT w.to_id), COUNT(DISTINCT s.to_id) "
        "FROM cur_links w "
        "JOIN cur_techreg_item t ON t.id = w.from_id AND t.item_type = 'piping.weld' "
        "JOIN cur_links s ON s.from_id = w.to_id AND s.relation = 'belongs_to' "
        "WHERE w.relation = 'belongs_to'",
    )
    assert linked == [(2000, 10, 1)]
    units = rows(
        runs[0],
        "SELECT DISTINCT s.commodity, s.uom FROM cur_awp_scope_item s "
        "JOIN cur_core_record r ON r.id = s.id WHERE s.description_text LIKE 'Welds of line %'",
    )
    assert units == [("piping", "in")]


def test_the_scope_goes_to_the_sections_own_piping_iwp(runs: tuple[Path, Path, str]) -> None:
    db = runs[0]
    found = rows(
        db,
        "SELECT DISTINCT i.id, i.discipline, c.discipline, i.estimated_hours FROM cur_links s "
        "JOIN cur_awp_scope_item x ON x.id = s.from_id "
        "JOIN cur_awp_iwp i ON i.id = s.to_id JOIN cur_awp_cwp c ON c.id = i.cwp_id "
        "WHERE s.relation = 'belongs_to' AND x.description_text LIKE 'Welds of line %'",
    )
    assert len(found) == 1
    iwp, discipline, cwp_discipline, hours = found[0]
    assert (discipline, cwp_discipline) == ("PIP", "PIP")
    assert 60 <= float(str(hours)) <= 850  # the default of awp.iwp.size_hours
    events = rows(db, f"SELECT event_type, payload FROM events WHERE stream_id = '{iwp}'")
    assert events[0][0] == "Record.Created"
    assert "IWP.ScopeAdded" in [e for e, _ in events]
    assert not [p for _, p in events if "iwp_oversize" in str(p) or "iwp_undersize" in str(p)]


#: streams of other sections the section may write to: the scope item number counter and the
#: account the register role is granted to
SHARED = {
    ("numbering.Counter", "numbering:project:P200:awp.ScopeItem:P200-SCI-"),
    ("core.Account", "account:lhartmann"),
}
#: the first event of the section: the draft of the pack (no other section of this set uses the
#: schema registry, and the section runs last)
START = "(SELECT MIN(seq) FROM events WHERE stream_type LIKE 'schemareg%')"


def test_the_section_writes_to_no_record_of_another(runs: tuple[Path, Path, str]) -> None:
    db = runs[0]
    account = rows(db, "SELECT account_id FROM cur_account WHERE username = 'lhartmann'")[0][0]
    touched = rows(
        db,
        "SELECT DISTINCT stream_type, stream_id FROM events "
        f"WHERE seq >= {START} AND stream_id IN "
        f"(SELECT stream_id FROM events WHERE seq < {START})",
    )
    named = {(k, str(s).replace(f"account:{account}", "account:lhartmann")) for k, s in touched}
    assert named <= SHARED, sorted(named - SHARED)


def test_every_records_first_event_is_its_earliest(runs: tuple[Path, Path, str]) -> None:
    # records only: ``core`` makes the accounts on the wall clock, so a grant dated on the project's
    # timeline is earlier than the account it is made to
    early = rows(
        runs[0],
        "SELECT f.stream_type, f.stream_id FROM events f JOIN events e "
        "ON e.stream_id = f.stream_id AND e.effective_at < f.effective_at "
        "WHERE f.stream_version = 1 AND f.stream_id IN (SELECT id FROM cur_core_record) "
        f"AND f.stream_id IN (SELECT stream_id FROM events WHERE seq >= {START})",
    )
    assert early == []


def test_the_importer_holds_the_register_role(runs: tuple[Path, Path, str]) -> None:
    found = rows(
        runs[0],
        "SELECT a.username, g.role FROM cur_account_module_role g "
        "JOIN cur_account a ON a.account_id = g.account_id WHERE g.module = 'techreg'",
    )
    assert found == [("lhartmann", "superuser")]


def test_two_runs_give_the_same_keys(runs: tuple[Path, Path, str]) -> None:
    keys = (
        "SELECT type, key FROM cur_core_record "
        "WHERE type IN ('techreg.Item', 'awp.ScopeItem') ORDER BY type, key"
    )
    values = (
        "SELECT r.key, r.psets_json FROM cur_core_record r "
        "WHERE r.type = 'techreg.Item' ORDER BY r.key"
    )
    a, b, _ = runs
    assert rows(a, keys) == rows(b, keys)
    assert rows(a, values) == rows(b, values)
