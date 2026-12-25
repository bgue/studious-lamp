"""P2-REGISTER S3: ``subject_reads.live_step_states`` and the class ``CreateTraveler`` reads."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

import pytest
import yaml
from sqlalchemy import text
from tl_adapters.db import is_postgres, open_uow
from tl_core import confidentiality as cf
from tl_core.modules import (
    ChildSource,
    ConfidentialSource,
    ModuleHookError,
    ModuleSpec,
    load_modules,
    use_modules,
)
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_mod_assign.testing import PACKAGE, RtWorld
from tl_mod_assign.walk_world import count_statements
from tl_mod_route.handlers.create import MSG_CHILD_SUBJECT, subject_class
from tl_mod_route.names import CONFIRMED, DONE, NOT_READY
from tl_mod_route.subject_reads import SubjectTraveler, live_step_states
from tl_testkit.quality.insp_world import QUESTIONS, answers

SEES_ALL = cf.Viewer(actor="user:ada", level=1, account="user:ada")
LOW = cf.Viewer(actor="user:rob", level=0, account="user:rob")


def states(world: RtWorld, *items: str, viewer: cf.Viewer = LOW) -> dict[str, SubjectTraveler]:
    with open_uow(world.db, readonly=True) as uow, cf.use_viewer(viewer):
        return live_step_states(uow.conn(), list(items))


def step_states(found: SubjectTraveler) -> dict[str, str]:
    return {s.key: s.state for s in found.steps}


def test_a_gate_is_done_from_a_result_and_confirmed_only_when_verified(world: RtWorld) -> None:
    item = world.scope_item()
    traveler = world.traveler(item=item)
    found = states(world, item)[item]
    assert found.route is not None
    assert found.traveler_id == traveler and found.route.id == "concrete-pour"
    assert step_states(found)["client-hold"] == NOT_READY
    assert [s.key for s in found.steps] == [
        s.key for s in found.route.steps if s.key in found.planned
    ]
    assert found.planned["pour"] == "12"
    checklist = str(world.call("uma", "CreateChecklist", title="P", questions=QUESTIONS).stream_id)
    world.call("con", "PublishChecklist", checklist=checklist)
    inspection = world.gate_inspection(traveler)
    world.call(
        "uma",
        "ScheduleInspection",
        inspection=inspection,
        checklist=checklist,
        scheduled_for="2026-12-01",
        inspector="M. Okafor",
    )
    world.call("rob", "RecordInspectionResult", inspection=inspection, answers=answers(q1="yes"))
    assert step_states(states(world, item)[item])["client-hold"] == DONE
    world.call("con", "VerifyInspection", inspection=inspection)
    assert step_states(states(world, item)[item])["client-hold"] == CONFIRMED


def test_a_recorded_step_carries_its_attempt_and_quantity(world: RtWorld) -> None:
    traveler = world.ready_pour()
    item = world.traveler_row(traveler)["subject_id"]
    world.step("rob", traveler, "pour", **world.pour_values())
    pour = next(s for s in states(world, item)[item].steps if s.key == "pour")
    assert (pour.state, pour.attempt, pour.quantity) == (DONE, 1, "12")


def test_excluded_steps_are_left_out(world: RtWorld) -> None:
    item = world.scope_item(cold=False)
    world.traveler(item=item)
    found = states(world, item)[item]
    keys = {s.key for s in found.steps}
    assert "cold-weather-protection" not in keys and set(found.planned) == keys


def test_a_traveler_whose_route_no_longer_resolves_is_still_read(
    world: RtWorld, schema_dir: Path
) -> None:
    traveler = world.ready_pour()
    item = world.traveler_row(traveler)["subject_id"]
    world.step("rob", traveler, "pour", **world.pour_values())
    before = states(world, item)[item]
    assert before.route is not None and before.complete
    assert step_states(before)["client-hold"] == CONFIRMED
    path = schema_dir / f"{PACKAGE}.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["routes"][0]["steps"][0]["instruction"] = "Changed."
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")

    with use_provider(DirectorySchemaProvider(schema_dir)):
        found = states(world, item)[item]
    assert found == replace(before, route=None)


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("steps_json", "[1]"),
        ("steps_json", "not json"),
        ("gate_inspections_json", "[]"),
        ("gate_inspections_json", '{"client-hold": "01J00000000000000000000000"}'),
    ],
)
def test_a_traveler_that_cannot_be_read_whole_says_so(
    world: RtWorld, column: str, value: str
) -> None:
    item = world.scope_item()
    traveler = world.traveler(item=item)
    if is_postgres(world.db) and value == "not json":
        pytest.skip("a jsonb column holds no text that is not JSON")
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text(f"UPDATE cur_route_traveler SET {column} = :v WHERE id = :i"),
            {"v": value, "i": traveler},
        )
    found = states(world, item)[item]
    assert found.traveler_id == traveler and not found.complete


def test_a_voided_traveler_is_not_live(world: RtWorld) -> None:
    item = world.scope_item()
    traveler = world.traveler(item=item)
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_core_record SET status = 'Void' WHERE id = :i"), {"i": traveler}
        )
    assert states(world, item) == {}


@contextmanager
def classed_items(world: RtWorld, restricted: str, rows: list[str]) -> Iterator[None]:
    """A class on ``awp.ScopeItem`` for the block: ``restricted`` is, the rest of ``rows`` not."""
    with open_uow(world.db) as uow:
        uow.conn().execute(text("CREATE TABLE demo_item (id TEXT PRIMARY KEY, cls TEXT)"))
        for item in rows:
            uow.conn().execute(
                text("INSERT INTO demo_item VALUES (:i, :c)"),
                {"i": item, "c": "restricted" if item == restricted else "internal"},
            )
    source = ConfidentialSource(
        record_types=frozenset({"awp.ScopeItem"}),
        table="demo_item",
        id_column="id",
        class_column="cls",
    )
    specs = [
        replace(m, confidential=(*m.confidential, source)) if m.name == "awp" else m
        for m in load_modules()
    ]
    with use_modules(specs):
        yield


def test_a_hidden_traveler_is_left_out(world: RtWorld) -> None:
    open_item, secret = world.scope_item(), world.scope_item()
    world.traveler(item=open_item)
    world.traveler(item=secret)
    with classed_items(world, secret, [open_item, secret]):
        assert set(states(world, open_item, secret)) == {open_item}
        assert set(states(world, open_item, secret, viewer=SEES_ALL)) == {open_item, secret}


def test_the_statements_do_not_grow_with_the_subjects(world: RtWorld) -> None:
    items = [world.scope_item() for _ in range(30)]
    for item in items:
        world.traveler(item=item)
    counts: list[int] = []
    for asked in (items[:1], items):
        with open_uow(world.db, readonly=True) as uow, cf.use_viewer(LOW):
            conn = uow.conn()
            with count_statements(conn) as statements:
                found = live_step_states(conn, asked)
        assert len(found) == len(asked)
        counts.append(len(statements))
    assert counts[0] == counts[1] <= 4, counts


def test_no_subject_reads_nothing(world: RtWorld) -> None:
    assert states(world) == {}


def _demo_spec() -> ModuleSpec:
    return ModuleSpec(
        name="demo",
        record_types=frozenset({"demo.Root", "demo.Kid"}),
        projectors=list,
        confidential=(
            ConfidentialSource(
                record_types=frozenset({"demo.Root"}),
                table="demo_root",
                id_column="id",
                class_column="cls",
                children=(ChildSource(frozenset({"demo.Kid"}), "demo_kid", "id", "root_id"),),
            ),
        ),
    )


def test_the_class_read_is_copied_as_it_is_and_fails_closed(world: RtWorld) -> None:
    rows = {"a": "internal", "b": "restricted", "c": "bogus", "d": None}
    with open_uow(world.db) as uow:
        uow.conn().execute(text("CREATE TABLE demo_root (id TEXT PRIMARY KEY, cls TEXT)"))
        for key, cls in rows.items():
            uow.conn().execute(text("INSERT INTO demo_root VALUES (:i, :c)"), {"i": key, "c": cls})
    with use_modules([*load_modules(), _demo_spec()]), open_uow(world.db) as uow:
        conn = uow.conn()
        read = {key: subject_class(conn, "demo.Root", key) for key in rows}
        # a NULL the source gives no meaning to hides the record: never written as internal
        assert read == {"a": None, "b": "restricted", "c": "bogus", "d": "restricted"}
        assert subject_class(conn, "awp.ScopeItem", "a") is None  # no source
        with pytest.raises(ModuleHookError, match=MSG_CHILD_SUBJECT):
            subject_class(conn, "demo.Kid", "a")


@pytest.mark.parametrize("value", ["[]", "{}"])
def test_recorded_work_the_stored_steps_do_not_name_is_not_complete(
    world: RtWorld, value: str
) -> None:
    traveler = world.ready_pour()
    item = world.traveler_row(traveler)["subject_id"]
    world.step("rob", traveler, "pour", **world.pour_values())
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text(
                "UPDATE cur_route_traveler SET steps_json = :v, gate_inspections_json = '{}' "
                "WHERE id = :i"
            ),
            {"v": value, "i": traveler},
        )
    found = states(world, item)[item]
    assert found.steps == () and not found.complete
