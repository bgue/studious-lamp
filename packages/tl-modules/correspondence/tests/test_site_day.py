"""The dates and response clocks of correspondence are those of the site (P2-SITEFORMS-S14a).

The zone is the default, ``America/Toronto``; the clock is ``common.now`` and, for the ledger,
the ``datetime`` of ``tl_core.util`` (as ``testing.at`` does, for one moment instead of a day).
"""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from email.message import EmailMessage
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import event
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core import util
from tl_core.auth import accounts
from tl_core.auth.password import prepare_password
from tl_core.auth.queries import find_account
from tl_core.settings.service import set_setting
from tl_mod_correspondence import evidence as ev
from tl_mod_correspondence import export, sources, views, views_domain
from tl_mod_correspondence import reports_commercial as rc
from tl_mod_correspondence import reports_technical as rt
from tl_mod_correspondence.errors import (
    EvidenceDateError,
    InvalidClockError,
    InvalidItemError,
    ItemBackdatedError,
)
from tl_mod_correspondence.handlers import common
from tl_mod_correspondence.handlers.mail import IngestEmail, ingest_email, read_email
from tl_mod_correspondence.testing import BASE, CONTROLLER, PROJECT, CorrWorld, as_controller
from tl_mod_documents.handlers.transmittals import (
    CreateTransmittal,
    Recipient,
    handle_create_transmittal,
)
from tl_mod_documents.testing import DocumentsWorld

EVENING = "2027-01-16T00:30"  # 19:30 on 01-15 in Toronto
MORNING = "2027-01-16T07:00"  # 02:00 on 01-16: the site and UTC agree
NOWHERE = "project:NOPE"


@contextmanager
def clock(moment: str) -> Generator[None]:
    """It is ``moment`` (UTC) for the module and for the ledger."""
    chosen = datetime.fromisoformat(moment).replace(tzinfo=UTC)

    class _Moment(datetime):
        @classmethod
        def now(cls, tz: Any = None) -> _Moment:  # type: ignore[override]
            return cls.fromtimestamp(chosen.timestamp(), tz)

    original, ledger = common.now, getattr(util, "datetime")  # noqa: B009
    common.now = lambda: chosen
    setattr(util, "datetime", _Moment)  # noqa: B010
    try:
        yield
    finally:
        common.now = original
        setattr(util, "datetime", ledger)  # noqa: B010


def ingest(world: CorrWorld) -> str:
    msg = EmailMessage()
    msg["From"] = "Meridian Energy <pm@meridian.example>"
    msg["To"] = "site@acme.example"
    msg["Subject"] = "Revised programme"
    msg["Message-ID"] = "<abc123@mail.meridian.example>"
    msg.set_content("Please confirm.")
    data = msg.as_bytes()
    with open_uow(world.db) as uow:
        made = ingest_email(uow, IngestEmail(**BASE), read_email(data), data)
    return made.key or ""


def aware_default(world: CorrWorld) -> str:
    with as_controller():
        made = world.raise_commercial()
        return str(world.commercial(made.key or "").data.aware_on)


# --- the days a person writes ------------------------------------------------------------------


@pytest.mark.parametrize(("moment", "day"), [(EVENING, "2027-01-15"), (MORNING, "2027-01-16")])
def test_mail_and_awareness_are_dated_on_the_site_day(
    world: CorrWorld, moment: str, day: str
) -> None:
    with clock(moment):
        assert world.item(ingest(world)).received_on == day
        assert aware_default(world) == day


@pytest.mark.parametrize(
    ("moment", "day"),
    [
        ("2027-07-16T03:59", "2027-07-15"),
        ("2027-07-16T04:00", "2027-07-16"),
        ("2027-03-14T04:59", "2027-03-13"),  # the day the clocks go forward
        ("2027-03-14T05:00", "2027-03-14"),
        ("2027-03-15T03:59", "2027-03-14"),
        ("2027-03-15T04:00", "2027-03-15"),
        ("2027-11-07T03:59", "2027-11-06"),  # the day they go back
        ("2027-11-07T04:00", "2027-11-07"),
        ("2027-11-08T04:59", "2027-11-07"),
        ("2027-11-08T05:00", "2027-11-08"),
    ],
)
def test_received_on_turns_at_site_midnight(world: CorrWorld, moment: str, day: str) -> None:
    with clock(moment):
        made = world.receive()
    assert world.item(made.key or "").received_on == day


def test_a_project_has_its_own_zone(world: CorrWorld) -> None:
    with open_uow(world.db) as uow:
        set_setting(
            uow,
            key="project.time_zone",
            layer=PROJECT,
            value="America/Vancouver",
            actor="user:ada",
            source="test",
            reason="t",
        )
    with clock("2027-07-16T06:30"):  # 02:30 on 07-16 in Toronto
        made = world.receive()
    assert world.item(made.key or "").received_on == "2027-07-15"


def test_in_the_evening_today_is_not_before_today_and_tomorrow_is_not_allowed(
    world: CorrWorld,
) -> None:
    with clock(EVENING):
        raised = world.raise_technical(required_by="2027-01-15")
        world.submit_technical(raised.stream_id)
        with pytest.raises(InvalidItemError, match=r"before today \(2027-01-15\)"):
            world.raise_technical(required_by="2027-01-14")
        with as_controller(), pytest.raises(InvalidItemError, match="after today"):
            world.raise_commercial(aware_on="2027-01-16")
        with pytest.raises(InvalidItemError, match="after today"):
            world.receive(received_on="2027-01-16")
        early = world.receive(received_on="2027-01-15")
        with pytest.raises(InvalidItemError, match="after today"):
            world.update(early.stream_id, received_on="2027-01-16")


def test_an_answer_recorded_today_needs_no_reason(world: CorrWorld) -> None:
    with clock(EVENING):
        letter = world.receive()
        world.triage(letter.stream_id)
        answer = world.draft()
        with pytest.raises(ItemBackdatedError, match="in the future"):
            world.respond(letter.stream_id, answer.stream_id, responded_on="2027-01-16")
        world.respond(letter.stream_id, answer.stream_id, responded_on="2027-01-15")
    assert world.item(letter.key or "").state == "Responded"


def test_the_days_of_the_events_are_site_days(world: CorrWorld) -> None:
    with open_uow(world.db) as uow:
        for name in ("u", "boss"):
            if find_account(uow.conn(), username=name) is None:
                accounts.create_account(
                    uow, username=name, display_name=name, kind="person", roles=["user"],
                    password=prepare_password("correct horse battery"), by="svc:test",
                )  # fmt: skip
    with clock(EVENING), cf.use_viewer(CONTROLLER):
        letter = world.receive()
        world.triage(letter.stream_id)
        world.set_class(letter.stream_id, "privileged", grant=["user:boss"])
    events = dict(world.events_of(letter.stream_id))
    assert events["Correspondence.Triaged"]["triaged_on"] == "2027-01-15"
    assert events["Correspondence.ClearanceGranted"]["granted_on"] == "2027-01-15"


# --- clocks --------------------------------------------------------------------------------------


def started(world: CorrWorld) -> tuple[str, str]:
    """A 14 day clock that is due on 2027-01-15."""
    with clock("2027-01-01T15:00"):
        item = world.receive()
        made = world.start_clock(item.stream_id, warn_days=[])
    assert world.clock(made.stream_id).due_on == "2027-01-15"
    return item.stream_id, made.stream_id


@pytest.mark.parametrize(
    ("moment", "left", "state"),
    [("2027-01-16T04:59", 0, "running"), ("2027-01-16T05:00", -1, "expired")],
)
def test_a_clock_runs_until_site_midnight(
    world: CorrWorld, moment: str, left: int, state: str
) -> None:
    _, clock_id = started(world)
    with clock(moment):
        world.sweep()
        with open_uow(world.db, readonly=True) as uow:
            [listed] = views.clock_views(uow.conn(), PROJECT, open_only=False)
            one = views.clock_view_by_id(uow.conn(), PROJECT, clock_id)
    assert (listed.days_left, listed.effective_state) == (left, state)
    assert (one.days_left, one.effective_state) == (left, state)
    stored = [name for name, _ in world.events_of(clock_id)]
    assert ("ResponseClock.Expired" in stored) is (state == "expired")


def test_the_sweep_does_not_take_utc_tomorrow(world: CorrWorld) -> None:
    started(world)
    with clock(EVENING), pytest.raises(InvalidClockError, match="today is 2027-01-15"):
        world.sweep(on="2027-01-16")


# --- reports -------------------------------------------------------------------------------------


def test_an_item_raised_in_the_evening_is_raised_today(world: CorrWorld) -> None:
    with clock(EVENING):
        world.raise_technical(required_by="2027-01-29")
        with open_uow(world.db, readonly=True) as uow:
            [line] = rt.rfi_log(uow.conn(), PROJECT).lines
    assert line.raised_on == "2027-01-15"  # today on the site: 0 days open


def test_an_answer_needed_today_is_not_overdue_in_the_evening(world: CorrWorld) -> None:
    with clock("2027-01-14T15:00"), cf.use_viewer(CONTROLLER):
        raised = world.raise_technical(required_by="2027-01-15")
        world.submit_technical(raised.stream_id)
        world.issue_technical(raised.stream_id)
    with clock(EVENING), open_uow(world.db, readonly=True) as uow:
        [line] = rt.rfi_log(uow.conn(), PROJECT).lines
    assert (line.overdue, line.days_overdue) == (False, None)
    with clock("2027-01-16T05:00"), open_uow(world.db, readonly=True) as uow:
        [late] = rt.rfi_log(uow.conn(), PROJECT).lines
    assert (late.overdue, late.days_overdue) == (True, 1)


@pytest.mark.parametrize(
    ("moment", "day", "late"),
    [("2027-01-16T01:00", "2027-01-15", False), ("2027-01-16T05:00", "2027-01-16", True)],
)
def test_the_detail_read_names_the_day_the_log_row_is_judged_on(
    world: CorrWorld, moment: str, day: str, late: bool
) -> None:
    with clock("2027-01-14T15:00"), cf.use_viewer(CONTROLLER):
        raised = world.raise_technical(required_by="2027-01-15")
        world.submit_technical(raised.stream_id)
        world.issue_technical(raised.stream_id)
    with clock(moment), open_uow(world.db, readonly=True) as uow:
        log = rt.rfi_log(uow.conn(), PROJECT)
        [line] = log.lines
        view = views_domain.technical_view(uow.conn(), PROJECT, line.number)
    assert (view.as_of, log.as_of, line.overdue) == (day, day, late)


def test_a_time_bar_is_judged_on_the_site_day(world: CorrWorld) -> None:
    with clock(EVENING), as_controller():
        world.raise_commercial()
        with open_uow(world.db, readonly=True) as uow:
            [line] = rc.commercial_register(uow.conn(), PROJECT).lines
    assert line.time_bar_due is not None
    due = f"{date.fromisoformat(line.time_bar_due).isoformat()}T"
    with clock(due + "23:30"), as_controller(), open_uow(world.db, readonly=True) as uow:
        [on_due] = rc.commercial_register(uow.conn(), PROJECT).lines
    with clock(due + "00:30"), as_controller(), open_uow(world.db, readonly=True) as uow:
        [evening_before] = rc.commercial_register(uow.conn(), PROJECT).lines
    assert on_due.time_bar_days_left == 0
    assert evening_before.time_bar_days_left == 1


def test_reads_of_a_project_with_no_records_are_empty(world: CorrWorld) -> None:
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        assert views.clock_views(conn, NOWHERE) == []
        assert views.register(conn, NOWHERE) == []
        assert rt.rfi_log(conn, NOWHERE).lines == []
        assert rc.commercial_register(conn, NOWHERE).lines == []
        assert export.commercial_export(conn, NOWHERE).rows == []


# --- the evidence trail ---------------------------------------------------------------------------


def test_the_trail_of_a_day_ends_at_site_midnight(world: CorrWorld) -> None:
    with clock(EVENING):
        letter = world.forge_item("P123-COR-0001", subject="Client letter", state="Received")
        raised = world.raise_technical(
            required_by="2027-01-29", references=[{"record_id": letter, "note": "the letter"}]
        )
    number = world.technical(raised.key or "").item.number
    with clock("2027-01-18T12:00"), open_uow(world.db, readonly=True) as uow:
        found = ev.evidence_trail(uow.conn(), PROJECT, number, "2027-01-15")
        with pytest.raises(EvidenceDateError, match="did not exist"):
            ev.evidence_trail(uow.conn(), PROJECT, number, "2027-01-14")
    root, linked = found.nodes
    assert root.created_on == linked.created_on == "2027-01-15"
    assert linked.via is not None and linked.via.since == "2027-01-15"


@pytest.mark.parametrize(("moment", "seen"), [("2027-01-16T04:59", True), (None, False)])
def test_the_midnight_itself_is_the_next_day(
    world: CorrWorld, moment: str | None, seen: bool
) -> None:
    with clock(moment or "2027-01-16T05:00"):
        raised = world.raise_technical(required_by="2027-01-29")
    number = world.technical(raised.key or "").item.number
    with clock("2027-01-18T12:00"), open_uow(world.db, readonly=True) as uow:
        if seen:
            assert ev.evidence_trail(uow.conn(), PROJECT, number, "2027-01-15").nodes
        else:
            with pytest.raises(EvidenceDateError, match="did not exist"):
                ev.evidence_trail(uow.conn(), PROJECT, number, "2027-01-15")


def test_the_default_day_of_the_trail_is_the_site_day(world: CorrWorld) -> None:
    with clock(EVENING):
        raised = world.raise_technical(required_by="2027-01-29")
        number = world.technical(raised.key or "").item.number
        with open_uow(world.db, readonly=True) as uow:
            assert ev.evidence_trail(uow.conn(), PROJECT, number).as_of == "2027-01-15"
            with pytest.raises(EvidenceDateError, match="after today"):
                ev.evidence_trail(uow.conn(), PROJECT, number, "2027-01-16")


@pytest.mark.parametrize(
    ("zone", "moment", "day"),
    [
        ("America/Toronto", EVENING, "2027-01-15"),
        ("Australia/Perth", "2027-01-15T17:30", "2027-01-16"),
    ],
)
def test_a_draft_transmittal_is_registered_on_the_site_day_it_was_made(
    world: CorrWorld, tmp_path: Path, zone: str, moment: str, day: str
) -> None:
    """The register line of a transmittal not yet issued (P2-SITEFORMS-S14e)."""
    docs = DocumentsWorld(world.db, tmp_path / "docs")
    docs.issued_document("ISO-1234")
    with open_uow(world.db) as uow:
        set_setting(
            uow, key="project.time_zone", layer=PROJECT, value=zone,
            actor="user:ada", source="test", reason="t",
        )  # fmt: skip
    with clock(moment), open_uow(world.db) as uow:
        handle_create_transmittal(
            uow,
            CreateTransmittal(
                **BASE,
                subject="Isometrics for construction",
                purpose="for_construction",
                recipients=[Recipient(name="Site")],
                revision_ids=[docs.revision("ISO-1234", "A").id],
            ),
        )
    with open_uow(world.db, readonly=True) as uow:
        lines = views.register(uow.conn(), PROJECT)
    assert [line.on for line in lines if line.kind == "transmittal"] == [day]


def test_the_register_asks_the_zone_once_however_many_drafts(
    world: CorrWorld, tmp_path: Path
) -> None:
    docs = DocumentsWorld(world.db, tmp_path / "docs")
    docs.issued_document("ISO-1234")
    revision = docs.revision("ISO-1234", "A").id

    def draft(subject: str) -> None:
        with open_uow(world.db) as uow:
            handle_create_transmittal(
                uow,
                CreateTransmittal(
                    **BASE,
                    subject=subject,
                    purpose="for_construction",
                    recipients=[Recipient(name="Site")],
                    revision_ids=[revision],
                ),
            )

    def statements() -> tuple[int, int]:
        """The statements of one read of the transmittal lines, and the lines."""
        seen: list[str] = []

        def note(*args: Any) -> None:
            seen.append(str(args[2]))

        with open_uow(world.db, readonly=True) as uow:
            conn = uow.conn()
            event.listen(conn, "before_cursor_execute", note)
            try:
                lines = sources.SOURCES["documents.transmittal"](conn, PROJECT, 100)
            finally:
                event.remove(conn, "before_cursor_execute", note)
        return len(seen), len(lines)

    draft("one")
    one, lines = statements()
    assert lines == 1
    for n in range(19):
        draft(f"more {n}")
    assert statements() == (one, 20)
