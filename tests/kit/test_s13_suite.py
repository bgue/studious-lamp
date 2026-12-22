"""P2-KIT-S13: the suite holds what the compiler cannot read, and a register shows no key or title
of another project's record."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import date
from typing import Any

import pytest
from sqlalchemy import text
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core import confidentiality as cf
from tl_core.kit import reads
from tl_mod_scaffold._kit import KIT
from tl_mod_scaffold.module import spec
from tl_schema.kit.ir import ColumnIR
from tl_testkit.kit.conformance import (
    KitCase,
    _history_silent,  # pyright: ignore[reportPrivateUsage]
    _installed,  # pyright: ignore[reportPrivateUsage]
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


def registered(world: KitWorld, subject: bool = True) -> str:
    fields: dict[str, Any] = {"for_record_id": world.record("awp.IWP")} if subject else {}
    request = world.call("RaiseRequisition", who=WORKER, requisition=REQUEST, **fields).stream_id
    world.call("ApproveRequisition", requisition=request, expected_version=world.version(request))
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
        with pytest.raises(AssertionError, match="tells of its hidden inspection") as caught:
            _history_silent(s, parent, str(child["id"]), INSPECTION)
        assert str(child["id"]) in str(caught.value) and "One board short" in str(caught.value)
        _history_silent(s, other, str(child["id"]), INSPECTION)  # another record says nothing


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
