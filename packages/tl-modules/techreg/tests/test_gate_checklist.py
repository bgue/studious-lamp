"""A register item's gate takes only the checklist its step names by code (P2-QUAL G3): the
`cs-butt-weld` visual hold, `weld-visual`."""

from __future__ import annotations

from collections.abc import Callable, Iterator

import pytest
from tl_adapters.db import DbTarget
from tl_mod_quality.errors import InspectionRuleError
from tl_mod_quality.handlers.inspection import MSG_GATE_CHECKLIST
from tl_testkit.quality.insp_world import QUESTIONS, answers

from .s4b_world import Views, pack_text, views_world

WELD_FORM = "        evidence: {form: weld-record, version: 1}\n"


@pytest.fixture
def views(new_db: Callable[[], DbTarget], schema_dir: object) -> Iterator[Views]:
    with views_world(new_db(), pack_text(**{WELD_FORM: ""})) as made:
        yield made


def plain(views: Views, code: str | None = None) -> str:
    more = {} if code is None else {"code": code}
    made = views.call("CreateChecklist", title="Other", questions=QUESTIONS, **more)
    views.call("PublishChecklist", who="ada", checklist=str(made.stream_id))
    return str(made.stream_id)


def schedule(views: Views, inspection: str, checklist: str) -> None:
    views.call(
        "ScheduleInspection",
        inspection=inspection,
        checklist=checklist,
        scheduled_for="2026-12-01",
        inspector="M. Okafor",
    )


def refused(views: Views, inspection: str, checklist: str) -> None:
    events = views.scalar("SELECT COUNT(*) FROM events")
    with pytest.raises(InspectionRuleError) as caught:
        schedule(views, inspection, checklist)
    assert str(caught.value) == MSG_GATE_CHECKLIST + "weld-visual"
    assert views.scalar("SELECT COUNT(*) FROM events") == events


@pytest.mark.parametrize("reinspected", [False, True])
def test_a_register_item_gate_takes_only_the_named_code(views: Views, reinspected: bool) -> None:
    traveler = views.traveler(views.weld(pwht_required=False))
    views.confirm_step(traveler, "fitup")
    views.confirm_step(traveler, "weld")
    (planned,) = views.inspections(traveler)
    inspection = str(planned["id"])
    if reinspected:
        schedule(views, inspection, views.coded_checklist("weld-visual"))
        views.call("RecordInspectionResult", inspection=inspection, answers=answers(q1="no"))
        views.call("VerifyInspection", who="ada", inspection=inspection)
        inspection = str(views.call("ReinspectInspection", inspection=inspection).stream_id)
    refused(views, inspection, plain(views, "pre-pour-hold"))
    refused(views, inspection, plain(views))
    schedule(views, inspection, views.coded_checklist("weld-visual"))
