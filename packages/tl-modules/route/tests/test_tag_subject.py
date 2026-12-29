"""``engineering.Tag`` as the subject of a traveler (P2-COMPLETIONS S1, ADR-0090 d2).

A route's ``applies_to.subtype`` is a lower case code, so the classes it names here are ``pump`` and
``motor``; the shipped standards spell theirs ``Pump`` and ``Motor`` (S1 report, open question).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from tl_adapters.db import open_uow
from tl_core.ledger import NewEvent
from tl_mod_assign.testing import PACKAGE, RtWorld
from tl_mod_engineering.handlers.tags import CreateTag, handle_create_tag
from tl_mod_engineering.traveler_subject import TAG_SUBJECT
from tl_mod_route import errors as e
from tl_mod_route import subjects
from tl_testkit.quality.punch_world import SCOPE

TAG = "engineering.Tag"


def _tag(world: RtWorld, number: str, class_code: str) -> str:
    cmd = CreateTag(
        actor="user:uma", source="test", scope=SCOPE, number=number, class_code=class_code
    )
    with open_uow(world.db) as uow:
        return str(handle_create_tag(uow, cmd).stream_id)


def _tag_class(world: RtWorld, code: str, mnemonic: str) -> None:
    created = {
        "record_type": "engineering.TagClass",
        "key": f"TC:{code}",
        "title": code,
        "psets": {},
    }
    defined = {
        "code": code,
        "label": code,
        "family": code,
        "required_psets": [],
        "itr_templates": [],
        "mnemonics": [mnemonic],
        "edition": "co.acme.standards@1.0.0",
    }
    with open_uow(world.db) as uow:
        uow.append(
            stream_id=f"C-{code}",
            stream_type="engineering.TagClass",
            scope="company",
            expected_version=0,
            events=[
                NewEvent(event_type="Record.Created", payload=created),
                NewEvent(event_type="TagClass.Defined", payload=defined),
            ],
            actor="user:seed",
            source="test",
            correlation_id="seed",
        )


@pytest.fixture
def tags(world: RtWorld, schema_dir: Path) -> dict[str, str]:
    """A pump and a motor, and the fixture route remade for tags of class ``pump``."""
    _tag_class(world, "pump", "P")
    _tag_class(world, "motor", "M")
    path = schema_dir / f"{PACKAGE}.yaml"
    package = yaml.safe_load(path.read_text(encoding="utf-8"))
    route = package["routes"][0]
    route["applies_to"] = {"record_type": TAG, "subtype": "pump"}
    route["steps"] = [{"key": "check", "name": "Check", "instruction": "Do it."}]
    path.write_text(yaml.safe_dump(package, sort_keys=False), encoding="utf-8")
    return {
        "pump": _tag(world, "47-P-0001", "pump"),
        "motor": _tag(world, "47-M-0001", "motor"),
    }


def test_the_registry_resolves_the_tag_and_reads_its_values(
    world: RtWorld, tags: dict[str, str]
) -> None:
    assert subjects.subjects()[TAG] is TAG_SUBJECT
    world.set_psets(tags["pump"], {"valve_data": {"size": 50, "unset": None}})
    with open_uow(world.db, readonly=True) as uow:
        found = dict(TAG_SUBJECT.values(uow.conn(), tags["pump"]))
    assert found == {
        "class_code": "pump",
        "area": "47",
        "mnemonic": "P",
        "psets.valve_data.size": 50,
    }


def test_a_pump_takes_a_traveler_and_a_motor_is_refused(
    world: RtWorld, tags: dict[str, str]
) -> None:
    events = world.count("events")
    with pytest.raises(e.RouteRuleError) as seen:
        world.traveler(item=tags["motor"])
    assert str(seen.value) == e.MSG_SUBTYPE and world.count("events") == events
    traveler = world.traveler(item=tags["pump"])
    row = world.traveler_row(traveler)
    assert row["subject_id"] == tags["pump"] and row["subject_type"] == TAG
    with pytest.raises(e.RouteStateError, match=e.MSG_EXISTS):
        world.traveler(item=tags["pump"])


@pytest.mark.parametrize("name", ["class_code", "area", "mnemonic", "psets.x.y"])
def test_an_input_may_not_shadow_a_tag_value(
    world: RtWorld, tags: dict[str, str], name: str
) -> None:
    inputs: dict[str, Any] = {name: "x"}
    with pytest.raises(e.RouteRuleError) as seen:
        world.traveler(item=tags["pump"], inputs=inputs)
    assert str(seen.value) == e.MSG_INPUTS
