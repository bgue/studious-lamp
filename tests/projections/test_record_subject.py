"""``cur_core_subject`` equals the column each module keeps (P2-HSQL-T): after every real command,
after every kind of rebuild, and the check names where it does not.

The declared links are read through ``subject._links``, so this file says nothing about where they
are declared."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest
from sqlalchemy import text
from subject_cases import CASES, core_records, new_world, stored  # pyright: ignore
from tl_adapters.db import DbTarget, create_schema, open_uow, rebuild_projections
from tl_core.modules import load_modules, use_modules
from tl_core.projection import subject
from tl_core.services.commands import CreateRecord
from tl_core.services.records import create_module_record
from tl_core.util import new_ulid

NewDb = Callable[[], DbTarget]


def declaring() -> dict[str, subject.Link]:
    return {link[0]: link for link in subject._links(load_modules())}


def drift(db: DbTarget) -> list[subject.SubjectDrift]:
    with open_uow(db, readonly=True) as uow:
        return subject.subject_drift(uow.conn())


def declared(db: DbTarget, record_type: str) -> list[tuple[str, str | None]]:
    """``(record, declared subject)`` for each record of ``record_type`` with a module row."""
    _, table, id_column, column = declaring()[record_type]
    sql = text(
        f"SELECT r.id, m.{column} FROM cur_core_record r JOIN {table} m ON m.{id_column} = r.id "
        "WHERE r.type = :type"
    )
    with open_uow(db, readonly=True) as uow:
        return [(r[0], r[1]) for r in uow.conn().execute(sql, {"type": record_type})]


def test_every_declaring_type_has_a_case() -> None:
    covered = {kind for case in CASES.values() for kind in case.types}
    assert sorted(set(declaring()) - covered) == []


def rebuilds(db: DbTarget, module_projectors: list[str]) -> None:
    """Every kind of rebuild leaves the table as live writes did, with no drift."""
    live = stored(db)
    for types in (None, ["core_subject"], ["core_record"], *[[n] for n in module_projectors]):
        rebuild_projections(db, types=types)
        assert stored(db) == live, types
        assert drift(db) == [], types


@pytest.mark.parametrize("name", sorted(CASES))
def test_stored_equals_declared_for_the_real_commands(
    name: str, new_db: NewDb, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = new_db()
    new_world(db, name, tmp_path, monkeypatch)
    table = stored(db)
    for record_type in sorted(CASES[name].types):
        found = declared(db, record_type)
        assert found, f"{name} made no {record_type}"
        assert any(about is not None for _, about in found), f"{record_type}: never a subject"
        for record, about in found:
            assert record in table, f"{record_type} {record} has no row"
            assert table[record] == about, record_type
    with open_uow(db, readonly=True) as uow:
        rows = uow.conn().execute(text("SELECT id FROM cur_core_record"))
        assert sorted(table) == sorted(r[0] for r in rows)
    assert drift(db) == []
    modules = {kind.partition(".")[0] for kind in CASES[name].types}
    rebuilds(db, [p.name for s in load_modules() if s.name in modules for p in s.projectors()])


def test_a_core_record_and_an_extension_type_have_no_subject(new_db: NewDb, tmp_path: Path) -> None:
    db = new_db()
    create_schema(db)
    record, observation = core_records(db, tmp_path)
    assert stored(db) == {record: None, observation: None}
    rebuilds(db, [])


def test_only_a_late_type_has_a_row_before_its_module_row(new_db: NewDb) -> None:
    db = new_db()
    create_schema(db)
    cmd = CreateRecord(actor="user:uma", source="test", scope="project:P1", title="x", key="x",
                       record_type="core.Record")  # fmt: skip
    with open_uow(db) as uow:  # the envelope alone: no module event follows
        late = create_module_record(uow, cmd, record_type="route.Traveler", title="a", key="a")
        create_module_record(uow, cmd, record_type="quality.PunchItem", title="b", key="b")
    assert stored(db) == {late.stream_id: None}


def test_a_record_of_an_unknown_type_gets_no_row(new_db: NewDb) -> None:
    db = new_db()
    create_schema(db)
    kept = [spec for spec in load_modules() if spec.name != "awp"]
    cmd = CreateRecord(actor="user:uma", source="test", scope="project:P1", title="x", key="x",
                       record_type="core.Record")  # fmt: skip
    with open_uow(db) as uow:
        made = create_module_record(uow, cmd, record_type="awp.IWP", title="y", key="y")
    assert stored(db) == {made.stream_id: None}
    with use_modules(kept):
        rebuild_projections(db)
        assert stored(db) == {}
        assert drift(db) == []  # an absent module's records have no row on purpose


@pytest.mark.parametrize("name", ["quality_and_qr", "permits"])
def test_a_rebuild_without_a_module_leaves_its_records_without_a_row(
    name: str, new_db: NewDb, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = new_db()
    new_world(db, name, tmp_path, monkeypatch)
    live = stored(db)
    module = name.partition("_")[0]
    with open_uow(db, readonly=True) as uow:
        theirs = {
            r[0]
            for r in uow.conn().execute(
                text("SELECT id FROM cur_core_record WHERE type LIKE :t"), {"t": f"{module}.%"}
            )
        }
    assert theirs
    with use_modules([spec for spec in load_modules() if spec.name != module]):
        rebuild_projections(db)
        assert theirs.isdisjoint(stored(db))
    assert {d.record_id for d in drift(db) if d.stored is None} >= theirs
    rebuild_projections(db)
    assert stored(db) == live
    assert drift(db) == []


def test_a_type_that_gains_a_link_drifts_until_the_rebuild(
    new_db: NewDb, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = new_db()
    declared_links = subject._links
    punch = "quality.PunchItem"
    with monkeypatch.context() as before:  # the ledger is written before punch items had a link
        before.setattr(
            subject,
            "_links",
            lambda specs: tuple(x for x in declared_links(specs) if x[0] != punch),
        )
        with use_modules([replace(spec) for spec in load_modules()]):  # new projector instances
            new_world(db, "quality_and_qr", tmp_path, monkeypatch)
    named = drift(db)
    assert {d.record_type for d in named} == {punch}
    assert all(d.stored is None and d.declared is not None for d in named)
    rebuild_projections(db, types=["core_subject"])
    assert drift(db) == []


def test_a_projector_that_raises_refuses_the_write(
    new_db: NewDb, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = new_db()
    new_world(db, "requisitions", tmp_path, monkeypatch)

    def counts() -> list[int]:
        with open_uow(db, readonly=True) as uow:
            return [
                uow.conn().execute(text(f"SELECT count(*) FROM {t}")).scalar_one()
                for t in ("events", "cur_core_record", "cur_core_subject")
            ]

    from tl_testkit.requisitions.req_world import World

    world = World(db)
    about = world.record("awp.IWP", "IWP-9")
    before = counts()

    def boom(*args: object) -> None:
        raise RuntimeError("planted")

    monkeypatch.setattr(subject.RecordSubjectProjector, "_copy", boom)
    with pytest.raises(RuntimeError, match="planted"):
        world.raise_labor(for_record_id=about)
    assert counts() == before


@pytest.mark.parametrize("planted", ["wrong", "missing", "stray"])
def test_planted_drift_is_reported(
    planted: str, new_db: NewDb, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = new_db()
    new_world(db, "scaffold", tmp_path, monkeypatch)
    record, about = declared(db, "scaffold.ScaffoldInspection")[0]
    other = new_ulid()
    statement, expected = {
        "wrong": (
            "UPDATE cur_core_subject SET subject_id = :o WHERE id = :r",
            (record, "scaffold.ScaffoldInspection", other, about),
        ),
        "missing": (
            "DELETE FROM cur_core_subject WHERE id = :r",
            (record, "scaffold.ScaffoldInspection", None, about),
        ),
        "stray": (
            "INSERT INTO cur_core_subject (id, subject_id) VALUES (:o, :r)",
            (other, "", record, None),
        ),
    }[planted]
    with open_uow(db) as uow:
        uow.conn().execute(text(statement), {"o": other, "r": record})
    assert drift(db) == [subject.SubjectDrift(*expected)]
