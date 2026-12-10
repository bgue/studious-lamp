"""The certification reads: order, filters, scope, count, next number, paging."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from test_certification_projector import certify
from tl_adapters.db import open_uow
from tl_mod_schedule import registry
from tl_mod_schedule.handlers.schedules import DefineSchedule, handle_define_schedule
from tl_mod_schedule.registry import CertificationRow
from tl_mod_schedule.testing import BASE, PROJECT, ScheduleWorld

OTHER = "project:P999"


def _read[T](world: ScheduleWorld, fn: Callable[..., T], *args: Any, **kw: Any) -> T:
    with open_uow(world.db, readonly=True) as uow:
        return fn(uow.conn(), *args, **kw)


def _define_elsewhere(world: ScheduleWorld, code: str) -> str:
    with open_uow(world.db) as uow:
        made = handle_define_schedule(
            uow,
            DefineSchedule(**{**BASE, "scope": OTHER, "code": code, "name": code}),
        )
    return made.stream_id


def _seed(world: ScheduleWorld) -> None:
    """MAIN: 1 baseline, 2 update, 3 update, 4 recovery; ALPHA: 1 update; OTHER scope: MAIN 1, 2."""
    world.define("MAIN")
    world.define("ALPHA")
    foreign = _define_elsewhere(world, "MAIN")
    for number, kind in ((1, "baseline"), (2, "update"), (3, "update"), (4, "recovery")):
        certify(world, "MAIN", number, kind)
    certify(world, "ALPHA", 1, "update")
    certify(world, "MAIN", 1, "baseline", scope=OTHER, schedule_id=foreign)
    certify(world, "MAIN", 2, "update", scope=OTHER, schedule_id=foreign)


def _ids(rows: list[CertificationRow]) -> list[tuple[str, str, int]]:
    return [(r.schedule_code, r.kind, r.number) for r in rows]


def test_a_row_carries_every_field(world: ScheduleWorld) -> None:
    world.define()
    certify(world, number=1, kind="baseline", note="first")
    schedule = world.schedule()
    row = _read(world, registry.get_certification, schedule.id, 1)
    assert row is not None
    assert (row.scope, row.key, row.schedule_id, row.schedule_code) == (
        PROJECT,
        "MAIN#C1",
        schedule.id,
        "MAIN",
    )
    assert (row.number, row.snapshot_number, row.kind, row.note) == (1, 1, "baseline", "first")
    assert (row.certified_by, row.data_date) == ("user:u", "2026-10-12T08:00")
    assert (row.source_sha256, row.typed_sha256) == ("a" * 64, "b" * 64)
    assert row.certified_at and row.snapshot_id and row.id
    assert _read(world, registry.get_certification, schedule.id, 2) is None


def test_certifications_of_is_number_ascending_across_kinds(world: ScheduleWorld) -> None:
    _seed(world)
    rows = _read(world, registry.certifications_of, world.schedule("MAIN").id)
    assert [(r.number, r.kind) for r in rows] == [
        (1, "baseline"),
        (2, "update"),
        (3, "update"),
        (4, "recovery"),
    ]
    assert {r.scope for r in rows} == {PROJECT}


def test_list_orders_by_code_kind_then_number_descending(world: ScheduleWorld) -> None:
    _seed(world)
    rows = _read(world, registry.list_certifications, PROJECT)
    assert _ids(rows) == [
        ("ALPHA", "update", 1),
        ("MAIN", "baseline", 1),
        ("MAIN", "recovery", 4),
        ("MAIN", "update", 3),
        ("MAIN", "update", 2),
    ]


def test_list_filters_by_kind_and_by_schedule(world: ScheduleWorld) -> None:
    _seed(world)
    main = world.schedule("MAIN").id
    by_kind = _read(world, registry.list_certifications, PROJECT, kind="update")
    assert _ids(by_kind) == [("ALPHA", "update", 1), ("MAIN", "update", 3), ("MAIN", "update", 2)]
    by_schedule = _read(world, registry.list_certifications, PROJECT, schedule_id=main)
    assert {r.schedule_code for r in by_schedule} == {"MAIN"} and len(by_schedule) == 4
    both = _read(world, registry.list_certifications, PROJECT, schedule_id=main, kind="update")
    assert _ids(both) == [("MAIN", "update", 3), ("MAIN", "update", 2)]
    none = _read(world, registry.list_certifications, PROJECT, kind="nothing")
    assert none == []


def test_list_never_returns_another_scopes_row(world: ScheduleWorld) -> None:
    _seed(world)
    mine = _read(world, registry.list_certifications, PROJECT)
    theirs = _read(world, registry.list_certifications, OTHER)
    assert {r.scope for r in mine} == {PROJECT} and len(mine) == 5
    assert {r.scope for r in theirs} == {OTHER} and len(theirs) == 2
    assert not {r.id for r in mine} & {r.id for r in theirs}
    # a schedule id of the other scope, asked for in this scope, finds nothing
    foreign_id = theirs[0].schedule_id
    assert _read(world, registry.list_certifications, PROJECT, schedule_id=foreign_id) == []
    assert _read(world, registry.count_certifications, PROJECT, schedule_id=foreign_id) == 0
    assert _read(world, registry.list_certifications, "project:none") == []


def test_count_equals_the_unpaged_list(world: ScheduleWorld) -> None:
    _seed(world)
    main = world.schedule("MAIN").id
    for scope, kw in (
        (PROJECT, {}),
        (OTHER, {}),
        (PROJECT, {"kind": "update"}),
        (PROJECT, {"schedule_id": main}),
        (PROJECT, {"schedule_id": main, "kind": "recovery"}),
        (PROJECT, {"kind": "nothing"}),
    ):
        count = _read(world, registry.count_certifications, scope, **kw)
        assert count == len(_read(world, registry.list_certifications, scope, **kw)), (scope, kw)
    assert _read(world, registry.count_certifications, PROJECT) == 5


def test_next_number_is_one_then_the_highest_plus_one(world: ScheduleWorld) -> None:
    world.define()
    world.define("ALPHA")
    main = world.schedule("MAIN").id
    assert _read(world, registry.next_certification_number, main) == 1
    certify(world, number=1)
    assert _read(world, registry.next_certification_number, main) == 2
    certify(world, number=2, kind="update")
    certify(world, number=3, kind="recovery")
    assert _read(world, registry.next_certification_number, main) == 4
    assert _read(world, registry.next_certification_number, world.schedule("ALPHA").id) == 1


def test_a_page_never_repeats_or_skips_a_row(world: ScheduleWorld) -> None:
    _seed(world)
    whole = _read(world, registry.list_certifications, PROJECT)
    for size in (1, 2, 3, 5, 7):
        seen: list[CertificationRow] = []
        for offset in range(0, len(whole) + size, size):
            seen += _read(world, registry.list_certifications, PROJECT, limit=size, offset=offset)
        assert seen == whole, size
    assert _read(world, registry.list_certifications, PROJECT, limit=2, offset=99) == []
