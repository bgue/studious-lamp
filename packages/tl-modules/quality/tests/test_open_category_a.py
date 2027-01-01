"""``open_category_a`` (P2-COMPLETIONS S4a): the open category A punch items and deficiencies of a
record and of its members, read at the lowest class unless the caller says otherwise."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core import confidentiality as cf
from tl_core.services.links import AddLink, RetractLink, handle_add_link, handle_retract_link
from tl_mod_assign.testing import RtWorld
from tl_mod_assign.walk_world import count_statements
from tl_mod_quality.api import OpenItems, open_category_a
from tl_mod_quality.testing import provider
from tl_testkit.quality.punch_world import SCOPE


@pytest.fixture
def schema_dir(tmp_path: Path) -> Iterator[Path]:
    with provider(tmp_path) as directory:
        yield directory


@pytest.fixture
def world(new_db: Callable[[], DbTarget], schema_dir: Path) -> RtWorld:
    target = new_db()
    create_schema(target)
    made = RtWorld(target)
    made.people()
    made.editions()
    made.person("dora", ("user", "document_controller"))
    made.grant("dora", "quality", "superuser")
    return made


def _join(world: RtWorld, member: str, record: str, source: str = "module") -> str:
    cmd = AddLink(
        actor="user:uma",
        source="test",
        scope=SCOPE,
        from_id=member,
        to_id=record,
        relation="belongs_to",
        link_source=source,  # type: ignore[arg-type]
    )
    with open_uow(world.db) as uow:
        handle_add_link(uow, cmd, by_module=source == "module")
    found = world.scalar(
        "SELECT link_id FROM cur_links WHERE from_id = :f AND to_id = :t", f=member, t=record
    )
    return str(found)


def _punch(world: RtWorld, record: str, category: str = "A", who: str = "uma") -> str:
    made = world.call(
        who, "RaisePunchItem", subject="Guard", category=category, from_record_id=record
    )
    return str(made.stream_id)


def _deficiency(world: RtWorld, about: str, category: str = "A", who: str = "uma") -> str:
    made = world.call(
        who,
        "RaiseIssue",
        issue_type="deficiency",
        title="Loose",
        about_id=about,
        category=category,
    )
    return str(made.stream_id)


def _sql(world: RtWorld, statement: str, **params: Any) -> None:
    with open_uow(world.db) as uow:
        uow.conn().execute(text(statement), params)


def _open(world: RtWorld, *records: str, who: str | None = None) -> dict[str, OpenItems]:
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        if who is None:
            return open_category_a(conn, records, link_source="module")
        viewer = cf.viewer_for_actor(conn, f"user:{who}")
        return open_category_a(conn, records, link_source="module", viewer=viewer)


def _ids(found: OpenItems) -> set[str]:
    return {item.id for item in found.items}


def test_items_of_the_record_and_of_its_members_count_for_each_record(world: RtWorld) -> None:
    first, second, part, loose, empty = (world.record("awp.IWP", f"I-{n}") for n in range(5))
    _join(world, part, first)
    _join(world, loose, first, "manual")
    own, member = _punch(world, first), _punch(world, part)
    issue, other = _deficiency(world, part), _deficiency(world, second)
    _punch(world, loose)
    _punch(world, first, "B")
    _deficiency(world, first, "B")
    found = _open(world, first, second, empty)
    assert _ids(found[first]) == {own, member, issue}
    assert _ids(found[second]) == {other}
    assert found[empty] == OpenItems((), True)
    keys = [item.key for item in found[first].items]
    assert keys == sorted(keys)
    assert {(i.kind, i.state) for i in found[first].items} == {
        ("punch", "Open"),
        ("deficiency", "Open"),
    }


def test_an_item_raised_from_a_record_about_one_of_these_counts(world: RtWorld) -> None:
    """A failed inspection raises its items from what it inspected, so from a traveler too. The
    item stays where it is when its source is about another record, or about nothing."""
    record, part, other = (world.record("awp.IWP", f"I-{n}") for n in range(3))
    _join(world, part, record)
    on = {about: _punch(world, world.record("awp.IWP", f"T-{about[-12:]}")) for about in (record, part)}
    lost = _punch(world, world.record("awp.IWP", "T-other"))
    for about, item in {**on, other: lost}.items():
        _sql(
            world,
            "UPDATE cur_core_subject SET subject_id = :s WHERE id = "
            "(SELECT source_id FROM cur_quality_punch_item WHERE id = :i)",
            s=about,
            i=item,
        )
    far = _punch(world, world.record("awp.IWP", "T-far"))  # two steps from the member
    _sql(
        world,
        "UPDATE cur_core_subject SET subject_id = :s WHERE id = "
        "(SELECT source_id FROM cur_quality_punch_item WHERE id = :i)",
        s=world.scalar("SELECT source_id FROM cur_quality_punch_item WHERE id = :i", i=on[part]),
        i=far,
    )
    found = _open(world, record, part)
    assert _ids(found[record]) == {*on.values(), far}
    assert _ids(found[part]) == {on[part], far}
    assert found[record].complete


def test_a_cleared_item_is_open_and_a_verified_or_void_one_is_not(world: RtWorld) -> None:
    record = world.record("awp.IWP", "I-1")
    cleared, verified, void = (_punch(world, record) for _ in range(3))
    for item in (cleared, verified):
        world.call("con", "ClearPunchItem", punch_item=item, note="done")
    world.call("con2", "VerifyPunchItem", punch_item=verified)
    world.call("con", "VoidPunchItem", punch_item=void, reason="twice")
    [left] = _open(world, record)[record].items
    assert (left.id, left.state) == (cleared, "Cleared")


def test_a_retracted_membership_and_another_scope_count_nothing(world: RtWorld) -> None:
    record, part = world.record("awp.IWP", "I-1"), world.record("awp.IWP", "I-2")
    link = _join(world, part, record)
    _punch(world, part)
    with open_uow(world.db) as uow:
        cmd = RetractLink(
            actor="user:uma", source="test", scope=SCOPE, link_id=link, reason="moved"
        )
        handle_retract_link(uow, cmd, by_module=True)
    assert _open(world, record)[record].items == ()
    _punch(world, record)
    _sql(world, "UPDATE cur_core_record SET scope = 'project:P999' WHERE id = :i", i=record)
    assert _open(world, record)[record].items == ()


def test_the_default_viewer_is_the_lowest_and_says_it_left_something_out(world: RtWorld) -> None:
    """Never the ambient viewer: a caller that reads for a person says so."""
    secret, plain = world.hidden_record(), world.record("awp.IWP", "I-1")
    punch = _punch(world, secret, who="dora")
    shown = _punch(world, plain)
    with cf.system_view():
        found = _open(world, secret, plain)
    assert found[secret] == OpenItems((), False)
    assert (_ids(found[plain]), found[plain].complete) == ({shown}, True)
    cleared = _open(world, secret, who="dora")[secret]
    assert (_ids(cleared), cleared.complete) == ({punch}, True)


def test_an_item_with_no_subject_row_is_left_out(world: RtWorld) -> None:
    record = world.record("awp.IWP", "I-1")
    lost, kept = _punch(world, record), _punch(world, record)
    _sql(world, "DELETE FROM cur_core_subject WHERE id = :i", i=lost)
    found = _open(world, record)[record]
    assert (_ids(found), found.complete) == ({kept}, False)


def test_two_statements_read_any_number_of_records_beside_the_filter(world: RtWorld) -> None:
    records = [world.record("awp.IWP", f"I-{n}") for n in range(3)]
    for record in records:
        _punch(world, record)
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        with count_statements(conn) as one:
            open_category_a(conn, records[:1], link_source="module")
        with count_statements(conn) as three:
            open_category_a(conn, records, link_source="module")
    assert len(one) == len(three) == 3
