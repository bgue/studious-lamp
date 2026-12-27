"""``cur_core_subject`` equals the column each module keeps (P2-HSQL-T): after every real command,
after every kind of rebuild, and the check names where it does not.

Each case of ``CASES`` builds its own ledger and names the declaring types it covers. An intake item
has no command (the intake service appends its two events), so it is staged as the intake world
does. The declared links are read through ``subject._links``, so this file says nothing about where
they are declared."""

from __future__ import annotations

import shutil
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from tl_adapters.db import (
    DbTarget,
    create_schema,
    is_postgres,
    make_uow_factory,
    open_uow,
    rebuild_projections,
)
from tl_adapters.postgres import admin as postgres_admin
from tl_adapters.postgres import engine as postgres_engine
from tl_adapters.sqlite import admin as sqlite_admin
from tl_adapters.sqlite import engine as sqlite_engine
from tl_core import confidentiality as cf
from tl_core.extypes import registry as registry_of_types
from tl_core.extypes.provider import attach
from tl_core.ledger import NewEvent
from tl_core.modules import ModuleSpec, SubjectLink, load_modules, use_modules
from tl_core.projection import subject
from tl_core.qr import registry
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_core.services.commands import CreateRecord
from tl_core.services.records import create_module_record, handle_create_record
from tl_core.settings import resolver
from tl_core.util import new_ulid
from tl_mod_assign.testing import RtWorld, provider
from tl_mod_qr import service
from tl_mod_qr.commands import IssueScanCode
from tl_mod_quality.testing import provider as issue_routes
from tl_testkit.forms.forms_world import World as Forms
from tl_testkit.forms.forms_world import answer
from tl_testkit.kit.world import WORKER, KitWorld
from tl_testkit.models.world import World as Models
from tl_testkit.models.world import write_viewpoint
from tl_testkit.permits.permit_world import shared_provider
from tl_testkit.qr.qr_world import BASE, FakeProvider, providers_of
from tl_testkit.requisitions.req_world import World as Requisitions
from tl_testkit.scaffold.case import make

NewDb = Callable[[], DbTarget]
FIXTURE_TYPES = Path(__file__).resolve().parents[2] / "schema" / "fixtures" / "types"
ALICE = "user:alice"
OBSERVATION_VALUES: dict[str, Any] = {
    "observed_on": "2026-10-02",
    "category": "near_miss",
    "severity": "high",
    "location": "Unit 3 pipe rack",
}


@dataclass(frozen=True)
class Case:
    types: frozenset[str]
    build: Callable[[DbTarget, Path, pytest.MonkeyPatch], None]


def _requisitions(db: DbTarget, tmp: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    world = Requisitions(db)
    world.people()
    world.editions()
    about = world.record("awp.IWP", "IWP-1")
    item = world.record("materials.ProjectItem", "ITEM-1")
    bodies: list[dict[str, Any]] = [
        {
            "kind": "material",
            "subject": "Pipe",
            "lines": [{"item_id": item, "qty": "2", "uom": "EA"}],
        },
        {"kind": "general", "subject": "Crane", "general_type": "crane_lift"},
        {"kind": "scaffold", "subject": "Deck", "purpose": "Access", "duration_days": 5},
    ]
    for body in bodies:
        world.call("uma", "RaiseRequisition", requisition=body, for_record_id=about)
    world.raise_labor(for_record_id=about)
    world.approved()


def _quality_and_qr(db: DbTarget, tmp: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    world = KitWorld(db, "quality")
    world.people()
    about = world.record("awp.IWP")
    world.call("PlanInspection", subject_id=about, title="Flange", point="hold")
    punch = world.call("RaisePunchItem", subject="Rail", from_record_id=about).stream_id
    real = resolver.value_of

    def value_of(conn: Any, key: str, **kwargs: Any) -> Any:
        return BASE if key == service.BASE_URL else real(conn, key, **kwargs)

    monkeypatch.setattr(service, "value_of", value_of)
    fakes = providers_of(FakeProvider("quality.PunchItem"))
    monkeypatch.setattr(registry, "load_scan_cards", lambda *a, **k: fakes)
    cmd = IssueScanCode(actor="user:lead", source="test", scope=world.scope, target_id=punch)
    with open_uow(db) as uow:
        with cf.use_viewer(cf.viewer_for_actor(uow.conn(), cmd.actor)):
            service.issue(uow, cmd)


def _issue(db: DbTarget, tmp: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with issue_routes(tmp):
        world = KitWorld(db, "quality")
        world.people()
        about = world.record("awp.IWP")
        made = world.call(
            "RaiseIssue", issue_type="ncr", title="Weld", severity="minor", about_id=about
        )
        world.call("EditIssue", issue=made.stream_id, expected_version=made.version, area="A2")


def _forms(db: DbTarget, tmp: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    world = Forms(db)
    world.people()
    about, other = world.record("awp.IWP", "IWP-1"), world.record("awp.IWP", "IWP-2")
    form = world.template()
    world.submit("uma", form, subject_id=about)
    draft = str(world.save("uma", form, subject_id=about).stream_id)
    for about_now in (other, None):  # a draft's subject changed, then cleared
        world.save(
            "uma", draft_id=draft, subject_id=about_now, expected_version=world.version(draft)
        )
        assert world.submission(draft)["subject_id"] == about_now
        assert stored(db)[draft] == about_now
    intake = world.intake_template()
    _, code = world.issue(intake, context_id=about)
    world.stage_item(code)
    world.save("uma", form, subject_id=about, answers=[answer("topic", "Deck")])


def _scaffold(db: DbTarget, tmp: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    world = KitWorld(db, "scaffold")
    world.people()
    scaffold = make(world)
    for name, fields in (
        ("DesignScaffold", {"note": "SD-12"}),
        ("ErectScaffold", {}),
        ("InspectScaffold", {"result": "conditional", "note": "One board short"}),
    ):
        world.call(name, scaffold=scaffold, expected_version=world.version(scaffold), **fields)


def _permits(db: DbTarget, tmp: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    world = KitWorld(db, "permits")
    world.people()
    about = world.record("awp.IWP")
    with use_provider(shared_provider()):
        permit = world.call(
            "RequestPermit",
            who=WORKER,
            permit_kind="hot_work",
            for_record_id=about,
            work_description="Weld the bracket",
            area="A1",
            location_text="Deck",
            needed_from="2026-12-01",
            needed_until="2027-12-02",
            holder="Rob",
        ).stream_id
        world.call("ApprovePermit", permit=permit)
        world.call("RecordGasTest", permit=permit, instrument_text="MX4", o2_pct="20.9")
        world.call(
            "ApplyIsolation",
            point_record_id=about,
            point_text="Breaker 4",
            energy="electrical",
            method="Lock off",
            lock_number="1",
            tag_number="1",
        )


def _models(db: DbTarget, tmp: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    world = Models(db)
    model = world.register("dora", "Unit 1")
    world.call("dora", "AddModelRevision", model_id=model, locator="https://example.org/m/2")
    world.stored("dora")
    world.call("dora", "AddScope", model_id=model, title="Deck", storage="external",
               locator="https://example.org/s/1")  # fmt: skip
    write_viewpoint(world, "dora", model)


def _route(db: DbTarget, tmp: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with provider(tmp):
        world = RtWorld(db)
        world.people()
        world.editions()
        traveler = world.traveler()
        world.call(
            "uma",
            "OfferAssignment",
            assignee_id="user:rob",
            window_start="2026-12-02",
            window_end="2026-12-03",
            lines=[{"kind": "step", "traveler_id": traveler, "step_key": "formwork"}],
        )
        gate = world.gate_inspection(traveler)
        assert stored(db)[gate] == traveler  # named before the traveler's own row existed


CASES: dict[str, Case] = {
    "requisitions": Case(
        frozenset(
            f"requisitions.{kind}"
            for kind in (
                "LaborRequisition",
                "MaterialRequisition",
                "GeneralRequisition",
                "ScaffoldRequest",
                "WorkOrder",
            )
        ),
        _requisitions,
    ),
    "quality_and_qr": Case(
        frozenset({"quality.PunchItem", "quality.Inspection", "qr.ScanCode"}), _quality_and_qr
    ),
    "issue": Case(frozenset({"quality.Issue"}), _issue),
    "forms": Case(frozenset({"forms.Submission", "forms.IntakeCode", "forms.IntakeItem"}), _forms),
    "scaffold": Case(frozenset({"scaffold.Scaffold", "scaffold.ScaffoldInspection"}), _scaffold),
    "permits": Case(
        frozenset({"permits.Permit", "permits.Isolation", "permits.GasTest"}), _permits
    ),
    "models": Case(
        frozenset(f"models.{kind}" for kind in ("Model", "ModelRevision", "Scope", "Viewpoint")),
        _models,
    ),
    "route": Case(frozenset({"route.Traveler", "assign.Assignment"}), _route),
}


def core_records(db: DbTarget, tmp: Path) -> tuple[str, str]:
    """A core record and a record of a registered extension type: their ids."""
    create_schema(db)
    factory = make_uow_factory(db)
    root = tmp / "types"
    shutil.copytree(FIXTURE_TYPES, root)
    attach(factory, ttl=0.0)
    registry_of_types.sync(factory, root, actor=ALICE, source="test")
    observation = CreateRecord(
        actor=ALICE,
        source="test",
        scope="project:P1",
        record_type="co.acme.SafetyObservation",
        title="Observation",
        key="SO-1",
        psets={"co_acme_safety_observation": OBSERVATION_VALUES},
    )
    record = CreateRecord(
        actor=ALICE,
        source="test",
        scope="project:P1",
        record_type="core.Record",
        title="Valve",
        key=new_ulid(),
    )
    made: list[str] = []
    for cmd in (record, observation):
        with factory() as uow:
            made.append(str(handle_create_record(uow, cmd).stream_id))
    return made[0], made[1]


def new_world(db: DbTarget, name: str, tmp: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    create_schema(db)
    CASES[name].build(db, tmp, monkeypatch)


def stored(db: DbTarget) -> dict[str, str | None]:
    with open_uow(db, readonly=True) as uow:
        rows = uow.conn().execute(text("SELECT id, subject_id FROM cur_core_subject"))
        return {row[0]: row[1] for row in rows}


def declaring() -> dict[str, SubjectLink]:
    return {link.record_type: link for link in subject._links(load_modules())}


def drift(db: DbTarget) -> list[subject.SubjectDrift]:
    with open_uow(db, readonly=True) as uow:
        return subject.subject_drift(uow.conn())


def declared(db: DbTarget, record_type: str) -> list[tuple[str, str | None]]:
    """``(record, declared subject)`` for each record of ``record_type`` with a module row."""
    link = declaring()[record_type]
    sql = text(
        f"SELECT r.id, m.{link.column} FROM cur_core_record r "
        f"JOIN {link.table} m ON m.{link.id_column} = r.id WHERE r.type = :type"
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
    with use_provider(DirectorySchemaProvider()):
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


def restored(source: DbTarget, db: DbTarget, specs: list[ModuleSpec]) -> None:
    """``db`` made from the events of ``source`` with the modules ``specs`` installed."""
    admin, engine = (
        (postgres_admin, postgres_engine) if is_postgres(db) else (sqlite_admin, sqlite_engine)
    )
    with open_uow(source, readonly=True) as uow:
        events = uow.ledger.read_after(0, limit=10_000)
    with use_modules(specs):
        create_schema(db)
        with engine.write_tx(engine.make_engine(str(db))) as conn:
            admin.restore_events(conn, events)
        rebuild_projections(db)


@pytest.mark.parametrize("module", ["route", "quality"])
def test_a_restore_without_a_module_needs_a_full_rebuild(
    module: str, new_db: NewDb, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source, db = new_db(), new_db()
    case = "route" if module == "route" else "quality_and_qr"
    new_world(source, case, tmp_path, monkeypatch)
    restored(source, db, [spec for spec in load_modules() if spec.name != module])
    create_schema(db)  # the module is back: its tables are there and empty
    rebuild_projections(db, types=["core_subject"])
    named = [d for d in drift(db) if d.record_type.startswith(f"{module}.")]
    assert named and all(d.reason.endswith(": full rebuild needed") for d in named)
    assert {d.record_type for d in named} >= {
        "route.Traveler" if module == "route" else "quality.PunchItem"
    }
    rebuild_projections(db)
    assert drift(db) == []
    assert stored(db) == stored(source)


def test_a_quarantined_package_does_not_register_an_absent_modules_type(
    new_db: NewDb, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = new_db()
    create_schema(db)
    payload = {
        "type_ref": "permits.Permit@1.0.0",
        "location_uri": "file:///srv/types/permits/Permit/1.0.0",
        "content_hash": "0" * 64,
        "report": [{"kind": "example", "path": "x", "detail": "bad"}],
    }
    with open_uow(db) as uow:
        uow.append(
            stream_id=new_ulid(),
            stream_type="core.TypeRegistration",
            scope="company",
            expected_version=0,
            events=[NewEvent(event_type="TypeRegistration.Quarantined", payload=payload)],
            actor="user:ada",
            source="test",
            correlation_id=new_ulid(),
        )
    CASES["permits"].build(db, tmp_path, monkeypatch)
    with open_uow(db, readonly=True) as uow:
        rows = uow.conn().execute(text("SELECT type_name, status FROM cur_core_type_registration"))
        assert [tuple(r) for r in rows] == [("permits.Permit", "quarantined")]
        permits = uow.conn().execute(
            text("SELECT id FROM cur_core_record WHERE type = 'permits.Permit'")
        )
        theirs = {r[0] for r in permits}
    assert theirs
    with use_modules([spec for spec in load_modules() if spec.name != "permits"]):
        rebuild_projections(db)
        assert theirs.isdisjoint(stored(db))
        assert drift(db) == []
        with open_uow(db, readonly=True) as uow:
            assert subject.records_left_out(uow.conn()) >= len(theirs)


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
            lambda specs: tuple(x for x in declared_links(specs) if x.record_type != punch),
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

    world = Requisitions(db)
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
