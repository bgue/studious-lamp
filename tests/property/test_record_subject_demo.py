"""The full demo project: no drift after its live writes, nor after a full rebuild (P2-HSQL-T).

The project is generated once, on SQLite. On Postgres its events are restored into a ledger there
and replayed: generating it on Postgres takes a quarter of an hour (the live writes of each command
are tested on both databases by ``test_record_subject.py``)."""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from sqlalchemy import text
from tl_adapters.db import (
    DbTarget,
    create_schema,
    is_postgres,
    make_engine,
    make_ledger,
    open_uow,
    rebuild_projections,
)
from tl_adapters.postgres.admin import restore_events
from tl_adapters.postgres.engine import write_tx
from tl_core import confidentiality as cf
from tl_core.ledger import Event
from tl_core.modules import load_modules
from tl_core.projection import subject

from tests.confidentiality.test_hidden_sql_equal_old import ids_of, old_hidden_sql

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def demo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    base = tmp_path_factory.mktemp("subject-demo")
    done = subprocess.run(
        [sys.executable, "-m", "dev.seed.demo_project", "--db", str(base / "demo.db"),
         "--objects", str(base / "objects")],
        cwd=ROOT,
        env={**os.environ, "TL_ENV": "dev", "PYTHONPATH": str(ROOT)},
        capture_output=True,
        text=True,
        timeout=900,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr[-2000:]
    return base / "demo.db"


def stored(db: DbTarget) -> dict[str, str | None]:
    with open_uow(db, readonly=True) as uow:
        rows = uow.conn().execute(text("SELECT id, subject_id FROM cur_core_subject"))
        return {row[0]: row[1] for row in rows}


def checked(db: DbTarget) -> dict[str, str | None]:
    """The stored subjects, after asserting one row for each record and no drift."""
    with open_uow(db, readonly=True) as uow:
        assert subject.subject_drift(uow.conn()) == []
        records = sorted(r[0] for r in uow.conn().execute(text("SELECT id FROM cur_core_record")))
    table = stored(db)
    assert sorted(table) == records
    return table


def events(path: Path) -> Iterator[Event]:
    ledger = make_ledger(make_engine(path))
    cursor = 0
    while page := ledger.read_after(cursor, limit=1000):
        yield from page
        cursor = page[-1].seq


_SECOND = text(
    "SELECT id, document_id FROM cur_models_scope UNION ALL "
    "SELECT id, scope_document_id FROM cur_models_viewpoint"
)


def equals_the_old_statement(db: DbTarget) -> None:
    """P2-HSQL-B: the whole-ledger and the per-row form hide what the old statement hid, plus the
    scopes and viewpoints whose own document is hidden (which the old builder never read)."""
    with open_uow(db, readonly=True) as uow:
        conn = uow.conn()
        second = conn.execute(_SECOND).all()
        for account in ("", "user:treyes", "user:mokafor"):
            for level in (0, 1):
                viewer = cf.Viewer(actor=account or "agent:x", level=level, account=account)
                old = ids_of(conn, old_hidden_sql(viewer), viewer)
                whole = ids_of(conn, cf.hidden_sql(viewer), viewer)
                assert old, (account, level)
                assert whole == old | {rid for rid, doc in second if doc in old}
                each = cf.hidden_sql(viewer, only="hr.id = l.id")
                rows = f"SELECT l.id FROM cur_core_record l WHERE l.id IN ({each})"
                assert ids_of(conn, rows, viewer) == whole, (account, level)


@pytest.mark.timeout(1200)  # the project is generated in the fixture
def test_the_demo_project_has_no_drift(new_db: Callable[[], DbTarget], demo: Path) -> None:
    db = new_db()
    live = checked(demo)
    declaring = {link.record_type for link in subject._links(load_modules())}
    with open_uow(demo, readonly=True) as uow:
        kinds = dict(uow.conn().execute(text("SELECT id, type FROM cur_core_record")).all())
    assert len({kinds[i] for i, about in live.items() if about} & declaring) >= 12
    if is_postgres(db):
        create_schema(db)
        with write_tx(make_engine(db)) as conn:
            restore_events(conn, events(demo))
    else:
        db = demo
    rebuild_projections(db)
    assert checked(db) == live
    equals_the_old_statement(db)
