"""``SetItemClass`` (P2-REGISTER S5, D13): the class of an item and everything under it.

After every act no item under a restricted parent is internal (the copy-down proof the module kit
asks for, C9), and an item made under a restricted one afterwards is restricted.
"""

from __future__ import annotations

import contextvars
import random
import threading
from typing import Any

import pytest
from pydantic import ValidationError
from tl_adapters.db import DbTarget, open_uow, rebuild_projections
from tl_core import confidentiality as cf
from tl_core.actions import allowed_actions
from tl_core.auth import accounts
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import holder_for_actor, require_command_access
from tl_core.intent import intent_scope
from tl_core.kit.common import version_of
from tl_core.kit.errors import MSG_STALE, KitRuleError, KitStaleError
from tl_core.services.errors import NoChangesError, RecordNotFoundError
from tl_core.services.workflow import TransitionWorkflow, handle_transition_workflow
from tl_core.text import MSG_RECORD_ID
from tl_core.util import new_ulid
from tl_mod_schemareg.handlers.adoption import AdoptSchemaPackage
from tl_mod_schemareg.handlers.packages import (
    AnalyseSchemaPackage,
    ApproveSchemaPackage,
    DraftSchemaPackage,
    PublishSchemaPackage,
    SubmitSchemaPackage,
)
from tl_mod_schemareg.testing import ADMIN, RegistryWorld
from tl_mod_techreg import testing
from tl_mod_techreg.commands import (
    CreateItem,
    ReviseRegisterItem,
    SetItemClass,
    SupersedeItem,
)
from tl_mod_techreg.handlers import classify
from tl_mod_techreg.names import ITEM_TABLE, T_SUPERSEDE, T_VOID
from tl_mod_techreg.testing import PACK, ItemWorld
from tl_testkit.quality.punch_world import SCOPE

from . import pack_data

LINE, ISO, WELD = "piping.line", "piping.iso", "piping.weld"
LOWER_FIRST = "the parent of this item is restricted; lower the parent first"
ALREADY = "the class is already set"
ONLY_CLEARED = (
    "only an admin or a document controller may restrict an item: "
    "without that role you could not read it afterwards"
)


def classes(world: ItemWorld) -> dict[str, str]:
    rows = world.rows(f"SELECT item_key, class FROM {ITEM_TABLE}")
    return {r["item_key"]: r["class"] or "internal" for r in rows}


def events_in(world: ItemWorld) -> int:
    return int(world.scalar("SELECT count(*) FROM events"))


def state_of(world: ItemWorld) -> list[tuple[str, str | None, str | None]]:
    rows = world.rows(f"SELECT id, class, class_act FROM {ITEM_TABLE} ORDER BY id")
    return [(r["id"], r["class"], r["class_act"]) for r in rows]


def act_of(world: ItemWorld, item: str) -> str | None:
    return world.item_row(item)["class_act"]


def assert_copied_down(world: ItemWorld) -> None:
    broken = world.rows(
        f"SELECT c.item_key FROM {ITEM_TABLE} c JOIN {ITEM_TABLE} p ON p.id = c.parent_id "
        "WHERE p.class = 'restricted' AND COALESCE(c.class, 'internal') <> 'restricted'"
    )
    assert broken == [], "a readable item stands under a restricted one"


def set_class(
    world: ItemWorld, who: str, item: str, to: str, *, probe: bool = False, **more: Any
) -> Any:
    """The command, then the invariant; with ``probe`` an item made under it takes its class."""
    done = world.run(who, "SetItemClass", item=item, item_class=to, reason="why", **more)
    assert_copied_down(world)
    if probe:
        parent = world.item_row(item)["item_type"]
        child_type = {LINE: ISO, ISO: WELD}[parent]
        key = None if child_type == WELD else f"probe-{new_ulid()[-12:]}"
        made = world.create("dora", item_type=child_type, pack=PACK, parent_id=item, key=key)
        assert (world.item_row(made.stream_id)["class"] or "internal") == to
        assert act_of(world, made.stream_id) is None
    return done


def weld(world: ItemWorld, parent: str, who: str = "uma") -> str:
    return str(world.create(who, item_type=WELD, pack=PACK, parent_id=parent).stream_id)


class Tree:
    """A line with two isos of two welds each."""

    def __init__(self, world: ItemWorld) -> None:
        self.line = world.item("L-1", LINE)
        self.a = world.item("I-1", ISO, self.line)
        self.b = world.item("I-2", ISO, self.line)
        self.a1, self.a2 = weld(world, self.a), weld(world, self.a)
        self.b1, self.b2 = weld(world, self.b), weld(world, self.b)
        self.all = [self.line, self.a, self.b, self.a1, self.a2, self.b1, self.b2]


def restricted(world: ItemWorld, *items: str) -> list[bool]:
    return [world.item_row(i)["class"] == "restricted" for i in items]


def test_raising_a_line_restricts_every_item_under_it_and_lowering_returns_them(
    world: ItemWorld,
) -> None:
    t = Tree(world)
    done = set_class(world, "ada", t.line, "restricted")
    assert restricted(world, *t.all) == [True] * 7
    sets = [e for e in done.events if e.event_type == "Item.ClassSet"]
    assert [e.stream_id for e in sets][0] == t.line
    assert sorted(e.stream_id for e in sets) == sorted(t.all)
    assert len({e.payload["act_id"] for e in sets}) == 1
    assert len({e.correlation_id for e in done.events}) == 1
    assert {e.payload["reason"] for e in sets} == {"why"}
    assert {act_of(world, i) for i in t.all} == {sets[0].payload["act_id"]}
    assert done.stream_id == t.line and done.key == "L-1"
    assert done.version == world.scalar(
        "SELECT version FROM cur_core_record WHERE id = :i", i=t.line
    )
    set_class(world, "ada", t.line, "internal", probe=True)
    assert restricted(world, *t.all) == [False] * 7


def test_an_item_restricted_by_its_own_act_is_kept_through_lower_and_raise(
    world: ItemWorld,
) -> None:
    t = Tree(world)
    set_class(world, "ada", t.a, "restricted", probe=True)
    own = act_of(world, t.a)
    done = set_class(world, "ada", t.line, "restricted")
    touched = {e.stream_id for e in done.events}
    assert touched == {t.line, t.b, t.b1, t.b2}  # the kept item and its subtree get no event
    assert act_of(world, t.a) == own
    done = set_class(world, "ada", t.line, "internal", probe=True)
    assert {e.stream_id for e in done.events} == {t.line, t.b, t.b1, t.b2}
    assert restricted(world, t.line, t.b, t.b1, t.a, t.a1, t.a2) == [False] * 3 + [True] * 3


def test_an_own_act_inside_an_own_act_and_lowering_the_top_then_the_middle(
    world: ItemWorld,
) -> None:
    t = Tree(world)
    set_class(world, "ada", t.a1, "restricted")
    set_class(world, "ada", t.a, "restricted")
    set_class(world, "ada", t.line, "restricted")
    set_class(world, "ada", t.line, "internal")
    assert restricted(world, t.line, t.a, t.a1, t.a2, t.b) == [False, True, True, True, False]
    set_class(world, "ada", t.a, "internal")
    assert restricted(world, t.a, t.a1, t.a2) == [False, True, False]
    set_class(world, "ada", t.a1, "internal")
    assert restricted(world, *t.all) == [False] * 7


def test_restricting_an_inherited_item_makes_it_its_own_act(world: ItemWorld) -> None:
    t = Tree(world)
    set_class(world, "ada", t.line, "restricted")
    top = act_of(world, t.line)
    done = set_class(world, "ada", t.a, "restricted")  # no class changes
    assert {e.stream_id for e in done.events} == {t.a, t.a1, t.a2}
    assert act_of(world, t.a) != top and act_of(world, t.a1) == act_of(world, t.a)
    with pytest.raises(NoChangesError, match=ALREADY):
        set_class(world, "ada", t.a, "restricted")
    set_class(world, "ada", t.line, "internal")
    assert restricted(world, t.line, t.b, t.a, t.a1, t.a2) == [False, False, True, True, True]


def test_an_item_made_restricted_then_set_by_its_own_act_is_kept(world: ItemWorld) -> None:
    line = world.item("L-1", LINE)
    set_class(world, "ada", line, "restricted")
    iso = world.item("I-1", ISO, line, who="dora")  # restricted by copy
    copied = world.item("I-2", ISO, line, who="dora")
    assert act_of(world, iso) is None
    set_class(world, "ada", iso, "restricted", probe=True)
    assert act_of(world, iso) is not None
    set_class(world, "ada", line, "internal")
    assert restricted(world, line, iso, copied) == [False, True, False]


def test_an_item_made_under_a_raised_one_lowers_with_it(world: ItemWorld) -> None:
    t = Tree(world)
    set_class(world, "ada", t.line, "restricted")
    later = world.item("I-3", ISO, t.line, who="dora")
    under = weld(world, later, "dora")
    assert (act_of(world, later), act_of(world, under)) == (None, None)
    set_class(world, "ada", t.line, "internal")
    assert restricted(world, later, under) == [False, False]


def _move(world: ItemWorld, item: str, transition: str) -> None:
    with cf.system_view(), open_uow(world.db) as uow:
        version = version_of(uow.conn(), item)
        handle_transition_workflow(
            uow,
            TransitionWorkflow(
                actor="user:con",
                source="test",
                scope=SCOPE,
                stream_id=item,
                expected_version=version,
                transition=transition,
                reason="test",
            ),
            by_module=True,
        )


def _offers(world: ItemWorld, who: str, item: str) -> list[str]:
    with open_uow(world.db, readonly=True) as uow:
        viewer = cf.viewer_for_actor(uow.conn(), f"user:{who}")
        with cf.use_viewer(viewer):
            found = allowed_actions(
                uow,
                item,
                actor=f"user:{who}",
                holds=lambda level: False,
                holder=holder_for_actor(uow.conn(), f"user:{who}"),
            )
    return [o.command for o in found.actions]


@pytest.mark.parametrize(("transition", "state"), [(T_SUPERSEDE, "Superseded"), (T_VOID, "Void")])
def test_a_superseded_or_void_item_can_be_set(
    world: ItemWorld, transition: str, state: str
) -> None:
    t = Tree(world)
    _move(world, t.a, transition)
    assert world.state(t.a) == state
    assert _offers(world, "con", t.a) == ["SetItemClass"]
    assert _offers(world, "uma", t.a) == []
    set_class(world, "ada", t.a, "restricted")
    set_class(world, "ada", t.a, "internal")
    set_class(world, "ada", t.line, "restricted")  # walked through in any state
    assert restricted(world, t.a, t.a1) == [True, True]
    set_class(world, "ada", t.a, "restricted")
    assert world.state(t.a) == state


def test_a_hidden_absent_or_other_item_is_not_found(world: ItemWorld) -> None:
    t = Tree(world)
    set_class(world, "ada", t.a, "restricted")
    before = events_in(world)
    for item in (t.a, t.a1, new_ulid()):
        for to in ("restricted", "internal"):
            with pytest.raises(RecordNotFoundError) as caught:
                set_class(world, "con", item, to)
            assert str(caught.value) == "item not found"
    spec = testing.SPEC["SetItemClass"]
    elsewhere = spec.model.model_validate(
        {
            "actor": "user:ada",
            "source": "test",
            "scope": "project:OTHER",
            "item": t.b,
            "item_class": "restricted",
            "reason": "why",
        }
    )
    with open_uow(world.db) as uow, cf.use_viewer(cf.viewer_for_actor(uow.conn(), "user:ada")):
        with intent_scope(None), pytest.raises(RecordNotFoundError, match="^item not found$"):
            spec.handler(uow, elsewhere)
    assert events_in(world) == before


def test_a_stale_version_is_refused(world: ItemWorld) -> None:
    t = Tree(world)
    version = int(world.scalar("SELECT version FROM cur_core_record WHERE id = :i", i=t.a))
    before = events_in(world)
    with pytest.raises(KitStaleError) as caught:
        set_class(world, "ada", t.a, "restricted", expected_version=version + 1)
    assert str(caught.value) == MSG_STALE and events_in(world) == before
    set_class(world, "ada", t.a, "restricted", expected_version=version)


def test_an_item_under_a_restricted_one_is_not_lowered(world: ItemWorld) -> None:
    t = Tree(world)
    set_class(world, "ada", t.a1, "restricted")
    set_class(world, "ada", t.line, "restricted")
    before = events_in(world)
    for item in (t.a, t.a1, t.b):
        with pytest.raises(KitRuleError) as caught:
            set_class(world, "ada", item, "internal")
        assert str(caught.value) == LOWER_FIRST
    assert events_in(world) == before


def test_an_act_that_changes_nothing_is_refused(world: ItemWorld) -> None:
    t = Tree(world)
    set_class(world, "ada", t.a1, "restricted")
    set_class(world, "ada", t.b, "restricted")
    before = events_in(world)
    for item, to in ((t.line, "internal"), (t.a, "internal"), (t.b, "restricted")):
        with pytest.raises(NoChangesError) as caught:
            set_class(world, "ada", item, to)
        assert str(caught.value) == ALREADY
    assert events_in(world) == before


def test_more_items_than_one_act_sets_are_refused_and_nothing_is_written(
    world: ItemWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert classify.MAX_SUBTREE == 1000
    t = Tree(world)
    set_class(world, "ada", t.a, "restricted")
    monkeypatch.setattr(classify, "MAX_SUBTREE", 3)
    before = events_in(world)
    with pytest.raises(KitRuleError) as caught:
        set_class(world, "ada", t.line, "restricted")
    # the kept subtree is not counted
    assert str(caught.value) == (
        "4 items would change; one act sets at most 3; set the class by parts"
    )
    assert events_in(world) == before
    monkeypatch.setattr(classify, "MAX_SUBTREE", 4)
    set_class(world, "ada", t.line, "restricted")


def test_a_tree_over_the_limit_is_restricted_and_lowered_by_parts(
    world: ItemWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Parts first, from below, then the top; lowering goes top first. No step leaves a readable
    item under a restricted one (``set_class`` asserts it after each)."""
    monkeypatch.setattr(classify, "MAX_SUBTREE", 3)
    t = Tree(world)
    with pytest.raises(KitRuleError, match="set the class by parts"):
        set_class(world, "ada", t.line, "restricted")
    set_class(world, "ada", t.a, "restricted")
    set_class(world, "ada", t.b, "restricted")
    set_class(world, "ada", t.line, "restricted")
    assert restricted(world, *t.all) == [True] * 7
    set_class(world, "ada", t.line, "internal")
    set_class(world, "ada", t.a, "internal")
    set_class(world, "ada", t.b, "internal")
    assert restricted(world, *t.all) == [False] * 7


def test_a_restricted_tree_that_grew_over_the_limit_is_lowered_by_parts(
    world: ItemWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(classify, "MAX_SUBTREE", 3)
    line = world.item("L-1", LINE)
    set_class(world, "ada", line, "restricted")
    isos = [world.item(f"I-{n}", ISO, line, who="dora") for n in (1, 2)]
    welds = [weld(world, iso, "dora") for iso in isos for _ in range(2)]
    with pytest.raises(KitRuleError, match="set the class by parts"):
        set_class(world, "ada", line, "internal")
    for iso in isos:  # its own act keeps each part while the top is lowered
        set_class(world, "ada", iso, "restricted")
    set_class(world, "ada", line, "internal")
    assert restricted(world, line, *isos, *welds) == [False] + [True] * 6
    for iso in isos:
        set_class(world, "ada", iso, "internal")
    assert restricted(world, line, *isos, *welds) == [False] * 7


def test_the_class_of_items_of_an_adopted_pack(db: DbTarget) -> None:
    """The item types of the pack the project adopted, with no rules of a test installed."""
    registry = RegistryWorld(db)
    pack_name = f"{pack_data.NAME}@1.0.0"
    with registry.installed():
        made = registry.do(DraftSchemaPackage, content=pack_data.text_of(pack_data.pack()))
        package_id = made.stream_id
        registry.do(AnalyseSchemaPackage, package_id=package_id)
        registry.do(SubmitSchemaPackage, package_id=package_id)
        registry.do(ApproveSchemaPackage, ADMIN, package_id=package_id)
        registry.do(PublishSchemaPackage, ADMIN, package_id=package_id, auto_adopt=False)
        registry.do(
            AdoptSchemaPackage,
            ADMIN,
            project=SCOPE.removeprefix("project:"),
            package=pack_data.NAME,
            version="1.0.0",
        )
        world = ItemWorld(db)
        world.people()
        line = world.create("uma", item_type=LINE, pack=pack_name, key="6-P-200").stream_id
        values = {"pack_weld": {"size_in": 6}}

        def pack_weld(who: str) -> str:
            made = world.create(who, item_type=WELD, pack=pack_name, parent_id=line, values=values)
            return str(made.stream_id)

        first = pack_weld("uma")
        set_class(world, "ada", line, "restricted")
        later = pack_weld("dora")
        assert restricted(world, line, first, later) == [True] * 3
        set_class(world, "ada", line, "internal")
        assert restricted(world, line, first, later) == [False] * 3


def _reparent(world: ItemWorld, item: str, parent: str) -> None:
    """A projection write: how a supersede with another parent (S6a) leaves an item."""
    world.run_sql("UPDATE cur_techreg_item SET parent_id = :p WHERE id = :i", p=parent, i=item)


def test_a_restricted_item_with_no_act_under_an_internal_parent_is_its_own(
    world: ItemWorld,
) -> None:
    old, new = world.item("L-1", LINE), world.item("L-2", LINE)
    set_class(world, "ada", old, "restricted")
    moved = world.item("I-1", ISO, old, who="dora")  # restricted by copy
    under = weld(world, moved, "dora")
    stays = world.item("I-2", ISO, new)
    _reparent(world, moved, new)
    assert act_of(world, moved) is None
    with pytest.raises(NoChangesError, match=ALREADY):
        set_class(world, "ada", moved, "restricted")
    before = events_in(world)
    with pytest.raises(NoChangesError, match=ALREADY):  # nothing under it is to be lowered
        set_class(world, "ada", new, "internal")
    assert events_in(world) == before and restricted(world, moved, under) == [True, True]
    done = set_class(world, "ada", new, "restricted")
    assert {e.stream_id for e in done.events} == {new, stays}


@pytest.mark.parametrize("who", ["dora", "ada"])
def test_a_child_the_actor_may_not_read_is_neither_written_nor_counted(
    world: ItemWorld, monkeypatch: pytest.MonkeyPatch, who: str
) -> None:
    """A class the register never writes is hidden from everyone: the walk leaves it alone."""
    if who == "dora":
        world._grant("dora", "techreg", "superuser")
    line = world.item("L-1", LINE)
    shown, odd = world.item("I-1", ISO, line), world.item("I-2", ISO, line)
    world.run_sql("UPDATE cur_techreg_item SET class = 'privileged' WHERE id = :i", i=odd)
    monkeypatch.setattr(classify, "MAX_SUBTREE", 1)
    with pytest.raises(KitRuleError, match="^2 items would change"):
        world.run(who, "SetItemClass", item=line, item_class="restricted", reason="why")
    monkeypatch.setattr(classify, "MAX_SUBTREE", 2)
    done = world.run(who, "SetItemClass", item=line, item_class="restricted", reason="why")
    assert {e.stream_id for e in done.events} == {line, shown}
    assert world.item_row(odd)["class"] == "privileged"


@pytest.mark.parametrize("item", ["line", "a1"])
def test_who_could_not_read_it_afterwards_does_not_restrict(world: ItemWorld, item: str) -> None:
    t = Tree(world)
    before = events_in(world)
    with pytest.raises(ForbiddenError) as caught:
        set_class(world, "con", getattr(t, item), "restricted")
    assert str(caught.value) == ONLY_CLEARED
    assert events_in(world) == before and restricted(world, *t.all) == [False] * 7


@pytest.mark.parametrize("who", ["ada", "dora"])
def test_an_admin_or_document_controller_restricts(world: ItemWorld, who: str) -> None:
    if who == "dora":
        world._grant("dora", "techreg", "superuser")
    line = world.item("L-1", LINE)
    set_class(world, who, line, "restricted")
    assert restricted(world, line) == [True]


def test_a_controller_without_clearance_still_lowers(world: ItemWorld) -> None:
    """Only restricting is refused: lowering leaves the item readable."""
    line = world.item("L-1", LINE)
    with pytest.raises(NoChangesError, match=ALREADY):
        set_class(world, "con", line, "internal")


def test_a_walk_over_more_parents_than_one_batch(
    world: ItemWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(classify, "BATCH", 1)
    t = Tree(world)
    set_class(world, "ada", t.line, "restricted")
    assert restricted(world, *t.all) == [True] * 7


def test_only_a_controller_sets_a_class(world: ItemWorld) -> None:
    t = Tree(world)
    with open_uow(world.db) as uow:
        accounts.create_account(
            uow,
            username="bot",
            display_name="Bot",
            kind="agent",
            roles=["user"],
            password=None,
            by="svc:test",
        )
    before = events_in(world)
    for who in ("uma", "vera", "dora"):
        with pytest.raises(ForbiddenError):
            set_class(world, who, t.a, "restricted")
    spec = testing.SPEC["SetItemClass"]
    cmd = spec.model.model_validate(
        {
            "actor": "agent:bot",
            "source": "test",
            "scope": SCOPE,
            "item": t.a,
            "item_class": "restricted",
            "reason": "why",
        }
    )
    with open_uow(world.db) as uow, pytest.raises(ForbiddenError):
        require_command_access(uow.conn(), cmd)
    assert spec.meta["delegation"] == "excluded:reserved"
    assert events_in(world) == before


@pytest.mark.parametrize(
    "fields",
    [
        {"item_class": "privileged", "reason": "why"},
        {"item_class": "restricted", "reason": " "},
        {"item_class": "restricted", "reason": "x" * 501},
        {"item_class": "restricted", "reason": "a\x07"},
    ],
)
def test_the_inputs_are_checked(world: ItemWorld, fields: dict[str, str]) -> None:
    with pytest.raises(ValueError):
        world.run("ada", "SetItemClass", item=new_ulid(), **fields)


def test_a_rebuild_gives_the_same_classes_and_acts(world: ItemWorld) -> None:
    t = Tree(world)
    set_class(world, "ada", t.a, "restricted")
    set_class(world, "ada", t.line, "restricted")
    set_class(world, "ada", t.line, "internal")
    before = state_of(world)
    assert any(act is not None for _, cls, act in before if cls is None)
    rebuild_projections(world.db)
    assert state_of(world) == before


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_random_trees_and_acts_keep_the_copy_down(world: ItemWorld, seed: int) -> None:
    """Restricted is exactly: the item or one above it was restricted by name and has not been
    lowered by name since."""
    rng = random.Random(seed)
    above: dict[str, str | None] = {}
    kind: dict[str, str] = {}

    def make(parent: str | None) -> None:
        wanted = LINE if parent is None else {LINE: ISO, ISO: WELD}[kind[parent]]
        key = None if wanted == WELD else f"K-{seed}-{len(above)}"
        made = world.create("dora", item_type=wanted, pack=PACK, parent_id=parent, key=key)
        above[str(made.stream_id)] = parent
        kind[str(made.stream_id)] = wanted
        assert_copied_down(world)

    make(None)
    make(None)
    for _ in range(12):
        make(rng.choice([i for i in above if kind[i] != WELD]))
    named: set[str] = set()

    def expected(item: str | None) -> bool:
        return item is not None and (item in named or expected(above[item]))

    for _ in range(30):
        if rng.random() < 0.2:
            make(rng.choice([i for i in above if kind[i] != WELD]))
        # upper items more often, so that acts nest
        item = rng.choice(list(above)[: rng.choice((3, 8, len(above)))])
        to = rng.choice(("restricted", "internal"))
        before = state_of(world)
        try:
            set_class(world, "ada", item, to)
        except (NoChangesError, KitRuleError) as exc:
            assert state_of(world) == before
            if isinstance(exc, KitRuleError):
                assert to == "internal" and expected(above[item])
        else:
            (named.add if to == "restricted" else named.discard)(item)
        for one in above:
            assert (world.item_row(one)["class"] == "restricted") == expected(one), one
    live = state_of(world)
    rebuild_projections(world.db)
    assert state_of(world) == live


def test_a_create_running_against_a_raise_ends_restricted(world: ItemWorld) -> None:
    line = world.item("L-1", LINE)
    iso = world.item("I-1", ISO, line)
    made: list[Any] = []

    def create() -> None:
        made.append(world.create("dora", item_type=WELD, pack=PACK, parent_id=iso))

    other = threading.Thread(target=contextvars.copy_context().run, args=(create,))
    spec = testing.SPEC["SetItemClass"]
    cmd = spec.model.model_validate(
        {
            "actor": "user:ada",
            "source": "test",
            "scope": SCOPE,
            "item": iso,
            "item_class": "restricted",
            "reason": "why",
        }
    )
    with open_uow(world.db) as uow:
        with cf.use_viewer(cf.viewer_for_actor(uow.conn(), "user:ada")), intent_scope(None):
            spec.handler(uow, cmd)
        other.start()
        other.join(timeout=1.0)
        assert other.is_alive() and not made, "the create did not wait for the open unit"
    other.join(timeout=60)
    assert not other.is_alive()
    assert world.item_row(made[0].stream_id)["class"] == "restricted"
    assert_copied_down(world)


@pytest.mark.parametrize(
    ("model", "field", "rest"),
    [
        (SetItemClass, "reason", {"item": "x", "item_class": "restricted"}),
        (SupersedeItem, "reason", {"item": "x"}),
        (ReviseRegisterItem, "source_ref", {"item": "x", "revision": "B"}),
        (CreateItem, "source_ref", {"item_type": LINE, "pack": PACK}),
    ],
)
def test_a_record_id_in_a_register_items_free_text_is_refused_by_the_model(
    model: Any, field: str, rest: dict[str, str]
) -> None:
    base = {"actor": "user:con", "source": "t", "scope": SCOPE, **rest}
    ident = new_ulid()
    with pytest.raises(ValidationError) as caught:
        model.model_validate({**base, field: f"see {ident}"})
    assert MSG_RECORD_ID in str(caught.value) and ident not in str(caught.value)
    model.model_validate({**base, field: "0" * 26})
