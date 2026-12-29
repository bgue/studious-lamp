"""The instrument register and its calibration history (P2-QUAL U4a; ADR-0050 d6 to d8).

``lead`` is the controller, ``worker`` a plain user and ``reader`` a viewer (``KitWorld``).
"""

from __future__ import annotations

import asyncio
import hashlib
import io
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
import typer
from fastapi.testclient import TestClient
from mcp.server.mcpserver.exceptions import ToolError
from textual.pilot import Pilot
from textual.widgets import Input, Static
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_adapters.objectstore import FsObjectStore
from tl_api.backend import open_backend
from tl_api.tokens import add_token
from tl_cli import kit_group
from tl_cli.main import app as cli_app
from tl_core import confidentiality as cf
from tl_core import sitetime
from tl_core.actions import ActionOffer, allowed_actions
from tl_core.auth import sessions
from tl_core.auth.errors import ForbiddenError
from tl_core.files.service import CompleteUpload, FileService, RegisterUpload
from tl_core.kit import reads, registry
from tl_core.kit.common import due_day
from tl_core.kit.errors import KitStateError
from tl_core.services.errors import RecordNotFoundError, ServiceError
from tl_core.util import new_ulid
from tl_mod_quality.handlers import instrument as rules
from tl_mod_quality.module import spec
from tl_mod_quality.testing import attach_certificate, provider, site_today
from tl_testkit.api.harness import Harness, ensure_agent
from tl_testkit.kit.world import LEAD, OTHER_SCOPE, READER, SCOPE, WORKER, KitWorld
from tl_testkit.mcp.mcp_harness import McpHarness
from tl_testkit.tui.helpers import run_pilot, screen_text, settle
from tl_tui import kit_ui
from tl_tui.app import TlApp
from tl_tui.embedded import EmbeddedClient
from tl_tui.widgets.register_form import RegisterFormScreen
from tl_tui.widgets.register_log import RegisterLogScreen
from typer.testing import CliRunner

PASSWORD = "correct horse battery"
ORIGIN = "http://127.0.0.1"


@pytest.fixture(autouse=True)
def test_routes(tmp_path: Path) -> Iterator[None]:
    with provider(tmp_path):
        yield


@pytest.fixture
def world(new_db: Callable[[], DbTarget]) -> Iterator[KitWorld]:
    target = new_db()
    create_schema(target)
    made = KitWorld(target, "quality")
    made.people()
    yield made
    made.close()


def register(world: KitWorld, serial: str = "TW-1", interval: int = 365, **more: Any) -> str:
    fields = {"title": "Torque wrench", "instrument_kind": "Torque wrench", **more}
    made = world.call("RegisterInstrument", serial=serial, interval_days=interval, **fields)
    return str(made.stream_id)


def day(world: KitWorld, offset: int = 0) -> str:
    return (date.fromisoformat(site_today(world)) + timedelta(days=offset)).isoformat()


def calibrate(world: KitWorld, instrument: str, on: str | None = None, **more: Any) -> Any:
    """Attach a certificate and record a calibration with it."""
    more.setdefault("certificate", attach_certificate(world, instrument))
    fields = {"calibrated_on": on or day(world), "lab": "Metrology Ltd", **more}
    return world.call("RecordCalibration", instrument=instrument, **fields)


def record(world: KitWorld, instrument: str, **fields: Any) -> Any:
    fields = {"calibrated_on": day(world), "lab": "Lab", **fields}
    return world.call("RecordCalibration", instrument=instrument, **fields)


def fail(world: KitWorld, instrument: str, **fields: Any) -> Any:
    fields = {"failed_on": day(world), "reason": "Out of tolerance", **fields}
    return world.call("FailCalibration", instrument=instrument, **fields)


def refused(message: str, run: Callable[[], Any]) -> None:
    with pytest.raises(ServiceError) as found:
        run()
    assert str(found.value) == message


def the_row(world: KitWorld, instrument: str) -> dict[str, Any]:
    return world.rows("SELECT * FROM cur_quality_instrument WHERE id = :i", i=instrument)[0]


def entries(world: KitWorld, instrument: str) -> list[dict[str, Any]]:
    sql = "SELECT * FROM cur_quality_calibration WHERE instrument_id = :i ORDER BY seq"
    return world.rows(sql, i=instrument)


def state(world: KitWorld, instrument: str) -> str:
    found = world.scalar("SELECT status FROM cur_core_record WHERE id = :i", i=instrument)
    return "Active" if found is None else str(found)


def offers(world: KitWorld, instrument: str, who: str = LEAD) -> dict[str, ActionOffer]:
    with open_uow(world.db) as uow:
        conn = uow.conn()
        with cf.use_viewer(cf.viewer_for_actor(conn, f"user:{who}")):
            found = allowed_actions(
                uow,
                instrument,
                actor=f"user:{who}",
                holds=lambda level: who == LEAD or level == "user",
            )
    return {offer.command: offer for offer in found.actions}


def listed(world: KitWorld, name: str, filters: dict[str, str] | None = None) -> set[str]:
    """The serial numbers a list of the register shows ``lead``, with its flag filters."""
    found = registry.find_register("instruments")
    assert found is not None
    with open_uow(world.db, readonly=True) as uow:
        viewer = cf.viewer_for_actor(uow.conn(), "user:lead")
        with cf.use_viewer(viewer):
            page = reads.list_register(
                uow.conn(),
                found.record,
                SCOPE,
                today=due_day(uow.conn(), SCOPE),
                list_name=name,
                filters=filters,
                viewer=viewer,
            )
    return {str(r["serial"]) for r in page.rows}


# --- register and edit ----------------------------------------------------------------------------


def test_a_serial_is_one_instrument_of_a_project_until_it_is_retired(world: KitWorld) -> None:
    first = register(world, "TW-9")
    assert str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=first)) == (
        "P123-INST-0001"
    )
    for again in ("TW-9", "tw-9"):
        refused(rules.MSG_SERIAL, lambda s=again: register(world, s))
    second = register(world, "TW-10")
    refused(
        rules.MSG_SERIAL,
        lambda: world.call("EditInstrument", instrument=second, serial="Tw-9"),
    )
    world.call("EditInstrument", instrument=first, serial="tw-9")  # its own
    with world.in_scope(OTHER_SCOPE):
        register(world, "TW-9")
    world.call("RetireInstrument", instrument=first, reason="Broken")
    register(world, "TW-9")


@pytest.mark.parametrize("interval", [0, 3661])
def test_the_interval_is_1_to_3660_days(world: KitWorld, interval: int) -> None:
    refused(rules.MSG_INTERVAL, lambda: register(world, "A", interval))
    good = register(world, "B", 1)
    refused(
        rules.MSG_INTERVAL,
        lambda: world.call("EditInstrument", instrument=good, interval_days=interval),
    )
    world.call("EditInstrument", instrument=good, interval_days=3660)


def test_an_edit_keeps_what_it_does_not_send_and_the_interval_waits(world: KitWorld) -> None:
    instrument = register(world, owner="Acme", range_text="20 to 100 Nm")
    calibrate(world, instrument)
    before = the_row(world, instrument)
    world.call("EditInstrument", instrument=instrument, interval_days=30)
    after = the_row(world, instrument)
    assert (after["owner"], after["range_text"], after["serial"]) == (
        "Acme",
        "20 to 100 Nm",
        "TW-1",
    )
    assert (after["interval_days"], after["due_on"]) == (30, before["due_on"])
    calibrate(world, instrument)
    assert the_row(world, instrument)["due_on"] == day(world, 30)


# --- dates ----------------------------------------------------------------------------------------


def test_the_due_date_is_computed_or_sooner(world: KitWorld) -> None:
    instrument = register(world, interval=10)
    on = day(world, -3)
    calibrate(world, instrument, on)
    assert the_row(world, instrument)["due_on"] == day(world, 7)
    for bad in (on, day(world, 8)):
        refused(rules.MSG_DUE, lambda b=bad: calibrate(world, instrument, on, due_on=b))
    calibrate(world, instrument, on, due_on=day(world, -2))
    assert the_row(world, instrument)["due_on"] == day(world, -2)


def test_a_date_is_of_the_calendar_not_ahead_and_not_before_the_last(world: KitWorld) -> None:
    instrument = register(world)
    refused(rules.MSG_DATE, lambda: calibrate(world, instrument, "2026-02-30"))
    refused(rules.MSG_DATE, lambda: calibrate(world, instrument, due_on="2026-02-30"))
    refused(rules.MSG_DATE, lambda: fail(world, instrument, failed_on="2026-02-30"))
    refused(rules.MSG_FUTURE_DATE, lambda: calibrate(world, instrument, day(world, 1)))
    refused(rules.MSG_FUTURE_DATE, lambda: fail(world, instrument, failed_on=day(world, 1)))
    calibrate(world, instrument, day(world, -5))
    refused(rules.MSG_OLDER, lambda: calibrate(world, instrument, day(world, -6)))
    calibrate(world, instrument, day(world, -5))


def test_a_correction_replaces_the_last_calibration_and_keeps_its_file(world: KitWorld) -> None:
    instrument = register(world)
    refused(
        rules.MSG_NO_CORRECTION,
        lambda: record(world, instrument, corrects_last=True, note="x"),
    )
    calibrate(world, instrument, day(world, -20))
    calibrate(world, instrument, day(world, -5))
    kept = entries(world, instrument)[-1]
    refused(rules.MSG_NOTE, lambda: record(world, instrument, corrects_last=True))
    refused(
        rules.MSG_OLDER,
        lambda: record(
            world, instrument, corrects_last=True, note="x", calibrated_on=day(world, -21)
        ),
    )
    offered = offers(world, instrument)["RecordCalibration"]
    assert offered.carries == {}
    assert offered.shows == [
        "No certificate attached since the last entry",
        'A correction of the last calibration keeps "cert.pdf"',
    ]
    # older than the entry it replaces, not than the one before it
    record(world, instrument, corrects_last=True, note="wrong day", calibrated_on=day(world, -10))
    old, replaced, new = entries(world, instrument)
    assert [bool(e["replaced"]) for e in (old, replaced, new)] == [False, True, False]
    assert replaced["id"] == kept["id"]
    assert (new["certificate_file_id"], new["certificate_name"], new["note"]) == (
        kept["certificate_file_id"],
        "cert.pdf",
        "wrong day",
    )
    assert the_row(world, instrument)["calibrated_on"] == day(world, -10)
    fresh = attach_certificate(world, instrument, name="right.pdf")
    refused(
        rules.MSG_PASS.format(name='"right.pdf"', file_id=fresh),
        lambda: record(world, instrument, corrects_last=True, note="x"),
    )
    record(world, instrument, corrects_last=True, note="x", certificate=fresh)
    assert entries(world, instrument)[-1]["certificate_name"] == "right.pdf"
    fail(world, instrument)
    refused(
        rules.MSG_NO_CORRECTION,
        lambda: record(world, instrument, corrects_last=True, note="x"),
    )


# --- the certificate ------------------------------------------------------------------------------


def quarantined(world: KitWorld, instrument: str, tmp: Path) -> str:
    """A PDF that no scanner has passed."""
    body = b"%PDF-1.4 not scanned"
    common: dict[str, Any] = {"actor": "user:lead", "source": "test", "scope": SCOPE}
    files = FileService(FsObjectStore(tmp / "objects", secret=b"s"), secret=b"s", scan_inline=False)
    declared = RegisterUpload(
        **common,
        record_id=instrument,
        filename="late.pdf",
        content_type="application/pdf",
        size=len(body),
        sha256=hashlib.sha256(body).hexdigest(),
    )
    with open_uow(world.db) as uow:
        ticket = files.register_upload(uow, declared)
    with open_uow(world.db) as uow:
        done = files.complete_upload(
            uow,
            CompleteUpload(**common, upload_id=ticket.upload_id),
            io.BytesIO(body),
        )
    assert done.status == "quarantined"
    return str(done.file_id)


def test_a_calibration_needs_a_certificate_attached_since_the_last_entry(
    world: KitWorld, tmp_path: Path
) -> None:
    instrument = register(world)
    other = register(world, "TW-2")
    attach_certificate(world, other)  # another instrument's
    refused(rules.MSG_ATTACH, lambda: record(world, instrument))
    attach_certificate(world, instrument, "text/plain", "notes.txt")
    refused(rules.MSG_ATTACH, lambda: record(world, instrument))
    unscanned = quarantined(world, instrument, tmp_path)
    refused(rules.MSG_ATTACH, lambda: record(world, instrument))
    refused(rules.MSG_OTHER_FILE, lambda: record(world, instrument, certificate=unscanned))
    calibrate(world, instrument)
    used = entries(world, instrument)[0]["certificate_file_id"]
    refused(rules.MSG_ATTACH, lambda: record(world, instrument))  # before the last entry
    refused(rules.MSG_OTHER_FILE, lambda: record(world, instrument, certificate=used))


def test_the_newest_file_is_taken_and_only_when_it_is_named(world: KitWorld) -> None:
    instrument = register(world)
    first = attach_certificate(world, instrument, name="one.pdf")
    second = attach_certificate(world, instrument, "image/png", "two.png")
    refused(
        rules.MSG_PASS.format(name='"two.png"', file_id=second),
        lambda: record(world, instrument),
    )
    for wrong in (first, new_ulid()):
        refused(rules.MSG_OTHER_FILE, lambda w=wrong: record(world, instrument, certificate=w))
        refused(rules.MSG_OTHER_FILE, lambda w=wrong: fail(world, instrument, certificate=w))
    assert entries(world, instrument) == []
    record(world, instrument, certificate=second)
    assert entries(world, instrument)[0]["certificate_name"] == "two.png"


def test_the_offers_show_the_certificate_and_carry_it(world: KitWorld) -> None:
    instrument = register(world)
    for command in ("RecordCalibration", "FailCalibration"):
        offered = offers(world, instrument)[command]
        assert offered.carries == {}
        assert offered.shows == ["No certificate attached since the last entry"]
    file_id = attach_certificate(world, instrument, name='cert "A".pdf')
    with open_uow(world.db, readonly=True) as uow:
        today = sitetime.site_day(uow.conn(), SCOPE, datetime.now(UTC)).isoformat()
    for command in ("RecordCalibration", "FailCalibration"):
        offered = offers(world, instrument)[command]
        assert offered.carries == {"certificate": file_id}
        assert offered.shows == [f"Certificate: \"cert 'A'.pdf\", attached by Lead on {today}"]
    assert offers(world, instrument)["EditInstrument"].shows == []
    assert set(offers(world, instrument, WORKER)) == {"EditInstrument"}


# --- failure, retirement --------------------------------------------------------------------------


def test_a_failed_instrument_is_calibrated_again_and_a_retired_one_is_closed(
    world: KitWorld,
) -> None:
    instrument = register(world)
    fail(world, instrument, failed_on=day(world, -4))
    assert state(world, instrument) == "Failed"
    assert the_row(world, instrument)["failed_on"] == day(world, -4)
    refused(rules.MSG_OLDER, lambda: calibrate(world, instrument, day(world, -5)))
    calibrate(world, instrument, day(world, -4))
    assert state(world, instrument) == "Active"
    assert the_row(world, instrument)["failed_on"] is None
    with_file = attach_certificate(world, instrument, name="report.pdf")
    fail(world, instrument, certificate=with_file)
    history = entries(world, instrument)
    assert [(e["entry"], e["certificate_name"], e["note"]) for e in history] == [
        ("failure", None, "Out of tolerance"),
        ("calibration", "cert.pdf", None),
        ("failure", "report.pdf", "Out of tolerance"),
    ]
    at = world.rows(
        "SELECT payload, effective_at FROM events WHERE stream_id = :i AND "
        "event_type = 'Instrument.CalibrationFailed' ORDER BY seq DESC LIMIT 1",
        i=instrument,
    )[0]
    assert f"{day(world)}T0" in str(at["payload"])  # site midnight, in UTC
    world.call("RetireInstrument", instrument=instrument, reason="Broken")
    assert the_row(world, instrument)["retired_on"] == day(world)
    for run in (
        lambda: record(world, instrument),
        lambda: fail(world, instrument),
        lambda: world.call("EditInstrument", instrument=instrument, owner="x"),
        lambda: world.call("RetireInstrument", instrument=instrument, reason="again"),
    ):
        with pytest.raises(KitStateError):
            run()
    with pytest.raises(ServiceError, match="a retired instrument accepts no further change"):
        attach_certificate(world, instrument)


def test_a_rebuild_gives_the_same_rows(world: KitWorld, tmp_path: Path) -> None:
    instrument = register(world)
    calibrate(world, instrument)
    fail(world, instrument)
    calibrate(world, instrument)
    record(world, instrument, corrects_last=True, note="again")
    before = (the_row(world, instrument), entries(world, instrument))
    env = {"TL_ENV": "dev", "TL_DB": str(world.db), "TL_SESSION_FILE": str(tmp_path / "s.json")}
    argv = ["projections", "rebuild", "--only", "quality_issue"]
    done = CliRunner().invoke(cli_app, argv, env=env)
    assert done.exit_code == 0, done.output
    assert (the_row(world, instrument), entries(world, instrument)) == before


# --- the lists ------------------------------------------------------------------------------------


def test_overdue_and_due_read_the_due_date_of_an_active_instrument(world: KitWorld) -> None:
    for serial, due in (("yesterday", -1), ("today", 0), ("tomorrow", 1), ("failed", -1)):
        instrument = register(world, serial)
        calibrate(world, instrument, day(world, -10), due_on=day(world, due))
        if serial == "failed":
            fail(world, instrument)
    register(world, "never")
    assert listed(world, "all", {"overdue": "true"}) == {"yesterday"}
    assert listed(world, "due") == {"yesterday", "today"}
    assert listed(world, "all", {"never": "true"}) == {"never"}


def test_today_is_the_day_on_the_site(world: KitWorld, monkeypatch: pytest.MonkeyPatch) -> None:
    """02:00 UTC on the 23rd is the evening of the 22nd in Toronto."""
    now = datetime(2090, 1, 23, 2, tzinfo=UTC)
    monkeypatch.setattr("tl_core.kit.common.utcnow", lambda: now)
    monkeypatch.setattr("tl_core.kit.engine.utcnow", lambda: now)
    instrument = register(world, "site")
    refused(rules.MSG_FUTURE_DATE, lambda: calibrate(world, instrument, "2090-01-23"))
    calibrate(world, instrument, "2090-01-20", due_on="2090-01-22")
    assert listed(world, "all", {"overdue": "true"}) == set()
    assert listed(world, "due") == {"site"}
    sql = "SELECT payload FROM events WHERE stream_id = :i AND event_type = 'Instrument.Calibrated'"
    assert "2090-01-20T05:00:00" in str(world.scalar(sql, i=instrument))
    world.call("RetireInstrument", instrument=instrument, reason="x")
    assert the_row(world, instrument)["retired_on"] == "2090-01-22"


# --- who ------------------------------------------------------------------------------------------


def test_a_reader_runs_nothing_and_a_user_neither_calibrates_nor_fails(world: KitWorld) -> None:
    instrument = register(world)
    calls: dict[str, dict[str, Any]] = {
        "RecordCalibration": {"calibrated_on": day(world), "lab": "L"},
        "FailCalibration": {"failed_on": day(world), "reason": "r"},
        "RetireInstrument": {"reason": "r"},
        "EditInstrument": {"owner": "x"},
    }
    for name, fields in calls.items():
        for who in (READER,) if name == "EditInstrument" else (READER, WORKER):
            with pytest.raises(ForbiddenError):
                world.call(name, who=who, instrument=instrument, **fields)
    with pytest.raises(ForbiddenError):
        register(world, "R", who=READER)
    register(world, "W", who=WORKER)
    world.call("EditInstrument", who=WORKER, instrument=instrument, owner="x")


def test_a_hidden_or_foreign_id_answers_as_a_missing_one(world: KitWorld) -> None:
    with world.in_scope(OTHER_SCOPE):
        foreign = register(world, "F")
    for target in (new_ulid(), foreign, world.hidden_record()):
        with pytest.raises(RecordNotFoundError, match="^no record with that id$"):
            world.call("EditInstrument", instrument=target, owner="x")


def test_an_issue_about_an_instrument_is_read_by_every_reader(world: KitWorld) -> None:
    instrument = register(world)
    made = world.call(
        "RaiseIssue",
        issue_type="calibration",
        title="Reads high",
        severity="minor",
        about_id=instrument,
    )
    for who in (LEAD, WORKER, READER, "ada", "dora"):
        assert world.readable(str(made.stream_id), who), who


# --- the surfaces ---------------------------------------------------------------------------------


@dataclass
class Http:
    harness: Harness
    client: TestClient

    def person(self, name: str) -> dict[str, str]:
        token = sessions.sign_in(self.harness.backend, username=name, password=PASSWORD)[1]
        return {"Cookie": f"tl_session={token}"}

    def bearer(self, actor: str) -> TestClient:
        token = add_token(self.harness.settings.tokens_path, actor)
        client = TestClient(self.harness.app, raise_server_exceptions=False)
        client.headers.update({"Authorization": f"Bearer {token}"})
        return client


def hidden_fields(page: str) -> dict[str, str]:
    """The hidden inputs of a form."""
    found = re.findall(r'<input type="hidden" name="([^"]+)" value="([^"]*)"', page)
    return dict(found)


@pytest.fixture
def http(world: KitWorld, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Http]:
    monkeypatch.delenv("TL_SCHEMA_DIR", raising=False)
    root = tmp_path / "http"
    root.mkdir()
    harness = Harness.build(root, target=world.db)
    try:
        yield Http(harness, TestClient(harness.app, base_url=ORIGIN, follow_redirects=False))
    finally:
        harness.close()


def test_the_web_form_sends_the_file_it_showed(world: KitWorld, http: Http) -> None:
    instrument = register(world)
    attach_certificate(world, instrument, name="shown.pdf")
    cookie = http.person("lead")
    url = f"/web/p/P123/records/{instrument}/do/RecordCalibration"
    drawn = http.client.get(f"{url}/form", headers=cookie)
    assert drawn.status_code == 200 and "shown.pdf" in drawn.text
    hidden = hidden_fields(drawn.text)
    csrf = hidden.pop("csrf")
    assert set(hidden) == {"certificate"}
    values = {**hidden, "calibrated_on": day(world), "lab": "L"}
    headers = {**cookie, "Origin": ORIGIN, "X-CSRF-Token": csrf}
    attach_certificate(world, instrument, name="later.pdf")  # after the page was drawn
    events = world.event_count()
    stale = http.client.post(url, data=values, headers=headers)
    assert stale.status_code >= 400 and rules.MSG_OTHER_FILE in stale.text, stale.text
    assert world.event_count() == events
    again = hidden_fields(http.client.get(f"{url}/form", headers=cookie).text)
    values["certificate"] = again["certificate"]
    assert http.client.post(url, data=values, headers=headers).status_code == 200
    assert entries(world, instrument)[0]["certificate_name"] == "later.pdf"


def test_the_api_takes_only_the_file_named(world: KitWorld, http: Http) -> None:
    instrument = register(world)
    first = attach_certificate(world, instrument, name="shown.pdf")
    attach_certificate(world, instrument, name="later.pdf")
    body = {"scope": SCOPE, "instrument": instrument, "calibrated_on": day(world), "lab": "L"}
    client = TestClient(http.harness.app, raise_server_exceptions=False)
    token = sessions.sign_in(http.harness.backend, username="lead", password=PASSWORD)[1]
    client.headers.update({"Authorization": f"Bearer {token}"})
    events = world.event_count()
    stale = client.post("/commands/RecordCalibration", json={**body, "certificate": first})
    assert stale.status_code >= 400 and rules.MSG_OTHER_FILE in stale.text, stale.text
    unnamed = client.post("/commands/RecordCalibration", json=body)
    assert unnamed.status_code >= 400 and "later.pdf" in unnamed.text, unnamed.text
    assert world.event_count() == events


def test_an_agent_runs_no_command_and_has_no_register(
    world: KitWorld, http: Http, tmp_path: Path
) -> None:
    instrument = register(world)
    ensure_agent(http.harness)
    agent = http.bearer("agent:triage")
    events = world.event_count()
    body = {"scope": SCOPE, "instrument": instrument, "reason": "r"}
    assert agent.post("/commands/RetireInstrument", json=body).status_code == 403
    assert agent.get("/projects/P123/registers/instruments").status_code == 403
    assert world.event_count() == events
    env = McpHarness.build(tmp_path / "mcp", target=world.db)

    def reply(slug: str) -> str:
        try:
            asked = env.server.call_tool("list_register", {"project": "P123", "register": slug})
            return str(asyncio.run(asked).structured_content)  # type: ignore[union-attr]
        except ToolError as exc:
            return f"ERROR {exc}"

    try:
        assert "unknown register" in reply("instruments")
        assert reply("instruments") == reply("nothing")
    finally:
        env.close()


def test_the_command_line_takes_only_the_file_named(
    world: KitWorld, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("TL_SCHEMA_DIR", raising=False)
    # who is signed in is not under test, and a Postgres ledger takes no bare --actor
    monkeypatch.setattr(kit_group, "acting", lambda db, actor: actor)
    instrument = register(world)
    first = attach_certificate(world, instrument, name="shown.pdf")
    env = {
        "TL_ENV": "dev",
        "TL_DB": str(world.db),
        "TL_SESSION_FILE": str(tmp_path / "session.json"),
        "COLUMNS": "400",
    }

    root = typer.Typer()

    @root.callback()
    def main_(ctx: typer.Context) -> None:
        ctx.obj = world.db

    kit_group.add_kit_groups(root, [spec()])

    def run(*more: str) -> Any:
        argv = ["quality", "record-calibration", "P123-INST-0001", "--project", "P123"]
        argv += ["--actor", "user:lead", "--calibrated-on", day(world), "--lab", "L"]
        return CliRunner().invoke(root, [*argv, *more], env=env)

    asked = run()
    assert asked.exit_code != 0 and first in asked.output and "shown.pdf" in asked.output
    attach_certificate(world, instrument, name="later.pdf")
    stale = run("--certificate", first)
    assert stale.exit_code != 0 and rules.MSG_OTHER_FILE in stale.output, stale.output
    assert entries(world, instrument) == []


def test_the_terminal_form_sends_the_file_it_showed(
    world: KitWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("TL_SCHEMA_DIR", raising=False)
    instrument = register(world)
    attach_certificate(world, instrument, name="shown.pdf")
    factory = open_backend(world.db)
    client = EmbeddedClient(factory, actor="user:lead")
    seen: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any]) -> None:
        app = pilot.app
        await settle(pilot)
        app.push_screen(RegisterLogScreen(client, "P123", "instruments"))
        await settle(pilot)
        found = registry.find_register("instruments")
        assert found is not None
        await pilot.press(kit_ui.action_rows(found)["RecordCalibration"].key)
        await settle(pilot)
        await settle(pilot)
        assert isinstance(app.screen, RegisterFormScreen)
        seen["shown"] = str(app.screen.query_one("#form-shows Static", Static).render())
        assert not app.screen.query("#field-certificate")
        app.screen.query_one("#field-calibrated_on", Input).value = day(world)
        app.screen.query_one("#field-lab", Input).value = "L"
        attach_certificate(world, instrument, name="later.pdf")
        seen["events"] = world.event_count()
        for _ in range(8):
            if not isinstance(app.screen, RegisterFormScreen):
                break
            await pilot.press("enter")
            await settle(pilot)
        await settle(pilot)
        seen["after"] = screen_text(app)

    try:
        run_pilot(TlApp(client, scope=SCOPE, actor="user:lead"), steps, size=(160, 44))
    finally:
        factory.close()
    assert "shown.pdf" in seen["shown"] and "later.pdf" not in seen["shown"]
    assert rules.MSG_OTHER_FILE in " ".join(seen["after"].split())
    assert world.event_count() == seen["events"]


def test_the_history_and_the_certificate_name_are_in_the_detail(world: KitWorld) -> None:
    instrument = register(world)
    calibrate(world, instrument)
    found = registry.find_register("instruments")
    kit = spec().kit
    assert found is not None and kit is not None
    with open_uow(world.db, readonly=True) as uow:
        viewer = cf.viewer_for_actor(uow.conn(), "user:lead")
        with cf.use_viewer(viewer):
            detail = reads.read_register(
                uow.conn(), kit, found.record, SCOPE, "P123-INST-0001", viewer=viewer
            )
    assert detail is not None
    (line,) = detail.children["history"]
    assert (line["entry"], line["certificate_name"]) == ("calibration", "cert.pdf")
