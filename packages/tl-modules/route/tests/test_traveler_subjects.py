"""Traveler subjects a module declares, and ``applies_to.subtype`` (P2-QUAL U0a, ADR-0051 d1, d2).

``demo`` is a module of this test: one record type, ``demo.Thing``, with a class in a table of its
own, read through ``use_modules``. Its values are the property values of the record.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml
from sqlalchemy import Connection, text
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.modules import (
    ConfidentialSource,
    ModuleHookError,
    ModuleSpec,
    TravelerSubject,
    load_modules,
    use_modules,
)
from tl_core.services.errors import RecordNotFoundError
from tl_mod_assign.testing import FIXTURES, PACKAGE, RtWorld
from tl_mod_route import errors as e
from tl_mod_route import subjects
from tl_testkit.quality.punch_world import SCOPE

THING = "demo.Thing"
ABSENT = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"

#: What ``iwps`` answers, by subject id (a test fills it).
CANDIDATES: dict[str, list[str]] = {}


def _values(conn: Connection, subject_id: str) -> Mapping[str, Any]:
    raw = conn.execute(
        text("SELECT psets_json FROM cur_core_record WHERE id = :i"), {"i": subject_id}
    ).scalar_one()
    return json.loads(raw) if isinstance(raw, str | bytes) else dict(raw)


def _iwps(_conn: Connection, subject_id: str) -> Sequence[str]:
    return CANDIDATES.get(subject_id, [])


ENTRY = TravelerSubject(
    record_type=THING,
    values=_values,
    subtype_field="kind",
    quantity_field="amount",
    reserved=("kind", "grade", "extra."),
    iwps=_iwps,
)


@pytest.fixture
def demo(world: RtWorld, monkeypatch: pytest.MonkeyPatch) -> Iterator[RtWorld]:
    found = ModuleType("tl_mod_demo.subjects")
    found.__dict__["THING"] = ENTRY
    monkeypatch.setitem(sys.modules, found.__name__, found)
    CANDIDATES.clear()
    spec = ModuleSpec(
        name="demo",
        record_types=frozenset({THING}),
        projectors=list,
        confidential=(
            ConfidentialSource(
                record_types=frozenset({THING}),
                table="demo_thing",
                id_column="id",
                class_column="cls",
            ),
        ),
        traveler_subjects=("tl_mod_demo.subjects:THING",),
    )
    with open_uow(world.db) as uow:
        uow.conn().execute(text("CREATE TABLE demo_thing (id TEXT PRIMARY KEY, cls TEXT)"))
    with use_modules([*load_modules(), spec]):
        yield world


def _thing(world: RtWorld, cls: str = "internal", scope: str = SCOPE, **values: Any) -> str:
    with use_modules(load_modules()):
        made = world.record(THING, f"T-{world.count('cur_core_record')}", scope=scope)
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text("INSERT INTO demo_thing (id, cls) VALUES (:i, :c)"), {"i": made, "c": cls}
        )
    world.set_psets(made, {"kind": "rfi.design", "amount": 7, **values})
    return made


def _route(schema_dir: Path, **applies: str) -> None:
    """The package's route remade for ``demo.Thing``: a step by ``when``, one with a quantity, a
    gate with an inspection."""
    path = schema_dir / f"{PACKAGE}.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    route = data["routes"][0]
    route["applies_to"] = {"record_type": THING, **applies}
    plain = {"instruction": "Do it."}
    route["steps"] = [
        {"key": "deep", "name": "Deep", "when": {"q": "grade", "is": "a"}, **plain},
        {"key": "work", "name": "Work", "quantity": {"unit": "m3"}, **plain},
        {
            "key": "check",
            "name": "Check",
            "gate": True,
            "inspection": {"point": "hold", "checklist": "pre-pour-hold", "party": "client"},
            **plain,
        },
    ]
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def _steps(world: RtWorld, traveler: str) -> dict[str, dict[str, Any]]:
    raw = world.traveler_row(traveler)["steps_json"]
    return {s["key"]: s for s in (json.loads(raw) if isinstance(raw, str) else raw)}


def test_a_declared_subject_takes_a_traveler_with_its_values_and_its_gate(
    demo: RtWorld, schema_dir: Path
) -> None:
    _route(schema_dir, subtype="rfi.design")
    thing = _thing(demo, grade="a")
    traveler = demo.traveler(item=thing, inputs={"crew": "A"})
    row = demo.traveler_row(traveler)
    assert row["subject_id"] == thing and row["subject_type"] == THING
    steps = _steps(demo, traveler)
    assert steps["deep"]["included"] is True
    assert steps["work"]["quantity_planned"] == "7"
    inspection = demo.traveler_gates(traveler)["check"]
    planned = demo.rows("SELECT * FROM cur_quality_inspection WHERE id = :i", i=inspection)[0]
    assert planned["subject_id"] == traveler and planned["for_iwp_id"] == traveler  # no candidate
    other = demo.traveler(item=_thing(demo, grade="b"))
    assert _steps(demo, other)["deep"]["included"] is False


@contextmanager
def _classed_iwps(world: RtWorld, seen: str) -> Iterator[None]:
    """Give ``awp.IWP`` a class table for the block: only ``seen`` has a row, so every other
    package is hidden from everyone."""
    with open_uow(world.db) as uow:
        uow.conn().execute(text("CREATE TABLE demo_iwp (id TEXT PRIMARY KEY, cls TEXT)"))
        uow.conn().execute(text("INSERT INTO demo_iwp VALUES (:i, 'internal')"), {"i": seen})
    source = ConfidentialSource(
        record_types=frozenset({"awp.IWP"}), table="demo_iwp", id_column="id", class_column="cls"
    )
    specs = [
        replace(m, confidential=(*m.confidential, source)) if m.name == "awp" else m
        for m in load_modules()
    ]
    with use_modules(specs):
        yield


def test_the_first_candidate_iwp_the_actor_may_read_is_taken(
    demo: RtWorld, schema_dir: Path
) -> None:
    _route(schema_dir)
    thing = _thing(demo)
    hidden, seen = demo.record("awp.IWP", "IWP-8"), demo.record("awp.IWP", "IWP-9")
    CANDIDATES[thing] = [hidden, seen]
    with _classed_iwps(demo, seen):
        inspection = demo.traveler_gates(demo.traveler(item=thing))["check"]
    planned = demo.rows("SELECT * FROM cur_quality_inspection WHERE id = :i", i=inspection)[0]
    assert planned["for_iwp_id"] == seen


def test_with_only_hidden_candidates_no_iwp_is_named(demo: RtWorld, schema_dir: Path) -> None:
    _route(schema_dir)
    thing = _thing(demo)
    hidden = demo.record("awp.IWP", "IWP-8")
    CANDIDATES[thing] = [hidden]
    with _classed_iwps(demo, ABSENT):
        traveler = demo.traveler(item=thing)
    inspection = demo.traveler_gates(traveler)["check"]
    planned = demo.rows("SELECT * FROM cur_quality_inspection WHERE id = :i", i=inspection)[0]
    assert planned["for_iwp_id"] == traveler


def test_a_hidden_subject_answers_as_an_absent_one(demo: RtWorld, schema_dir: Path) -> None:
    _route(schema_dir)
    hidden = _thing(demo, cls="restricted")
    events = demo.count("events")
    answers = set()
    for subject in (hidden, ABSENT):
        with pytest.raises(RecordNotFoundError) as seen:
            demo.traveler(item=subject)
        answers.add((type(seen.value), str(seen.value)))
    assert len(answers) == 1 and answers.pop()[1] == e.MSG_UNKNOWN
    assert demo.count("events") == events


def test_a_type_no_module_declares_and_a_traveler_answer_as_an_absent_one(
    demo: RtWorld, schema_dir: Path
) -> None:
    traveler = demo.traveler()
    _route(schema_dir)
    for subject in (demo.record("awp.IWP", "IWP-2"), traveler):
        with pytest.raises(RecordNotFoundError, match=e.MSG_UNKNOWN):
            demo.traveler(item=subject)


@pytest.mark.parametrize("values", [{"kind": "rfi.field"}, {"kind": None}])
def test_a_route_of_another_subtype_is_refused(
    demo: RtWorld, schema_dir: Path, values: dict[str, Any]
) -> None:
    _route(schema_dir, subtype="rfi.design")
    thing = _thing(demo, **values)
    events = demo.count("events")
    with pytest.raises(e.RouteRuleError) as seen:
        demo.traveler(item=thing)
    assert str(seen.value) == e.MSG_SUBTYPE
    assert demo.count("events") == events


def test_a_subtype_route_is_refused_for_a_subject_with_no_subtype(
    world: RtWorld, schema_dir: Path
) -> None:
    path = schema_dir / f"{PACKAGE}.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["routes"][0]["applies_to"] = {"record_type": "awp.ScopeItem", "subtype": "concrete"}
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    with pytest.raises(e.RouteRuleError) as seen:
        world.traveler()
    assert str(seen.value) == e.MSG_SUBTYPE


@pytest.mark.parametrize("name", ["kind", "grade", "extra.a"])
def test_a_reserved_input_name_is_refused(demo: RtWorld, schema_dir: Path, name: str) -> None:
    _route(schema_dir)
    thing = _thing(demo)
    with pytest.raises(e.RouteRuleError) as seen:
        demo.traveler(item=thing, inputs={name: "x"})
    assert str(seen.value) == e.MSG_INPUTS
    assert demo.traveler(item=thing, inputs={"kinds": "x", "extra": 1, "commodity": "y"})


def test_the_scope_item_entry_is_built_in(monkeypatch: pytest.MonkeyPatch) -> None:
    with use_modules(load_modules()):
        assert subjects.subjects()["awp.ScopeItem"] is subjects.SCOPE_ITEM_SUBJECT
    found = ModuleType("tl_mod_awp.zz_subjects")
    found.__dict__["AGAIN"] = replace(ENTRY, record_type="awp.ScopeItem")
    monkeypatch.setitem(sys.modules, found.__name__, found)
    specs = [
        replace(m, traveler_subjects=("tl_mod_awp.zz_subjects:AGAIN",)) if m.name == "awp" else m
        for m in load_modules()
    ]
    with use_modules(specs), pytest.raises(ModuleHookError) as seen:
        subjects.subjects()
    assert str(seen.value) == "a traveler subject is declared twice"


@pytest.mark.parametrize("name", ["kind", "amount", "grade"])
def test_a_name_the_subject_owns_is_refused_as_an_input_without_being_reserved(
    demo: RtWorld, schema_dir: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    """The subtype and quantity fields while the record leaves them empty, and a value that is
    set: none of the three is in ``reserved`` here."""
    monkeypatch.setitem(
        sys.modules["tl_mod_demo.subjects"].__dict__, "THING", replace(ENTRY, reserved=())
    )
    _route(schema_dir)
    thing = _thing(demo)
    demo.set_psets(thing, {"grade": "b"})  # ``kind`` and ``amount`` are unset
    events = demo.count("events")
    with pytest.raises(e.RouteRuleError) as seen:
        demo.traveler(item=thing, inputs={name: "a"})
    assert str(seen.value) == e.MSG_INPUTS
    assert demo.count("events") == events
    assert demo.traveler(item=thing, inputs={"crew": "a"})


def test_a_candidate_that_is_not_a_package_is_not_taken(demo: RtWorld, schema_dir: Path) -> None:
    _route(schema_dir)
    thing = _thing(demo)
    area = demo.record("awp.CWP", "CWP-1")
    seen = demo.record("awp.IWP", "IWP-9")
    CANDIDATES[thing] = [area]
    traveler = demo.traveler(item=thing)
    planned = demo.rows(
        "SELECT * FROM cur_quality_inspection WHERE id = :i",
        i=demo.traveler_gates(traveler)["check"],
    )[0]
    assert planned["for_iwp_id"] == traveler  # no candidate
    other = _thing(demo)
    CANDIDATES[other] = [area, seen]
    gate = demo.traveler_gates(demo.traveler(item=other))["check"]
    planned = demo.rows("SELECT * FROM cur_quality_inspection WHERE id = :i", i=gate)[0]
    assert planned["for_iwp_id"] == seen


def test_a_subject_of_another_project_answers_as_an_absent_one(
    demo: RtWorld, schema_dir: Path
) -> None:
    _route(schema_dir)
    elsewhere = _thing(demo, scope="project:other")
    events = demo.count("events")
    with pytest.raises(RecordNotFoundError) as seen:
        demo.traveler(item=elsewhere)
    assert str(seen.value) == e.MSG_UNKNOWN
    assert demo.count("events") == events


def test_the_traveler_and_its_gate_inspection_are_hidden_with_the_subject(
    demo: RtWorld, schema_dir: Path
) -> None:
    _route(schema_dir)
    thing = _thing(demo)
    traveler = demo.traveler(item=thing)
    made = [traveler, demo.traveler_gates(traveler)["check"]]

    def hidden() -> list[bool]:
        with open_uow(demo.db) as uow:
            viewer = cf.viewer_for_actor(uow.conn(), "user:uma")
            return [cf.is_hidden(uow.conn(), i, viewer) for i in made]

    assert hidden() == [False, False]
    with open_uow(demo.db) as uow:
        uow.conn().execute(
            text("UPDATE demo_thing SET cls = 'restricted' WHERE id = :i"), {"i": thing}
        )
    assert hidden() == [True, True]


def test_a_modules_subject_takes_only_the_version_in_force_and_a_scope_item_any_published(
    demo: RtWorld, schema_dir: Path
) -> None:
    _route(schema_dir)
    data = yaml.safe_load((schema_dir / f"{PACKAGE}.yaml").read_text(encoding="utf-8"))
    data["version"] = "0.9.0"  # published, and not the one in force
    older = f"{data['package']}@0.9.0"
    path = schema_dir / f"{older}.yaml"
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    thing = _thing(demo)
    events = demo.count("events")
    with pytest.raises(e.RouteRuleError) as seen:
        demo.traveler(item=thing, route_package=older)
    assert str(seen.value) == e.MSG_ROUTE_NOT_IN_FORCE
    assert demo.count("events") == events
    assert demo.traveler(item=thing)
    # the built-in scope item: the older version of its own route is still taken
    original = dict(data, version="0.8.0")
    original["routes"] = yaml.safe_load(
        (FIXTURES / "packages" / f"{PACKAGE}.yaml").read_text(encoding="utf-8")
    )["routes"]
    scoped = f"{data['package']}@0.8.0"
    (schema_dir / f"{scoped}.yaml").write_text(
        yaml.safe_dump(original, sort_keys=False), encoding="utf-8"
    )
    assert demo.traveler(route_package=scoped)
