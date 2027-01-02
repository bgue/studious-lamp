"""Travelers on register items (P2-REGISTER S4a): the ``techreg.Item`` subject entry and the
piping pack 1.1.0, through ``route``'s ``CreateTraveler``."""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
import yaml
from sqlalchemy import text
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core import confidentiality as cf
from tl_core.modules import resolve_traveler_subjects
from tl_core.services.errors import UnsupportedRecordTypeError
from tl_core.services.links import AddLink, RetractLink, handle_add_link, handle_retract_link
from tl_core.services.psets import SetPsetValues, handle_set_pset_values
from tl_core.util import new_ulid
from tl_mod_assign import testing as rt
from tl_mod_route import errors as route_errors
from tl_mod_route.readiness import read_effective
from tl_mod_schemareg.errors import ImpactReviewRequiredError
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
from tl_mod_techreg.rules import StaticRules, installed
from tl_mod_techreg.traveler_subject import ITEM_SUBJECT
from tl_schema.packages import PackageDoc
from tl_testkit.kit.world import LEAD, SCOPE, KitWorld

REPO = Path(__file__).resolve().parents[4]
NAME = "co.acme.techreg.piping"
PACK = f"{NAME}@1.1.0"
DATA = REPO / "dev" / "seed" / "demo_project" / "data"
PROJECT = SCOPE.removeprefix("project:")
WELD = {
    "size_in": 6,
    "weld_type": "BW",
    "shop_or_field": "field",
    "pwht_required": False,
}


def _text(version: str) -> str:
    return (DATA / f"{NAME}@{version}.yaml").read_text("utf-8")


def _publish(registry: RegistryWorld, version: str, content: str | None = None) -> None:
    content = content or _text(version)
    package_id = registry.do(DraftSchemaPackage, content=content).stream_id
    registry.do(AnalyseSchemaPackage, package_id=package_id)
    registry.do(SubmitSchemaPackage, package_id=package_id)
    registry.do(ApproveSchemaPackage, ADMIN, package_id=package_id)
    registry.do(PublishSchemaPackage, ADMIN, package_id=package_id, auto_adopt=False)


class Register(KitWorld):
    """The people of the kit suite (``lead`` holds every word) on a project with the pack."""

    def line(self) -> str:
        data = {"class": "A1A", "size": 6, "service": "Crude feed", "fluid_code": "P"}
        return self.item("piping.line", key=f"L-{new_ulid()[-12:]}", values={"piping_line": data})

    def iso(self) -> str:
        return self.item("piping.iso", key=f"I-{new_ulid()[-12:]}", parent_id=self.line())

    def weld(self, parent: str | None = None, **values: Any) -> str:
        given = {k: v for k, v in {**WELD, **values}.items() if v is not None}
        return self.item("piping.weld", parent_id=parent or self.iso(), values={"weld": given})

    def item(self, item_type: str, **fields: Any) -> str:
        return str(self.call("CreateItem", item_type=item_type, pack=PACK, **fields).stream_id)

    def traveler(self, item: str, **more: Any) -> str:
        fields: dict[str, Any] = {
            "route_package": NAME,
            "route_id": "cs-butt-weld",
            "route_version": 1,
            **more,
        }
        return str(self.call("CreateTraveler", subject_id=item, **fields).stream_id)

    def steps(self, traveler: str) -> dict[str, dict[str, Any]]:
        raw = self.scalar("SELECT steps_json FROM cur_route_traveler WHERE id = :i", i=traveler)
        return {s["key"]: s for s in (json.loads(raw) if isinstance(raw, str) else raw)}

    def inspections(self, traveler: str) -> list[dict[str, Any]]:
        return self.rows("SELECT * FROM cur_quality_inspection WHERE subject_id = :i", i=traveler)

    def link(self, from_id: str, to_id: str) -> str:
        cmd = AddLink(
            actor=f"user:{LEAD}",
            source="test",
            scope=SCOPE,
            from_id=from_id,
            to_id=to_id,
            relation="belongs_to",
            link_source="rule",
        )
        with cf.system_view(), open_uow(self.db) as uow:
            return str(handle_add_link(uow, cmd, by_module=True).stream_id)

    def unlink(self, link_id: str) -> None:
        cmd = RetractLink(
            actor=f"user:{LEAD}", source="test", scope=SCOPE, link_id=link_id, reason="test"
        )
        with cf.system_view(), open_uow(self.db) as uow:
            handle_retract_link(uow, cmd, by_module=True)

    def values(self, item: str) -> dict[str, Any]:
        with open_uow(self.db, readonly=True) as uow:
            return dict(ITEM_SUBJECT.values(uow.conn(), item))

    def iwps(self, item: str) -> list[str]:
        assert ITEM_SUBJECT.iwps is not None
        with open_uow(self.db, readonly=True) as uow:
            return list(ITEM_SUBJECT.iwps(uow.conn(), item))


def _adopt(registry: RegistryWorld, version: str) -> None:
    """Pin ``version``, with the digest of the impact report when the change asks for it."""
    pin: dict[str, Any] = {"project": PROJECT, "package": NAME, "version": version}
    try:
        registry.do(AdoptSchemaPackage, ADMIN, **pin)
    except ImpactReviewRequiredError as exc:
        digest = re.findall(r"[0-9a-f]{64}", str(exc))[0]
        registry.do(AdoptSchemaPackage, ADMIN, impact_sha256=digest, **pin)


@contextmanager
def _project(target: DbTarget) -> Iterator[tuple[RegistryWorld, Register]]:
    """A ledger with the people of the register; no package yet."""
    create_schema(target)
    registry = RegistryWorld(target)
    with registry.installed():
        made = Register(target, "techreg")
        made.people()
        try:
            yield registry, made
        finally:
            made.close()


@pytest.fixture
def register(new_db: Callable[[], DbTarget]) -> Iterator[Register]:
    with _project(new_db()) as (registry, made):
        _publish(registry, "1.1.0")
        _adopt(registry, "1.1.0")
        yield made


def _refused(
    register: Register, run: Callable[[], Any], error: type[Exception], message: str
) -> None:
    before = register.event_count()
    with pytest.raises(error) as caught:
        run()
    assert str(caught.value) == message
    assert register.event_count() == before


# --- the entry ----------------------------------------------------------------------------------


def test_the_registered_entry_resolves_in_a_full_install(
    new_db: Callable[[], DbTarget], tmp_path: Path
) -> None:
    assert resolve_traveler_subjects()["techreg.Item"] is ITEM_SUBJECT
    with rt.provider(tmp_path):  # a broken entry would stop the scope item's traveler too
        target = new_db()
        create_schema(target)
        world = rt.RtWorld(target)
        world.people()
        world.editions()
        assert world.traveler_row(world.traveler())["subject_type"] == "awp.ScopeItem"


def test_the_values_are_the_fields_and_the_standard_layer_and_all_are_reserved(
    register: Register,
) -> None:
    weld = register.weld(schedule="40")
    with open_uow(register.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_core_record SET psets_json = :v WHERE id = :i"),
            {
                "v": json.dumps(
                    {
                        "weld": {**WELD, "schedule": None, "x": {"stamp": "AB"}},
                        "prj": {"weld": {"note": "n"}},
                    }
                ),
                "i": weld,
            },
        )
    found = register.values(weld)
    assert found["key"].endswith("-FW01") and found["item_type"] == "piping.weld"
    assert found["psets.weld.size_in"] == 6 and found["psets.weld.pwht_required"] is False
    assert found["credit_qty"] == "6" and found["credit_unit"] == "inch-dia"
    assert sorted(found) == sorted(
        ["key", "item_type", "credit_qty", "credit_unit", *(f"psets.weld.{n}" for n in WELD)]
    )
    assert ITEM_SUBJECT.subtype_field == "item_type"
    assert ITEM_SUBJECT.quantity_field == "credit_qty"
    assert ITEM_SUBJECT.reserved == (
        "key",
        "item_type",
        "revision",
        "credit_qty",
        "credit_unit",
        "psets.",
        "samples.",
    )


def test_the_iwps_are_those_of_the_scope_item_in_order_without_retracted_links(
    register: Register,
) -> None:
    scope_item, other = register.record("awp.ScopeItem"), register.record("awp.ScopeItem")
    iwps = [register.record("awp.IWP") for _ in range(3)]
    weld = register.weld()
    assert register.iwps(weld) == []
    register.link(weld, iwps[2])  # not through a scope item
    assert register.iwps(weld) == []
    register.link(weld, scope_item)
    link = register.link(scope_item, iwps[0])
    register.link(scope_item, iwps[1])
    register.link(scope_item, register.record("awp.ScopeItem"))  # not a package
    register.link(register.record("awp.ScopeItem"), iwps[2])  # not this item's
    assert register.iwps(weld) == sorted(iwps[:2])
    register.unlink(link)
    assert register.iwps(weld) == [iwps[1]]
    second = register.link(weld, other)
    register.link(other, iwps[0])
    register.unlink(second)
    assert register.iwps(weld) == [iwps[1]]


# --- a traveler on a weld -----------------------------------------------------------------------


@pytest.mark.parametrize("pwht", [True, False])
def test_a_traveler_takes_its_route_from_the_pack_and_its_steps_from_the_values(
    register: Register, pwht: bool
) -> None:
    scope_item, iwp = register.record("awp.ScopeItem"), register.record("awp.IWP")
    register.link(scope_item, iwp)
    weld = register.weld(pwht_required=pwht)
    register.link(weld, scope_item)
    traveler = register.traveler(weld)
    steps = register.steps(traveler)
    assert [k for k, s in steps.items() if s["included"]] == [
        "fitup",
        "weld",
        "visual",
        *(["pwht"] if pwht else []),
    ]
    (inspection,) = register.inspections(traveler)
    assert inspection["point"] == "hold" and inspection["for_iwp_id"] == iwp
    _refused(
        register,
        lambda: register.traveler(weld),
        route_errors.RouteStateError,
        route_errors.MSG_EXISTS,
    )


@pytest.mark.parametrize("name", ["psets.weld.size_in", "samples.rt", "revision", "item_type"])
def test_an_input_may_not_name_a_value_of_the_item(register: Register, name: str) -> None:
    weld = register.weld()
    _refused(
        register,
        lambda: register.traveler(weld, inputs={name: "1"}),
        route_errors.RouteRuleError,
        route_errors.MSG_INPUTS,
    )


@pytest.mark.parametrize("how", ["superseded", "void"])
def test_a_superseded_or_void_item_takes_no_traveler(register: Register, how: str) -> None:
    weld = register.weld()
    if how == "void":
        register.call("VoidItem", item=weld, reason="twice")
    else:
        register.call("SupersedeItem", item=weld, reason="cut out")
    run = lambda: register.traveler(weld)  # noqa: E731
    _refused(register, run, UnsupportedRecordTypeError, e.MSG_NOT_ACTIVE)


@pytest.mark.parametrize(
    ("values", "named"),
    [
        ({"size_in": None}, "weld.size_in"),
        ({"pwht_required": None}, "weld.pwht_required"),
        ({"weld_type": None, "shop_or_field": None}, "weld.weld_type, weld.shop_or_field"),
    ],
)
def test_a_missing_required_value_is_refused_by_name(
    register: Register, values: dict[str, Any], named: str
) -> None:
    weld = register.weld(**values)
    _refused(
        register,
        lambda: register.traveler(weld),
        UnsupportedRecordTypeError,
        e.MSG_REQUIRED_VALUES.format(names=named),
    )


def test_an_empty_text_is_a_missing_value_and_false_is_not(register: Register) -> None:
    weld = register.weld(pwht_required=False)
    register.values(weld)
    with open_uow(register.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_core_record SET psets_json = :v WHERE id = :i"),
            {"v": json.dumps({"weld": {**WELD, "weld_type": ""}}), "i": weld},
        )
    with pytest.raises(UnsupportedRecordTypeError) as caught:
        register.values(weld)
    assert str(caught.value) == e.MSG_REQUIRED_VALUES.format(names="weld.weld_type")


def test_an_item_whose_pack_is_gone_is_refused(register: Register) -> None:
    weld = register.weld()
    with installed(StaticRules()):
        _refused(
            register, lambda: register.traveler(weld), UnsupportedRecordTypeError, e.MSG_PACK_GONE
        )


def test_an_item_whose_type_has_no_route_is_refused(register: Register) -> None:
    line = register.line()
    with pytest.raises(UnsupportedRecordTypeError) as caught:
        register.values(line)
    assert str(caught.value) == e.MSG_NO_ROUTE


@pytest.mark.parametrize("blank", ["   ", "\t"])
def test_a_text_of_spaces_is_a_missing_value(register: Register, blank: str) -> None:
    weld = register.weld()
    with open_uow(register.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_core_record SET psets_json = :v WHERE id = :i"),
            {"v": json.dumps({"weld": {**WELD, "weld_type": blank}}), "i": weld},
        )
    with pytest.raises(UnsupportedRecordTypeError) as caught:
        register.values(weld)
    assert str(caught.value) == e.MSG_REQUIRED_VALUES.format(names="weld.weld_type")


# --- the version in force -----------------------------------------------------------------------


def test_a_published_version_the_project_has_not_adopted_gives_no_traveler(
    new_db: Callable[[], DbTarget],
) -> None:
    with _project(new_db()) as (registry, register):
        _publish(registry, "1.0.0")
        _adopt(registry, "1.0.0")
        _publish(registry, "1.1.0")
        data = {"class": "A1A", "size": 6, "service": "Crude feed", "fluid_code": "P"}
        line = str(
            register.call(
                "CreateItem",
                item_type="piping.line",
                pack=f"{NAME}@1.0.0",
                key="L-1",
                values={"piping_line": data},
            ).stream_id
        )
        iso = register.call(
            "CreateItem",
            item_type="piping.iso",
            pack=f"{NAME}@1.0.0",
            key="I-1",
            parent_id=line,
        ).stream_id
        weld = str(
            register.call(
                "CreateItem",
                item_type="piping.weld",
                pack=f"{NAME}@1.0.0",
                parent_id=str(iso),
                values={"weld": {"size_in": 6}},
            ).stream_id
        )
        _refused(
            register,
            lambda: register.traveler(weld),  # the name takes 1.0.0, which has no route
            route_errors.RouteRuleError,
            route_errors.MSG_ROUTE_UNKNOWN,
        )


def test_a_newer_route_that_is_only_published_is_not_taken(new_db: Callable[[], DbTarget]) -> None:
    with _project(new_db()) as (registry, register):
        _publish(registry, "1.1.0")
        _adopt(registry, "1.1.0")
        _publish(registry, "1.2.0", _text("1.1.0").replace("version: 1.1.0\n", "version: 1.2.0\n"))
        weld = register.weld()
        traveler = register.traveler(weld)
        stored = register.scalar(
            "SELECT route_package FROM cur_route_traveler WHERE id = :i", i=traveler
        )
        assert stored == PACK


def test_a_traveler_keeps_its_version_after_a_later_adoption(
    new_db: Callable[[], DbTarget],
) -> None:
    plain = _text("1.1.0").replace("        evidence: {form: weld-fitup-record, version: 1}\n", "")
    assert plain != _text("1.1.0")  # a fit-up that is recorded without a form
    with _project(new_db()) as (registry, register):
        _publish(registry, "1.1.0", plain)
        _adopt(registry, "1.1.0")
        weld = register.weld()
        traveler = register.traveler(weld)
        other = register.weld()
        _publish(registry, "1.2.0", plain.replace("version: 1.1.0\n", "version: 1.2.0\n"))
        _adopt(registry, "1.2.0")
        register.call("RecordStep", traveler_id=traveler, step_key="fitup")
        with open_uow(register.db, readonly=True) as uow:
            conn = uow.conn()
            with cf.use_viewer(cf.viewer_for_actor(conn, f"user:{LEAD}")):
                states = {v.key: str(v.state) for v in read_effective(conn, traveler)}
        assert states["fitup"] == "done"
        second = register.traveler(other)  # the name takes the version now in force
        packages = {
            made: register.scalar(
                "SELECT route_package FROM cur_route_traveler WHERE id = :i", i=made
            )
            for made in (traveler, second)
        }
        assert packages == {traveler: PACK, second: f"{NAME}@1.2.0"}


def test_a_weld_made_under_1_0_0_needs_its_values_once_1_1_0_is_adopted(
    new_db: Callable[[], DbTarget],
) -> None:
    with _project(new_db()) as (registry, register):
        _publish(registry, "1.0.0")
        _adopt(registry, "1.0.0")
        old = f"{NAME}@1.0.0"
        data = {"class": "A1A", "size": 6, "service": "Crude feed", "fluid_code": "P"}
        line = register.call(
            "CreateItem",
            item_type="piping.line",
            pack=old,
            key="L-1",
            values={"piping_line": data},
        ).stream_id
        iso = register.call(
            "CreateItem", item_type="piping.iso", pack=old, key="I-1", parent_id=str(line)
        ).stream_id
        made = register.call(
            "CreateItem",
            item_type="piping.weld",
            pack=old,
            parent_id=str(iso),
            values={"weld": {"size_in": 6}},
        )
        weld = str(made.stream_id)
        _publish(registry, "1.1.0")
        _adopt(registry, "1.1.0")
        _refused(
            register,
            lambda: register.traveler(weld),
            UnsupportedRecordTypeError,
            e.MSG_REQUIRED_VALUES.format(
                names="weld.weld_type, weld.shop_or_field, weld.pwht_required"
            ),
        )
        with open_uow(register.db) as uow:
            handle_set_pset_values(
                uow,
                SetPsetValues(
                    actor=f"user:{LEAD}",
                    source="test",
                    scope=SCOPE,
                    stream_id=weld,
                    expected_version=register.version(weld),
                    pset="weld",
                    layer="standard",
                    values={"weld_type": "BW", "shop_or_field": "field", "pwht_required": True},
                ),
            )
        assert register.steps(register.traveler(weld))["pwht"]["included"] is True


# --- the pack -----------------------------------------------------------------------------------


def _data(version: str) -> dict[str, Any]:
    return dict(yaml.safe_load((DATA / f"{NAME}@{version}.yaml").read_text("utf-8")))


def test_the_pack_is_1_0_0_plus_the_route_and_the_required_values() -> None:
    old, new = _data("1.0.0"), _data("1.1.0")
    routes = new.pop("routes")
    weld = new["techreg.item_types"][3]
    assert weld.pop("route") == "cs-butt-weld"
    assert weld.pop("required_values") == [
        "weld.size_in",
        "weld.weld_type",
        "weld.shop_or_field",
        "weld.pwht_required",
    ]
    assert {**new, "version": "1.0.0"} == old
    steps = routes[0]["steps"]
    assert [s["key"] for s in steps] == ["fitup", "weld", "visual", "pwht", "nde"]
    assert sum(s["credit"]["weight"] for s in steps) == 100
    PackageDoc.model_validate(_data("1.1.0"))


def test_a_project_on_1_0_0_adopts_1_1_0_after_the_impact_report(
    new_db: Callable[[], DbTarget],
) -> None:
    target = new_db()
    create_schema(target)
    registry = RegistryWorld(target)
    with registry.installed():
        _publish(registry, "1.0.0")
        _publish(registry, "1.1.0")
        adopt: dict[str, Any] = {"project": PROJECT, "package": NAME}
        registry.do(AdoptSchemaPackage, ADMIN, version="1.0.0", **adopt)
        with pytest.raises(ImpactReviewRequiredError) as caught:  # a constraining change
            registry.do(AdoptSchemaPackage, ADMIN, version="1.1.0", **adopt)
        digest = re.findall(r"[0-9a-f]{64}", str(caught.value))[0]
        registry.do(AdoptSchemaPackage, ADMIN, version="1.1.0", impact_sha256=digest, **adopt)
