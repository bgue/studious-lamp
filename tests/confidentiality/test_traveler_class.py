"""P2-REGISTER S3: a traveler carries its subject's class (ADR-0016, ADR-0043, ADR-0051 d1).

A chain that ends at a traveler (a scan code on a hold inspection of it) stops at ``_HOPS``, so the
traveler is a confidential source of its own. The test registers its own ``TravelerSubject`` for
``techreg.Item``, so it does not depend on the techreg module declaring one.
"""

from __future__ import annotations

import sys
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml
from sqlalchemy import text
from tl_adapters.db import DbTarget, create_schema, open_uow, rebuild_projections
from tl_core import confidentiality as cf
from tl_core.modules import (
    TravelerSubject,
    confidential_sources,
    load_modules,
    resolve_traveler_subjects,
    use_modules,
)
from tl_core.qr import registry
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_core.services import queries
from tl_core.services.errors import RecordNotFoundError
from tl_core.settings import resolver
from tl_core.util import new_ulid
from tl_mod_assign.testing import PACKAGE, RtWorld, provider
from tl_mod_qr import service
from tl_mod_qr.commands import IssueScanCode
from tl_mod_route.names import CLASS_EVENTS, SCOPE_ITEM
from tl_mod_techreg.names import ITEM
from tl_mod_techreg.testing import RULES, ItemWorld, use_rules, write_package
from tl_testkit.qr.qr_world import BASE, FakeProvider, providers_of
from tl_testkit.quality.punch_world import SCOPE

ROUTE_ID = "item-route"
INSPECTION = "quality.Inspection"

LOW = cf.Viewer(actor="user:rob", level=0, account="user:rob")
AGENT = cf.Viewer(actor="agent:bot", level=0, account="")
CONTROLLER = cf.Viewer(actor="user:dora", level=1, account="user:dora")


def _write_route(directory: Path) -> None:
    """A second route in the fixture package, for a register item: a step and a hold gate."""
    path = directory / f"{PACKAGE}.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    route = dict(data["routes"][0])
    route["id"] = ROUTE_ID
    route["applies_to"] = {"record_type": ITEM}
    route["steps"] = [
        {"key": "fit", "name": "Fit", "instruction": "Fit it."},
        {
            "key": "client-hold",
            "name": "Hold",
            "instruction": "Wait.",
            "gate": True,
            "inspection": {"point": "hold", "checklist": "pre-pour-hold", "party": "client"},
        },
    ]
    data["routes"].append(route)
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


@dataclass
class Pair:
    route: RtWorld
    items: ItemWorld

    def item(self, key: str, item_type: str = "piping.line", parent: str | None = None) -> str:
        return self.items.item(key, item_type, parent, who="ada")

    def set_class(self, item: str, to: str) -> None:
        self.items.run("ada", "SetItemClass", item=item, item_class=to, reason="test")

    def traveler(self, item: str, who: str = "ada") -> str:
        return self.route.traveler(who=who, item=item, route_id=ROUTE_ID)

    def classes(self) -> dict[str, str | None]:
        rows = self.route.rows("SELECT id, class AS cls FROM cur_route_traveler_class")
        return {r["id"]: r["cls"] for r in rows}

    def hidden(self, record: str, viewer: cf.Viewer) -> bool:
        with open_uow(self.route.db, readonly=True) as uow:
            return cf.is_hidden(uow.conn(), record, viewer)

    def payload(self, traveler: str) -> dict[str, Any]:
        with cf.system_view(), open_uow(self.route.db, readonly=True) as uow:
            events = uow.ledger.read_after(0, scope=SCOPE, limit=1000)
        return next(
            dict(e.payload)
            for e in events
            if e.stream_id == traveler and e.event_type == "Traveler.Created"
        )


@pytest.fixture
def world(
    new_db: Callable[[], DbTarget], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Pair]:
    declared = ModuleType("tl_mod_techreg.zz_s3_subject")
    declared.__dict__["ITEM_SUBJECT"] = TravelerSubject(record_type=ITEM, values=lambda c, i: {})
    monkeypatch.setitem(sys.modules, declared.__name__, declared)
    specs = [
        replace(m, traveler_subjects=(f"{declared.__name__}:ITEM_SUBJECT",))
        if m.name == "techreg"
        else m
        for m in load_modules()
    ]
    with use_modules(specs), provider(tmp_path) as directory:
        write_package(directory)
        _write_route(directory)
        with use_provider(DirectorySchemaProvider(directory)), use_rules(RULES):
            target = new_db()
            create_schema(target)
            route = RtWorld(target)
            route.people()
            route.editions()
            route.person("dora", ("user", "document_controller"))
            yield Pair(route, ItemWorld(target))


@pytest.mark.parametrize("cls", ["restricted", "internal"])
def test_gate_inspections_are_planned_for_a_new_traveler(world: Pair, cls: str) -> None:
    item = world.item("L-1")
    if cls == "restricted":
        world.set_class(item, cls)
    traveler = world.traveler(item)
    inspection = world.route.gate_inspection(traveler)
    (row,) = world.route.rows(
        "SELECT subject_id FROM cur_quality_inspection WHERE id = :i", i=inspection
    )
    assert row["subject_id"] == traveler
    assert not world.hidden(traveler, CONTROLLER) and not world.hidden(inspection, CONTROLLER)
    assert world.hidden(inspection, LOW) is (cls == "restricted")


def test_code_on_a_hold_inspection_of_a_restricted_item_is_hidden(
    world: Pair, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = resolver.value_of

    def value_of(conn: Any, key: str, **kwargs: Any) -> Any:
        return BASE if key == service.BASE_URL else real(conn, key, **kwargs)

    monkeypatch.setattr(service, "value_of", value_of)
    fake = providers_of(FakeProvider(INSPECTION))
    monkeypatch.setattr(registry, "load_scan_cards", lambda *a, **k: fake)
    item, plain = world.item("L-1"), world.item("L-2")
    codes: list[str] = []
    for target in (item, plain):
        cmd = IssueScanCode(
            actor="user:dora",
            source="test",
            scope=SCOPE,
            target_id=world.route.gate_inspection(world.traveler(target)),
        )
        with open_uow(world.route.db) as uow:
            with cf.use_viewer(cf.viewer_for_actor(uow.conn(), cmd.actor)):
                codes.append(service.issue(uow, cmd).result.stream_id)
    secret, shown = codes
    assert not world.hidden(secret, LOW)
    world.set_class(item, "restricted")
    ghost = new_ulid()
    for viewer in (LOW, AGENT):
        with open_uow(world.route.db, readonly=True) as uow, cf.use_viewer(viewer):
            conn = uow.conn()
            assert queries.get_record_by_id(uow, secret) is None
            assert queries.record_history(uow, secret) == queries.record_history(uow, ghost)
            with pytest.raises(RecordNotFoundError) as caught:
                cf.require_visible(conn, secret)
            assert str(caught.value) == f"no record {secret!r}"
            clause, params = cf.not_hidden("r.id", viewer)
            listed = conn.execute(
                text(f"SELECT r.id FROM cur_qr_scan_code r WHERE {clause}"), params
            ).scalars()
            assert list(listed) == [shown]
    assert not world.hidden(secret, CONTROLLER)


def test_restricting_and_lowering_an_item_moves_its_travelers(world: Pair) -> None:
    line = world.item("L-1")
    plain = world.item("ISO-1", "piping.iso", line)
    own = world.item("ISO-2", "piping.iso", line)
    under_line, under_plain, under_own = (world.traveler(i) for i in (line, plain, own))
    world.set_class(own, "restricted")  # by its own act
    assert world.classes() == {under_line: None, under_plain: None, under_own: "restricted"}
    world.set_class(line, "restricted")
    assert set(world.classes().values()) == {"restricted"}
    assert all(world.hidden(t, LOW) for t in (under_line, under_plain, under_own))
    world.set_class(line, "internal")
    assert world.classes() == {under_line: None, under_plain: None, under_own: "restricted"}
    assert not world.hidden(under_plain, LOW) and world.hidden(under_own, LOW)


def test_a_traveler_made_on_a_restricted_item_is_restricted_from_creation(world: Pair) -> None:
    item = world.item("L-1")
    world.set_class(item, "restricted")
    traveler = world.traveler(item)
    assert world.classes() == {traveler: "restricted"}
    assert world.payload(traveler)["subject_class"] == "restricted"
    assert world.hidden(traveler, LOW) and world.hidden(traveler, AGENT)


def test_a_rebuild_gives_the_same_traveler_classes(world: Pair) -> None:
    low, high, moved = world.item("L-1"), world.item("L-2"), world.item("L-3")
    world.set_class(high, "restricted")
    for item in (low, high, moved):
        world.traveler(item)
    world.set_class(moved, "restricted")
    world.route.traveler()  # a scope item (no class)
    before = world.classes()
    assert sorted(before.values(), key=str) == [None, None, "restricted", "restricted"]
    with open_uow(world.route.db) as uow:
        uow.conn().execute(text("UPDATE cur_route_traveler_class SET class = 'bogus'"))
        uow.conn().execute(text("INSERT INTO cur_route_traveler_class (id) VALUES ('stray')"))
    rebuild_projections(world.route.db)
    assert world.classes() == before


def test_scope_item_travelers_are_unchanged(world: Pair) -> None:
    traveler = world.route.traveler()
    assert "subject_class" not in world.payload(traveler)
    assert world.classes() == {traveler: None}
    assert not world.hidden(traveler, LOW)


def test_every_classed_traveler_subject_is_followed(world: Pair) -> None:
    subjects = set(resolve_traveler_subjects()) | {SCOPE_ITEM}
    classed: set[str] = set()
    for source in confidential_sources():
        classed |= source.record_types
        for child in source.children:
            classed |= child.record_types
    assert ITEM in subjects & classed
    assert subjects & classed <= set(CLASS_EVENTS)
