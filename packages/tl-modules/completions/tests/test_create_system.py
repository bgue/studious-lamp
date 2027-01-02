"""CreateSystem (P2-COMPLETIONS S2; ADR-0090 d1, d10): the two kinds, the traveler, the refusals."""

from __future__ import annotations

from typing import Any

import pytest
from completions_world import CompletionsWorld
from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.auth.errors import ForbiddenError
from tl_core.kit.errors import MSG_UNKNOWN, KitRuleError
from tl_core.schema_provider import get_provider
from tl_core.services.commands import CreateRecord, UpdateRecord, VoidRecord
from tl_core.services.errors import (
    DuplicateKeyError,
    RecordNotFoundError,
    ReservedKeyError,
    UnsupportedRecordTypeError,
)
from tl_core.services.records import (
    handle_create_record,
    handle_update_record,
    handle_void_record,
)
from tl_core.typed_ids import TypedIdError
from tl_core.util import new_ulid
from tl_mod_completions.errors import (
    MSG_GATE,
    MSG_KEY_SPACE,
    MSG_NEEDS_PARENT,
    MSG_NO_PARENT,
    MSG_NO_ROUTE,
    MSG_NOT_PROJECT,
    MSG_TWO_ROUTES,
)
from tl_mod_completions.handlers import create as completions_create
from tl_mod_completions.traveler_subject import SYSTEM_SUBJECT
from tl_mod_route.errors import MSG_ROUTE_NOT_IN_FORCE, MSG_SYSTEM_TRAVELER, RouteRuleError
from tl_mod_route.handlers import create as route_create
from tl_mod_route.readiness import WHY_LINKED
from tl_mod_route.route_source import resolve_route
from tl_schema.packages import StepInspection

SCOPE = "project:P123"


def _travelers(world: CompletionsWorld, subject: str) -> list[dict[str, Any]]:
    return world.rows("SELECT * FROM cur_route_traveler WHERE subject_id = :s", s=subject)


def test_a_system_has_no_traveler(world: CompletionsWorld) -> None:
    system = world.system()
    row = world.rows("SELECT * FROM cur_completions_system WHERE id = :i", i=system)[0]
    assert (row["kind"], row["parent_id"]) == ("system", None)
    assert _travelers(world, system) == []


def test_a_new_subsystem_has_one_traveler_whose_mc_waits_for_its_tags(
    world: CompletionsWorld,
) -> None:
    system = world.system()
    subsystem = world.subsystem(system)
    [traveler] = _travelers(world, subsystem)
    assert traveler["route_id"] == "subsystem-turnover"
    assert traveler["subject_type"] == "completions.System"
    views = world.views(str(traveler["id"]), "uma")
    assert {key: (str(v.state), v.why) for key, v in views.items()} == {
        "mc": ("not_ready", WHY_LINKED)
    }
    with open_uow(world.db, readonly=True) as uow:
        assert SYSTEM_SUBJECT.values(uow.conn(), subsystem) == {"kind": "subsystem"}


def test_the_created_event_comes_before_the_traveler(world: CompletionsWorld) -> None:
    system = world.system()
    made = world.call(
        "uma", "CreateSystem", kind="subsystem", key="200-01", title="Pumps", parent_id=system
    )
    types = [e.event_type for e in made.events]
    assert types.index("System.Created") < types.index("Traveler.Created")
    created = next(e for e in made.events if e.event_type == "System.Created")
    assert created.payload == {
        "record_id": made.stream_id,
        "kind": "subsystem",
        "key": "200-01",
        "parent_id": system,
        "title": "Pumps",
    }


def test_the_completions_word_is_enough_and_no_route_word_is_asked(
    world: CompletionsWorld,
) -> None:
    subsystem = world.subsystem(world.system("ann"), who="ann")
    assert len(_travelers(world, subsystem)) == 1


def test_a_person_without_the_word_is_refused(world: CompletionsWorld) -> None:
    events = world.count("events")
    with pytest.raises(ForbiddenError):
        world.system("vera")
    assert world.count("events") == events


def _refused(world: CompletionsWorld, error: type[Exception], text: str, **fields: Any) -> None:
    before = (world.count("events"), world.count("cur_core_record"))
    with pytest.raises(error, match=f"^{text}$" if text else None):
        world.call("uma", "CreateSystem", **{"title": "T", "key": "900", **fields})
    assert (world.count("events"), world.count("cur_core_record")) == before


def test_the_parent_refusals(world: CompletionsWorld) -> None:
    system = world.system()
    subsystem = world.subsystem(system)
    _refused(world, KitRuleError, MSG_NEEDS_PARENT, kind="subsystem")
    _refused(world, KitRuleError, MSG_NEEDS_PARENT, kind="subsystem", parent_id=subsystem)
    _refused(world, KitRuleError, MSG_NO_PARENT, kind="system", parent_id=system)


def test_a_missing_other_type_or_other_project_parent_is_one_missing_record(
    world: CompletionsWorld,
) -> None:
    absent = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"
    other_type = world.record("awp.IWP", "IWP-1")
    other_project = world.call(
        "ada", "CreateSystem", scope="project:P999", kind="system", key="200", title="Far"
    ).stream_id
    voided = world.system(key="300")
    with open_uow(world.db) as uow:
        sql = text("UPDATE cur_core_record SET voided = :v WHERE id = :i")
        uow.conn().execute(sql, {"v": True, "i": voided})
    for parent in (absent, other_type, str(other_project), voided):
        _refused(world, RecordNotFoundError, MSG_UNKNOWN, kind="subsystem", parent_id=parent)


def test_a_hidden_parent_is_a_missing_record(
    world: CompletionsWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    system = world.system()
    real = cf.is_hidden
    monkeypatch.setattr(
        cf, "is_hidden", lambda conn, i, viewer=None: i == system or real(conn, i, viewer)
    )
    _refused(world, RecordNotFoundError, MSG_UNKNOWN, kind="subsystem", parent_id=system)


def test_no_route_in_force_is_refused_and_writes_nothing(bare: CompletionsWorld) -> None:
    bare.publish(adopt=False)
    system = bare.system()
    _refused(bare, KitRuleError, MSG_NO_ROUTE, kind="subsystem", parent_id=system)
    bare.adopt()
    assert bare.subsystem(system)


def test_a_used_key_and_a_reserved_key_are_the_core_refusals(world: CompletionsWorld) -> None:
    system = world.system()
    _refused(world, DuplicateKeyError, "", kind="system", key="200")
    _refused(world, DuplicateKeyError, "", kind="subsystem", key="200", parent_id=system)
    _refused(world, ReservedKeyError, "", kind="system", key="200@A")


def test_the_generic_record_commands_refuse_a_system(world: CompletionsWorld) -> None:
    system = world.system()
    version = world.version(system)
    who, origin = "user:ada", "test"
    create = CreateRecord(
        actor=who, source=origin, scope=SCOPE, record_type="completions.System", title="x"
    )
    update = UpdateRecord(
        actor=who,
        source=origin,
        scope=SCOPE,
        stream_id=system,
        expected_version=version,
        changes={"title": "x"},
    )
    void = VoidRecord(
        actor=who,
        source=origin,
        scope=SCOPE,
        stream_id=system,
        expected_version=version,
        reason="x",
    )
    attempts: list[Any] = [
        (handle_create_record, create),
        (handle_update_record, update),
        (handle_void_record, void),
    ]
    events = world.count("events")
    for handler, command in attempts:
        with pytest.raises(UnsupportedRecordTypeError), open_uow(world.db) as uow:
            handler(uow, command)
    assert world.count("events") == events


def test_the_route_commands_neither_make_nor_void_a_turnover_traveler(
    world: CompletionsWorld,
) -> None:
    """ADR-0090 d10: only CreateSystem makes it, whatever route words the person holds."""
    system = world.system()
    subsystem = world.subsystem(system)
    traveler = world.traveler_of(subsystem)
    route = {
        "route_package": "co.acme.completions",
        "route_id": "subsystem-turnover",
        "route_version": 1,
    }
    events = world.count("events")
    for subject in (system, subsystem):
        with pytest.raises(RouteRuleError) as caught:
            world.call("con", "CreateTraveler", subject_id=subject, **route)
        assert str(caught.value) == MSG_SYSTEM_TRAVELER
    with pytest.raises(RouteRuleError) as caught:
        world.call("con", "VoidTraveler", traveler_id=traveler, reason="no")
    assert str(caught.value) == MSG_SYSTEM_TRAVELER
    assert world.count("events") == events


def test_a_turnover_route_with_an_inspection_step_is_refused(
    world: CompletionsWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The command asks its own word only, so it plans no gate inspection."""
    system = world.system()
    real = resolve_route

    def gated(package: str, route_id: str, version: int) -> Any:
        route = real(package, route_id, version)
        gate = StepInspection(point="hold", checklist="mc-check", party="contractor")
        return route.model_copy(
            update={"steps": [s.model_copy(update={"inspection": gate}) for s in route.steps]}
        )

    monkeypatch.setattr("tl_mod_route.handlers.create.resolve_route", gated)
    _refused(world, KitRuleError, MSG_GATE, kind="subsystem", parent_id=system)


def test_a_key_with_an_outer_space_and_another_scope_are_refused(world: CompletionsWorld) -> None:
    for key in ("200 ", " 200", "200\u00a0"):
        _refused(world, KitRuleError, MSG_KEY_SPACE, kind="system", key=key)
    events = world.count("events")
    with pytest.raises(KitRuleError, match=MSG_NOT_PROJECT):
        world.call("ada", "CreateSystem", scope="company", kind="system", key="200", title="T")
    assert world.count("events") == events


def test_the_route_is_the_highest_version_of_the_one_package_that_has_it(
    world: CompletionsWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    provider = get_provider()
    [ref] = [r for r in provider.effective(SCOPE).packages if r.name == "co.acme.completions"]
    doc = provider.registry().get(ref.name, ref.version)  # type: ignore[attr-defined]
    [route] = [r for r in doc.routes if r.id == "subsystem-turnover"]
    versions = [route.model_copy(update={"version": v}) for v in (1, 3, 2)]

    class Registry:
        def get(self, name: str, version: str) -> Any:
            return doc.model_copy(update={"routes": versions})

    class Provider:
        def __init__(self, *names: str) -> None:
            self.packages = [ref.model_copy(update={"name": n}) for n in names]

        def effective(self, scope: str) -> Any:
            return self

        def registry(self) -> Registry:
            return Registry()

    monkeypatch.setattr(completions_create, "get_provider", lambda: Provider("co.a"))
    package, found = completions_create.adopted_route(SCOPE)
    assert (package, found.version) == (f"co.a@{ref.version}", 3)
    monkeypatch.setattr(completions_create, "get_provider", lambda: Provider("co.a", "co.b"))
    with pytest.raises(KitRuleError, match=MSG_TWO_ROUTES):
        completions_create.adopted_route(SCOPE)


def test_a_version_adopted_during_the_act_makes_no_subsystem(
    world: CompletionsWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The signed step was looked for in the version the act began with, so no other is used."""
    system = world.system()
    monkeypatch.setattr(
        route_create, "adopted_package", lambda scope, name: "co.acme.completions@1.1.0"
    )
    _refused(world, RouteRuleError, MSG_ROUTE_NOT_IN_FORCE, kind="subsystem", parent_id=system)


def test_the_author_of_a_system_is_refused_an_id_in_its_title(world: CompletionsWorld) -> None:
    """S3b F6: the title is copied into checked streams."""
    with pytest.raises(TypedIdError, match="^title: use the record's key"):
        world.system(title=f"Water {new_ulid()}")
