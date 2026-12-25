"""Every quality event names its own stream in ``record_id`` (P2-TOOLS-PV2); an old event without
the slot still projects, and a create whose module event is refused leaves nothing behind."""

from __future__ import annotations

import json
from typing import Any

import pytest
from tl_adapters import _payload_check as pc
from tl_adapters.db import DbTarget, open_uow, rebuild_projections
from tl_core.ledger import NewEvent
from tl_core.util import new_ulid
from tl_mod_quality.names import CHECKLIST_TABLE, INSPECTION_TABLE, PUNCH_ITEM_TABLE
from tl_schema import catalog
from tl_testkit.quality.insp_world import IWP, QUESTIONS, SCOPE, InspWorld, answers

PREFIXES = ("Checklist.", "Inspection.", "PunchItem.")


def _walk(insp: InspWorld) -> None:
    """Every quality command once, or as often as its events need."""
    call = insp.call
    checklist = str(
        call("uma", "CreateChecklist", title="Pre-check", questions=QUESTIONS).stream_id
    )
    call("uma", "EditChecklist", checklist=checklist, title="Pre-check 2")
    call("sue", "PublishChecklist", checklist=checklist)
    revision = str(call("sue", "ReviseChecklist", checklist=checklist).stream_id)
    call("sue", "PublishChecklist", checklist=revision)  # retires the first
    call("sue", "RetireChecklist", checklist=revision)

    item = insp.scheduled()
    insp.recorded(item, answers=answers(q1="no"))  # raises a punch item
    call("sue", "VerifyInspection", inspection=item)
    call("uma", "ReinspectInspection", inspection=item)
    call("sue", "CancelInspection", inspection=insp.plan(), reason="moved")

    punch = insp.raise_item()
    call("uma", "EditPunchItem", punch_item=punch, subject="Guard loose")
    call("uma", "ClearPunchItem", punch_item=punch, note="fixed")
    call("rob", "VerifyPunchItem", punch_item=punch)
    call("sue", "ReopenPunchItem", punch_item=punch, reason="came off")
    call("sue", "VoidPunchItem", punch_item=punch, reason="duplicate")


def test_every_quality_event_names_its_own_stream(insp: InspWorld) -> None:
    _walk(insp)
    events = insp.rows("SELECT event_type, stream_id, payload FROM events ORDER BY seq")
    mine = [e for e in events if str(e["event_type"]).startswith(PREFIXES)]
    wrong = [
        e["event_type"]
        for e in mine
        if json.loads(str(e["payload"])).get("record_id") != e["stream_id"]
    ]
    assert not wrong
    declared = {t for t in catalog.event_types() if t.startswith(PREFIXES)}
    assert {e["event_type"] for e in mine} == declared


@pytest.mark.parametrize(
    ("refused", "command", "fields"),
    [
        ("PunchItem.Raised", "RaisePunchItem", {"subject": "Guard missing"}),
        ("Checklist.Created", "CreateChecklist", {"title": "Pre-check", "questions": QUESTIONS}),
        ("Inspection.Planned", "PlanInspection", {"title": "Flange", "point": "hold"}),
    ],
)
def test_a_create_whose_module_event_is_refused_leaves_no_record(
    insp: InspWorld,
    monkeypatch: pytest.MonkeyPatch,
    refused: str,
    command: str,
    fields: dict[str, Any],
) -> None:
    if command == "PlanInspection":
        fields = {**fields, "subject_id": insp.record(IWP, "IWP-1")}
    before = (insp.count(), insp.count("cur_core_record"))
    monkeypatch.setenv("TL_PAYLOAD_VALIDATION", "enforce")
    monkeypatch.setattr(pc, "check", lambda t, v, p: [("x", "refused")] if t == refused else [])
    with pytest.raises(pc.PayloadInvalid, match=refused):
        insp.call("uma", command, **fields)
    assert (insp.count(), insp.count("cur_core_record")) == before


def _old_form(db: DbTarget, record_type: str, key: str, event_type: str, payload: Any) -> str:
    """A record written as before PV2: the module event has no ``record_id``."""
    stream = new_ulid()
    envelope = {
        "record_type": record_type,
        "key": key,
        "title": key,
        "description": None,
        "psets": {},
    }
    with open_uow(db) as uow:
        uow.append(
            stream_id=stream,
            stream_type=record_type,
            scope=SCOPE,
            expected_version=0,
            events=[
                NewEvent(event_type="Record.Created", payload=envelope),
                NewEvent(event_type=event_type, payload={**payload, "feed_policy": "none"}),
            ],
            actor="user:uma",
            source="test",
            correlation_id=new_ulid(),
        )
    return stream


def test_old_events_without_record_id_rebuild(
    insp: InspWorld, db: DbTarget, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TL_PAYLOAD_VALIDATION", "off")  # the old form is what is under test
    punch = _old_form(
        db, "quality.PunchItem", "P123-PUN-0901", "PunchItem.Raised",
        {"raised_by": "user:uma", "category": "A"},
    )  # fmt: skip
    checklist = _old_form(
        db, "quality.Checklist", "P123-CHK-0901", "Checklist.Created",
        {"questions": QUESTIONS, "question_count": 3, "version": 1},
    )  # fmt: skip
    inspection = _old_form(
        db, "quality.Inspection", "P123-INS-0901", "Inspection.Planned",
        {"point": "hold", "subject_id": None},
    )  # fmt: skip
    wanted = {PUNCH_ITEM_TABLE: punch, CHECKLIST_TABLE: checklist, INSPECTION_TABLE: inspection}

    def rows() -> list[list[dict[str, Any]]]:
        return [insp.rows(f"SELECT * FROM {t} ORDER BY id") for t in wanted]

    before = rows()
    assert [[r["id"] for r in found] for found in before] == [[i] for i in wanted.values()]
    rebuild_projections(db)
    assert rows() == before
