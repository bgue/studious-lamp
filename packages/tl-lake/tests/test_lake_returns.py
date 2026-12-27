"""A record that becomes readable again returns to the lake (P2-HSQL-L; ADR-0016, ADR-0041).

A record with no stored subject row is hidden from everyone, the lake's reader too. When the rows
come back (the upgrade rebuild, a module installed again), the next sync copies what it lacks, in
every table the purge empties, even when the ledger has no new event: the lake then equals one built
from nothing. The lake stores nothing about a record while it is hidden, not even its id: not in a
table, not in a file, not after a crash.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from builder import LedgerBuilder
from lakecheck import do_sync, lake_dump, lake_table_names
from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.modules import load_modules, use_modules
from tl_lake import LakeConfig, read_snapshot, sync, sync_lake
from tl_lake.duck import connect, open_lake, sql_str
from tl_mod_documents.testing import DocumentsWorld

#: The silver tables the purge empties (those with a record column in ``_VISIBLE_ENDS``), then the
#: bronze events and every mart built from them.
TABLES = (
    "cur_core_record",
    "links",
    "pset_values",
    "cur_documents_document",
    "cur_documents_revision",
    "cur_materials_movement",
    "cur_materials_stock",
    "events",
    "mart_document_status",
    "mart_document_turnaround",
    "mart_document_issues",
    "mart_materials",
    "mart_iwp_readiness_history",
)


class World:
    """Rows in every table the purge empties, and the ids and words that name them."""

    def __init__(self, ledger: LedgerBuilder, objects: Path) -> None:
        self.ledger = ledger
        first, second, lot, iwp = (ledger.record(k) for k in ("SEC-A", "SEC-B", "SEC-L", "SEC-W"))
        links = [ledger.link(first, second), ledger.link(second, lot)]
        ledger.values(first, "valve_data", {"size_in": 4, "manufacturer": "Acme"})
        ledger.move(lot, "receive", "10", to_location_id="L1")
        ledger.evaluate(iwp, today="2026-12-01", ready=True, checks=[])
        documents = DocumentsWorld(ledger.db, objects)
        with cf.system_view():
            documents.register("SECDOC-1", title="Title of SECDOC-1")
            documents.create_revision("SECDOC-1")
            documents.attach("SECDOC-1", "A")
            documents.issue("SECDOC-1", "A", "IFR")
            document = documents.document("SECDOC-1").id
            revision = documents.revision("SECDOC-1", "A").id
        self.document = (document, revision, "SECDOC-1")
        self.records = (first, second, lot, iwp, *links, "SEC-A", "SEC-B", "SEC-L", "SEC-W")

    def empty_subjects(self) -> None:
        with open_uow(self.ledger.db) as uow:
            uow.conn().execute(text("DELETE FROM cur_core_subject"))


@pytest.fixture
def world(ledger: LedgerBuilder, tmp_path: Path) -> World:
    return World(ledger, tmp_path / "objects")


@pytest.fixture
def written(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The text of every file the process writes with ``Path.write_text`` (the loader's scratch
    files and the sync's own), so that a file removed again is seen too."""
    log: list[str] = []
    real: Callable[..., int] = Path.write_text

    def spy(path: Path, data: str, *args: Any, **kwargs: Any) -> int:
        log.append(data)
        return real(path, data, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", spy)
    return log


def stored(config: LakeConfig) -> str:
    """Everything the lake directory holds: every file's bytes and every Parquet file's rows,
    the files of old snapshots included."""
    parts: list[str] = []
    con = connect()
    try:
        for path in sorted(config.lake_dir.rglob("*")):
            if not path.is_file():
                continue
            parts.append(path.read_bytes().decode("latin-1"))
            if path.suffix == ".parquet":
                rows = con.execute(f"SELECT * FROM read_parquet({sql_str(str(path))})").fetchall()
                parts.extend(str(row) for row in rows)
    finally:
        con.close()
    return "\n".join(parts)


def silver_text(config: LakeConfig) -> str:
    """The rows of every current table but the copied events (ADR-0016: they stay)."""
    with open_lake(config, write=False) as con:
        return "\n".join(
            str(row)
            for table in lake_table_names(config)
            if table != "events"
            for row in con.execute(f'SELECT * FROM "{table}"').fetchall()  # noqa: S608
        )


def assert_nothing_of(hidden: tuple[str, ...], text_: str) -> None:
    found = [word for word in hidden if word in text_]
    assert not found, found


def assert_equals_fresh(ledger: LedgerBuilder, lake: LakeConfig, fresh_dir: Path) -> None:
    fresh = LakeConfig.at(fresh_dir)
    do_sync(ledger, fresh)
    assert lake_table_names(lake) == lake_table_names(fresh)
    assert set(TABLES) <= set(lake_table_names(fresh))
    for table in lake_table_names(fresh):
        if table == "_tl_sync":
            continue
        assert lake_dump(lake, table) == lake_dump(fresh, table), table
    for table in TABLES:
        assert lake_dump(fresh, table)[2], f"{table} is empty: it proves nothing"


@pytest.mark.parametrize("synced_before", [False, True])
def test_the_lake_gets_everything_back_after_the_subjects_are_rebuilt(
    world: World, lake: LakeConfig, tmp_path: Path, written: list[str], synced_before: bool
) -> None:
    ledger = world.ledger
    hidden = (*world.records, *world.document)
    if synced_before:
        do_sync(ledger, lake)
        assert "SEC-A" in silver_text(lake)
    world.empty_subjects()
    ledger.record("NEW-1")
    written.clear()
    do_sync(ledger, lake)
    assert "NEW-1" in silver_text(lake)
    assert_nothing_of(hidden, silver_text(lake))
    assert_nothing_of(hidden, "\n".join(written))
    if not synced_before:
        assert_nothing_of(hidden, stored(lake))

    ledger.rebuild_projections()
    do_sync(ledger, lake)  # no new event since the last sync
    assert_equals_fresh(ledger, lake, tmp_path / "fresh")


def test_the_documents_return_when_their_module_is_installed_again(
    world: World, lake: LakeConfig, tmp_path: Path, written: list[str]
) -> None:
    ledger = world.ledger
    without = [spec for spec in load_modules() if spec.name != "documents"]
    assert len(without) == len(load_modules()) - 1
    with use_modules(without):
        ledger.rebuild_projections()
        written.clear()
        do_sync(ledger, lake)
        assert "SEC-A" in silver_text(lake)
        assert_nothing_of(world.document, stored(lake))
        assert_nothing_of(world.document, "\n".join(written))
    ledger.rebuild_projections()
    do_sync(ledger, lake)
    assert_equals_fresh(ledger, lake, tmp_path / "fresh")


class Crash(RuntimeError):
    pass


def crash(*args: Any, **kwargs: Any) -> None:
    raise Crash


@pytest.mark.parametrize("step", ["_purge_hidden", "build_gold_marts", "_write_stamp"])
def test_a_crash_between_steps_stores_nothing_and_the_next_sync_finishes(
    world: World,
    lake: LakeConfig,
    tmp_path: Path,
    written: list[str],
    monkeypatch: pytest.MonkeyPatch,
    step: str,
) -> None:
    ledger = world.ledger
    hidden = (*world.records, *world.document)
    world.empty_subjects()
    ledger.record("NEW-1")
    written.clear()
    with monkeypatch.context() as patch:
        patch.setattr(sync, step, crash)
        with pytest.raises(Crash):
            do_sync(ledger, lake)
    assert_nothing_of(hidden, stored(lake))
    assert_nothing_of(hidden, "\n".join(written))
    do_sync(ledger, lake)

    ledger.rebuild_projections()
    with monkeypatch.context() as patch:
        patch.setattr(sync, step, crash)
        with pytest.raises(Crash):
            do_sync(ledger, lake)
    do_sync(ledger, lake)
    assert_equals_fresh(ledger, lake, tmp_path / "fresh")


def test_a_sync_with_nothing_to_bring_back_does_not_read_every_record(
    world: World, lake: LakeConfig, monkeypatch: pytest.MonkeyPatch
) -> None:
    do_sync(world.ledger, lake)
    monkeypatch.setattr(sync, "_hidden_ids", crash)
    engine = world.ledger.engine()
    try:
        with read_snapshot(engine) as conn:
            assert sync_lake(lake, conn).up_to_date
    finally:
        engine.dispose()


def test_a_rebuild_that_brings_nothing_back_adds_no_snapshot(
    world: World, lake: LakeConfig, tmp_path: Path
) -> None:
    documents = DocumentsWorld(world.ledger.db, tmp_path / "more")
    with cf.system_view():  # a record that stays hidden is not one the lake lacks
        documents.register("SECDOC-2", title="t", confidentiality="restricted")
    do_sync(world.ledger, lake)
    (lake.lake_dir / "subjects.count").unlink()
    engine = world.ledger.engine()
    try:
        with read_snapshot(engine) as conn:
            assert sync_lake(lake, conn).up_to_date
            assert (lake.lake_dir / "subjects.count").exists()
    finally:
        engine.dispose()
