"""The reads before a reconfigure and the place of a traveler (P2-RT2A S6b; ADR-0070 d5): the
preview, the due list and ``SetTravelerLocation``. Who may call them over HTTP, and the hidden
answers there, are walked in ``tests/confidentiality/test_rt1_walk.py``."""

from __future__ import annotations

import copy
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import ValidationError
from sqlalchemy import Connection, text
from test_reconfigure import (  # pyright: ignore[reportMissingImports]
    Steps,
    act,
    drop,
    offer,
    publish,
    reword,
    set_qty,
    swap_gate,
    version_one,  # pyright: ignore[reportUnusedImport]  # noqa: F401  (autouse)
)
from tl_adapters.db import DbTarget, open_uow, rebuild_projections
from tl_core import confidentiality as cf
from tl_core.services.errors import ServiceError
from tl_mod_assign.testing import PACKAGE, RtWorld, now
from tl_mod_assign.walk_world import READERS, WalkWorld, count_statements
from tl_mod_engineering.handlers.tags import CreateTag, handle_create_tag
from tl_mod_route import errors as e
from tl_mod_route import reconfigure as rc
from tl_mod_route import reconfigure_reads as reads
from tl_mod_route.scan_card import TravelerScanCard
from tl_mod_route.views import traveler_detail, traveler_list
from tl_testkit.quality.punch_world import SCOPE

SYSTEM = READERS["system"]
COLD = "cold-weather-protection"


@contextmanager
def reading(world: RtWorld, viewer: cf.Viewer | None = None) -> Iterator[Connection]:
    """A read-only unit as ``viewer``, else as the controller ``con``."""
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        who = viewer or cf.viewer_for_actor(conn, "user:con")
        with cf.system_view() if who.system else cf.use_viewer(who):
            yield conn


def due(world: RtWorld, viewer: cf.Viewer | None = None, **page: Any) -> reads.DuePage:
    with reading(world, viewer) as conn:
        return reads.due(conn, SCOPE, **page)


def why(world: RtWorld, traveler: str) -> str | None:
    key = key_of(world, traveler)
    return next((r.why for r in due(world).rows if r.key == key), None)


def key_of(world: RtWorld, record: str) -> str:
    return str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=record))


def preview(
    world: RtWorld, traveler: str, target: int | None = None, viewer: cf.Viewer | None = None
) -> reads.ReconfigurationPreview | None:
    key = key_of(world, traveler)
    with reading(world, viewer) as conn:
        return reads.preview(conn, SCOPE, key, target)


def locate(world: RtWorld, traveler: str, place: str, who: str = "rob") -> Any:
    return world.call(who, "SetTravelerLocation", traveler_id=traveler, location_ref=place)


# --- preview -------------------------------------------------------------------------------------


def test_the_preview_hash_is_the_commands_and_the_preview_writes_nothing(
    world: RtWorld, schema_dir: Path
) -> None:
    traveler = world.traveler()
    old = world.gate_inspection(traveler)
    world.step("rob", traveler, "formwork", quantity="12")

    def change(steps: Steps) -> None:
        swap_gate(steps)
        reword("formwork", "rebar")(steps)
        drop("embeds")(steps)

    publish(schema_dir, 2, change)
    tables = ("events", "cur_quality_inspection", "cur_route_traveler_step", "cur_core_record")
    before = [world.count(t) for t in tables]
    found = preview(world, traveler)  # no target: the highest version
    assert [world.count(t) for t in tables] == before
    assert found is not None
    assert (found.route_package, found.target_version) == ("co.acme.routes@1.1.0", 2)
    assert found.added == ["post-hold"] and found.dropped == ["embeds", "client-hold"]
    assert found.changed == ["rebar", "pour"]  # pour also waited for a dropped step
    assert found.kept == [reads.KeptStep("formwork", "work")]
    assert found.inspections_to_plan == ["post-hold"]
    assert found.inspections_to_cancel == [key_of(world, old)]  # a key, never the id
    assert found.completes is False and found.earned_before is not None
    assert old not in str(found) and traveler not in str(found)
    act(world, traveler, digest=found.delta_hash)


def test_no_target_means_the_highest_version_in_the_package(
    world: RtWorld, schema_dir: Path
) -> None:
    traveler = world.traveler()
    publish(schema_dir, 2)
    path = schema_dir / "co.acme.routes@1.1.0.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["routes"].append({**copy.deepcopy(data["routes"][0]), "version": 3})
    path.write_text(yaml.safe_dump(data, sort_keys=False), "utf-8")
    newest, older = preview(world, traveler), preview(world, traveler, 2)
    assert newest is not None and older is not None
    assert (newest.target_version, older.target_version) == (3, 2)


def test_the_preview_refuses_a_route_for_another_record_type(
    world: RtWorld, schema_dir: Path
) -> None:
    traveler = world.traveler()
    publish(schema_dir, 2)
    path = schema_dir / "co.acme.routes@1.1.0.yaml"
    path.write_text(
        path.read_text(encoding="utf-8").replace("awp.ScopeItem", "engineering.Tag"), "utf-8"
    )
    with pytest.raises(e.RouteRuleError) as seen:
        preview(world, traveler)
    assert str(seen.value) == e.MSG_NOT_FOR_SUBJECT


def test_the_preview_of_a_package_without_the_route_is_refused(
    world: RtWorld, schema_dir: Path
) -> None:
    traveler = world.traveler()
    publish(schema_dir, 2)
    path = schema_dir / "co.acme.routes@1.1.0.yaml"
    path.write_text(
        path.read_text(encoding="utf-8").replace("concrete-pour", "other-route"), "utf-8"
    )
    with pytest.raises(e.RouteRuleError) as seen:
        preview(world, traveler)
    assert str(seen.value) == e.MSG_ROUTE_UNKNOWN
    assert why(world, traveler) is None  # no higher version of this route


# --- why a traveler is due -----------------------------------------------------------------------


def test_a_newer_version_is_due_and_a_new_package_of_the_same_version_is_not(
    world: RtWorld, schema_dir: Path
) -> None:
    item = world.scope_item()
    traveler = world.traveler(item=item)
    assert due(world) == reads.DuePage([], None)
    data = (schema_dir / f"{PACKAGE}.yaml").read_text(encoding="utf-8")
    same = schema_dir / "co.acme.routes@1.0.1.yaml"
    same.write_text(data.replace("version: 1.0.0", "version: 1.0.1"), "utf-8")
    assert due(world).rows == []
    publish(schema_dir, 2)
    row = reads.DueRow(key_of(world, traveler), key_of(world, item), 1, "version")
    assert due(world).rows == [row]


def test_a_value_change_is_due_until_the_reconfigure_and_a_kept_step_is_not(
    world: RtWorld,
) -> None:
    item = world.scope_item(cold=True)
    traveler = world.traveler(item=item)
    offer(world, traveler, COLD)
    set_qty(world, item, "20")  # a quantity alone changes no step
    assert why(world, traveler) is None
    world.set_psets(item, {"site": {"cold_weather": False}})
    assert why(world, traveler) == "values"
    act(world, traveler, target=1)  # the step is kept, with its old definition
    assert why(world, traveler) is None


def test_a_step_added_by_hand_is_not_a_value_change(world: RtWorld) -> None:
    item = world.scope_item()
    traveler = world.traveler(item=item)
    assert why(world, traveler) is None
    world.call("con", "AddStep", traveler_id=traveler, step_key=COLD, cause_ref=item)
    assert why(world, traveler) is None


def test_a_new_value_that_includes_a_step_is_due(world: RtWorld) -> None:
    item = world.scope_item()
    traveler = world.traveler(item=item)
    world.set_psets(item, {"site": {"cold_weather": True}})
    assert why(world, traveler) == "values"


def test_a_superseded_tag_is_unavailable(world: RtWorld, schema_dir: Path) -> None:
    path = schema_dir / f"{PACKAGE}.yaml"
    text_ = path.read_text(encoding="utf-8").replace("awp.ScopeItem", "engineering.Tag")
    lines = [ln for ln in text_.splitlines() if "commodity:" not in ln]
    path.write_text("\n".join(lines), "utf-8")
    cmd = CreateTag(
        actor="user:uma", source="test", scope=SCOPE, number="47-P-0001", class_code="Pump"
    )
    with open_uow(world.db) as uow:
        tag = str(handle_create_tag(uow, cmd).stream_id)
    traveler = world.traveler(item=tag)
    assert why(world, traveler) is None
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_core_record SET status = 'Deleted' WHERE id = :i"), {"i": tag}
        )
    assert why(world, traveler) == "unavailable"


@pytest.mark.parametrize("damage", ["changed", "missing"])
def test_a_route_that_cannot_be_read_is_unavailable(
    world: RtWorld, schema_dir: Path, damage: str
) -> None:
    traveler = world.traveler()
    publish(schema_dir, 2)
    old = schema_dir / f"{PACKAGE}.yaml"
    if damage == "changed":
        old.write_text(old.read_text(encoding="utf-8").replace("Embeds", "Inserts"), "utf-8")
    else:
        old.unlink()
    assert why(world, traveler) == "unavailable"


# --- what the list takes and how it pages --------------------------------------------------------


def test_only_open_and_in_progress_travelers_that_are_neither_owned_nor_long(
    world: RtWorld, schema_dir: Path
) -> None:
    opened, started, void, owned, long = (world.traveler() for _ in range(5))
    world.step("rob", started, "formwork", quantity="12")
    world.call("con", "VoidTraveler", traveler_id=void, reason="wrong")
    publish(schema_dir, 2)
    other = world.scope_item()
    with open_uow(world.db) as uow:
        conn = uow.conn()
        conn.execute(
            text("UPDATE cur_route_traveler SET subject_type = 'quality.Issue' WHERE id = :i"),
            {"i": owned},
        )
        conn.execute(
            text(
                "UPDATE cur_core_subject SET subject_id = :o WHERE id = "
                "(SELECT subject_id FROM cur_route_traveler WHERE id = :i)"
            ),
            {"o": other, "i": long},
        )
    assert [r.key for r in due(world).rows] == [key_of(world, t) for t in (opened, started)]


def test_pages_of_one_walk_every_due_traveler_once(world: RtWorld, schema_dir: Path) -> None:
    quiet = world.traveler()
    behind = [world.traveler(item=world.scope_item()) for _ in range(3)]
    publish(schema_dir, 2)
    act(world, quiet)  # not due: its page is empty and still says where to go on
    pages: list[reads.DuePage] = [due(world, limit=1)]
    while (after := pages[-1].next) is not None:
        pages.append(due(world, limit=1, after=after))
    assert pages[0] == reads.DuePage([], key_of(world, quiet))
    seen = [r.key for page in pages for r in page.rows]
    assert seen == [key_of(world, t) for t in behind] and len(pages) == 4


def test_a_page_of_fifty_takes_a_fixed_number_of_statements(
    world: RtWorld, schema_dir: Path
) -> None:
    def statements() -> int:
        with reading(world) as conn, count_statements(conn) as seen:
            reads.due(conn, SCOPE)
        return len(seen)

    world.traveler()
    one = statements()
    for _ in range(4):
        world.traveler()
    assert statements() == one


# --- hidden travelers ----------------------------------------------------------------------------


@pytest.fixture
def walk(db: DbTarget, monkeypatch: pytest.MonkeyPatch) -> WalkWorld:
    w = WalkWorld(db)
    w.people()
    w.editions()
    w.build()
    w.classify(monkeypatch)
    return w


def test_a_hidden_traveler_is_not_listed_named_or_previewed(
    walk: WalkWorld, schema_dir: Path
) -> None:
    last = walk.open_traveler_on_new_item()
    publish(schema_dir, 2)
    keys = [key_of(walk, t) for t in (walk.open_traveler, walk.secret_traveler, last)]
    assert keys == sorted(keys)  # the hidden one is between the two readable ones
    user, controller = READERS["user"], READERS["controller"]
    page = due(walk, user, limit=1)
    assert ([r.key for r in page.rows], page.next) == ([keys[0]], keys[0])
    page = due(walk, user, limit=1, after=page.next)  # the limit counts readable travelers only
    assert ([r.key for r in page.rows], page.next) == ([keys[2]], None)
    assert [r.key for r in due(walk, controller).rows] == keys
    assert preview(walk, walk.secret_traveler, viewer=user) is None
    assert preview(walk, walk.secret_traveler, viewer=controller) is not None


def test_a_reader_who_may_not_see_the_end_gets_no_next_for_it(
    walk: WalkWorld, schema_dir: Path
) -> None:
    publish(schema_dir, 2)  # the last traveler of the world is the hidden one
    assert due(walk, READERS["user"], limit=1).next is None


# --- SetTravelerLocation -------------------------------------------------------------------------


def test_a_location_is_set_shown_and_rebuilt(world: RtWorld, schema_dir: Path) -> None:
    traveler = world.traveler()
    publish(schema_dir, 2)
    before = preview(world, traveler)
    assert before is not None
    rows = world.step_rows(traveler)
    locate(world, traveler, "Grid B4")
    locate(world, traveler, "Grid C7")
    assert world.step_rows(traveler) == rows
    after = preview(world, traveler)
    assert after is not None and after.delta_hash == before.delta_hash
    key = key_of(world, traveler)
    with reading(world) as conn:
        viewer = cf.current_viewer()
        detail = traveler_detail(conn, SCOPE, key, viewer=viewer)
        listed = traveler_list(conn, SCOPE, viewer=viewer).rows
        card = TravelerScanCard().card(conn, traveler, viewer, now())
    assert detail is not None and detail.row.location_ref == "Grid C7"
    assert [r.location_ref for r in listed] == ["Grid C7"]
    assert card is not None and ("Place", "Grid C7") in [(x.label, x.value) for x in card.lines]
    live = world.traveler_row(traveler)
    rebuild_projections(world.db)
    assert world.traveler_row(traveler) == live
    said = world.rows("SELECT payload FROM events WHERE event_type = 'Traveler.LocationSet'")
    assert len(said) == 2 and "user:rob" in str(said[0]["payload"])


@pytest.mark.parametrize("state", ["Void", "Complete", "Closed"])
def test_a_location_is_refused_on_a_traveler_that_takes_no_more_steps(
    world: RtWorld, state: str
) -> None:
    traveler = world.traveler()
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_core_record SET status = :s WHERE id = :i"),
            {"s": state, "i": traveler},
        )
    events = world.count("events")
    with pytest.raises(e.RouteStateError) as seen:
        locate(world, traveler, "Grid B4")
    assert str(seen.value) == e.MSG_TRAVELER_STATE and world.count("events") == events


@pytest.mark.parametrize("bad", ["", "   ", "x" * 41, "two\nlines"])
def test_a_location_is_one_line_of_at_most_40_characters(world: RtWorld, bad: str) -> None:
    traveler = world.traveler()
    with pytest.raises((ValidationError, ServiceError)):
        locate(world, traveler, bad)
    locate(world, traveler, "x" * 40)


def test_the_preview_asks_the_commands_plan(
    world: RtWorld, schema_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    traveler = world.traveler()
    publish(schema_dir, 2)
    asked: list[int] = []
    real = rc.plan

    def spy(conn: Connection, row: Any, target: int) -> rc.Plan:
        asked.append(target)
        return real(conn, row, target)

    monkeypatch.setattr(reads, "plan", spy)
    assert preview(world, traveler) is not None and asked == [2]


def test_a_null_character_names_no_traveler_and_starts_no_page(
    world: RtWorld, schema_dir: Path
) -> None:
    world.traveler()
    publish(schema_dir, 2)
    with reading(world) as conn:
        assert reads.preview(conn, SCOPE, "a\x00b") is None
    assert due(world).rows and due(world, after="a\x00b") == reads.DuePage([], None)
