"""The calibration block, the impact read and the calibration issue (P2-QUAL U4b; ADR-0050).

People of ``RtWorld``: ``con`` holds the controller words, ``rob`` is a plain user, ``vera`` a
viewer, ``ada`` the administrator and ``dora`` the document controller, who reads restricted
records.
"""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import shutil
import tempfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from functools import cache, partial
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest
import typer
from fastapi.testclient import TestClient
from mcp_types import CallToolResult
from test_issue_commands import row, schema_dir, traveler_of
from test_issue_hold import make_world
from test_issue_step_acts import Site, do
from tl_adapters.db import DbTarget, open_uow, rebuild_projections
from tl_adapters.objectstore import FsObjectStore
from tl_api.tokens import add_token
from tl_cli import insp as insp_cli
from tl_cli import insp_read, insp_write
from tl_core import confidentiality as cf
from tl_core.auth import sessions
from tl_core.files.service import CompleteUpload, FileService, RegisterUpload
from tl_core.kit import reads, registry
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_core.services.errors import RecordNotFoundError, ServiceError
from tl_core.services.settings import ChangeSetting, handle_change_setting
from tl_core.text import holds_record_id
from tl_core.util import new_ulid
from tl_mcp.server import build_server
from tl_mod_assign.testing import FIXTURES, RtWorld
from tl_mod_quality import calibration, insp_views
from tl_mod_quality.commands import RecordInspectionResult
from tl_mod_quality.errors import InspectionRuleError
from tl_mod_quality.handlers import instrument as rules
from tl_mod_quality.handlers import issue as issue_rules
from tl_mod_quality.testing import PACKAGE
from tl_testkit.api.harness import Harness, ensure_agent
from tl_testkit.mcp.mcp_harness import McpHarness
from tl_testkit.quality.insp_world import answers, coded_checklist
from tl_testkit.quality.punch_world import IWP, SCOPE
from typer.testing import CliRunner

__all__ = ["schema_dir"]  # the fixture of the test routes

PASSWORD = "correct horse battery"
SHIPPED = FIXTURES / "packages" / "co.acme.quality-routes@1.1.0.yaml"
MODE = "quality.calibration.block_mode"
READERS = ("ada", "con", "rob", "vera", "dora")
#: the administrator and the document controller read restricted records
CLEARED = ("ada", "dora")
#: D5: a test world seeds settings as the system, not as a person who needs the layer right
change = partial(handle_change_setting, check_writer=False)


@pytest.fixture
def world(new_db: Callable[[], DbTarget], schema_dir: Path) -> RtWorld:
    return make_world(new_db())


@cache
def site_day() -> date:
    """Today at the site (the default ``project.time_zone``), read once in a test."""
    return datetime.now(ZoneInfo("America/Toronto")).date()


@pytest.fixture(autouse=True)
def one_day() -> Iterator[None]:
    """A test that runs over midnight at the site keeps the day it began with."""
    site_day.cache_clear()
    yield
    site_day.cache_clear()


def day(offset: int = 0) -> date:
    return site_day() + timedelta(days=offset)


def instrument(
    world: RtWorld, serial: str = "TW-1", interval: int = 365, title: str = "Torque wrench"
) -> str:
    made = world.call(
        "con",
        "RegisterInstrument",
        title=title,
        instrument_kind="Torque wrench",
        serial=serial,
        interval_days=interval,
    )
    return str(made.stream_id)


def certificate(world: RtWorld, record: str) -> str:
    body = b"%PDF-1.4 " + new_ulid().encode()
    common: dict[str, Any] = {"actor": "user:con", "source": "test", "scope": SCOPE}
    declared = RegisterUpload(
        **common,
        record_id=record,
        filename="cert.pdf",
        content_type="application/pdf",
        size=len(body),
        sha256=hashlib.sha256(body).hexdigest(),
    )
    with tempfile.TemporaryDirectory() as objects:
        files = FileService(FsObjectStore(Path(objects), secret=b"s"), secret=b"s")
        with open_uow(world.db) as uow:
            ticket = files.register_upload(uow, declared)
        with open_uow(world.db) as uow:
            done = files.complete_upload(
                uow, CompleteUpload(**common, upload_id=ticket.upload_id), io.BytesIO(body)
            )
    return str(done.file_id)


def calibrate(world: RtWorld, item: str, on: int = 0, **more: Any) -> Any:
    return world.call(
        "con",
        "RecordCalibration",
        instrument=item,
        calibrated_on=day(on).isoformat(),
        lab="Lab",
        certificate=certificate(world, item),
        **more,
    )


def fail(world: RtWorld, item: str, on: int = 0, **more: Any) -> Any:
    return world.call(
        "con",
        "FailCalibration",
        instrument=item,
        failed_on=day(on).isoformat(),
        reason="Out of tolerance",
        **more,
    )


def scheduled(world: RtWorld, subject: str | None = None, who: str = "uma") -> str:
    """A Scheduled inspection, planned long enough ago for a back-dated result."""
    checklist = coded_checklist(world, "cal-check", title="Check", publisher="con")
    subject = subject or world.record(IWP, f"IWP-{world.count('cur_core_record')}")
    made = world.call(
        who,
        "PlanInspection",
        title="Flange make-up",
        point="witness",
        subject_id=subject,
        planned_on=day(-400).isoformat(),
    )
    item = str(made.stream_id)
    world.call(
        who,
        "ScheduleInspection",
        inspection=item,
        checklist=checklist,
        scheduled_for=day(-400).isoformat(),
        inspector="M. Okafor",
    )
    return item


def record(
    world: RtWorld,
    item: str,
    used: list[str],
    *,
    on: int | None = None,
    ok: bool = True,
    who: str = "rob",
    at: datetime | None = None,
) -> Any:
    if on is not None:
        at = datetime.combine(day(on), time(12), UTC)
    return world.call(
        who,
        "RecordInspectionResult",
        inspection=item,
        answers=answers() if ok else answers(q1="no"),
        instrument_ids=used,
        at=at,
    )


def refused(message: str, run: Callable[[], Any]) -> None:
    with pytest.raises(ServiceError) as found:
        run()
    assert str(found.value) == message


def uses(world: RtWorld) -> list[dict[str, Any]]:
    return world.rows("SELECT * FROM cur_quality_inspection_instrument ORDER BY id")


def key_of(world: RtWorld, record_id: str) -> str:
    return str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=record_id))


def result_payload(world: RtWorld, item: str) -> dict[str, Any]:
    found = world.scalar(
        "SELECT payload FROM events WHERE stream_id = :i "
        "AND event_type = 'Inspection.ResultRecorded'",
        i=item,
    )
    return json.loads(found) if isinstance(found, str) else dict(found)  # type: ignore[arg-type]


def set_setting(world: RtWorld, key: str, value: str, layer: str) -> None:
    command = ChangeSetting(
        actor="user:ada",
        source="test",
        scope=layer,
        key=key,
        layer=layer,
        value=value,
        reason="test",
        accept_risk=True,
    )
    with open_uow(world.db) as uow:
        change(uow, command)


# --- the standing --------------------------------------------------------------------------------


@dataclass
class Entry:
    entry: str
    on_date: str
    due_on: str | None
    seq: int


def cal(on: str, due: str, seq: int) -> Entry:
    return Entry("calibration", on, due, seq)


def bad(on: str, seq: int) -> Entry:
    return Entry("failure", on, None, seq)


@pytest.mark.parametrize(
    ("entries", "retired", "on", "expected"),
    [
        ([], None, "2026-05-01", "overdue"),  # never calibrated
        ([cal("2026-02-01", "2027-02-01", 1)], None, "2026-01-31", "overdue"),
        ([cal("2026-01-01", "2026-03-01", 1)], None, "2026-03-01", None),
        ([cal("2026-01-01", "2026-03-01", 1)], None, "2026-03-02", "overdue"),
        ([cal("2026-01-01", "2027-01-01", 1), bad("2026-03-01", 2)], None, "2026-02-28", None),
        ([cal("2026-01-01", "2027-01-01", 1), bad("2026-03-01", 2)], None, "2026-03-01", "failed"),
        (
            [bad("2026-03-01", 1), cal("2026-04-01", "2027-04-01", 2)],
            None,
            "2026-03-31",
            "failed",
        ),
        ([bad("2026-03-01", 1), cal("2026-04-01", "2027-04-01", 2)], None, "2026-04-01", None),
        ([cal("2026-01-01", "2027-01-01", 1)], "2026-06-01", "2026-05-31", None),
        ([cal("2026-01-01", "2027-01-01", 1)], "2026-06-01", "2026-06-01", "retired"),
        # the latest calibration by seq decides, not the longest due date
        (
            [cal("2026-01-01", "2027-01-01", 1), cal("2026-02-01", "2026-03-01", 2)],
            None,
            "2026-04-01",
            "overdue",
        ),
    ],
)
def test_the_standing_of_each_day(
    entries: list[Entry], retired: str | None, on: str, expected: str | None
) -> None:
    assert calibration.standing(entries, retired, date.fromisoformat(on)) == expected


def test_a_corrected_calibration_does_not_count(world: RtWorld) -> None:
    item = instrument(world)
    calibrate(world, item, -10)
    version = world.version(item)
    calibrate(world, item, -100, corrects_last=True, note="wrong", expected_version=version,
              due_on=day(-20).isoformat())  # fmt: skip
    with open_uow(world.db, readonly=True) as uow:
        assert calibration.standing_of(uow.conn(), item, day()) == "overdue"


# --- the block ----------------------------------------------------------------------------------


def test_a_hard_block_refuses_an_accept_and_writes_nothing(world: RtWorld) -> None:
    item = instrument(world)
    inspection = scheduled(world)
    events = world.count("events")
    said = f"{key_of(world, item)} may not be used for a reading of {day()}: calibration overdue"
    refused(said, lambda: record(world, inspection, [item]))
    assert world.count("events") == events and uses(world) == []
    calibrate(world, item, -1)
    record(world, inspection, [item])
    assert [(u["instrument_id"], u["warning"]) for u in uses(world)] == [(item, None)]


@pytest.mark.parametrize("why", ["failed", "retired"])
def test_the_refusal_says_why(world: RtWorld, why: str) -> None:
    item = instrument(world)
    calibrate(world, item, -5)
    if why == "failed":
        fail(world, item)
    else:
        world.call("con", "RetireInstrument", instrument=item, reason="x")
    said = calibration.SAID[why]
    with pytest.raises(InspectionRuleError, match=f"reading of {day()}: {said}$"):
        record(world, scheduled(world), [item])


def test_a_reject_is_recorded_with_the_warning_and_its_punch_items(world: RtWorld) -> None:
    good, late = instrument(world, "A"), instrument(world, "B")
    calibrate(world, good, -1)
    inspection = scheduled(world)
    record(world, inspection, [late, good], ok=False)
    payload = result_payload(world, inspection)
    assert payload["result"] == "reject" and payload["punch_item_ids"]
    assert payload["instrument_ids"] == [late, good]
    assert payload["reading_on"] == day().isoformat()
    assert payload["instrument_warnings"] == [{"id": late, "why": "overdue"}]
    assert [(u["instrument_id"], u["warning"]) for u in uses(world)] == [
        (late, "overdue"),
        (good, None),
    ]


@pytest.mark.parametrize("layers", [("company",), ("company", "project")])
def test_soft_records_and_the_project_overrides_the_company(
    world: RtWorld, layers: tuple[str, ...]
) -> None:
    item = instrument(world)
    set_setting(world, MODE, "soft", "company")
    if "project" in layers:
        set_setting(world, MODE, "hard", SCOPE)
    inspection = scheduled(world)
    if "project" in layers:
        with pytest.raises(InspectionRuleError, match="overdue"):
            record(world, inspection, [item])
    else:
        record(world, inspection, [item])
        assert [u["warning"] for u in uses(world)] == ["overdue"]


def test_the_due_day_is_judged_on_the_day_of_a_back_dated_reading(world: RtWorld) -> None:
    item = instrument(world, interval=30)
    calibrate(world, item, -100)  # due at -70
    record(world, scheduled(world), [item], on=-70)
    with pytest.raises(InspectionRuleError, match=f"reading of {day(-69)}: calibration overdue$"):
        record(world, scheduled(world), [item], on=-69)


def test_the_day_of_a_reading_is_the_site_day(world: RtWorld) -> None:
    """02:00 UTC is the evening before in Toronto, the default zone: the due day, not the day
    after."""
    item = instrument(world, interval=30)
    calibrate(world, item, -100)
    inspection = scheduled(world)
    at = datetime.combine(day(-69), time(2), UTC)
    record(world, inspection, [item], at=at)
    assert result_payload(world, inspection)["reading_on"] == day(-70).isoformat()


def test_a_hidden_foreign_or_other_id_answers_as_missing(world: RtWorld) -> None:
    hidden = world.hidden_record()
    inspection = scheduled(world)
    iwp = world.record(IWP, "IWP-X")
    events = world.count("events")
    for other in (new_ulid(), hidden, iwp):
        refused("no record with that id", lambda o=other: record(world, inspection, [o]))
    assert world.count("events") == events


@pytest.mark.parametrize("ids", [["a", "b", "c", "d", "e", "f"], ["a", "a"]])
def test_a_sixth_and_a_duplicate_id_are_refused_by_the_command(ids: list[str]) -> None:
    fields = {"actor": "user:rob", "source": "test", "scope": SCOPE, "inspection": "i"}
    RecordInspectionResult.model_validate({**fields, "answers": [], "instrument_ids": ids[:1]})
    with pytest.raises(ValueError):
        RecordInspectionResult.model_validate({**fields, "answers": [], "instrument_ids": ids})


def test_a_result_without_instruments_says_nothing_and_a_rebuild_is_live(world: RtWorld) -> None:
    item = instrument(world)
    calibrate(world, item, -1)
    plain, used = scheduled(world), scheduled(world)
    record(world, plain, [])
    record(world, used, [item], ok=False)
    assert "instrument_ids" not in result_payload(world, plain)
    before = uses(world)
    rebuild_projections(world.db, types=["quality_inspection"])
    assert uses(world) == before and len(before) == 1


def test_a_rebuild_creates_the_table_a_ledger_lacks(world: RtWorld) -> None:
    record(world, scheduled(world), [])
    with open_uow(world.db) as uow:
        uow.conn().exec_driver_sql("DROP TABLE cur_quality_inspection_instrument")
    rebuild_projections(world.db, types=["quality_inspection"])
    assert uses(world) == []


def test_the_detail_names_the_instruments_the_viewer_reads(world: RtWorld) -> None:
    good, late = instrument(world, "A"), instrument(world, "B")
    calibrate(world, good, -1)
    inspection = scheduled(world)
    record(world, inspection, [late, good], ok=False)
    with open_uow(world.db, readonly=True) as uow:
        found = insp_views.inspection_detail(uow.conn(), SCOPE, key_of(world, inspection))
    assert found is not None and found.punch_keys == ["P123-PUN-0001"]
    assert [(u.key, u.name, u.warning) for u in found.instruments] == [
        (key_of(world, late), "Torque wrench", "calibration overdue"),
        (key_of(world, good), "Torque wrench", None),
    ]


def command_line(world: RtWorld) -> typer.Typer:
    root = typer.Typer()

    @root.callback()
    def main_(ctx: typer.Context) -> None:
        ctx.obj = world.db

    root.add_typer(insp_cli.app, name="insp")
    return root


def test_the_command_line_takes_a_key_and_shows_it(
    world: RtWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    item = instrument(world)
    calibrate(world, item, -1)
    inspection = scheduled(world)
    monkeypatch.setattr(insp_write, "acting", lambda db, actor: actor)
    root = command_line(world)
    monkeypatch.setattr(insp_read, "enter", lambda db, scope, actor: cf.LOWEST)
    env = {"TL_ENV": "dev", "TL_DB": str(world.db), "COLUMNS": "400"}
    base = ["insp", "record", key_of(world, inspection), "--project", "P123"]
    base += ["--actor", "user:rob", "--answer", "q1=yes", "--answer", "q2=yes", "--answer", "q3=5"]
    missing = CliRunner().invoke(root, [*base, "--instrument", "P123-INST-0009"], env=env)
    assert missing.exit_code != 0 and "no record P123-INST-0009" in missing.output
    done = CliRunner().invoke(root, [*base, "--instrument", key_of(world, item)], env=env)
    assert done.exit_code == 0, done.output
    shown = CliRunner().invoke(
        root, ["insp", "show", key_of(world, inspection), "--project", "P123"], env=env
    )
    assert f"{key_of(world, item)} Torque wrench" in shown.output, shown.output


# --- the impact read ----------------------------------------------------------------------------


def impacted(
    world: RtWorld, item: str, who: str = "dora", limit: int = 50, offset: int = 0
) -> tuple[str | None, str | None, int, list[str]]:
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        viewer = cf.viewer_for_actor(conn, f"user:{who}")
        since, until, total, rows, _ = calibration.impact(
            conn, SCOPE, item, viewer=viewer, limit=limit, offset=offset
        )
    return since, until, total, [r.key for r in rows]


def read_on(world: RtWorld, item: str, offset: int, subject: str | None = None) -> str:
    inspection = scheduled(world, subject, who="dora" if subject else "uma")
    record(world, inspection, [item], on=offset, ok=False, who="dora" if subject else "rob")
    return key_of(world, inspection)


def test_the_window_holds_both_ends(world: RtWorld) -> None:
    set_setting(world, MODE, "soft", "company")
    item = instrument(world)
    calibrate(world, item, -30)
    keys = {offset: read_on(world, item, offset) for offset in (-31, -30, -20, -10, -5, -4)}
    assert impacted(world, item)[:2] == (day(-30).isoformat(), None)
    assert impacted(world, item)[3] == [keys[o] for o in (-30, -20, -10, -5, -4)]
    fail(world, item, -10)
    calibrate(world, item, -5)
    since, until, total, rows = impacted(world, item)
    assert (since, until) == (day(-30).isoformat(), day(-5).isoformat())
    assert rows == [keys[o] for o in (-30, -20, -10, -5)] and total == 4
    assert impacted(world, item, limit=2, offset=2)[2:] == (4, [keys[-10], keys[-5]])
    assert impacted(world, item, offset=9)[2:] == (4, [])


def test_a_failure_with_no_calibration_before_it_is_open(world: RtWorld) -> None:
    item = instrument(world)
    assert calibration.window([bad("2026-01-01", 1)]) == (None, None)
    fail(world, item)
    assert impacted(world, item) == (None, None, 0, [])


@pytest.fixture
def harness(world: RtWorld, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Harness]:
    monkeypatch.delenv("TL_SCHEMA_DIR", raising=False)
    root = tmp_path / "http"
    root.mkdir()
    made = Harness.build(root, target=world.db)
    try:
        yield made
    finally:
        made.close()


def client(harness: Harness, who: str) -> TestClient:
    token = sessions.sign_in(harness.backend, username=who, password=PASSWORD)[1]
    found = TestClient(harness.app, raise_server_exceptions=False)
    found.headers.update({"Authorization": f"Bearer {token}"})
    return found


def seen(
    world: RtWorld,
    harness: Harness,
    item: str,
    who: str,
    monkeypatch: pytest.MonkeyPatch,
    failed_on: str | None = None,
) -> tuple[Any, str, Any]:
    """What ``who`` gets: the route, the command line and the record page's section."""
    url = f"/quality/instruments/{key_of(world, item)}/impact?project=P123"
    if failed_on is not None:
        url += f"&failed_on={failed_on}"
    got = client(harness, who).get(url)
    assert got.status_code == 200, got.text
    with open_uow(world.db, readonly=True) as uow:
        viewer = cf.viewer_for_actor(uow.conn(), f"user:{who}")
    monkeypatch.setattr(insp_read, "enter", lambda db, scope, actor: viewer)
    root = command_line(world)
    argv = ["insp", "impact", key_of(world, item), "--project", "P123"]
    if failed_on is not None:
        argv += ["--failed-on", failed_on]
    line = CliRunner().invoke(root, argv, env={"TL_DB": str(world.db), "COLUMNS": "400"})
    assert line.exit_code == 0, line.output
    found = registry.find_register("instruments")
    assert found is not None
    with open_uow(world.db, readonly=True) as uow, cf.use_viewer(viewer):
        page = reads.read_register(
            uow.conn(), found.kit, found.record, SCOPE, key_of(world, item), viewer=viewer
        )
    assert page is not None
    return got.json(), line.output, page.sections


def test_a_restricted_subject_is_not_counted_for_who_cannot_read_it(
    world: RtWorld, harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    set_setting(world, MODE, "soft", "company")
    item = instrument(world)
    calibrate(world, item, -30)
    open_key = read_on(world, item, -3)
    before = {who: seen(world, harness, item, who, monkeypatch) for who in READERS}
    secret_key = read_on(world, item, -2, subject=world.hidden_record())
    for who in READERS:
        route, line, sections = seen(world, harness, item, who, monkeypatch)
        if who not in CLEARED:
            assert (route, line, sections) == before[who], who
            assert secret_key not in line
            continue
        assert route["total"] == 2 and [r["key"] for r in route["rows"]] == [open_key, secret_key]
        assert line.endswith("2 of 2\n") and secret_key in line
        assert sections[0].columns == ("Number", "Title", "Reading", "Result", "Warning")
        assert [r[0] for r in sections[0].rows] == [open_key, secret_key]
        assert sections[0].note == (
            f"Readings from {day(-30)} to now. 2 of 2, more with: tl insp impact "
            f"{key_of(world, item)}"
        )


def test_the_route_answers_unknown_as_missing_and_agents_are_closed(
    world: RtWorld, harness: Harness
) -> None:
    item = instrument(world)
    asked = client(harness, "rob")
    missing = asked.get("/quality/instruments/P123-INST-0009/impact?project=P123")
    assert missing.status_code == 404 and "record_not_found" in missing.text
    past = asked.get(f"/quality/instruments/{key_of(world, item)}/impact?project=P123&offset=5")
    assert past.json()["rows"] == [] and past.json()["total"] == 0
    ensure_agent(harness)
    agent = TestClient(harness.app, raise_server_exceptions=False)
    token = add_token(harness.settings.tokens_path, "agent:triage")
    agent.headers.update({"Authorization": f"Bearer {token}"})
    url = f"/quality/instruments/{key_of(world, item)}/impact?project=P123"
    assert agent.get(url).status_code == 403


# --- each failure keeps its window ----


def failures_of(world: RtWorld, item: str, failed_on: str | None = None) -> Any:
    with open_uow(world.db, readonly=True) as uow:
        since, until, total, rows, failures = calibration.impact(
            uow.conn(), SCOPE, item, failed_on=failed_on
        )
    assert total == len(rows)
    return since, until, [r.key for r in rows], failures


def twice_failed(world: RtWorld) -> tuple[str, dict[int, str]]:
    """Calibrate, read, fail, calibrate, read, fail again, calibrate; and a later reading."""
    set_setting(world, MODE, "soft", "company")
    item = instrument(world)
    calibrate(world, item, -30)
    keys = {-25: read_on(world, item, -25)}
    fail(world, item, -20)
    calibrate(world, item, -15)
    keys |= {offset: read_on(world, item, offset) for offset in (-15, -12)}
    fail(world, item, -8)
    calibrate(world, item, -5)
    keys[-3] = read_on(world, item, -3)
    return item, keys


def test_a_later_failure_hides_no_reading_of_an_earlier_one(world: RtWorld) -> None:
    item, keys = twice_failed(world)
    days = [day(-8).isoformat(), day(-20).isoformat()]
    newest = (day(-15).isoformat(), day(-5).isoformat(), [keys[-15], keys[-12]], days)
    assert failures_of(world, item) == newest
    assert failures_of(world, item, days[0]) == newest
    assert failures_of(world, item, days[1]) == (
        day(-30).isoformat(),
        day(-15).isoformat(),
        [keys[-25], keys[-15]],
        days,
    )


def test_two_failures_of_one_day_are_one_window(world: RtWorld) -> None:
    set_setting(world, MODE, "soft", "company")
    item = instrument(world)
    calibrate(world, item, -30)
    keys = [read_on(world, item, -20)]
    fail(world, item, -10)
    calibrate(world, item, -10)
    fail(world, item, -10)
    calibrate(world, item, -5)
    keys.append(read_on(world, item, -7))
    assert failures_of(world, item) == (
        day(-30).isoformat(),
        day(-5).isoformat(),
        keys,
        [day(-10).isoformat()],
    )


def test_a_day_without_a_failure_is_refused_on_each_surface(
    world: RtWorld, harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    item = instrument(world)
    calibrate(world, item, -30)
    none = day(-9).isoformat()
    said = f"no calibration failure on {none}"
    refused(said, lambda: failures_of(world, item, none))
    fail(world, item, -10)
    refused(said, lambda: failures_of(world, item, none))
    url = f"/quality/instruments/{key_of(world, item)}/impact?project=P123&failed_on={none}"
    got = client(harness, "rob").get(url)
    assert got.status_code == 422 and said in got.text, got.text
    monkeypatch.setattr(insp_read, "enter", lambda db, scope, actor: cf.LOWEST)
    argv = ["insp", "impact", key_of(world, item), "--project", "P123", "--failed-on", none]
    line = CliRunner().invoke(command_line(world), argv, env={"TL_DB": str(world.db)})
    assert line.exit_code == 1 and f"error: {said}" in line.output, line.output


def test_the_earlier_failures_are_named_when_there_is_more_than_one(
    world: RtWorld, harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    item, keys = twice_failed(world)
    key, older = key_of(world, item), day(-20).isoformat()
    named = f"Earlier failures: {older}, with: tl insp impact {key} --failed-on <day>"
    route, line, sections = seen(world, harness, item, "rob", monkeypatch)
    assert route["failures"] == [day(-8).isoformat(), older]
    assert line.splitlines()[1] == named and line.endswith("2 of 2\n")
    assert sections[0].heading == "Readings to review"
    assert sections[0].note.endswith(f"tl insp impact {key}. {named}")


def test_the_page_names_an_earlier_failure_when_the_newest_has_no_reading(
    world: RtWorld, harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    item = instrument(world)
    for offset in (-30, -15):
        calibrate(world, item, offset)
        if offset == -30:
            read_on(world, item, -25)
        fail(world, item, offset + 5)
    _, _, (section,) = seen(world, harness, item, "rob", monkeypatch)
    assert section.rows == () and ". 0 of 0, " in section.note
    assert f"Earlier failures: {day(-25).isoformat()}, " in section.note


def test_the_five_readers_on_an_earlier_failure(
    world: RtWorld, harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    item, keys = twice_failed(world)
    older = day(-20).isoformat()

    def look(who: str) -> tuple[Any, str, Any]:
        return seen(world, harness, item, who, monkeypatch, failed_on=older)

    before = {who: look(who) for who in READERS}
    secret = read_on(world, item, -24, subject=world.hidden_record())
    for who in READERS:
        route, line, sections = look(who)
        if who not in CLEARED:
            assert (route, line, sections) == before[who], who
            assert secret not in line
            continue
        assert [r["key"] for r in route["rows"]] == [keys[-25], secret, keys[-15]]
        assert route["total"] == 3 and secret in line and line.endswith("3 of 3\n")


def test_an_instrument_that_never_failed_is_not_said_to_be_in_doubt(
    world: RtWorld, harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    item = instrument(world)
    calibrate(world, item, -30)
    read_on(world, item, -3)
    route, line, sections = seen(world, harness, item, "rob", monkeypatch)
    assert route["failures"] == [] and "failure" not in line.lower()
    assert sections[0].heading == "Readings since calibration"
    assert "doubt" not in sections[0].note and "failure" not in sections[0].note


# --- the register is closed to agents ----


def agent_client(harness: Harness) -> TestClient:
    ensure_agent(harness)
    agent = TestClient(harness.app, raise_server_exceptions=False)
    token = add_token(harness.settings.tokens_path, "agent:triage")
    agent.headers.update({"Authorization": f"Bearer {token}"})
    return agent


def inspected(world: RtWorld) -> tuple[str, str]:
    """``(inspection key, instrument key)`` of a recorded result that names an instrument."""
    item = instrument(world)
    calibrate(world, item, -1)
    inspection = scheduled(world)
    record(world, inspection, [item])
    return key_of(world, inspection), key_of(world, item)


def test_the_route_gives_an_agent_no_instruments(world: RtWorld, harness: Harness) -> None:
    inspection, used = inspected(world)
    url = f"/quality/inspections/{inspection}?project=P123"
    person = client(harness, "rob").get(url).json()
    assert [u["key"] for u in person["instruments"]] == [used]
    got = agent_client(harness).get(url)
    assert got.status_code == 200, got.text
    assert got.json()["instruments"] == [] and used not in got.text


def test_the_tool_gives_an_agent_no_instruments(world: RtWorld, tmp_path: Path) -> None:
    inspection, used = inspected(world)
    env = McpHarness.build(tmp_path / "mcp", target=world.db)

    def got(actor: str) -> Any:
        server = build_server(env.factory, actor=actor)
        arguments = {"project": "P123", "key": inspection}
        result = asyncio.run(server.call_tool("get_inspection", arguments))
        assert isinstance(result, CallToolResult) and not result.is_error
        return result.structured_content

    try:
        assert [u["key"] for u in got("user:rob")["instruments"]] == [used]
        assert got("agent:triage")["instruments"] == []
    finally:
        env.close()


def as_checked(world: RtWorld, argv: list[str], actor: str, monkeypatch: pytest.MonkeyPatch) -> Any:
    """The command line for ``actor`` once ``enter`` has let it through (on a server ledger that
    takes a session, which these tests leave to the sign-in's own tests)."""
    monkeypatch.setattr(insp_read, "enter", lambda db, scope, who: cf.LOWEST)
    env = {"TL_DB": str(world.db), "COLUMNS": "400"}
    return CliRunner().invoke(command_line(world), [*argv, "--actor", actor], env=env)


def test_the_command_line_gives_an_agent_no_instruments(
    world: RtWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    inspection, used = inspected(world)
    argv = ["insp", "show", inspection, "--project", "P123"]
    person = as_checked(world, argv, "user:rob", monkeypatch)
    assert person.exit_code == 0 and used in person.output, person.output
    agent = as_checked(world, argv, "agent:triage", monkeypatch)
    assert agent.exit_code == 0, agent.output
    assert used not in agent.output and "Instrument" not in agent.output


def test_the_impact_verb_refuses_an_agent(world: RtWorld, monkeypatch: pytest.MonkeyPatch) -> None:
    item = instrument(world)
    argv = ["insp", "impact", key_of(world, item), "--project", "P123"]
    line = as_checked(world, argv, "agent:triage", monkeypatch)
    said = "error: forbidden: this register is not open to agents\n"
    assert line.exit_code == 1 and line.output == said, line.output


# --- the calibration issue ----------------------------------------------------------------------


def cal_issues(world: RtWorld) -> list[dict[str, Any]]:
    return world.rows("SELECT * FROM cur_quality_issue WHERE issue_type = 'calibration'")


def failure_payload(world: RtWorld, item: str) -> dict[str, Any]:
    found = world.scalar(
        "SELECT payload FROM events WHERE stream_id = :i "
        "AND event_type = 'Instrument.CalibrationFailed'",
        i=item,
    )
    return json.loads(found) if isinstance(found, str) else dict(found)  # type: ignore[arg-type]


def test_a_failure_raises_one_issue_with_its_traveler(world: RtWorld) -> None:
    item = instrument(world)
    calibrate(world, item, -5)
    fail(world, item)
    (issue,) = cal_issues(world)
    assert key_of(world, str(issue["id"])) == "P123-CAL-0001"
    assert issue["severity"] == "major" and issue["about_id"] == item
    assert failure_payload(world, item)["issue_id"] == issue["id"]
    assert failure_payload(world, item)["severity"] == "major"
    title = world.scalar("SELECT title FROM cur_core_record WHERE id = :i", i=issue["id"])
    assert title == f"Calibration failed: {key_of(world, item)} Torque wrench"
    steps = world.step_rows(traveler_of(world, str(issue["id"])))
    assert {key for key, _ in steps} >= {"fix", "close"}
    with pytest.raises(ServiceError):
        fail(world, item)
    assert len(cal_issues(world)) == 1
    before = (world.rows("SELECT * FROM cur_quality_instrument"), cal_issues(world))
    rebuild_projections(world.db, types=["quality_issue"])
    assert (world.rows("SELECT * FROM cur_quality_instrument"), cal_issues(world)) == before


def test_an_id_in_the_title_does_not_keep_a_failed_instrument_in_use(world: RtWorld) -> None:
    """The issue's traveler copies the title, and its events hold no record id in free text."""
    item = instrument(world, title=f"Gauge {new_ulid()}")
    fail(world, item)
    (issue,) = cal_issues(world)
    assert failure_payload(world, item)["issue_id"] == issue["id"]
    status = world.scalar("SELECT status FROM cur_core_record WHERE id = :i", i=item)
    assert status == "Failed"
    traveler = traveler_of(world, str(issue["id"]))
    title = str(world.scalar("SELECT title FROM cur_core_record WHERE id = :i", i=traveler))
    assert title.endswith(": P123-CAL-0001")


def test_a_title_that_the_cut_turns_into_an_id_does_not_stop_a_failure(world: RtWorld) -> None:
    """A traveler's title is cut to 200 characters: the cut leaves 26 of a longer code, which reads
    as a record id though the instrument's title holds none."""

    def failed(item: str) -> str:
        fail(world, item)
        status = world.scalar("SELECT status FROM cur_core_record WHERE id = :i", i=item)
        assert status == "Failed"
        (issue,) = [row for row in cal_issues(world) if row["about_id"] == item]
        found = traveler_of(world, str(issue["id"]))
        return str(world.scalar("SELECT title FROM cur_core_record WHERE id = :i", i=found))

    before = len(failed(instrument(world, title="x"))) - 1  # what stands before the title
    title = "x" * (200 - before - 27) + " " + "0A" * 20
    assert not holds_record_id(title)
    assert holds_record_id(title[: 200 - before])
    assert failed(instrument(world, serial="TW-2", title=title)).endswith(": P123-CAL-0002")


def test_the_severity_given_is_the_issues(world: RtWorld) -> None:
    item = instrument(world)
    fail(world, item, severity="critical")
    (issue,) = cal_issues(world)
    assert issue["severity"] == "critical"


def test_without_one_route_in_force_the_failure_is_still_recorded(
    world: RtWorld, schema_dir: Path
) -> None:
    (schema_dir / f"{PACKAGE}.yaml").unlink()
    with use_provider(DirectorySchemaProvider(schema_dir)):
        item = instrument(world)
        fail(world, item)
        assert cal_issues(world) == []
        assert failure_payload(world, item)["issue_id"] is None
        status = world.scalar("SELECT status FROM cur_core_record WHERE id = :i", i=item)
        assert status == "Failed"


def test_another_refusal_of_the_raise_refuses_the_whole_command(
    world: RtWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    item = instrument(world)

    def broken(*args: Any) -> Any:
        raise InspectionRuleError("no")

    monkeypatch.setattr(issue_rules, "handle_raise_issue", broken)
    events = world.count("events")
    refused("no", lambda: fail(world, item))
    assert world.count("events") == events


def test_the_shipped_route_is_walked_to_closed(
    new_db: Callable[[], DbTarget], schema_dir: Path, tmp_path: Path
) -> None:
    (schema_dir / f"{PACKAGE}.yaml").unlink()
    shutil.copy(SHIPPED, schema_dir / SHIPPED.name)
    with use_provider(DirectorySchemaProvider(schema_dir)):
        world = make_world(new_db())
        site = Site(world, tmp_path, SHIPPED)
        item = instrument(world)
        fail(world, item)
        (issue,) = cal_issues(world)
        issue_id = str(issue["id"])
        for key, code in (("impact", "cal-impact"), ("disposition", "cal-disposition")):
            site.form(code, issue_id)
            do(world, "rob", "RecordIssueStep", issue=issue_id, step=key)
            site.sign(issue_id, key)
        do(world, "rob", "RecordIssueStep", issue=issue_id, step="close")
        site.sign(issue_id, "close")
        assert row(world, issue_id)["issue_status"] == "Closed"


def test_a_person_raises_it_by_hand_about_the_instrument(world: RtWorld) -> None:
    item = instrument(world)
    made = world.call(
        "rob",
        "RaiseIssue",
        issue_type="calibration",
        title="Reads high",
        severity="minor",
        about_id=item,
    )
    assert row(world, str(made.stream_id))["about_id"] == item


def test_a_name_of_control_characters_is_said_as_unnamed() -> None:
    assert rules.stored_name("\u202e\x07") == "unnamed file"
    assert rules.file_name("\x00") == '"unnamed file"'
    assert rules.stored_name("a\x07b.pdf") == "a b.pdf"


def test_an_instrument_id_that_is_not_there_is_a_missing_record(world: RtWorld) -> None:
    with pytest.raises(RecordNotFoundError):
        record(world, scheduled(world), [new_ulid()])
