"""V3-FH (owner D45): a form's draft events stay with their author after submit.

The V3-FG probe: uma saves EARLY-A, re-saves EARLY-B, submits FINAL. Before the fix every reader of
the submitted form also read its ``DraftSaved`` and ``DraftDiscarded`` events, with the earlier
answers in clear. Now the author alone reads them, on every read that serves a person or an agent;
the ``system`` viewer reads all. To the others the events look as if never recorded.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.insights.activity import record_activity
from tl_core.integration.visibility import event_hidden
from tl_core.intent import redact_for_viewer
from tl_core.ledger.types import Event
from tl_core.services import queries
from tl_core.webhooks.rows import OutboxRow

_FORMS_TESTS = str(Path(__file__).resolve().parents[2] / "packages/tl-modules/forms/tests")
if _FORMS_TESTS not in sys.path:
    sys.path.insert(0, _FORMS_TESTS)

from forms_world import World, answer  # noqa: E402


@pytest.fixture
def world(db: Any) -> World:
    w = World(db)
    w.people()
    return w


DRAFTS = cf.DRAFT_EVENT_TYPES
AUTHOR = cf.Viewer(actor="user:uma", level=0, account="user:uma")
SYSTEM = cf.Viewer(actor="system", level=1, system=True)
STRANGERS = {
    "level-0 person": cf.Viewer(actor="user:rob", level=0, account="user:rob"),
    "higher class": cf.Viewer(actor="user:dora", level=1, account="user:dora"),
    "admin": cf.Viewer(actor="user:ada", level=1, account="user:ada"),
    "agent": cf.Viewer(actor="agent:bot", level=0, account=""),
    "nobody": cf.LOWEST,
}


def story(world: World) -> str:
    """uma saves EARLY-A, re-saves EARLY-B, discards nothing, submits FINAL: the submission id."""
    tpl = world.template()
    first = world.save("uma", tpl, answers=[answer("topic", "EARLY-A")])
    draft = str(first.stream_id)
    world.save("uma", draft_id=draft, answers=[answer("topic", "EARLY-B")])
    world.submit("uma", draft_id=draft, answers=[answer("topic", "FINAL")])
    return draft


def stream(world: World, record: str) -> list[Event]:
    with open_uow(world.db, readonly=True) as uow:
        return uow.ledger.read_stream(record)


def kinds(events: list[Event]) -> list[str]:
    return [e.event_type for e in events]


def dump(events: list[Event]) -> str:
    return json.dumps([e.model_dump(mode="json") for e in events], sort_keys=True)


def history(world: World, record: str, viewer: cf.Viewer) -> list[Event]:
    with open_uow(world.db, readonly=True) as uow, cf.use_viewer(viewer):
        return queries.record_history(uow, record)


def test_the_story_records_the_draft_events(world: World) -> None:
    draft = story(world)
    assert len([k for k in kinds(stream(world, draft)) if k in DRAFTS]) >= 2


def test_the_author_reads_all_events_before_and_after_submit(world: World) -> None:
    draft = story(world)
    every = stream(world, draft)
    assert kinds(history(world, draft, AUTHOR)) == kinds(every)
    assert "EARLY-A" in json.dumps([e.payload for e in history(world, draft, AUTHOR)])
    with open_uow(world.db, readonly=True) as uow, cf.system_view():
        assert kinds(queries.record_history(uow, draft)) == kinds(every)


@pytest.mark.parametrize("name", list(STRANGERS))
def test_history_of_a_submitted_form_has_no_draft_event(world: World, name: str) -> None:
    draft = story(world)
    every = stream(world, draft)
    seen = history(world, draft, STRANGERS[name])
    assert seen, name  # the submitted form itself is still readable
    assert kinds(seen) == [k for k in kinds(every) if k not in DRAFTS]
    assert "EARLY" not in json.dumps([e.payload for e in seen])


@pytest.mark.parametrize("name", list(STRANGERS))
def test_filter_events_equals_a_ledger_where_the_drafts_never_happened(
    world: World, name: str
) -> None:
    draft = story(world)
    every = stream(world, draft)
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        kept = redact_for_viewer(conn, cf.filter_events(conn, every, STRANGERS[name]))
        expected = redact_for_viewer(
            conn,
            cf.filter_events(
                conn, [e for e in every if e.event_type not in DRAFTS], STRANGERS[name]
            ),
        )
    assert dump(kept) == dump(expected)
    assert kept
    # the author's view of the same list holds the drafts
    with open_uow(world.db, readonly=True) as uow:
        mine = cf.filter_events(uow.conn(), every, AUTHOR)
        assert kinds(mine) == kinds(every)


@pytest.mark.parametrize("name", list(STRANGERS))
def test_the_activity_tab_has_no_draft_event(world: World, name: str) -> None:
    draft = story(world)
    with open_uow(world.db, readonly=True) as uow, cf.use_viewer(STRANGERS[name]):
        page = record_activity(uow, draft)
    got = [r.event.event_type for r in page.rows]
    assert got, name
    assert not set(got) & DRAFTS
    assert "EARLY" not in json.dumps([r.event.payload for r in page.rows])
    with open_uow(world.db, readonly=True) as uow, cf.use_viewer(AUTHOR):
        mine = [r.event.event_type for r in record_activity(uow, draft).rows]
    assert set(mine) & DRAFTS


def test_a_page_of_activity_is_full_of_visible_events(world: World) -> None:
    tpl = world.template()
    first = str(world.save("uma", tpl, answers=[answer("topic", "EARLY-A")]).stream_id)
    for i in range(5):
        world.save("uma", draft_id=first, answers=[answer("topic", f"EARLY-{i}")])
    world.submit("uma", draft_id=first, answers=[answer("topic", "FINAL")])
    with open_uow(world.db, readonly=True) as uow, cf.use_viewer(STRANGERS["level-0 person"]):
        page = record_activity(uow, first, limit=2)
    assert len(page.rows) == 2  # not cut short by the six draft events newer than the first
    assert not {r.event.event_type for r in page.rows} & DRAFTS


def test_the_lake_and_feed_paths_hide_the_rows(world: World) -> None:
    draft = story(world)
    with open_uow(world.db, readonly=True) as uow:
        rows = [
            dict(r)
            for r in uow.conn()
            .execute(
                text(
                    "SELECT event_id, stream_id, stream_type, event_type, payload FROM events "
                    "WHERE stream_id = :s ORDER BY seq"
                ),
                {"s": draft},
            )
            .mappings()
        ]
        wanted = {r["event_id"] for r in rows if r["event_type"] in DRAFTS}
        assert wanted
        assert cf.hidden_row_ids(uow.conn(), rows, cf.LOWEST) >= wanted
        assert not cf.hidden_row_ids(uow.conn(), rows, SYSTEM)
        assert not cf.hidden_row_ids(uow.conn(), rows, AUTHOR) & wanted
        for name, viewer in STRANGERS.items():
            assert cf.hidden_row_ids(uow.conn(), rows, viewer) >= wanted, name


def test_an_automation_does_not_see_the_draft_events(world: World) -> None:
    draft = story(world)
    with open_uow(world.db, readonly=True) as uow:
        outbox = [
            OutboxRow(**{k: v for k, v in m.items() if k in OutboxRow.__dataclass_fields__})
            for m in uow.conn()
            .execute(
                text("SELECT * FROM outbox_events WHERE stream_id = :s ORDER BY seq"), {"s": draft}
            )
            .mappings()
        ]
        for row in outbox:
            for name, viewer in STRANGERS.items():
                assert event_hidden(uow.conn(), row, viewer) == (row.event_type in DRAFTS), name
            assert not event_hidden(uow.conn(), row, SYSTEM)


@pytest.mark.parametrize("name", list(STRANGERS))
def test_a_discarded_draft_leaves_no_event_for_anyone_but_its_author(
    world: World, name: str
) -> None:
    tpl = world.template()
    gone = str(world.save("uma", tpl, answers=[answer("topic", "EARLY-X")]).stream_id)
    world.call("uma", "DiscardFormDraft", submission_id=gone)
    every = stream(world, gone)
    assert "Submission.DraftDiscarded" in kinds(every)
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        mine = cf.filter_events(conn, every, AUTHOR)
        assert kinds(mine) == kinds(every)
        assert not {e.event_type for e in cf.filter_events(conn, every, STRANGERS[name])} & DRAFTS
        rows = [
            {
                "event_id": e.event_id,
                "stream_id": e.stream_id,
                "stream_type": e.stream_type,
                "event_type": e.event_type,
                "payload": e.payload,
            }
            for e in every
        ]
        hidden = cf.hidden_row_ids(conn, rows, STRANGERS[name])
        assert {e.event_id for e in every if e.event_type in DRAFTS} <= hidden
