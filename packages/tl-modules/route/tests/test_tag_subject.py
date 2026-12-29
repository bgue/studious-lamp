"""``engineering.Tag`` as the subject of a traveler (P2-COMPLETIONS S1, ADR-0090 d2).

A route's ``applies_to.subtype`` is the tag's class code as the standards spell it (``Pump``).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_mod_assign.testing import PACKAGE, RtWorld
from tl_mod_engineering.errors import TagSupersededError
from tl_mod_engineering.handlers.tags import (
    CreateTag,
    RenameTag,
    handle_create_tag,
    handle_rename_tag,
)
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


@pytest.fixture
def tags(world: RtWorld, schema_dir: Path) -> dict[str, str]:
    """A pump and a motor, and the fixture route remade for tags of class ``Pump``."""
    path = schema_dir / f"{PACKAGE}.yaml"
    package = yaml.safe_load(path.read_text(encoding="utf-8"))
    route = package["routes"][0]
    route["applies_to"] = {"record_type": TAG, "subtype": "Pump"}
    route["steps"] = [{"key": "check", "name": "Check", "instruction": "Do it."}]
    path.write_text(yaml.safe_dump(package, sort_keys=False), encoding="utf-8")
    return {
        "pump": _tag(world, "47-P-0001", "Pump"),
        "motor": _tag(world, "47-M-0001", "Motor"),
    }


def test_the_registry_resolves_the_tag_and_reads_its_values(
    world: RtWorld, tags: dict[str, str]
) -> None:
    assert subjects.subjects()[TAG] is TAG_SUBJECT
    world.set_psets(
        tags["pump"],
        {
            "valve_data": {"size": 50, "unset": None, "x": {"note": 53}},
            "enrich": {"probe": {"size": 51}},  # the layers other than the standard one
            "prj": {"p123": {"size": 52}},
        },
    )
    with open_uow(world.db, readonly=True) as uow:
        found = dict(TAG_SUBJECT.values(uow.conn(), tags["pump"]))
    assert found == {
        "class_code": "Pump",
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


@pytest.mark.parametrize("ended", ["Superseded", "Deleted"])
def test_a_tag_that_was_replaced_or_deleted_takes_no_traveler(
    world: RtWorld, tags: dict[str, str], ended: str
) -> None:
    old, takes = tags["pump"], tags["pump"]
    with open_uow(world.db) as uow:
        if ended == "Superseded":
            renamed = RenameTag(
                actor="user:uma",
                source="test",
                scope=SCOPE,
                stream_id=old,
                new_number="47-P-0002",
                reason="Renumbered",
            )
            takes = str(handle_rename_tag(uow, renamed).stream_id)
        else:
            uow.conn().execute(
                text("UPDATE cur_core_record SET status = 'Deleted' WHERE id = :i"), {"i": old}
            )
    events = world.count("events")
    with pytest.raises(TagSupersededError) as seen:
        world.traveler(item=old)
    assert str(seen.value) == f"tag 47-P-0001 is {ended} and takes no traveler"
    assert world.count("events") == events
    if takes != old:
        world.traveler(item=takes)


@pytest.mark.parametrize("name", ["class_code", "area", "mnemonic", "psets.x.y"])
def test_an_input_may_not_shadow_a_tag_value(
    world: RtWorld, tags: dict[str, str], name: str
) -> None:
    with open_uow(world.db) as uow:  # a value the tag does not have is kept from an input too
        uow.conn().execute(
            text("UPDATE cur_engineering_tag SET area = NULL, mnemonic = NULL WHERE id = :i"),
            {"i": tags["pump"]},
        )
    inputs: dict[str, Any] = {name: "x"}
    with pytest.raises(e.RouteRuleError) as seen:
        world.traveler(item=tags["pump"], inputs=inputs)
    assert str(seen.value) == e.MSG_INPUTS
