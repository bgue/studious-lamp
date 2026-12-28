"""A gate as the last open step completes a register item's traveler (P2-QUAL G2). A weld with no
post-weld heat treatment and no radiography ends in its visual hold."""

from __future__ import annotations

from collections.abc import Callable, Iterator

import pytest
from tl_adapters.db import DbTarget, rebuild_projections
from tl_mod_route import errors as route_errors
from tl_testkit.quality.insp_world import QUESTIONS, answers

from .s4b_world import Views, pack_text, views_world

WELD_FORM = "        evidence: {form: weld-record, version: 1}\n"


@pytest.fixture
def views(new_db: Callable[[], DbTarget], schema_dir: object) -> Iterator[Views]:
    with views_world(new_db(), pack_text(**{WELD_FORM: ""})) as made:
        yield made


def record_hold(views: Views, inspection: str, q1: str) -> None:
    made = views.call("CreateChecklist", title="Visual", questions=QUESTIONS)
    views.call("PublishChecklist", who="ada", checklist=str(made.stream_id))
    views.call(
        "ScheduleInspection",
        inspection=inspection,
        checklist=str(made.stream_id),
        scheduled_for="2026-12-01",
        inspector="M. Okafor",
    )
    views.call("RecordInspectionResult", inspection=inspection, answers=answers(q1=q1))


def status(views: Views, traveler: str) -> str:
    found = views.scalar("SELECT status FROM cur_core_record WHERE id = :i", i=traveler)
    return str(found or "Open")


@pytest.mark.parametrize("reinspected", [False, True])
@pytest.mark.parametrize("pwht", [False, True], ids=["last", "middle"])
def test_a_verified_hold_completes_the_weld_only_when_it_is_last(
    views: Views, pwht: bool, reinspected: bool
) -> None:
    traveler = views.traveler(views.weld(pwht_required=pwht))
    views.confirm_step(traveler, "fitup")
    views.confirm_step(traveler, "weld")
    (planned,) = views.inspections(traveler)
    inspection = str(planned["id"])
    if reinspected:
        record_hold(views, inspection, "no")
        views.call("VerifyInspection", who="ada", inspection=inspection)
        assert status(views, traveler) == "In progress"
        made = views.call("ReinspectInspection", inspection=inspection)
        inspection = str(made.stream_id)
    record_hold(views, inspection, "yes")
    views.call("VerifyInspection", who="ada", inspection=inspection)
    wanted = "In progress" if pwht else "Complete"
    assert status(views, traveler) == wanted
    rebuild_projections(views.db)
    assert status(views, traveler) == wanted
    if pwht:
        return
    events = views.scalar("SELECT COUNT(*) FROM events")
    with pytest.raises(route_errors.RouteStateError) as caught:
        views.call("VoidTraveler", who="ada", traveler_id=traveler, reason="no")
    assert str(caught.value) == route_errors.MSG_TRAVELER_STATE
    assert views.scalar("SELECT COUNT(*) FROM events") == events
