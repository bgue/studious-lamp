"""The read views of assignments (P2-RT1 S4): order, filters, the window, totals before the limit,
``my_work_today``, the statement bound, and an assignment hidden with its traveler (real filter)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from tl_adapters.db import DbTarget, open_uow
from tl_core import confidentiality as cf
from tl_mod_assign import views
from tl_mod_assign.testing import RtWorld
from tl_mod_assign.walk_world import (
    MAY_READ_SECRET,
    MISSING_KEY,
    READERS,
    SECRET_WORD,
    WalkWorld,
    count_statements,
)
from tl_testkit.quality.punch_world import SCOPE


@pytest.fixture
def walk(db: DbTarget, monkeypatch: pytest.MonkeyPatch) -> WalkWorld:
    w = WalkWorld(db)
    w.people()
    w.editions()
    w.build()
    w.classify(monkeypatch)
    return w


def key_of(world: RtWorld, record: str) -> str:
    return str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=record))


def read(world: RtWorld, fn: Callable[..., Any], *args: Any, **kw: Any) -> Any:
    with open_uow(world.db, readonly=True) as uow:
        return fn(uow.conn(), SCOPE, *args, **kw)


def offer(
    world: RtWorld,
    lines: list[dict[str, Any]],
    *,
    to: str = "rob",
    start: str = "2026-12-02",
    end: str = "2026-12-03",
    **more: Any,
) -> str:
    made = world.call(
        "uma",
        "OfferAssignment",
        assignee_id=f"user:{to}",
        window_start=start,
        window_end=end,
        lines=lines,
        **more,
    )
    return str(made.stream_id)


WORK = [{"kind": "work", "text": "Sweep the deck"}]


def step_line(traveler: str, key: str) -> dict[str, Any]:
    return {"kind": "step", "traveler_id": traveler, "step_key": key}


def confirmed(world: RtWorld, assignment: str) -> None:
    world.call("rob", "AcceptAssignment", assignment_id=assignment)
    world.call("rob", "MarkAssignmentDone", assignment_id=assignment)
    world.call("con", "ConfirmAssignment", assignment_id=assignment, seen=[])


# --- the list ------------------------------------------------------------------------------------


def test_the_list_is_ordered_by_key_and_counts_before_the_limit(world: RtWorld) -> None:
    made = [offer(world, WORK, to=who) for who in ("rob", "ria", "rob")]
    keys = sorted(key_of(world, m) for m in made)
    page = read(world, views.assignment_list)
    assert [r.key for r in page.rows] == keys and page.total == 3
    short = read(world, views.assignment_list, limit=2)
    assert [r.key for r in short.rows] == keys[:2] and short.total == 3
    assert len(read(world, views.assignment_list, limit=0).rows) == 1
    assert len(read(world, views.assignment_list, limit=10**9).rows) == 3


def test_the_limit_is_clamped_to_the_cap(world: RtWorld, monkeypatch: pytest.MonkeyPatch) -> None:
    for _ in range(3):
        offer(world, WORK)
    monkeypatch.setattr(views, "MAX_LIMIT", 2)
    page = read(world, views.assignment_list, limit=500)
    assert len(page.rows) == 2 and page.total == 3


def test_the_list_filters_by_state_by_assignee_and_by_day(world: RtWorld) -> None:
    early = offer(world, WORK, start="2026-12-01", end="2026-12-02")
    late = offer(world, WORK, to="ria", start="2026-12-05", end="2026-12-06")
    world.call("rob", "AcceptAssignment", assignment_id=early)
    assert [r.id for r in read(world, views.assignment_list, state="Accepted").rows] == [early]
    assert [r.id for r in read(world, views.assignment_list, state="Offered").rows] == [late]
    assert read(world, views.assignment_list, state="Done").total == 0
    assert [r.id for r in read(world, views.assignment_list, assignee_id="user:ria").rows] == [late]
    on = {
        day: [r.id for r in read(world, views.assignment_list, on=day).rows]
        for day in (
            "2026-11-30",
            "2026-12-01",
            "2026-12-02",
            "2026-12-03",
            "2026-12-05",
            "2026-12-06",
        )
    }
    assert on == {
        "2026-11-30": [],
        "2026-12-01": [early],
        "2026-12-02": [early],
        "2026-12-03": [],
        "2026-12-05": [late],
        "2026-12-06": [late],
    }
    with pytest.raises(ValueError, match="unknown assignment state"):
        read(world, views.assignment_list, state="Dancing")
    for bad in ("tomorrow", "2026-13-01", ""):
        with pytest.raises(ValueError, match="YYYY-MM-DD"):
            read(world, views.assignment_list, on=bad)


def test_a_row_names_the_traveler_and_counts_the_lines(world: RtWorld) -> None:
    traveler = world.traveler()
    made = offer(
        world,
        [step_line(traveler, "formwork"), step_line(traveler, "rebar"), WORK[0]],
        shift="day",
        place="Bay 4",
    )
    (row,) = read(world, views.assignment_list).rows
    assert row.id == made and "-ASG-" in row.key and row.state == "Offered"
    assert row.traveler_key == key_of(world, traveler) and row.lines_total == 3
    assert (row.assignee_id, row.window_start, row.window_end) == (
        "user:rob",
        "2026-12-02",
        "2026-12-03",
    )
    assert (row.shift, row.place) == ("day", "Bay 4")
    plain = offer(world, WORK)
    rows = {r.id: r for r in read(world, views.assignment_list).rows}
    assert rows[plain].traveler_key is None and rows[plain].lines_total == 1


# --- the detail ----------------------------------------------------------------------------------


def test_the_detail_gives_the_lines_with_the_effective_state_of_each_step(world: RtWorld) -> None:
    traveler = world.traveler()
    work = {"kind": "work", "text": "Clean the bay", "qty": "2", "unit": "h"}
    made = offer(world, [step_line(traveler, "formwork"), step_line(traveler, "rebar"), work])
    key = key_of(world, made)
    detail = read(world, views.assignment_detail, key)
    assert detail.offered_by == "user:uma" and detail.accepted_at is None
    assert detail.confirmed_by is None and detail.cancel_reason is None
    assert [
        (line.line_no, line.kind, line.step_key, line.step_name, line.step_state)
        for line in detail.lines
    ] == [
        (1, "step", "formwork", "Formwork", "ready"),
        (2, "step", "rebar", "Reinforcement", "ready"),
        (3, "work", None, None, None),
    ]
    assert (
        detail.lines[0].traveler_key == key_of(world, traveler)
        and detail.lines[2].traveler_key is None
    )
    assert (detail.lines[2].text, detail.lines[2].qty, detail.lines[2].unit) == (
        "Clean the bay",
        "2",
        "h",
    )
    world.call("rob", "AcceptAssignment", assignment_id=made)
    world.step("rob", traveler, "formwork", assignment_id=made)
    world.step("rob", traveler, "rebar", assignment_id=made)
    world.call("rob", "MarkAssignmentDone", assignment_id=made)
    after = read(world, views.assignment_detail, key)
    assert after.row.state == "Done" and after.accepted_at and after.done_at
    assert [line.step_state for line in after.lines][:2] == ["done", "done"]
    seen = [
        {
            "traveler_id": traveler,
            "step_key": k,
            "attempt": 1,
            "seen_fact_event_ids": world.fact_ids(traveler, k),
        }
        for k in ("formwork", "rebar")
    ]
    world.call("con", "ConfirmAssignment", assignment_id=made, seen=seen)
    last = read(world, views.assignment_detail, key)
    assert last.row.state == "Confirmed" and last.confirmed_by == "user:con" and last.confirmed_at
    assert [line.step_state for line in last.lines][:2] == ["confirmed", "confirmed"]
    assert last.version > after.version > detail.version


def test_a_cancelled_assignment_shows_its_reason(world: RtWorld) -> None:
    made = offer(world, WORK)
    world.call("uma", "CancelAssignment", assignment_id=made, reason="Plan changed")
    detail = read(world, views.assignment_detail, key_of(world, made))
    assert detail.row.state == "Cancelled" and detail.cancel_reason == "Plan changed"


def test_another_project_and_a_missing_key_answer_none(world: RtWorld) -> None:
    made = offer(world, WORK)
    key = key_of(world, made)
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        assert views.assignment_detail(conn, "project:P999", key) is None
        assert views.assignment_detail(conn, SCOPE, "P123-ASG-9999") is None
        assert views.assignment_list(conn, "project:P999").total == 0
        assert views.my_work_today(conn, "project:P999", "user:rob", "2026-12-02") == []
        assert views.assignment_detail(conn, SCOPE, key) is not None


# --- my work today -------------------------------------------------------------------------------


def test_my_work_today_is_the_open_work_whose_window_holds_the_day(world: RtWorld) -> None:
    traveler = world.traveler()
    later = offer(world, WORK, start="2026-12-02", end="2026-12-04")
    first = offer(world, [step_line(traveler, "formwork")], start="2026-12-01", end="2026-12-03")
    same = offer(world, WORK, start="2026-12-02", end="2026-12-02")
    cancelled = offer(world, WORK)
    world.call("uma", "CancelAssignment", assignment_id=cancelled, reason="No")
    done = offer(world, WORK)
    confirmed(world, done)
    other = offer(world, WORK, to="ria")
    outside = offer(world, WORK, start="2026-12-05", end="2026-12-06")
    world.call("rob", "AcceptAssignment", assignment_id=later)
    mine = read(world, views.my_work_today, "user:rob", "2026-12-02")
    by_start = sorted(
        [(first, "2026-12-01"), (later, "2026-12-02"), (same, "2026-12-02")],
        key=lambda p: (p[1], key_of(world, p[0])),
    )
    assert [d.row.id for d in mine] == [p[0] for p in by_start]
    assert {d.row.state for d in mine} == {"Offered", "Accepted"}
    assert all(other != d.row.id and outside != d.row.id for d in mine)
    assert mine[0].lines[0].step_state == "ready" and mine[0].row.traveler_key is not None
    assert read(world, views.my_work_today, "user:ria", "2026-12-02")[0].row.id == other
    assert read(world, views.my_work_today, "user:rob", "2026-12-06")[0].row.id == outside
    assert read(world, views.my_work_today, "user:rob", "2026-11-30") == []
    for bad in ("today", "2026-02-30"):
        with pytest.raises(ValueError, match="YYYY-MM-DD"):
            read(world, views.my_work_today, "user:rob", bad)


def test_a_done_assignment_is_still_open_work_until_it_is_confirmed(world: RtWorld) -> None:
    made = offer(world, WORK)
    world.call("rob", "AcceptAssignment", assignment_id=made)
    world.call("rob", "MarkAssignmentDone", assignment_id=made)
    (found,) = read(world, views.my_work_today, "user:rob", "2026-12-03")
    assert found.row.id == made and found.row.state == "Done"
    world.call("con", "ConfirmAssignment", assignment_id=made, seen=[])
    assert read(world, views.my_work_today, "user:rob", "2026-12-03") == []


# --- the statement bound -------------------------------------------------------------------------


def test_a_call_asks_a_fixed_number_of_statements_whatever_the_page(world: RtWorld) -> None:
    for _ in range(4):
        offer(world, [step_line(world.traveler(), "formwork")])
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        with count_statements(conn) as seen:
            page = views.assignment_list(conn, SCOPE)
        assert len(page.rows) == 4 and len(seen) <= 5
        with count_statements(conn) as seen:
            views.assignment_detail(conn, SCOPE, page.rows[0].key)
        assert len(seen) <= 5
        with count_statements(conn) as seen:
            found = views.my_work_today(conn, SCOPE, "user:rob", "2026-12-02")
        assert len(found) == 4 and len(seen) <= 5


# --- hidden with its traveler (the real filter) --------------------------------------------------


def test_an_assignment_on_a_restricted_traveler_is_read_by_the_readers_who_may_read_it(
    walk: WalkWorld,
) -> None:
    secret_key = key_of(walk, walk.secret_assignment)
    open_key = key_of(walk, walk.open_assignment)
    for reader in READERS:
        may = reader in MAY_READ_SECRET
        page = walk.read(reader, views.assignment_list)
        assert [r.key for r in page.rows] == sorted([open_key, secret_key] if may else [open_key])
        assert page.total == len(page.rows)
        assert (walk.read(reader, views.assignment_detail, secret_key) is not None) is may
        assert walk.read(reader, views.assignment_detail, open_key) is not None
        today = walk.read(reader, views.my_work_today, "user:rob", "2026-12-02")
        assert {d.row.key for d in today} == ({open_key, secret_key} if may else {open_key})


@pytest.mark.parametrize("reader", [r for r in READERS if r not in MAY_READ_SECRET])
def test_a_hidden_assignment_answers_as_a_missing_one_on_every_read(
    walk: WalkWorld, reader: str
) -> None:
    secret_key = key_of(walk, walk.secret_assignment)
    assert (
        walk.read(reader, views.assignment_detail, secret_key)
        == walk.read(reader, views.assignment_detail, "P123-ASG-9999")
        is None
    )
    page = walk.read(reader, views.assignment_list)
    for text in (
        repr(page),
        repr(walk.read(reader, views.my_work_today, "user:rob", "2026-12-02")),
    ):
        assert SECRET_WORD not in text and walk.secret_traveler not in text
        assert walk.secret_assignment not in text and secret_key not in text
        assert key_of(walk, walk.secret_traveler) not in text
    assert walk.read(reader, views.assignment_list, state="Offered").total == 1
    assert walk.read(reader, views.assignment_list, assignee_id="user:rob").total == 1
    assert walk.read(reader, views.assignment_list, on="2026-12-02").total == 1
    assert walk.read(reader, views.assignment_list, limit=1).total == 1


def test_an_assignment_with_no_traveler_is_its_own_subject_at_the_lowest_class(
    walk: WalkWorld,
) -> None:
    made = offer(walk, WORK)
    key = key_of(walk, made)
    for reader in READERS:
        assert walk.read(reader, views.assignment_detail, key) is not None, reader
    cf_viewer = cf.Viewer(actor="user:nobody", level=0, account="user:nobody")
    with open_uow(walk.db, readonly=True) as uow:
        assert views.assignment_detail(uow.conn(), SCOPE, key, viewer=cf_viewer) is not None
        assert views.assignment_detail(uow.conn(), SCOPE, MISSING_KEY, viewer=cf_viewer) is None


def test_the_total_and_the_page_agree_for_a_reader_who_hides_some(walk: WalkWorld) -> None:
    for _ in range(3):  # three more open assignments after the hidden one, by key
        offer(walk, WORK)
    page = walk.read("user", views.assignment_list, limit=2)
    assert (len(page.rows), page.total) == (2, 4)  # the hidden one: not counted, no gap
    full = walk.read("user", views.assignment_list)
    assert page.rows == full.rows[:2] and full.total == 4
    assert walk.read("controller", views.assignment_list).total == 5
