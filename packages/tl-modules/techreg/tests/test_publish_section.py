"""Publishing a package with ``techreg.item_types`` (P2-REGISTER S2b): each refusal, its fixed text,
and a good pack with and without a route."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from typing import Any

import pytest
import yaml
from tl_adapters.db import DbTarget, create_schema
from tl_core.modules import resolve_package_loaders
from tl_core.services.errors import UnsupportedFieldError
from tl_mod_schemareg import analysis
from tl_mod_schemareg.analysis import parse_content
from tl_mod_schemareg.errors import InvalidSchemaPackageError
from tl_mod_schemareg.handlers.packages import (
    AnalyseSchemaPackage,
    ApproveSchemaPackage,
    DraftSchemaPackage,
    PublishSchemaPackage,
    SubmitSchemaPackage,
)
from tl_mod_schemareg.testing import ADMIN, RegistryWorld
from tl_mod_techreg import types_loader
from tl_mod_techreg.commands import ITEM_TYPE_PATTERN
from tl_schema.packages import ITEM_TYPE_KEY_PATTERN, PackageDoc
from tl_schema.registry import parse_package

from .pack_data import pack, route, text_of

#: A marker no fixed text holds: what the caller typed must not come back.
TYPED = "zzqx"


@pytest.fixture
def registry_world(new_db: Callable[[], DbTarget]) -> Iterator[RegistryWorld]:
    target = new_db()
    create_schema(target)
    made = RegistryWorld(target)
    with made.installed():
        yield made


def _submit(world: RegistryWorld, data: dict[str, Any]) -> str:
    package_id = world.do(DraftSchemaPackage, content=text_of(data)).stream_id
    world.do(AnalyseSchemaPackage, package_id=package_id)
    world.do(SubmitSchemaPackage, package_id=package_id)
    return str(package_id)


def _publish(world: RegistryWorld, data: dict[str, Any]) -> str:
    package_id = _submit(world, data)
    world.do(ApproveSchemaPackage, ADMIN, package_id=package_id)
    world.do(PublishSchemaPackage, ADMIN, package_id=package_id)
    return package_id


def _types(data: dict[str, Any]) -> list[dict[str, Any]]:
    return data["techreg.item_types"]


def _unknown_parent(data: dict[str, Any]) -> None:
    _types(data)[1]["parents"] = [f"piping.{TYPED}"]


def _unknown_pset(data: dict[str, Any]) -> None:
    _types(data)[1]["required_psets"] = [TYPED]


def _unknown_credit_pset(data: dict[str, Any]) -> None:
    _types(data)[1]["credit"]["from"] = f"psets.{TYPED}.size_in"


def _unknown_credit_property(data: dict[str, Any]) -> None:
    _types(data)[1]["credit"]["from"] = f"psets.pack_weld.{TYPED}"


def _credit_not_a_value(data: dict[str, Any]) -> None:
    _types(data)[1]["credit"]["from"] = f"{TYPED}.pack_weld.size_in"


def _twice(data: dict[str, Any]) -> None:
    _types(data).append(dict(_types(data)[0]))


def _unknown_rule(data: dict[str, Any]) -> None:
    _types(data)[0]["numbering"] = {"rule": TYPED}


def _unknown_field_rule(data: dict[str, Any]) -> None:
    _types(data)[0]["numbering"] = {"rule": "external", "field": TYPED}


def _empty_field_rule(data: dict[str, Any]) -> None:
    _types(data)[0]["numbering"] = {"rule": "external", "field": ""}


def _set_of_another_record(data: dict[str, Any]) -> None:
    data["psets"]["pack_weld"]["applies_to"] = ["core.Record"]


def _credit_set_of_another_record(data: dict[str, Any]) -> None:
    # the set the credit reads is one the type does not require
    data["psets"]["other_set"] = dict(data["psets"]["pack_weld"], applies_to=["core.Record"])
    _types(data)[1]["credit"]["from"] = "psets.other_set.size_in"


def _binds_another_record(data: dict[str, Any]) -> None:
    data["psets"]["other_set"] = dict(data["psets"]["pack_weld"], applies_to=["core.Record"])


def _unknown_route(data: dict[str, Any]) -> None:
    data["routes"] = [route("test-route")]
    _types(data)[1]["route"] = TYPED


REFUSED: list[tuple[str, Callable[[dict[str, Any]], None], str]] = [
    ("parent", _unknown_parent, "T002 techreg.item_types.1.parents: " + "item types: a parent"),
    ("pset", _unknown_pset, "T004 techreg.item_types.1.required_psets: item types: a required"),
    ("credit pset", _unknown_credit_pset, "T005 techreg.item_types.1.credit: item types:"),
    ("credit property", _unknown_credit_property, "T005 techreg.item_types.1.credit: item types:"),
    ("credit path", _credit_not_a_value, "T005 techreg.item_types.1.credit: item types:"),
    ("duplicate", _twice, "T001 techreg.item_types.2.key: item types: a key is used twice"),
    ("rule", _unknown_rule, "T003 techreg.item_types.0.numbering: item types:"),
    ("field rule", _unknown_field_rule, "T003 techreg.item_types.0.numbering: item types:"),
    ("empty field rule", _empty_field_rule, "T003 techreg.item_types.0.numbering: item types:"),
    ("set not of the item", _set_of_another_record, "T007 techreg.item_types.1.required_psets:"),
    (
        "credit set not of the item",
        _credit_set_of_another_record,
        "T007 techreg.item_types.1.credit: item types:",
    ),
    ("binds another record", _binds_another_record, "T008 psets.1.applies_to: item types:"),
    ("route", _unknown_route, "T006 techreg.item_types.1.route: item types: the route"),
]


@pytest.mark.parametrize(("name", "edit", "found"), REFUSED, ids=[r[0] for r in REFUSED])
def test_a_bad_section_is_refused_and_writes_nothing(
    registry_world: RegistryWorld,
    name: str,
    edit: Callable[[dict[str, Any]], None],
    found: str,
) -> None:
    data = pack()
    edit(data)
    world = registry_world
    package_id = world.do(DraftSchemaPackage, content=text_of(data)).stream_id
    world.do(AnalyseSchemaPackage, package_id=package_id)
    before = int(world.scalar("SELECT COUNT(*) FROM events"))
    with pytest.raises(InvalidSchemaPackageError) as caught:
        world.do(SubmitSchemaPackage, package_id=package_id)
    message = str(caught.value)
    assert found in message and TYPED not in message, message
    assert int(world.scalar("SELECT COUNT(*) FROM events")) == before


@pytest.mark.parametrize(("name", "edit", "found"), REFUSED, ids=[r[0] for r in REFUSED])
def test_the_publish_loader_refuses_the_same_without_the_typed_text(
    name: str, edit: Callable[[dict[str, Any]], None], found: str
) -> None:
    data = pack()
    edit(data)
    doc: PackageDoc = parse_content(text_of(data))
    loaders = [f for f in resolve_package_loaders() if f is types_loader.load_package_item_types]
    assert len(loaders) == 1
    with pytest.raises(UnsupportedFieldError) as caught:
        loaders[0](None, None, doc)  # type: ignore[arg-type]
    assert TYPED not in str(caught.value) and str(caught.value).startswith("item types: ")


def test_a_draft_with_a_repeated_key_is_refused_and_writes_nothing(
    registry_world: RegistryWorld,
) -> None:
    content = text_of(pack()) + f"description: {TYPED}\n"
    world = registry_world
    before = int(world.scalar("SELECT COUNT(*) FROM events"))
    with pytest.raises(InvalidSchemaPackageError) as caught:
        world.do(DraftSchemaPackage, content=content)
    message = str(caught.value)
    assert "a mapping key is repeated" in message and TYPED not in message, message
    assert int(world.scalar("SELECT COUNT(*) FROM events")) == before


def test_publish_itself_refuses_a_bad_section_and_writes_nothing(
    registry_world: RegistryWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = pack()
    _unknown_parent(data)
    world = registry_world
    with monkeypatch.context() as patched:  # as if approved before the rule existed
        patched.setattr(analysis, "lint_errors", lambda doc: [])
        package_id = _submit(world, data)
    world.do(ApproveSchemaPackage, ADMIN, package_id=package_id)
    before = int(world.scalar("SELECT COUNT(*) FROM events"))
    with pytest.raises(UnsupportedFieldError) as caught:
        world.do(PublishSchemaPackage, ADMIN, package_id=package_id)
    assert str(caught.value) == "item types: a parent is not an item type of this package"
    assert int(world.scalar("SELECT COUNT(*) FROM events")) == before
    assert world.package(package_id).state == "Approved"


def test_a_pack_with_no_route_publishes(registry_world: RegistryWorld) -> None:
    package_id = _publish(registry_world, pack())
    assert registry_world.package(package_id).state == "Published"


def test_a_pack_with_a_route_of_its_own_publishes(registry_world: RegistryWorld) -> None:
    data = pack()
    data["routes"] = [route("test-route")]
    _types(data)[1]["route"] = "test-route"
    package_id = _publish(registry_world, data)
    assert registry_world.package(package_id).state == "Published"


def test_the_section_reads_back_under_its_own_keys() -> None:
    doc = parse_package(text_of(pack()), source="t")
    dumped = yaml.safe_dump(doc.model_dump(mode="json", exclude_none=True))
    again = parse_package(dumped, source="t")
    assert again == doc
    assert doc.model_dump(mode="json")["techreg.item_types"][1]["credit"]["from"] == (
        "psets.pack_weld.size_in"
    )


def test_a_project_package_cannot_carry_item_types() -> None:
    data = pack() | {"kind": "project", "project": "P1", "psets": {}}
    with pytest.raises(Exception, match="only a company package can carry item types"):
        parse_package(text_of(data), source="t")


def test_an_item_type_key_is_the_shape_the_command_takes() -> None:
    assert f"^{ITEM_TYPE_KEY_PATTERN.pattern}$" == ITEM_TYPE_PATTERN
    longest = f"a{'b' * 31}.c{'d' * 31}"
    assert len(longest) == 65 and re.fullmatch(ITEM_TYPE_PATTERN, longest)
    data = pack()
    _types(data)[0]["key"] = longest
    _types(data)[1]["parents"] = [longest]
    assert parse_package(text_of(data), source="t")
    _types(data)[0]["key"] = f"{TYPED}.A"
    with pytest.raises(Exception, match="an item type key is") as caught:
        parse_package(text_of(data), source="t")
    assert TYPED not in str(caught.value)
