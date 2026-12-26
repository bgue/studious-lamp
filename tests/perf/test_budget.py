"""V3-P1: the speed budget: each module list view answers in under 1 s on the full demo ledger.

The ledger is the whole demo project (``python -m dev.seed.demo_project``, all sections, about four
minutes), built once and cached under ``.gate/demo-full/<hash of dev/seed/** and schema/**>.db``:
built beside the cache under a file lock, then renamed into place, so two runs never build
twice and a half-built ledger is never read. Each list view is timed as the lowest viewer
(``user:treyes``, no clearance) and as a full viewer (``user:mokafor``, the administrator),
median of five calls. Run it by path (``just gate tests/perf``); the whole-suite gate leaves it out.
"""

from __future__ import annotations

import fcntl
import hashlib
import os
import shutil
import sqlite3
import statistics
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import event, text
from tl_adapters.sqlite.factory import SqliteUowFactory
from tl_tui.embedded import EmbeddedClient

pytestmark = pytest.mark.perf  # skipped unless named by path or TL_PERF=1 (conftest.py)

ROOT = Path(__file__).resolve().parents[2]
PROJECT = "P200"
LOW = "user:treyes"
FULL = "user:mokafor"
BUDGET_SECONDS = 1.0
REPEATS = 5
SCHEMA_DIR = ROOT / "dev" / "data" / "demo-project-schema"
TOP = 5

# name -> call: the list view of each module, as the embedded client serves it.
Call = Callable[[EmbeddedClient], Any]
VIEWS: dict[str, Call] = {
    "records": lambda c: c.list_records(f"project:{PROJECT}"),
    "tags": lambda c: c.list_tags(PROJECT),
    "documents": lambda c: c.list_documents(PROJECT),
    "transmittals": lambda c: c.list_transmittals(PROJECT),
    "correspondence": lambda c: c.list_correspondence(PROJECT),
    "rfis": lambda c: c.list_rfis(PROJECT),
    "commercial": lambda c: c.list_commercial(PROJECT),
    "threads": lambda c: c.list_threads(PROJECT),
    "clocks": lambda c: c.list_clocks(PROJECT),
    "punch": lambda c: c.list_punch_items(PROJECT),
    "inspections": lambda c: c.list_inspections(PROJECT),
    "checklists": lambda c: c.list_checklists(PROJECT),
    "scaffolds": lambda c: c.list_scaffolds(PROJECT),
    "permits": lambda c: c.list_permits(PROJECT),
    "isolations": lambda c: c.list_isolations(PROJECT),
    "cwas": lambda c: c.list_cwas(PROJECT),
    "cwps": lambda c: c.list_cwps(PROJECT),
    "iwps": lambda c: c.list_iwps(PROJECT),
    "constraints": lambda c: c.list_constraints(PROJECT),
    "requisitions": lambda c: c.list_requisitions(PROJECT),
    "work_orders": lambda c: c.list_work_orders(PROJECT),
    "materials_stock": lambda c: c.list_materials_stock(PROJECT),
    "materials_items": lambda c: c.list_materials_items(project=PROJECT),
    "weekly_plans": lambda c: c.list_weekly_plans(PROJECT),
    "form_templates": lambda c: c.list_form_templates(),
    "form_submissions": lambda c: c.list_form_submissions(PROJECT),
    "technical_register": lambda c: c.list_register(PROJECT, "technical-items"),
    "technical_register_welds": lambda c: c.list_register(
        PROJECT, "technical-items", filters={"item_type": "piping.weld"}
    ),
}


def ledger_key() -> str:
    """A hash of the generator, the schema and the package sources (``packages/*/src``, which the
    generator runs): a change to any of them builds a new ledger."""
    digest = hashlib.sha256()
    tops = [ROOT / "dev/seed", ROOT / "schema", ROOT / "dev/data/demo-project-schema"]
    tops += sorted(ROOT.glob("packages/*/src")) + sorted(ROOT.glob("packages/tl-modules/*/src"))
    for top in tops:
        for path in sorted(top.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
                digest.update(str(path.relative_to(ROOT)).encode())
                digest.update(path.read_bytes())
    return digest.hexdigest()[:16]


def build_cached_ledger(cache_dir: Path, key: str) -> Path:
    """The cached full ledger for ``key``; built under a file lock and renamed into place."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    final = cache_dir / f"{key}.db"
    if final.exists():
        return final
    with open(cache_dir / f"{key}.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if final.exists():  # another run built it while this one waited
            return final
        partial = cache_dir / f"{key}.{os.getpid()}.partial"
        for old in cache_dir.glob(f"{key}.*.partial*"):
            old.unlink(missing_ok=True)
        env = {**os.environ, "TL_SCHEMA_DIR": str(SCHEMA_DIR)}
        done = subprocess.run(
            [sys.executable, "-m", "dev.seed.demo_project", "--db", str(partial)],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        if done.returncode != 0:
            partial.unlink(missing_ok=True)
            raise RuntimeError(
                f"demo project build failed:\n{done.stdout[-800:]}{done.stderr[-800:]}"
            )
        conn = sqlite3.connect(partial)
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        conn.close()
        for side in ("-wal", "-shm"):
            Path(f"{partial}{side}").unlink(missing_ok=True)
        os.replace(partial, final)  # atomic: a reader sees the whole ledger or none
    return final


@pytest.fixture(scope="session")
def ledger(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    """A private copy of the cached ledger (a read opens WAL side files; the cache stays clean)."""
    cached = build_cached_ledger(ROOT / ".gate" / "demo-full", ledger_key())
    mine = tmp_path_factory.mktemp("perf") / "demo-full.db"
    shutil.copyfile(cached, mine)
    old = os.environ.get("TL_SCHEMA_DIR")
    os.environ["TL_SCHEMA_DIR"] = str(SCHEMA_DIR)
    try:
        yield mine
    finally:
        if old is None:
            os.environ.pop("TL_SCHEMA_DIR", None)
        else:
            os.environ["TL_SCHEMA_DIR"] = old


def median_seconds(call: Call, client: EmbeddedClient) -> float:
    took: list[float] = []
    for _ in range(REPEATS):
        start = time.perf_counter()
        call(client)
        took.append(time.perf_counter() - start)
    return statistics.median(took)


def test_every_list_view_is_under_a_second(ledger: Path, pytestconfig: pytest.Config) -> None:
    factory = SqliteUowFactory(str(ledger))
    clients = {who: EmbeddedClient(factory, actor=who) for who in (LOW, FULL)}
    results: list[tuple[float, str, str]] = []
    slow: list[str] = []
    for who, client in clients.items():
        for name, call in VIEWS.items():
            seconds = median_seconds(call, client)
            if seconds > BUDGET_SECONDS:  # a busy box can slow one run: measure once more
                again = median_seconds(call, client)
                if again > BUDGET_SECONDS:
                    slow.append(f"{name} as {who}: {seconds:.2f} s, then {again:.2f} s")
                else:
                    print(f"{name} as {who}: {seconds:.2f} s, then {again:.2f} s (passes)")
                seconds = min(seconds, again)
            results.append((seconds, name, who))
    results.sort(reverse=True)
    lines = [f"  {seconds:6.3f} s  {name}  {who}" for seconds, name, who in results[:TOP]]
    report = (
        f"slowest {TOP} of {len(results)} list views (budget {BUDGET_SECONDS} s):\n"
        + "\n".join(lines)
    )
    terminal = pytestconfig.pluginmanager.get_plugin("terminalreporter")
    if terminal is not None:
        terminal.write_line("")
        terminal.write_line(report)
    (ROOT / ".gate").mkdir(exist_ok=True)
    (ROOT / ".gate" / "perf-top5.txt").write_text(report + "\n")
    assert not slow, "over the 1 s budget twice:\n" + "\n".join(slow) + "\n" + report


def test_the_register_reads_hold_the_demo_welds(ledger: Path) -> None:
    """P2-REGISTER T04: the register reads timed above are of the full register. The lowest viewer
    does not get the 20 welds of the restricted iso."""
    factory = SqliteUowFactory(str(ledger))
    for who, welds in ((LOW, 1980), (FULL, 2000)):
        call = VIEWS["technical_register_welds"]
        assert call(EmbeddedClient(factory, actor=who)).total == welds, who


def test_the_report_selects_are_under_a_second(ledger: Path) -> None:
    """V3-P0c: the QR code report (one select with ``not_hidden`` on the code's subject), and the
    requisition and activity reports, as the lowest viewer and as a full viewer. The generator
    issues no scan codes, so 2,000 rows are written into this private copy first, over the
    project's records, so the select has something to filter."""
    from tl_adapters.db import open_uow
    from tl_core import confidentiality as cf
    from tl_core.modules import module_reports
    from tl_core.report_out import render

    scope = f"project:{PROJECT}"
    with open_uow(str(ledger)) as uow:
        conn = uow.conn()
        targets = [
            str(r[0])
            for r in conn.exec_driver_sql(
                "SELECT id FROM cur_core_record WHERE scope = ? ORDER BY id LIMIT 200", (scope,)
            )
        ]
        for n in range(2000):
            conn.exec_driver_sql(
                "INSERT INTO cur_qr_scan_code (id, scope, code_hash, target_id, target_type, "
                "label_text, size, issued_by, issued_at, last_seq) "
                "VALUES (?, ?, ?, ?, 'x.Y', ?, 'tag', 'user:uma', ?, 1)",
                (
                    f"01PERFQRCODE{n:014d}", scope, f"{n:064x}", targets[n % len(targets)],
                    f"Label {n}", f"2026-10-01T08:{n % 60:02d}:00",
                ),
            )  # fmt: skip
    slow: list[str] = []
    for who in (LOW, FULL):
        viewer = cf.Viewer(actor=who, level=0 if who == LOW else 1, account=who)
        for name in ("qr-codes", "requisitions", "activities"):
            report = module_reports()[name]
            took: list[float] = []
            for _ in range(REPEATS):
                start = time.perf_counter()
                with open_uow(str(ledger), readonly=True) as uow:
                    "".join(render(report, uow.conn(), scope, viewer, "csv"))
                took.append(time.perf_counter() - start)
            if statistics.median(took) > BUDGET_SECONDS:
                slow.append(f"{name} as {who}: {statistics.median(took):.2f} s")
    assert not slow, "over the 1 s budget:\n" + "\n".join(slow)


#: P2-REGISTER PF1: the records added, none of them on either page.
MORE_RECORDS = 2000


def test_a_page_does_not_cost_more_for_unrelated_records(ledger: Path, tmp_path: Path) -> None:
    """P2-REGISTER PF1 and PF2: the class filter of these lists is run for the rows the list's own
    tables hold, not for every record of the ledger. Counted in SQLite virtual machine steps, not
    timed: the count is the same on a busy box, and it grows with every record the statement visits
    or checks. PF3: a register of more than ``EACH_ROWS_MAX`` rows (the demo's technical items)
    lists the hidden set, once: it grows no more than one such count does."""
    from tl_adapters.db import open_uow
    from tl_core import confidentiality as cf
    from tl_core.kit import reads
    from tl_mod_awp.iwp_views import iwp_list
    from tl_mod_awp.views import cwp_list
    from tl_mod_forms.views import submission_list, template_list
    from tl_mod_materials.views import items, stock
    from tl_mod_permits.iso_views import isolation_list
    from tl_mod_permits.views import permit_list
    from tl_mod_quality.insp_views import checklist_list, inspection_list
    from tl_mod_quality.views import punch_list
    from tl_mod_requisitions.views import requisition_list, work_order_list
    from tl_mod_scaffold.views import scaffold_list
    from tl_mod_techreg._kit import KIT as TECHREG

    scope = f"project:{PROJECT}"
    mine = tmp_path / "grown.db"
    shutil.copyfile(ledger, mine)

    def iwps(conn: Any, who: cf.Viewer) -> list[Any]:
        with cf.use_viewer(who):  # ``iwp_list`` reads the context's viewer
            return iwp_list(conn, scope)

    def cwps(conn: Any, who: cf.Viewer) -> list[Any]:
        with cf.use_viewer(who):  # ``cwp_list`` reads the context's viewer
            return cwp_list(conn, scope)

    now = datetime(2026, 12, 1, tzinfo=UTC)
    pages: dict[str, Callable[[Any, cf.Viewer], list[Any]]] = {
        "requisitions": lambda conn, who: requisition_list(conn, scope, viewer=who),
        "form_templates": lambda conn, who: template_list(conn, viewer=who).rows,
        "form_submissions": lambda conn, who: submission_list(conn, scope, viewer=who).rows,
        "work_orders": lambda conn, who: work_order_list(conn, scope, viewer=who),
        "inspections": lambda conn, who: inspection_list(conn, scope, viewer=who).rows,
        "iwps": iwps,
        "materials_stock": lambda conn, who: stock(conn, scope, viewer=who),
        "isolations": lambda conn, who: isolation_list(conn, scope, viewer=who).rows,
        "permits": lambda conn, who: permit_list(conn, scope, now=now, viewer=who).rows,
        "punch": lambda conn, who: punch_list(conn, scope, viewer=who).rows,
        "checklists": lambda conn, who: checklist_list(conn, scope, viewer=who).rows,
        "materials_items": lambda conn, who: items(conn, project=scope, viewer=who),
        "cwps": cwps,
    }
    record = TECHREG.record("Item")

    def register(conn: Any, who: cf.Viewer, **more: Any) -> list[Any]:
        return reads.list_register(conn, record, scope, today="2026-01-01", viewer=who, **more).rows

    def count_once(conn: Any, who: cf.Viewer) -> list[Any]:
        visible, params = cf.not_hidden("r.id", who)
        statement = f"SELECT COUNT(*) FROM cur_core_record r WHERE r.scope = :s AND {visible}"
        conn.execute(text(statement), {"s": scope, **params}).scalar_one()
        return ["counted"]

    large = {
        "technical_register": register,
        "technical_register_welds": partial(register, filters={"item_type": "piping.weld"}),
    }
    pages.update(large)
    pages["scaffolds"] = lambda conn, who: scaffold_list(conn, scope, viewer=who).rows
    pages["count_once"] = count_once
    viewers = [
        cf.Viewer(actor=who, level=0 if who == LOW else 1, account=who) for who in (LOW, FULL)
    ]

    def measure() -> dict[tuple[str, str], tuple[int, list[Any]]]:
        found: dict[tuple[str, str], tuple[int, list[Any]]] = {}
        with open_uow(str(mine), readonly=True) as uow:
            conn = uow.conn()
            raw: Any = conn.connection.driver_connection
            for name, page in pages.items():
                for who in viewers:
                    ticks: list[None] = []
                    raw.set_progress_handler(partial(ticks.append, None), 100)
                    try:
                        rows = page(conn, who)
                    finally:
                        raw.set_progress_handler(None, 0)
                    found[name, who.actor] = (len(ticks) * 100, list(rows))
        return found

    before = measure()
    from tl_testkit.subjects import fill_subjects

    with open_uow(str(mine)) as uow:
        conn = uow.conn()
        columns = [str(r[1]) for r in conn.exec_driver_sql("PRAGMA table_info(cur_core_record)")]
        picked = ", ".join("?" if c in ("id", "key") else c for c in columns)
        for n in range(MORE_RECORDS):
            new = {"id": f"01PERFMORE{n:016d}", "key": f"PERF-MORE-{n}"}
            conn.exec_driver_sql(
                f"INSERT INTO cur_core_record ({', '.join(columns)}) "
                f"SELECT {picked} FROM cur_core_record WHERE scope = ? ORDER BY id LIMIT 1",
                (*[new[c] for c in columns if c in new], scope),
            )
        fill_subjects(conn, [f"01PERFMORE{n:016d}" for n in range(MORE_RECORDS)])
    after = measure()
    for key, (steps, rows) in before.items():
        assert rows, key
        assert after[key][1] == rows, key
        name, who = key
        if name in large:
            grown = after[key][0] - steps
            once = after["count_once", who][0] - before["count_once", who][0]
            assert grown < once * 1.25, (key, grown, once)
        elif name != "count_once":
            assert after[key][0] < steps * 1.25, (key, steps, after[key][0])


#: P2-REGISTER PF3: rows added to a list's own table, well over ``EACH_ROWS_MAX``.
OWN_ROWS = 6000


def _clone(conn: Any, table: str, where: str, count: int, **over: Callable[[int], str]) -> None:
    """``count`` copies of one row of ``table``, the columns of ``over`` made anew for each."""
    picked = conn.exec_driver_sql(f"SELECT * FROM {table} WHERE {where} LIMIT 1")
    row = dict(picked.mappings().one())
    marks = ", ".join("?" for _ in row)
    conn.exec_driver_sql(
        f"INSERT INTO {table} ({', '.join(row)}) VALUES ({marks})",
        [tuple({**row, **{k: v(n) for k, v in over.items()}}.values()) for n in range(count)],
    )


def _steps(conn: Any, call: Callable[[], Any]) -> int:
    ticks: list[None] = []
    raw: Any = conn.connection.driver_connection
    raw.set_progress_handler(partial(ticks.append, None), 100)
    try:
        call()
    finally:
        raw.set_progress_handler(None, 0)
    return len(ticks) * 100


def test_many_own_rows_and_scope_links_look_for_the_hidden_records_once(
    ledger: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """P2-REGISTER PF3 items 4 and 5: above ``EACH_ROWS_MAX`` rows of its own, punch and the IWP
    scope counts list the ledger's hidden set in one statement, not a lookup for each row, and the
    whole list costs little more than one count through that set."""
    from tl_adapters.db import open_uow
    from tl_core import confidentiality as cf
    from tl_mod_awp.iwp_views import iwp_list
    from tl_mod_awp.names import SCOPE_ITEM, SCOPE_RELATION
    from tl_mod_quality.views import punch_list
    from tl_testkit.subjects import fill_subjects

    scope = f"project:{PROJECT}"
    mine = tmp_path / "own.db"
    shutil.copyfile(ledger, mine)
    with open_uow(str(mine)) as uow:
        conn = uow.conn()
        punch = conn.exec_driver_sql(
            "SELECT id FROM cur_quality_punch_item WHERE scope = ? ORDER BY id LIMIT 1", (scope,)
        ).scalar_one()
        new_punch = "01PERFPUNCH{:015d}".format
        _clone(conn, "cur_core_record", f"id = '{punch}'", OWN_ROWS, id=new_punch,
               key="PERF-P-{:06d}".format)  # fmt: skip
        _clone(conn, "cur_quality_punch_item", f"id = '{punch}'", OWN_ROWS, id=new_punch)
        link, member = conn.exec_driver_sql(
            "SELECT l.link_id, l.from_id FROM cur_links l JOIN cur_core_record t "
            "ON t.id = l.from_id WHERE t.type = ? AND l.relation = ? AND l.status = 'active' "
            "ORDER BY l.link_id LIMIT 1",
            (SCOPE_ITEM, SCOPE_RELATION),
        ).one()
        iwps = [
            str(r[0])
            for r in conn.exec_driver_sql(
                "SELECT id FROM cur_awp_iwp WHERE scope = ? ORDER BY id", (scope,)
            )
        ]
        new_item = "01PERFSCOPE{:015d}".format
        _clone(conn, "cur_core_record", f"id = '{member}'", OWN_ROWS, id=new_item,
               key="PERF-S-{:06d}".format)  # fmt: skip
        _clone(conn, "cur_links", f"link_id = '{link}'", OWN_ROWS,
               link_id="01PERFLINK{:016d}".format, from_id=new_item,
               to_id=lambda n: iwps[n % len(iwps)])  # fmt: skip
        fill_subjects(conn, [make(n) for make in (new_punch, new_item) for n in range(OWN_ROWS)])

    who = cf.Viewer(actor=LOW, level=0, account=LOW)
    with open_uow(str(mine), readonly=True) as uow, cf.use_viewer(who):
        conn = uow.conn()
        visible, params = cf.not_hidden("l.from_id", who)
        once = text(f"SELECT COUNT(*) FROM cur_links l WHERE {visible}")
        reference = _steps(conn, lambda: conn.execute(once, params).scalar_one())
        calls: dict[str, Callable[[], Any]] = {
            "punch": lambda: punch_list(conn, scope, viewer=who),
            "iwps": lambda: iwp_list(conn, scope),
        }
        for name, call in calls.items():
            seen: list[str] = []
            keep = partial(lambda held, *args: held.append(str(args[2])), seen)
            event.listen(conn, "before_cursor_execute", keep)
            try:
                steps = _steps(conn, call)
            finally:
                event.remove(conn, "before_cursor_execute", keep)
            assert sum("MATERIALIZED" in sql for sql in seen) == 1, name
            assert not any("hr.id = t.id" in sql and "cur_links" in sql for sql in seen), name
            assert steps < reference * 1.25, (name, steps, reference)
