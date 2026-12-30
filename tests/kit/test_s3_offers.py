"""What the kit offers a viewer: state and table word, nothing else."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest
from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.actions import ActionOffer, Level, allowed_actions
from tl_core.auth.module_roles import holder_for_actor
from tl_core.kit.offers import actions_hook, readable_types
from tl_core.modules import load_modules
from tl_mod_scaffold import _kit
from tl_testkit.scaffold.scaffold_world import SCOPE, World

USER_ACTS = {
    "Requested": ["DesignScaffold", "RemoveScaffold"],
    "Designed": ["ErectScaffold", "RemoveScaffold"],
    "Erecting": ["InspectScaffold"],
    "Inspected": ["InspectScaffold", "ReleaseScaffold", "ModifyScaffold", "DismantleScaffold"],
    "In Use": ["InspectScaffold", "ModifyScaffold", "DismantleScaffold"],
    "Modify": ["InspectScaffold", "DismantleScaffold"],
    "Dismantle": ["RemoveScaffold"],
    "Removed": [],
}
GREEN_STATES = ("Erecting", "Modify", "Inspected", "In Use")


def offers(
    world: World, record_id: str, *levels: str, kit: Any = _kit.KIT, record: str = "Scaffold"
) -> list[ActionOffer]:
    hook = actions_hook(kit, record)
    with open_uow(world.db, readonly=True) as uow:
        return hook(uow.conn(), record_id, lambda level: level in levels)


def set_state(world: World, record_id: str, state: str | None) -> None:
    with cf.system_view(), open_uow(world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_core_record SET status = :s WHERE id = :i"),
            {"s": state, "i": record_id},
        )


def names(found: list[ActionOffer]) -> list[str]:
    return [o.command for o in found]


def test_each_state_by_each_level(world: World) -> None:
    sid = world.register()
    for state, expected in USER_ACTS.items():
        set_state(world, sid, state)
        controller = ["TagScaffoldGreen"] if state in GREEN_STATES else []
        order = [c.name for c in _kit.KIT.commands]
        assert names(offers(world, sid, "user")) == expected, state
        assert names(offers(world, sid, "controller")) == controller, state
        assert names(offers(world, sid, "user", "controller")) == sorted(
            expected + controller, key=order.index
        ), state
        assert offers(world, sid, "admin") == offers(world, sid) == []


def test_an_unmoved_record_is_in_the_initial_state_and_carries_the_label(world: World) -> None:
    sid = world.register()
    set_state(world, sid, None)
    assert offers(world, sid, "user") == [
        ActionOffer(command="DesignScaffold", label="Design the scaffold"),
        ActionOffer(command="RemoveScaffold", label="Remove the scaffold, or withdraw the request"),
    ]


def test_company_and_unknown_words_are_never_offered(world: World) -> None:
    sid = world.register()
    for word in ("company", "scaffold.no_such_word", "nonsense"):
        kit = replace(
            _kit.KIT,
            commands=(replace(_kit.KIT.command("DesignScaffold"), word=word),),
        )
        hook = actions_hook(kit, "Scaffold")
        with open_uow(world.db, readonly=True) as uow:
            assert hook(uow.conn(), sid, lambda level: True) == [], word


def test_voided_closed_other_type_and_missing_are_offered_nothing(world: World) -> None:
    everything: tuple[Level, ...] = ("user", "controller", "admin")
    sid = world.register()
    assert offers(world, sid, *everything)
    closed = replace(_kit.KIT.record("Scaffold"), closed=("Requested",))
    assert offers(world, sid, *everything, kit=replace(_kit.KIT, records=(closed,))) == []
    assert offers(world, world.iwp("IWP-1"), *everything) == []
    assert offers(world, "01J9Z6Q4W3X2Y1V0T9S8R7Q6PZ", *everything) == []
    with cf.system_view(), open_uow(world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_core_record SET voided = :v WHERE id = :i"), {"v": True, "i": sid}
        )
    assert offers(world, sid, *everything) == []


def test_an_offer_writes_nothing(world: World) -> None:
    sid = world.register()
    before = world.count()
    offers(world, sid, "user", "controller")
    assert world.count() == before


def test_an_agent_is_offered_nothing(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    spec = next(m for m in load_modules() if m.name == "scaffold")
    kit_spec = replace(spec, actions={"scaffold.Scaffold": actions_hook(_kit.KIT, "Scaffold")})
    monkeypatch.setattr("tl_core.actions.load_modules", lambda: [kit_spec])
    sid = world.register()
    with open_uow(world.db, readonly=True) as uow:
        person = allowed_actions(uow, sid, actor="user:uma", holds=lambda level: True)
        agent = allowed_actions(uow, sid, actor="agent:bot", holds=lambda level: True)
    assert names(person.actions) and agent.actions == []


def test_a_picker_needs_the_read_word_of_the_owning_module(world: World) -> None:
    request = _kit.KIT.command("RegisterScaffold").inputs[0]
    both = replace(request, record_types=("requisitions.ScaffoldRequest", "core.Record"))
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        uma = holder_for_actor(conn, "user:uma", dev_file=False)
        nobody = holder_for_actor(conn, "user:nobody", dev_file=False)
        assert readable_types(conn, uma, both, SCOPE) == (
            "requisitions.ScaffoldRequest",
            "core.Record",
        )
        # no account holds no word: the module's type goes, the core type stays
        assert readable_types(conn, nobody, both, SCOPE) == ("core.Record",)


def stateless(world: World, monkeypatch: pytest.MonkeyPatch) -> tuple[str, Any]:
    """A scaffold as a record type without a workflow (its state is ``""``), with one act that
    names no states."""
    sid = world.register()
    set_state(world, sid, None)
    monkeypatch.setattr("tl_core.kit.offers.initial_state", lambda record_type, scope: "")
    act = replace(_kit.KIT.command("DesignScaffold"), states=())
    return sid, replace(_kit.KIT, commands=(act,))


def test_an_act_of_a_record_type_without_states_is_offered(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    sid, kit = stateless(world, monkeypatch)
    assert names(offers(world, sid, "user", kit=kit)) == ["DesignScaffold"]


def test_an_act_without_states_on_a_workflow_record_is_not_offered(world: World) -> None:
    sid = world.register()
    act = replace(_kit.KIT.command("DesignScaffold"), states=())
    kit = replace(_kit.KIT, commands=(act,))
    assert offers(world, sid, "user", "controller", "admin", kit=kit) == []


def test_without_states_voided_another_type_and_a_missing_word_offer_nothing(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    sid, kit = stateless(world, monkeypatch)
    assert offers(world, sid, "controller", kit=kit) == []
    assert offers(world, world.iwp("IWP-1"), "user", kit=kit) == []
    with cf.system_view(), open_uow(world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_core_record SET voided = :v WHERE id = :i"), {"v": True, "i": sid}
        )
    assert offers(world, sid, "user", kit=kit) == []
