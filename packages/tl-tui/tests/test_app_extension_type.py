"""The app opened on an extension type: its grid columns and its new-record form (P0-I8)."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from textual.pilot import Pilot
from textual.widgets import Input, Select
from tl_adapters.objectstore.fs import FsObjectStore
from tl_adapters.sqlite.factory import SqliteUowFactory
from tl_adapters.sqlite.uow import create_schema
from tl_core.extypes import registry
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_testkit.tui.fakes import SCOPE, FakeClient
from tl_testkit.tui.helpers import run_pilot, screen_text
from tl_tui.app import TlApp
from tl_tui.embedded import EmbeddedClient
from tl_tui.extension_columns import type_warning
from tl_tui.widgets.edit_form import EditForm
from tl_tui.widgets.extension_edit_form import ExtensionEditForm
from tl_tui.widgets.extension_form import ExtensionRecordForm
from tl_tui.widgets.grid import RecordGrid
from tl_tui.widgets.new_record_form import NewRecordForm

LIFT = "co.acme.LiftPlan"
LIFT_PSET = "co_acme_lift_plan"


def _client() -> FakeClient:
    client = FakeClient()
    client.add_example_type(LIFT)
    client.create_instance(
        LIFT,
        scope=SCOPE,
        title="Skid lift",
        key="LP-1",
        body={
            "lift_date": "2026-11-03",
            "crane": "CR-12",
            "load_tonnes": 42.5,
            "risk_class": "medium",
        },
    )
    return client


def test_the_grid_of_an_extension_type_shows_the_columns_of_its_form() -> None:
    app = TlApp(_client(), scope=SCOPE, record_type=LIFT)

    async def scenario(pilot: Pilot[Any]) -> None:
        await pilot.pause()
        grid = app.query_one("#grid", RecordGrid)
        assert [c.key for c in grid.columns] == [
            "key",
            "title",
            f"psets.{LIFT_PSET}.lift_date",
            f"psets.{LIFT_PSET}.crane",
            f"psets.{LIFT_PSET}.load_tonnes",
            f"psets.{LIFT_PSET}.risk_class",
            "status",
        ]
        text = screen_text(app)
        assert "LP-1" in text and "CR-12" in text and "Crane" in text

    run_pilot(app, scenario, size=(160, 40))


def test_core_records_keep_the_default_columns() -> None:
    app = TlApp(FakeClient.with_valve_example(), scope=SCOPE)

    async def scenario(pilot: Pilot[Any]) -> None:
        await pilot.pause()
        keys = [c.key for c in app.query_one("#grid", RecordGrid).columns]
        assert keys == ["key", "title", "status", "conformance"]  # plain: no Ver (D39, Q6)

    run_pilot(app, scenario, size=(120, 40))


def test_technical_mode_puts_ver_back_on_the_core_grid() -> None:
    app = TlApp(FakeClient.with_valve_example(), scope=SCOPE, is_admin=True)

    async def scenario(pilot: Pilot[Any]) -> None:
        await pilot.pause()
        await pilot.press("ctrl+d")  # an admin turns technical details on (D39, Q6)
        await pilot.pause()
        keys = [c.key for c in app.query_one("#grid", RecordGrid).columns]
        assert keys == ["key", "title", "status", "version", "conformance"]

    run_pilot(app, scenario, size=(120, 40))


def test_n_opens_the_generated_form_and_shows_the_new_record() -> None:
    client = _client()
    app = TlApp(client, scope=SCOPE, record_type=LIFT)

    async def scenario(pilot: Pilot[Any]) -> None:
        await pilot.pause()
        await pilot.press("n")
        await pilot.pause()
        form = app.screen
        assert isinstance(form, ExtensionRecordForm)
        for name, text in {
            "new_key": "LP-2",
            "new_title": "Second lift",
            "ext_lift_date": "2026-12-01",
            "ext_crane": "CR-14",
            "ext_load_tonnes": "7",
        }.items():
            form.query_one(f"#{name} Input", Input).value = text
        form.query_one("#ext_risk_class Select", Select).value = "high"
        await pilot.pause()
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert not isinstance(app.screen, ExtensionRecordForm)
        created = client.get_record(SCOPE, "LP-2")
        assert created is not None and created["type"] == LIFT
        assert client.get_record_body(created["id"]).body["crane"] == "CR-14"

    run_pilot(app, scenario, size=(160, 110))


def test_n_opens_the_plain_form_for_core_records() -> None:
    app = TlApp(FakeClient(), scope=SCOPE)

    async def scenario(pilot: Pilot[Any]) -> None:
        await pilot.pause()
        await pilot.press("n")
        await pilot.pause()
        assert isinstance(app.screen, NewRecordForm)

    run_pilot(app, scenario, size=(120, 40))


def test_the_app_on_a_real_ledger_lists_opens_and_creates_records_of_a_type(
    tmp_path: Path,
) -> None:
    db = tmp_path / "tl.db"
    create_schema(db)
    root = tmp_path / "types"
    shutil.copytree(Path(__file__).resolve().parents[3] / "schema" / "fixtures" / "types", root)
    with use_provider(DirectorySchemaProvider()):
        client = EmbeddedClient.for_sqlite(
            db, object_store=FsObjectStore(tmp_path / "objects", secret=b"s")
        )
        registry.sync(SqliteUowFactory(db), root, actor="user:ops", source="test")
        client.create_instance(
            LIFT,
            scope=SCOPE,
            title="Skid lift",
            key="LP-1",
            body={
                "lift_date": "2026-11-03",
                "crane": "CR-12",
                "load_tonnes": 42.5,
                "risk_class": "medium",
            },
        )
        app = TlApp(client, scope=SCOPE, record_type=LIFT)

        async def scenario(pilot: Pilot[Any]) -> None:
            await pilot.pause()
            await pilot.pause()
            text = screen_text(app)
            assert "LP-1" in text and "CR-12" in text and "medium" in text
            await pilot.press("enter")
            await pilot.pause()
            await pilot.pause()
            assert "Skid lift" in screen_text(app)

        run_pilot(app, scenario, size=(160, 40))


def test_a_type_with_no_active_registration_warns_in_the_status_line() -> None:
    client = FakeClient()
    client.add_example_type(LIFT, status="deprecated")
    app = TlApp(client, scope=SCOPE, record_type=LIFT)

    async def scenario(pilot: Pilot[Any]) -> None:
        await pilot.pause()
        assert "no active version (deprecated)" in screen_text(app)

    run_pilot(app, scenario, size=(160, 40))


def test_an_unknown_type_warns_and_a_known_one_does_not() -> None:
    unknown = TlApp(_client(), scope=SCOPE, record_type="co.acme.Nope")
    known = TlApp(_client(), scope=SCOPE, record_type=LIFT)
    core = TlApp(FakeClient(), scope=SCOPE)

    async def unknown_scenario(pilot: Pilot[Any]) -> None:
        await pilot.pause()
        assert "co.acme.Nope is not a registered record type" in screen_text(unknown)

    async def quiet(pilot: Pilot[Any]) -> None:
        await pilot.pause()

    run_pilot(unknown, unknown_scenario, size=(160, 40))
    run_pilot(known, quiet, size=(160, 40))
    run_pilot(core, quiet, size=(160, 40))
    assert type_warning(_client(), LIFT) is None
    assert type_warning(FakeClient(), None) is None
    assert type_warning(FakeClient(), "core.Record") is None


def _edit_crane(app: TlApp, value: str) -> None:
    form = app.screen
    assert isinstance(form, ExtensionEditForm)
    assert form.query_one("#ext_crane Input", Input).value == "CR-12"  # filled from the body
    form.query_one("#ext_crane Input", Input).value = value


def test_e_on_an_object_backed_record_edits_its_body() -> None:
    client = _client()
    app = TlApp(client, scope=SCOPE, record_type=LIFT)

    async def scenario(pilot: Pilot[Any]) -> None:
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause()
        await pilot.press("e")
        await pilot.pause()
        _edit_crane(app, "CR-14")
        await pilot.pause()
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert not isinstance(app.screen, ExtensionEditForm)
        record = client.get_record(SCOPE, "LP-1")
        assert record is not None
        assert client.get_record_body(record["id"]).body["crane"] == "CR-14"

    run_pilot(app, scenario, size=(160, 110))


def test_e_still_edits_a_record_of_a_retired_object_backed_type() -> None:
    client = _client()
    detail = client.get_type("co.acme.LiftPlan@1.0.0")
    client.types[detail.registration.type_ref] = detail.model_copy(
        update={"registration": detail.registration.model_copy(update={"status": "deprecated"})}
    )
    app = TlApp(client, scope=SCOPE, record_type=LIFT)

    async def scenario(pilot: Pilot[Any]) -> None:
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause()
        await pilot.press("e")
        await pilot.pause()
        assert isinstance(app.screen, ExtensionEditForm)

    run_pilot(app, scenario, size=(160, 110))


def test_e_on_a_core_record_opens_the_plain_edit_form() -> None:
    app = TlApp(FakeClient.with_valve_example(), scope=SCOPE)

    async def scenario(pilot: Pilot[Any]) -> None:
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause()
        await pilot.press("e")
        await pilot.pause()
        assert isinstance(app.screen, EditForm)

    run_pilot(app, scenario, size=(120, 40))


def test_e_on_a_real_ledger_edits_the_body_and_the_index_field_follows(tmp_path: Path) -> None:
    db = tmp_path / "tl.db"
    create_schema(db)
    root = tmp_path / "types"
    shutil.copytree(Path(__file__).resolve().parents[3] / "schema" / "fixtures" / "types", root)
    with use_provider(DirectorySchemaProvider()):
        client = EmbeddedClient.for_sqlite(
            db, object_store=FsObjectStore(tmp_path / "objects", secret=b"s")
        )
        registry.sync(SqliteUowFactory(db), root, actor="user:ops", source="test")
        client.create_instance(
            LIFT,
            scope=SCOPE,
            title="Skid lift",
            key="LP-1",
            body={
                "lift_date": "2026-11-03",
                "crane": "CR-12",
                "load_tonnes": 42.5,
                "risk_class": "medium",
            },
        )
        app = TlApp(client, scope=SCOPE, record_type=LIFT)

        async def scenario(pilot: Pilot[Any]) -> None:
            await pilot.pause()
            await pilot.pause()
            await pilot.press("enter")
            await pilot.pause()
            await pilot.pause()
            await pilot.press("e")
            await pilot.pause()
            await pilot.pause()
            _edit_crane(app, "CR-14")
            await pilot.pause()
            await pilot.press("ctrl+s")
            await pilot.pause()
            await pilot.pause()
            assert not isinstance(app.screen, ExtensionEditForm)
            record = client.get_record(SCOPE, "LP-1")
            assert record is not None
            assert client.get_record_body(record["id"]).body["crane"] == "CR-14"
            assert record["psets"]["co_acme_lift_plan"]["crane"] == "CR-14"

        run_pilot(app, scenario, size=(160, 110))
