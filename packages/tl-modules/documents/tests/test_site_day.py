"""The dates of document control are those of the site (P2-SITEFORMS-S14b).

The zone is the default, ``America/Toronto``; the clock is ``utcnow`` as ``handlers.common`` and
``reports`` see it.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from docworld import BASE, PROJECT, World
from pydantic import ValidationError
from tl_adapters.db import open_uow
from tl_core.settings.service import set_setting
from tl_mod_documents import reports
from tl_mod_documents.errors import BackdatedError, InvalidDocumentTypeError
from tl_mod_documents.handlers import common
from tl_mod_documents.handlers.reviews import (
    CloseReviewCycle,
    OpenReviewCycle,
    RecordReviewOutcome,
    ReviewerRequest,
    handle_close_review_cycle,
    handle_open_review_cycle,
    handle_record_review_outcome,
)
from tl_mod_documents.handlers.transmittals import (
    CreateTransmittal,
    IssueTransmittal,
    Recipient,
    RecordTransmittalResponse,
    handle_create_transmittal,
    handle_issue_transmittal,
    handle_record_transmittal_response,
)
from tl_mod_documents.names import DISCIPLINE_LIST
from tl_mod_engineering.handlers.standards import (
    AddCodeValue,
    RegisterCodeList,
    handle_add_code_value,
    handle_register_code_list,
)

EVENING = "2027-01-16T00:30"  # 19:30 on 01-15 in Toronto
MORNING = "2027-01-16T07:00"  # 02:00 on 01-16: the site and UTC agree
DAYS = pytest.mark.parametrize(
    ("moment", "day"), [(EVENING, "2027-01-15"), (MORNING, "2027-01-16")]
)


@contextmanager
def clock(moment: str) -> Iterator[None]:
    """It is ``moment`` (UTC) for the handlers and the reports."""
    chosen = datetime.fromisoformat(moment).replace(tzinfo=UTC)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(common, "utcnow", lambda: chosen)
        patch.setattr(reports, "utcnow", lambda: chosen)
        yield


def run(world: World, handler: Any, command: Any) -> Any:
    with open_uow(world.db) as uow:
        return handler(uow, command)


def payload(result: Any, event_type: str) -> dict[str, Any]:
    (found,) = [e.payload for e in result.events if e.event_type == event_type]
    return dict(found)


@pytest.fixture
def draft(world: World) -> World:
    """ISO-1234 registered with draft revision A and a PDF."""
    world.people("u", "ana")
    world.register()
    world.create_revision()
    world.attach("ISO-1234", "A")
    return world


def transmittal(world: World, **more: Any) -> str:
    """A draft transmittal of ISO-1234 A, which is issued on the way."""
    world.issue("ISO-1234", "A")
    made = run(
        world,
        handle_create_transmittal,
        CreateTransmittal(
            **BASE,
            subject="Isometrics to site",
            purpose="for_construction",
            recipients=[Recipient(name="Site")],
            revision_ids=[world.revision("ISO-1234", "A").id],
            **more,
        ),
    )
    return str(made.stream_id)


def open_review(world: World, due: str | None = None) -> Any:
    return run(
        world,
        handle_open_review_cycle,
        OpenReviewCycle(
            **BASE,
            revision_id=world.revision("ISO-1234", "A").id,
            reviewers=[ReviewerRequest(reviewer="user:ana")],
            due_date=due,
        ),
    )


@DAYS
def test_a_revision_is_dated_and_issued_on_the_site_day(
    world: World, moment: str, day: str
) -> None:
    world.people("u")
    world.register()
    with clock(moment):
        made = world.create_revision()
        world.attach("ISO-1234", "A")
        issued = world.issue("ISO-1234", "A")
    assert payload(made, "Revision.Defined")["revision_date"] == day
    assert payload(issued, "Revision.Issued")["issued_on"] == day


def test_the_date_a_controller_types_in_the_evening_is_judged_by_the_site(draft: World) -> None:
    with clock(EVENING):
        with pytest.raises(
            BackdatedError, match="2027-01-16 is in the future; today is 2027-01-15"
        ):
            draft.issue("ISO-1234", "A", issued_on="2027-01-16")
        with pytest.raises(BackdatedError, match=r"before today \(2027-01-15\); give the reason"):
            draft.issue("ISO-1234", "A", issued_on="2027-01-14")
        issued = draft.issue("ISO-1234", "A", issued_on="2027-01-15")
    found = payload(issued, "Revision.Issued")
    assert (found["issued_on"], found["date_reason"]) == ("2027-01-15", None)


@DAYS
def test_a_transmittal_is_issued_and_answered_on_the_site_day(
    draft: World, moment: str, day: str
) -> None:
    sent = transmittal(draft)
    with clock(moment):
        issued = run(draft, handle_issue_transmittal, IssueTransmittal(**BASE, stream_id=sent))
        answered = run(
            draft,
            handle_record_transmittal_response,
            RecordTransmittalResponse(**BASE, stream_id=sent, response_code="noted"),
        )
    assert payload(issued, "Transmittal.Issued")["issued_on"] == day
    assert payload(answered, "Transmittal.ResponseRecorded")["responded_on"] == day


@DAYS
def test_a_review_is_opened_answered_and_closed_on_the_site_day(
    draft: World, moment: str, day: str
) -> None:
    with clock(moment):
        opened = open_review(draft)
        answered = run(
            draft,
            handle_record_review_outcome,
            RecordReviewOutcome(
                **{**BASE, "actor": "user:ana"},
                review_cycle_id=opened.stream_id,
                outcome="approved",
            ),
        )
        closed = run(
            draft,
            handle_close_review_cycle,
            CloseReviewCycle(**BASE, review_cycle_id=opened.stream_id),
        )
    assert payload(opened, "ReviewCycle.Defined")["opened_on"] == day
    assert payload(answered, "ReviewCycle.OutcomeRecorded")["responded_on"] == day
    assert payload(closed, "ReviewCycle.Closed")["closed_on"] == day


@pytest.mark.parametrize(("moment", "days"), [("2027-01-16T04:59", []), ("2027-01-16T05:00", [1])])
def test_a_review_is_overdue_from_the_site_midnight(
    draft: World, moment: str, days: list[int]
) -> None:
    open_review(draft, due="2027-01-15")
    with clock(moment), open_uow(draft.db, readonly=True) as uow:
        late = reports.overdue_reviews(uow.conn(), PROJECT)
    assert [line.days_overdue for line in late] == days


@pytest.mark.parametrize(
    ("moment", "overdue"), [("2027-01-16T04:59", False), ("2027-01-16T05:00", True)]
)
def test_a_transmittal_is_overdue_from_the_site_midnight(
    draft: World, moment: str, overdue: bool
) -> None:
    sent = transmittal(draft, due_date="2027-01-15")
    with clock(EVENING):
        run(draft, handle_issue_transmittal, IssueTransmittal(**BASE, stream_id=sent))
    with clock(moment), open_uow(draft.db, readonly=True) as uow:
        (line,) = reports.transmittal_log(uow.conn(), PROJECT)
    assert line.overdue is overdue


@pytest.mark.parametrize(
    ("moment", "day"),
    [
        ("2027-07-16T03:59", "2027-07-15"),
        ("2027-07-16T04:00", "2027-07-16"),
        ("2027-03-14T04:59", "2027-03-13"),
        ("2027-03-14T05:00", "2027-03-14"),
        ("2027-03-15T04:00", "2027-03-15"),
        ("2027-11-07T03:59", "2027-11-06"),
        ("2027-11-07T04:00", "2027-11-07"),
        ("2027-11-08T05:00", "2027-11-08"),
    ],
)
def test_the_day_turns_at_site_midnight_in_summer_and_at_the_clock_changes(
    world: World, moment: str, day: str
) -> None:
    with clock(moment), open_uow(world.db, readonly=True) as uow:
        assert common.site_today(uow.conn(), PROJECT) == day


def test_a_project_has_its_own_zone(draft: World) -> None:
    with open_uow(draft.db) as uow:
        set_setting(
            uow,
            key="project.time_zone",
            layer=PROJECT,
            value="America/Vancouver",
            actor="user:ada",
            source="test",
            reason="t",
        )
    with clock("2027-07-16T06:30"):
        issued = draft.issue("ISO-1234", "A")
    assert payload(issued, "Revision.Issued")["issued_on"] == "2027-07-15"


def test_the_reports_of_a_project_with_no_records_answer_empty(world: World) -> None:
    with open_uow(world.db, readonly=True) as uow:
        assert reports.overdue_reviews(uow.conn(), "project:NOPE") == []
        assert reports.transmittal_log(uow.conn(), "project:NOPE") == []


PERTH_MORNING = "2027-01-15T17:30"  # 01:30 on 01-16 in Perth, still 01-15 in UTC


def perth(world: World) -> None:
    with open_uow(world.db) as uow:
        set_setting(
            uow, key="project.time_zone", layer=PROJECT, value="Australia/Perth",
            actor="user:ada", source="test", reason="t",
        )  # fmt: skip


def test_a_site_east_of_utc_is_a_day_ahead_in_its_morning(draft: World) -> None:
    perth(draft)
    with clock(PERTH_MORNING):
        issued = draft.issue("ISO-1234", "A", issued_on="2027-01-16")
    assert payload(issued, "Revision.Issued")["issued_on"] == "2027-01-16"


@pytest.mark.parametrize(
    ("moment", "today"), [(EVENING, "2027-01-15"), (PERTH_MORNING, "2027-01-15")]
)
def test_the_year_ahead_bound_counts_from_the_site_day(
    world: World, moment: str, today: str
) -> None:
    """366 days ahead of the site's day is the last one taken: a day more is refused in the
    words of the field check. In Perth the site's day is one past ``today`` (the UTC day)."""
    world.people("u")
    world.register()
    day = date.fromisoformat(today)
    if moment == PERTH_MORNING:
        perth(world)
        day += timedelta(days=1)
    last = (day + timedelta(days=366)).isoformat()
    past = (day + timedelta(days=367)).isoformat()
    with clock(moment):
        with pytest.raises(ValidationError, match=f"revision_date\n.*{past} is more than a year"):
            world.create_revision(revision_date=past)
        made = world.create_revision(revision_date=last)
    assert payload(made, "Revision.Defined")["revision_date"] == last


def test_the_year_ahead_bound_of_a_transmittal_and_a_review_is_the_site_day(
    draft: World,
) -> None:
    past = "2028-01-17"  # 367 days after 01-15, the site's day in the evening
    with clock(EVENING):
        with pytest.raises(ValidationError, match="due_date"):
            open_review(draft, due=past)
        with pytest.raises(ValidationError, match=r"reviewers\.0\.due_date"):
            run(
                draft,
                handle_open_review_cycle,
                OpenReviewCycle(
                    **BASE,
                    revision_id=draft.revision("ISO-1234", "A").id,
                    reviewers=[ReviewerRequest(reviewer="user:ana", due_date=past)],
                ),
            )
        with pytest.raises(ValidationError, match="due_date"):
            transmittal(draft, due_date=past)


@pytest.mark.parametrize(("moment", "taken"), [(EVENING, True), ("2027-01-16T05:00", False)])
def test_a_code_list_date_is_judged_on_the_site_day(world: World, moment: str, taken: bool) -> None:
    """The discipline ``PIP`` is in use up to 01-15: on the site's 15th it still is."""
    company = {**BASE, "scope": "company"}
    run(
        world,
        handle_register_code_list,
        RegisterCodeList(
            **company, code=DISCIPLINE_LIST, label="Disciplines", edition="co.acme.standards@1.0.0"
        ),
    )
    run(
        world,
        handle_add_code_value,
        AddCodeValue(
            **company,
            code_list=DISCIPLINE_LIST,
            code="PIP",
            label="Piping",
            effective_to="2027-01-15",
        ),
    )
    with clock(moment):
        if taken:
            world.register(discipline="PIP")
        else:
            with pytest.raises(InvalidDocumentTypeError, match="no longer in use"):
                world.register(discipline="PIP")
