"""Worlds that make, by the modules' own commands, one record of every type that declares a subject
(P2-HSQL-T). Each case builds its own ledger and names the types it covers. An intake item has no
command (the intake service appends its two events), so it is staged as the intake world does."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from extworld import ALICE, OBSERVATION, build_world  # pyright: ignore[reportMissingImports]
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core import confidentiality as cf
from tl_core.qr import registry
from tl_core.schema_provider import use_provider
from tl_core.services.commands import CreateRecord
from tl_core.services.records import handle_create_record
from tl_core.settings import resolver
from tl_core.util import new_ulid
from tl_mod_assign.testing import RtWorld, provider
from tl_mod_qr import service
from tl_mod_qr.commands import IssueScanCode
from tl_testkit.forms.forms_world import World as Forms
from tl_testkit.forms.forms_world import answer
from tl_testkit.kit.world import WORKER, KitWorld
from tl_testkit.models.world import World as Models
from tl_testkit.models.world import write_viewpoint
from tl_testkit.permits.permit_world import shared_provider
from tl_testkit.qr.qr_world import BASE, FakeProvider, providers_of
from tl_testkit.requisitions.req_world import World as Requisitions
from tl_testkit.scaffold.case import make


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


def _forms(db: DbTarget, tmp: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    world = Forms(db)
    world.people()
    about, other = world.record("awp.IWP", "IWP-1"), world.record("awp.IWP", "IWP-2")
    form = world.template()
    world.submit("uma", form, subject_id=about)
    draft = str(world.save("uma", form, subject_id=about).stream_id)
    for subject in (other, None):  # a draft's subject changed, then cleared
        world.save("uma", draft_id=draft, subject_id=subject, expected_version=world.version(draft))
        assert world.submission(draft)["subject_id"] == subject
        assert stored(db)[draft] == subject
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
    world = build_world(db, tmp)
    world.sync()
    observation = world.create_observation().stream_id
    cmd = CreateRecord(
        actor=ALICE, source="test", scope="project:P1", record_type="core.Record",
        title="Valve", key=new_ulid(),
    )  # fmt: skip
    with world.factory() as uow:
        record = handle_create_record(uow, cmd).stream_id
    assert OBSERVATION
    return str(record), str(observation)


def new_world(db: DbTarget, name: str, tmp: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    create_schema(db)
    CASES[name].build(db, tmp, monkeypatch)


def stored(db: DbTarget) -> dict[str, str | None]:
    from sqlalchemy import text

    with open_uow(db, readonly=True) as uow:
        rows = uow.conn().execute(text("SELECT id, subject_id FROM cur_core_subject"))
        return {row[0]: row[1] for row in rows}
