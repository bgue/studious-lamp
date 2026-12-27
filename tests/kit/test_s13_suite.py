"""P2-KIT-S13: the suite holds what the compiler cannot read, and a register shows no key or title
of another project's record."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import date
from typing import Any

import pytest
from sqlalchemy import text
from tl_adapters.db import DbTarget, create_schema, open_uow, rebuild_projections
from tl_core import confidentiality as cf
from tl_core.kit import reads
from tl_core.kit.projector import KitProjector
from tl_core.ledger import NewEvent
from tl_core.modules import ConfidentialSource, ModuleSpec
from tl_core.projection import subject as subject_projection
from tl_core.services import queries
from tl_mod_scaffold._kit import KIT
from tl_mod_scaffold.module import spec
from tl_schema.kit.ir import ColumnIR, Hidden, Value
from tl_testkit.kit.conformance import (
    KitCase,
    _every_record_hides,  # pyright: ignore[reportPrivateUsage]
    _history_silent,  # pyright: ignore[reportPrivateUsage]
    _installed,  # pyright: ignore[reportPrivateUsage]
    check,
)
from tl_testkit.kit.world import OTHER_SCOPE, WORKER, KitWorld

NewDb = Callable[[], DbTarget]
SCAFFOLD = KIT.record("Scaffold")
INSPECTION = KIT.record("ScaffoldInspection")
REQUEST = {
    "kind": "scaffold",
    "subject": "Scaffold at unit 4",
    "purpose": "Access to the valve",
    "elevation": "+12.0",
    "gridline": "C-4",
    "load_class": "Light",
    "duration_days": 14,
}


def approved(world: KitWorld, subject: bool = True) -> str:
    fields: dict[str, Any] = {"for_record_id": world.record("awp.IWP")} if subject else {}
    request = world.call("RaiseRequisition", who=WORKER, requisition=REQUEST, **fields).stream_id
    world.call("ApproveRequisition", requisition=request, expected_version=world.version(request))
    return request


def registered(world: KitWorld, subject: bool = True) -> str:
    request = approved(world, subject)
    return world.call("RegisterScaffold", request_id=request, title="Scaffold A").stream_id


CASE = KitCase(spec=spec, make=registered, answers={}, paths={})


def test_hide_goes_by_the_stored_subject_and_writes_no_module_column(new_db: NewDb) -> None:
    with _installed(CASE, new_db(), ledger=True, partial=False) as s:
        record_id = s.make()
        column = "SELECT for_record_id FROM cur_scaffold_scaffold WHERE id = :i"
        subject = s.world.scalar(column, i=record_id)
        assert s.world.hide(record_id)  # nothing hides an IWP: the suite's own class stands in
        assert s.world.scalar(column, i=record_id) == subject
        assert not s.world.readable(record_id) and not s.world.readable(subject)
        other = s.make()
        assert s.world.readable(other), "the stand-in hides the one record only"


def test_an_empty_hiding_column_fails(new_db: NewDb) -> None:
    with _installed(CASE, new_db(), ledger=True, partial=False) as s:
        record_id = registered(s.world, subject=False)
        says = "nothing fills cur_scaffold_scaffold.for_record_id: the record is open to everyone"
        with pytest.raises(AssertionError, match=says):
            s.world.hide(record_id)


def test_a_chain_longer_than_the_core_follows_fails(
    new_db: NewDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _installed(CASE, new_db(), ledger=True, partial=False) as s:
        record_id = s.make()
        monkeypatch.setattr(cf, "_HOPS", 0)
        with pytest.raises(AssertionError, match="the chain was scaffold.Scaffold .* -> awp.IWP"):
            s.world.hide(record_id)


def test_the_stand_in_is_taken_away_again(new_db: NewDb) -> None:
    before = cf.confidential_sources  # pyright: ignore[reportPrivateImportUsage]
    with _installed(CASE, new_db(), ledger=True, partial=False) as s:
        s.world.hide(s.make())
        assert cf.confidential_sources is not before  # pyright: ignore[reportPrivateImportUsage]
    assert cf.confidential_sources is before  # pyright: ignore[reportPrivateImportUsage]


def test_a_history_that_names_a_hidden_child_fails(new_db: NewDb) -> None:
    with _installed(CASE, new_db(), ledger=True, partial=False) as s:
        parent, other = s.make(), s.make()
        for name in ("DesignScaffold", "ErectScaffold"):
            s.world.call(name, scaffold=parent)
        s.world.call("InspectScaffold", scaffold=parent, result="fail", note="One board short")
        (child,) = s.world.rows("SELECT id FROM cur_scaffold_scaffold_inspection")
        with pytest.raises(AssertionError, match="tells of a hidden inspection") as caught:
            _history_silent(s, parent, str(child["id"]), INSPECTION)
        assert str(child["id"]) in str(caught.value) and "One board short" in str(caught.value)
        _history_silent(s, other, str(child["id"]), INSPECTION)  # another record says nothing


# --- every record that is not open, and a child with a class of its own ------------------------

ERECTED = ("DesignScaffold", "ErectScaffold")
TAGGED = (*ERECTED, "TagScaffoldGreen")
FULL = KitCase(
    spec=spec,
    make=registered,
    answers={
        "RegisterScaffold": {"request_id": lambda w: approved(w), "title": "Scaffold A"},
        "DesignScaffold": {"note": "SD-12"},
        "ErectScaffold": {},
        "InspectScaffold": {"result": "conditional", "note": "internal"},
        "TagScaffoldGreen": {},
        "ReleaseScaffold": {},
        "ModifyScaffold": {"reason": "A higher lift"},
        "DismantleScaffold": {"reason": "Work done"},
        "RemoveScaffold": {"reason": "Not needed"},
    },
    paths={
        "Requested": (),
        "Designed": ("DesignScaffold",),
        "Erecting": ERECTED,
        "Inspected": TAGGED,
        "In Use": (*TAGGED, "ReleaseScaffold"),
        "Modify": (*TAGGED, "ModifyScaffold"),
        "Dismantle": (*TAGGED, "DismantleScaffold"),
        "Removed": ("RemoveScaffold",),
    },
    unreached={"Scaffold.InspectionDue": "the inspections-due job appends it"},
)


def append(uow: Any, record_id: str, version: int, payload: dict[str, Any]) -> None:
    """``Scaffold.Designed`` as it is, past the compiler and the engine."""
    uow.append(
        stream_id=record_id,
        stream_type=SCAFFOLD.record_type,
        scope="project:P123",
        expected_version=version,
        events=[
            NewEvent(event_type="Scaffold.Designed", payload={"feed_policy": "none", **payload})
        ],
        actor="user:lead",
        source="test",
        correlation_id=record_id,
    )


def without_subject_row(
    monkeypatch: pytest.MonkeyPatch, record_type: str = INSPECTION.record_type
) -> None:
    """``record_type`` loses its subject link: the projector stores no subject for it and the
    suite's walk knows none, so its subject no longer hides it."""
    links = tuple(x for x in cf.subject_links() if x.record_type != record_type)
    monkeypatch.setattr(cf, "subject_links", lambda: links)
    real = subject_projection._links  # pyright: ignore[reportPrivateUsage]
    monkeypatch.setattr(
        subject_projection,
        "_links",
        lambda specs: tuple(x for x in real(specs) if x.record_type != record_type),
    )


def test_a_record_that_is_no_register_and_no_child_must_hide(
    new_db: NewDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken() -> ModuleSpec:
        found = spec()
        kit = replace(KIT, records=(replace(SCAFFOLD, children=()), INSPECTION))
        return replace(found, kit=kit)

    without_subject_row(monkeypatch)
    with pytest.raises(AssertionError, match="a inspection could not be hidden"):
        check(replace(FULL, spec=broken), "hidden_left_out", new_db())


def test_a_record_nothing_makes_a_row_of_is_named(new_db: NewDb) -> None:
    with _installed(CASE, new_db(), ledger=True, partial=False) as s:
        s.make()
        with pytest.raises(AssertionError, match="make and paths give no inspection"):
            _every_record_hides(s)


def test_a_classed_child_told_by_its_parents_history_fails(
    new_db: NewDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken() -> ModuleSpec:
        found = spec()
        classed = replace(INSPECTION, hidden=Hidden(kind="own_class", column="note"))
        source = ConfidentialSource(
            frozenset({INSPECTION.record_type}), INSPECTION.table, "id", "note", "internal"
        )
        return replace(
            found,
            kit=replace(KIT, records=(SCAFFOLD, classed)),
            confidential=(*found.confidential, source),
        )

    without_subject_row(monkeypatch)
    with pytest.raises(AssertionError, match="tells of a hidden inspection"):
        check(replace(FULL, spec=broken), "hidden_left_out", new_db())


def test_a_custom_event_that_tells_a_classed_record_to_another_stream_fails(
    new_db: NewDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The scaffold's ``Inspected`` declared ``custom`` over the inspections, which have a class of
    their own and are in no child list: only the read of the other stream's history sees it."""

    def broken() -> ModuleSpec:
        found = spec()
        classed = replace(INSPECTION, hidden=Hidden(kind="own_class", column="note"))
        source = ConfidentialSource(
            frozenset({INSPECTION.record_type}), INSPECTION.table, "id", "note", "internal"
        )
        events = tuple(
            replace(e, ops=(), custom=True, tables=(INSPECTION.table,))
            if e.event_type == "Scaffold.Inspected"
            else e
            for e in KIT.events
        )
        kit = replace(KIT, records=(replace(SCAFFOLD, children=()), classed), events=events)
        return replace(found, kit=kit, confidential=(*found.confidential, source))

    without_subject_row(monkeypatch)
    with pytest.raises(AssertionError, match="tells of a hidden inspection"):
        check(replace(FULL, spec=broken), "hidden_left_out", new_db())


def test_any_made_row_with_an_empty_hiding_column_fails(new_db: NewDb) -> None:
    with _installed(CASE, new_db(), ledger=True, partial=False) as s:
        registered(s.world, subject=False)  # not the newest row
        s.make()
        says = "nothing fills cur_scaffold_scaffold.for_record_id: a made scaffold is open"
        with pytest.raises(AssertionError, match=says):
            _every_record_hides(s)


@pytest.mark.parametrize("kind", ["with_record", "own_class"])
def test_no_declared_update_empties_a_hiding_column(
    kind: str, new_db: NewDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``Scaffold.Designed`` declared to write the hiding column, then null and empty text
    appended as they are: the record stays hidden, live and after a rebuild."""
    column = "for_record_id" if kind == "with_record" else "location_text"
    written = Value(source="payload", name=column)
    events = tuple(
        replace(e, ops=(replace(e.ops[0], set=((column, written),)),))
        if e.event_type == "Scaffold.Designed"
        else e
        for e in KIT.events
    )
    record, sources = SCAFFOLD, spec().confidential
    if kind == "own_class":
        without_subject_row(monkeypatch, SCAFFOLD.record_type)
        record = replace(SCAFFOLD, hidden=Hidden(kind="own_class", column=column))
        own = ConfidentialSource(
            frozenset({record.record_type}), record.table, "id", column, "internal"
        )
        sources = (*sources, own)
    kit = replace(KIT, records=(record, INSPECTION), events=events)

    def broken() -> ModuleSpec:
        return replace(
            spec(), kit=kit, confidential=sources, projectors=lambda: [KitProjector(kit)]
        )

    with _installed(replace(CASE, spec=broken), new_db(), ledger=True, partial=False) as s:
        made = s.make()

        def designed(value: str | None) -> None:
            with open_uow(s.world.db) as uow:
                append(uow, made, s.world.version(made), {"record_id": made, column: value})

        stored = f"SELECT {column} FROM cur_scaffold_scaffold WHERE id = :i"
        if kind == "own_class":
            designed("restricted")
            assert not s.world.readable(made)
        else:
            assert s.world.hide(made)
        before = s.world.scalar(stored, i=made)
        for value in (None, ""):
            designed(value)
            assert s.world.scalar(stored, i=made) == before and not s.world.readable(made)
        rebuild_projections(s.world.db)
        assert s.world.scalar(stored, i=made) == before and not s.world.readable(made)


def test_a_made_row_whose_value_names_no_record_fails(new_db: NewDb) -> None:
    with _installed(CASE, new_db(), ledger=True, partial=False) as s:
        made = s.make()
        with open_uow(s.world.db) as uow:
            uow.conn().execute(
                text("UPDATE cur_scaffold_scaffold SET for_record_id = 'nowhere' WHERE id = :i"),
                {"i": made},
            )
        says = "nothing fills cur_scaffold_scaffold.for_record_id"
        with pytest.raises(AssertionError, match=says):
            _every_record_hides(s)


def test_an_old_event_with_a_control_character_still_loads(new_db: NewDb) -> None:
    """Only commands refuse: a stored event is read and replayed as it is."""
    target = new_db()
    create_schema(target)
    world = KitWorld(target, "scaffold")
    world.people()
    made = registered(world)
    note = "before\x1bafter"
    with open_uow(target) as uow:
        append(uow, made, world.version(made), {"record_id": made, "note": note})
    rebuild_projections(target)
    with open_uow(target, readonly=True) as uow, cf.system_view():
        events = queries.record_history(uow, made)
    assert events[-1].payload["note"] == note


# --- Q2: another project's record -------------------------------------------------------------


def moved(world: KitWorld, record_id: str, scope: str) -> None:
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_core_record SET scope = :s WHERE id = :i"),
            {"s": scope, "i": record_id},
        )


@pytest.mark.parametrize(("scope", "shows"), [(OTHER_SCOPE, False), ("company", True)])
def test_a_reference_shows_only_this_project_or_the_company(
    scope: str, shows: bool, new_db: NewDb
) -> None:
    column = ColumnIR("noted", "Noted", "ref_key", "note")
    child = replace(SCAFFOLD.children[0], columns=(*SCAFFOLD.children[0].columns, column))
    record = replace(SCAFFOLD, children=(child,))
    kit = replace(KIT, records=(record, INSPECTION))
    target = new_db()
    create_schema(target)
    world = KitWorld(target, "scaffold")
    world.people()
    made = registered(world)
    subject = world.scalar("SELECT for_record_id FROM cur_scaffold_scaffold WHERE id = :i", i=made)
    for name in ("DesignScaffold", "ErectScaffold"):
        world.call(name, scaffold=made)
    world.call("InspectScaffold", scaffold=made, result="fail", note=subject)
    moved(world, subject, scope)
    key = world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=made)
    wanted = world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=subject)
    shown = wanted if shows else None
    with open_uow(target, readonly=True) as uow:
        conn = uow.conn()
        viewer = cf.viewer_for_actor(conn, "user:lead")
        page = reads.list_register(
            conn, record, "project:P123", today=date.today().isoformat(), viewer=viewer
        )
        detail = reads.read_register(conn, kit, record, "project:P123", key, viewer=viewer)
    assert detail is not None
    assert page.rows[0]["for_key"] == shown and detail.row["for_key"] == shown
    assert [r["noted"] for r in detail.children["inspections"]] == [shown]
    exported = reads.export_register(record, page, "csv")
    assert (str(wanted) in exported) is shows
