"""``CreateItem`` reads the item types of the pack the project has adopted (P2-REGISTER S2b)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

import pytest
from tl_adapters.db import DbTarget, open_uow
from tl_core.services.errors import (
    PsetValidationError,
    RecordNotFoundError,
    UnsupportedRecordTypeError,
)
from tl_core.services.psets import SetPsetValues, handle_set_pset_values
from tl_mod_schemareg.handlers.adoption import AdoptSchemaPackage
from tl_mod_schemareg.handlers.packages import (
    AnalyseSchemaPackage,
    ApproveSchemaPackage,
    DraftSchemaPackage,
    PublishSchemaPackage,
    SubmitSchemaPackage,
)
from tl_mod_schemareg.testing import ADMIN, RegistryWorld
from tl_mod_techreg import errors as e
from tl_mod_techreg.testing import ItemWorld
from tl_testkit.quality.punch_world import SCOPE

from .pack_data import NAME, pack, text_of

PACK = f"{NAME}@1.0.0"
PROJECT = SCOPE.removeprefix("project:")
OTHER = "P999"


def _publish(registry: RegistryWorld, data: dict[str, Any]) -> None:
    package_id = registry.do(DraftSchemaPackage, content=text_of(data)).stream_id
    registry.do(AnalyseSchemaPackage, package_id=package_id)
    registry.do(SubmitSchemaPackage, package_id=package_id)
    registry.do(ApproveSchemaPackage, ADMIN, package_id=package_id)
    registry.do(PublishSchemaPackage, ADMIN, package_id=package_id, auto_adopt=False)


def _adopt(registry: RegistryWorld, project: str = PROJECT, version: str = "1.0.0") -> None:
    registry.do(AdoptSchemaPackage, ADMIN, project=project, package=NAME, version=version)


@pytest.fixture
def registry(db: DbTarget) -> Iterator[RegistryWorld]:
    """The pack published in the ledger, adopted by no project; no rules of a test installed."""
    made = RegistryWorld(db)
    with made.installed():
        _publish(made, pack())
        yield made


@pytest.fixture
def people(db: DbTarget) -> ItemWorld:
    made = ItemWorld(db)
    made.people()
    return made


def _line(people: ItemWorld, key: str = "6-P-200") -> str:
    made = people.create("uma", item_type="piping.line", pack=PACK, key=key)
    return str(made.stream_id)


def _weld(people: ItemWorld, parent: str | None, **more: Any) -> Any:
    fields: dict[str, Any] = {"values": {"pack_weld": {"size_in": 6}}, **more}
    return people.create("uma", item_type="piping.weld", pack=PACK, parent_id=parent, **fields)


def test_an_unadopted_pack_answers_item_type_not_found(
    registry: RegistryWorld, people: ItemWorld
) -> None:
    with pytest.raises(RecordNotFoundError) as caught:
        _line(people)
    assert str(caught.value) == e.MSG_ITEM_TYPE
    assert not people.has("6-P-200")


def test_another_projects_adoption_does_not_count(
    registry: RegistryWorld, people: ItemWorld
) -> None:
    _adopt(registry, OTHER)
    with pytest.raises(RecordNotFoundError) as caught:
        _line(people)
    assert str(caught.value) == e.MSG_ITEM_TYPE


def test_only_the_adopted_version_and_its_types_are_known(
    registry: RegistryWorld, people: ItemWorld
) -> None:
    _adopt(registry)
    for item_type, named in (
        ("piping.spool", PACK),
        ("piping.line", f"{NAME}@2.0.0"),
        ("piping.line", "co.test.register@1.0.0"),  # a package with no item types
    ):
        with pytest.raises(RecordNotFoundError) as caught:
            people.create("uma", item_type=item_type, pack=named, key="X-1")
        assert str(caught.value) == e.MSG_ITEM_TYPE


def test_parent_numbering_psets_and_credit_come_from_the_pack(
    registry: RegistryWorld, people: ItemWorld
) -> None:
    _adopt(registry)
    line = _line(people)
    assert people.item_row(line)["credit_unit"] == "count"
    with pytest.raises(RecordNotFoundError) as needed:
        _weld(people, None, key="W1")
    assert str(needed.value) == e.MSG_PARENT_NEEDED
    weld = _weld(people, line)  # the field rule of the pack: allocated
    assert weld.key == "6-P-200-FW01"
    row = people.item_row(weld.stream_id)
    assert (row["credit_qty"], row["credit_unit"]) == ("6", "inch-dia")
    with pytest.raises(UnsupportedRecordTypeError) as wrong:
        _weld(people, weld.stream_id)
    assert str(wrong.value) == e.MSG_PARENT_TYPE


def test_a_create_without_the_required_pset_writes_nothing(
    registry: RegistryWorld, people: ItemWorld
) -> None:
    _adopt(registry)
    line = _line(people)
    before = people.scalar("SELECT count(*) FROM events")
    with pytest.raises(PsetValidationError) as caught:
        _weld(people, line, values={})
    assert str(caught.value) == e.MSG_PSETS
    assert people.scalar("SELECT count(*) FROM events") == before


def test_a_newer_version_is_read_only_once_the_pin_moves(
    registry: RegistryWorld, people: ItemWorld
) -> None:
    _adopt(registry)
    newer = f"{NAME}@1.1.0"
    _publish(registry, pack("1.1.0"))

    def refused(named: str) -> None:
        with pytest.raises(RecordNotFoundError) as caught:
            people.create("uma", item_type="piping.line", pack=named, key="L-NO")
        assert str(caught.value) == e.MSG_ITEM_TYPE

    refused(newer)
    _line(people, "L-OLD")
    _adopt(registry, version="1.1.0")
    refused(PACK)
    assert people.create("uma", item_type="piping.line", pack=newer, key="L-NEW").key == "L-NEW"


def test_a_cleared_required_value_is_accepted_and_shown_as_not_conforming(
    registry: RegistryWorld, people: ItemWorld
) -> None:
    """Platform rule (D22): a required value is not a refusal; history keeps the old one."""
    _adopt(registry)
    weld = _weld(people, _line(people))
    with open_uow(people.db) as uow:
        written = handle_set_pset_values(
            uow,
            SetPsetValues(
                actor="user:uma",
                source="test",
                scope=SCOPE,
                stream_id=weld.stream_id,
                expected_version=weld.version,
                pset="pack_weld",
                layer="standard",
                values={"size_in": None},
            ),
        )
    assert written.events[0].payload["conformance"] == "nonconformant"
    history = people.rows(
        "SELECT payload FROM events WHERE stream_id = :i AND event_type = 'Pset.ValuesSet' "
        "ORDER BY stream_version",
        i=weld.stream_id,
    )
    values = [
        (json.loads(p) if isinstance(p, str) else p)["values"]
        for p in (row["payload"] for row in history)
    ]
    assert values == [{"size_in": 6}, {"size_in": None}]


def test_a_create_without_the_required_value_succeeds_with_no_credit_quantity(
    registry: RegistryWorld, people: ItemWorld
) -> None:
    _adopt(registry)
    weld = _weld(people, _line(people), values={"pack_weld": {"welder": "AB"}})
    assert people.item_row(weld.stream_id)["credit_qty"] is None
