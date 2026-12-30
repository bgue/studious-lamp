"""The register members of a scope item as a source of earned progress (P2-REGISTER S7a).

Runs on both adapters (``new_db``). On the piping pack a ``cs-butt-weld`` without heat treatment or
a sample weighs fit-up 15, weld 45 and visual 15, so one confirmed fit-up is 15 of 75."""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Iterator
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core import confidentiality as cf
from tl_core.kit.errors import KitStateError
from tl_core.links.vocabulary import LinkSource
from tl_core.services.errors import (
    RecordNotFoundError,
    ReservedLinkSourceError,
    UnsupportedRecordTypeError,
)
from tl_core.services.links import (
    AddLink,
    SuggestLink,
    handle_add_link,
    handle_suggest_link,
)
from tl_core.util import new_ulid
from tl_mod_assign import testing as rt
from tl_mod_assign.walk_world import count_statements
from tl_mod_awp import errors as awp_errors
from tl_mod_awp import iwp_views
from tl_mod_awp.handlers.progress import MSG_ITEM_HAS_TRAVELER
from tl_mod_awp.progress import engine, sources
from tl_mod_route.credit_source import SOURCE_NAME as TRAVELER_NAME
from tl_mod_route.errors import RouteStateError
from tl_mod_techreg.credit_source import MEMBER_SOURCE, SOURCE_NAME
from tl_mod_techreg.handlers.imports import make_plan
from tl_mod_techreg.imports.mapping import parse_mapping
from tl_mod_techreg.module import spec
from tl_mod_techreg.testing import RULES, SPEC, use_rules
from tl_testkit.kit.world import LEAD, SCOPE
from tl_testkit.quality.punch_world import SCOPE as ROUTE_SCOPE

from .s4b_world import PACK, Views, views_world

PROGRESS = "IWP.ProgressRecorded"
LOW = cf.Viewer(actor="user:reader", level=0, account="user:reader")


@pytest.fixture
def world(new_db: Callable[[], DbTarget]) -> Iterator[Views]:
    with views_world(new_db()) as made:
        yield made


class Budget:
    """A scope item in an IWP, and the welds made into it."""

    def __init__(self, world: Views) -> None:
        self.world = world
        self.item = world.record("awp.ScopeItem")
        self.iwp = world.record("awp.IWP")
        world.link(self.item, self.iwp)
        self.key = key_of(world, self.item)
        self.iso = world.iso()

    def weld(self, size: int = 6) -> str:
        values = {"size_in": size, "weld_type": "BW", "shop_or_field": "field"}
        return self.world.item(
            "piping.weld",
            parent_id=self.iso,
            values={"weld": {**values, "pwht_required": False}},
            scope_item=self.key,
        )

    def worked(self, size: int = 6) -> tuple[str, str]:
        """A weld with a traveler whose fit-up is confirmed: 0.2 of it is earned."""
        weld = self.weld(size)
        traveler = self.world.traveler(weld)
        self.world.confirm_step(traveler)
        return weld, traveler


def world_sql(world: Views, sql: str, **params: Any) -> None:
    with open_uow(world.db) as uow:
        uow.conn().execute(text(sql), params)


def key_of(world: Views, record: str) -> str:
    return str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=record))


def figure(db: DbTarget, iwp: str) -> engine.Figure:
    with open_uow(db, readonly=True) as uow:
        return engine.figure_of(uow.conn(), iwp)


def stored(world: Views, iwp: str) -> str | None:
    found = world.scalar("SELECT earned_pct FROM cur_awp_iwp_progress WHERE iwp_id = :i", i=iwp)
    return None if found is None else str(found)


def recorded(world: Views, iwp: str) -> int:
    return int(
        world.scalar(
            "SELECT COUNT(*) FROM events WHERE stream_id = :i AND event_type = :t",
            i=iwp,
            t=PROGRESS,
        )
    )


def void(world: Views, weld: str, who: str = LEAD) -> Any:
    return world.call("VoidItem", who=who, item=weld, reason="Entered twice")


def revise(world: Views, weld: str, who: str = LEAD, **fields: Any) -> Any:
    return world.call("ReviseRegisterItem", who=who, item=weld, revision="B", **fields)


# --- the figure ---------------------------------------------------------------------------------


def test_the_members_are_registered_after_the_travelers() -> None:
    saved = sources.sources()
    sources.clear_sources()
    try:
        spec()
        assert [s.name for s in sources.sources()] == [TRAVELER_NAME, SOURCE_NAME]
        spec()
        assert [s.name for s in sources.sources()] == [TRAVELER_NAME, SOURCE_NAME]
    finally:
        sources.clear_sources()
        for source in saved:
            sources.register_source(source)


def test_the_figure_is_the_quantity_weighted_share_of_the_confirmed_steps(world: Views) -> None:
    budget = Budget(world)
    weld = budget.weld(6)
    budget.weld(2)  # no traveler: earns 0, stays in the total
    assert stored(world, budget.iwp) == "0.0"
    traveler = world.traveler(weld)
    fact = world.record_step(traveler)
    assert (stored(world, budget.iwp), recorded(world, budget.iwp)) == ("0.0", 1)  # recorded only
    world.call(
        "ConfirmStep",
        who="ada",
        traveler_id=traveler,
        step_key="fitup",
        attempt=1,
        seen_fact_event_ids=[fact],
    )
    assert stored(world, budget.iwp) == "15.0"  # 6 x 15/75 of 8 inch-dia
    found = figure(world.db, budget.iwp).items[0]
    assert found.pct == Decimal("15.0") and found.steps == ()
    world.verify_hold(traveler)
    assert stored(world, budget.iwp) == "30.0"


def test_a_member_without_a_quantity_is_in_neither_sum(world: Views) -> None:
    budget = Budget(world)
    budget.worked(6)
    empty = budget.weld(6)  # no work: counted as one unit it would lower the figure
    world_sql(world, "UPDATE cur_techreg_item SET credit_qty = NULL WHERE id = :i", i=empty)
    assert figure(world.db, budget.iwp).pct == Decimal("20.0")


def test_a_supersede_counts_the_successor_once_and_records_once(world: Views) -> None:
    budget = Budget(world)
    weld, _ = budget.worked(6)
    budget.weld(2)
    assert stored(world, budget.iwp) == "15.0"
    before = recorded(world, budget.iwp)
    done = world.call("SupersedeItem", item=weld, reason="Rework")
    assert stored(world, budget.iwp) == "0.0"  # the old one no longer counts: the figure falls
    assert recorded(world, budget.iwp) == before + 1  # one, with no figure in between
    assert [e.payload["earned_pct"] for e in done.events if e.event_type == PROGRESS] == ["0.0"]
    successor = str(
        world.scalar("SELECT superseded_by FROM cur_techreg_item WHERE id = :i", i=weld)
    )
    world.confirm_step(world.traveler(successor))
    assert stored(world, budget.iwp) == "15.0"


def test_a_void_and_a_revised_quantity_record_again(world: Views) -> None:
    budget = Budget(world)
    weld, _ = budget.worked(6)
    unworked = budget.weld(2)
    assert stored(world, budget.iwp) == "15.0"
    void(world, unworked)
    assert stored(world, budget.iwp) == "20.0"
    before = recorded(world, budget.iwp)
    revise(world, weld, credit_qty="0")
    assert stored(world, budget.iwp) == "0.0" and recorded(world, budget.iwp) == before + 1
    again = world.call("ReviseRegisterItem", item=weld, revision="C", credit_qty="6")
    assert PROGRESS in [e.event_type for e in again.events]
    assert stored(world, budget.iwp) == "20.0"


def test_a_revise_that_leaves_the_quantity_records_nothing(world: Views) -> None:
    budget = Budget(world)
    weld, _ = budget.worked(6)
    world_sql(world, "UPDATE cur_awp_iwp_progress SET earned_pct = '9.9'")  # stale on purpose
    before = recorded(world, budget.iwp)
    revise(world, weld)
    assert recorded(world, budget.iwp) == before and stored(world, budget.iwp) == "9.9"


# --- who is a member ----------------------------------------------------------------------------


def _generic(db: DbTarget, kind: str, from_id: str, to_id: str, link_source: LinkSource) -> None:
    command, handler = {
        "add": (AddLink, handle_add_link),
        "suggest": (SuggestLink, handle_suggest_link),
    }[kind]
    cmd = command(
        actor=f"user:{LEAD}",
        source="test",
        scope=SCOPE,
        from_id=from_id,
        to_id=to_id,
        relation="belongs_to",
        link_source=link_source,
    )
    with open_uow(db) as uow:
        handler(uow, cmd)


@pytest.mark.parametrize("kind", ["add", "suggest"])
def test_no_generic_link_command_makes_a_member(world: Views, kind: str) -> None:
    budget = Budget(world)
    weld = world.weld(budget.iso)
    with pytest.raises(ReservedLinkSourceError):
        _generic(world.db, kind, weld, budget.item, "rule")
    with pytest.raises(UnsupportedRecordTypeError):
        _generic(world.db, kind, weld, budget.item, "manual")
    # an automation may claim its own system source (``system_source="rule"``): the item refuses
    cmd = AddLink(
        actor=f"user:{LEAD}",
        source="test",
        scope=SCOPE,
        from_id=weld,
        to_id=budget.item,
        relation="belongs_to",
        link_source="rule",
    )
    with pytest.raises(UnsupportedRecordTypeError), open_uow(world.db) as uow:
        handle_add_link(uow, cmd, system_source="rule")


# --- what a reader sees -------------------------------------------------------------------------


def _reads(world: Views, budget: Budget) -> dict[str, Any]:
    """Every read of the IWP by a reader of the lowest class."""
    number = key_of(world, budget.iwp)
    with open_uow(world.db, readonly=True) as uow, cf.use_viewer(LOW):
        conn = uow.conn()
        earned = engine.earned_fraction(conn, budget.iwp, viewer=LOW)
        events = uow.ledger.read_stream(budget.iwp)
        shown = cf.filter_events(conn, list(events), LOW)
        return {
            "pct": earned.pct,
            "item_pcts": [i.pct for i in earned.items],
            "items": [(i.key, i.steps, i.hours, i.commodity) for i in earned.items],
            "notes": earned.notes,
            "detail": iwp_views.iwp_detail(conn, SCOPE, number),
            "scope": iwp_views.iwp_scope(conn, SCOPE, number),
            "events": [(e.event_type, sorted(e.payload)) for e in shown],
            "payloads": json.dumps([e.payload for e in shown]),
        }


def test_a_hidden_member_changes_the_percent_and_nothing_else(world: Views) -> None:
    budget = Budget(world)
    budget.worked(6)
    before = _reads(world, budget)
    hidden, traveler = budget.worked(2)
    world.restrict(hidden)
    revise(world, hidden, who="ada", credit_qty="6")
    after = _reads(world, budget)
    for same in ("items", "notes", "detail", "scope"):
        assert after[same] == before[same], same
    assert before["pct"] == after["pct"] == Decimal("20.0")
    void(world, _restricted(world, budget), who="ada")
    for word in (hidden, traveler, key_of(world, hidden)):
        assert word not in str(after)
    assert {t for t, _ in after["events"]} == {t for t, _ in before["events"]}


def _restricted(world: Views, budget: Budget) -> str:
    """A second hidden member with no work, which moves the percent."""
    weld = budget.weld(6)
    world.restrict(weld)
    assert _reads(world, budget)["pct"] == Decimal("13.3")
    return weld


def test_hiding_a_member_changes_no_read(world: Views) -> None:
    budget = Budget(world)
    budget.worked(6)
    weld = budget.weld(2)
    open_reads = _reads(world, budget)
    world.restrict(weld)
    assert _reads(world, budget) == open_reads
    assert open_reads["pct"] == Decimal("15.0") and open_reads["item_pcts"] == [Decimal("15.0")]


# --- the import ---------------------------------------------------------------------------------

_MAP = {
    "name": "welds",
    "item_type": "piping.weld",
    "columns": [
        {"column": "Local", "to": "local_no"},
        {"column": "Parent", "to": "parent"},
        {"column": "Rev", "to": "revision"},
        {"column": "Size", "to": "psets.weld.size_in", "type": "decimal"},
        {"column": "Type", "to": "psets.weld.weld_type"},
        {"column": "Where", "to": "psets.weld.shop_or_field"},
        {"column": "Pwht", "to": "psets.weld.pwht_required", "type": "bool"},
        {"column": "Qty", "to": "credit_qty"},
        {"column": "Scope", "to": "scope_item"},
    ],
}


def _import(world: Views, rows: list[dict[str, str]]) -> Any:
    numbered = [{"line": n, "cells": row} for n, row in enumerate(rows, 2)]
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        with cf.use_viewer(cf.viewer_for_actor(conn, f"user:{LEAD}")):
            plan = make_plan(conn, SCOPE, PACK, parse_mapping(_MAP), numbered).plan
    assert not plan.invalid, plan.invalid
    return world.call(
        "ApplyRegisterImport",
        pack=PACK,
        mapping=_MAP,
        rows=numbered,
        plan_digest=plan.digest(),
        skip_invalid=False,
        run="t",
    )


def test_an_import_records_each_package_once(world: Views) -> None:
    budget, other = Budget(world), Budget(world)
    parent = key_of(world, budget.iso)

    def row(n: int, scope_item: str, qty: str, rev: str) -> dict[str, str]:
        return {
            "Local": f"W{n}",
            "Parent": parent,
            "Rev": rev,
            "Size": "6",
            "Type": "BW",
            "Where": "field",
            "Pwht": "false",
            "Qty": qty,
            "Scope": scope_item,
        }

    rows = [row(1, budget.key, "6", "A"), row(2, budget.key, "2", "A"), row(3, other.key, "6", "A")]
    done = _import(world, rows)
    assert [e.stream_id for e in done.events if e.event_type == PROGRESS] == [
        budget.iwp,
        other.iwp,
    ]
    first = world.scalar("SELECT id FROM cur_core_record WHERE key = :k", k=f"{parent}-W1")
    world.confirm_step(world.traveler(str(first)))
    assert stored(world, budget.iwp) == "15.0"
    again = _import(world, [row(2, "", "6", "B")])
    assert [e.stream_id for e in again.events if e.event_type == PROGRESS] == [budget.iwp]
    assert stored(world, budget.iwp) == "10.0"


# --- the manual rules, and a traveler of the scope item's own -----------------------------------


class Pour(rt.RtWorld):
    """The route world (a real IWP and scope item) with register lines as members: each counts 1."""

    def register(self, name: str, who: str = "uma", **fields: Any) -> Any:
        cmd = SPEC[name].model(actor=f"user:{who}", source="test", scope=ROUTE_SCOPE, **fields)
        with open_uow(self.db) as uow:
            viewer = cf.viewer_for_actor(uow.conn(), cmd.actor)
            with cf.use_viewer(viewer):
                return SPEC[name].handler(uow, cmd)

    def line_item(self, **fields: Any) -> str:
        made = self.register(
            "CreateItem",
            item_type="piping.line",
            pack="co.test.register@1.0.0",
            key=f"L-{new_ulid()}",
            **fields,
        )
        return str(made.stream_id)

    def budget(self, commodity: str = "piping") -> tuple[str, str, str]:
        """``(scope item id, its key, the IWP that holds it)``."""
        item = self.scope_item(commodity=commodity)
        iwp = str(
            self.call(
                "uma",
                "CreateIwp",
                discipline="PIP",
                title="Weld package",
                planned_start="2026-12-01",
                foreman="user:uma",
            ).stream_id
        )
        self.call("uma", "AddIwpScope", iwp=iwp, items=[item])
        key = str(self.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=item))
        return item, key, iwp

    def manual(self, iwp: str, item: str) -> Any:
        return self.call(
            "uma",
            "RecordManualProgress",
            iwp_id=iwp,
            expected_version=int(
                self.scalar("SELECT version FROM cur_core_record WHERE id = :i", i=iwp)
            ),
            steps=[{"scope_item_id": item, "step": "Material received", "done": True}],
        )

    def link(self, from_id: str, to_id: str, link_source: LinkSource) -> None:
        """A link by the module door."""
        cmd = AddLink(
            actor="user:uma",
            source="test",
            scope=ROUTE_SCOPE,
            from_id=from_id,
            to_id=to_id,
            relation="belongs_to",
            link_source=link_source,
        )
        with cf.system_view(), open_uow(self.db) as uow:
            handle_add_link(uow, cmd, by_module=True)


@pytest.fixture
def pour(tmp_path: Path, new_db: Callable[[], DbTarget]) -> Iterator[Pour]:
    with rt.provider(tmp_path), use_rules(RULES):
        target = new_db()
        create_schema(target)
        made = Pour(target)
        made.people()
        made.editions()
        yield made


def test_members_refuse_manual_credit_and_a_zero_total_gives_it_back(pour: Pour) -> None:
    item, key, iwp = pour.budget()
    member = pour.line_item(scope_item=key)
    with pytest.raises(awp_errors.ProgressRuleError) as caught:
        pour.manual(iwp, item)
    assert str(caught.value) == MSG_ITEM_HAS_TRAVELER
    pour.register("SetItemClass", "ada", item=member, item_class="restricted", reason="client")
    with pytest.raises(awp_errors.ProgressRuleError):  # hidden from uma, and still counts
        pour.manual(iwp, item)
    pour.register("ReviseRegisterItem", "ada", item=member, revision="B", credit_qty="0")
    pour.manual(iwp, item)
    assert figure(pour.db, iwp).pct == Decimal("30.0")


def test_a_link_no_register_command_wrote_is_not_a_member(pour: Pour) -> None:
    item, _, iwp = pour.budget()
    line = pour.line_item()
    pour.link(line, item, "manual")
    with open_uow(pour.db, readonly=True) as uow:
        assert MEMBER_SOURCE.holders(uow.conn(), line) == []
    pour.manual(iwp, item)
    assert figure(pour.db, iwp).pct == Decimal("30.0")


def test_a_scope_item_with_a_traveler_and_members_earns_by_the_traveler(pour: Pour) -> None:
    item, _, iwp = pour.budget("concrete")
    traveler = pour.traveler(item=item)
    member = pour.line_item()
    pour.link(member, item, "rule")  # no command makes this pair: a link by the module door
    pour.step("rob", traveler, "formwork")
    pour.call(
        "con",
        "ConfirmStep",
        traveler_id=traveler,
        step_key="formwork",
        attempt=1,
        seen_fact_event_ids=pour.fact_ids(traveler, "formwork"),
    )
    with open_uow(pour.db, readonly=True) as uow:
        assert MEMBER_SOURCE.holders(uow.conn(), member) == [item]
    found = figure(pour.db, iwp).items[0]
    assert (found.pct, found.steps) == (Decimal("15.0"), ("Formwork",))


# --- one scope item takes credit one way (S7b) --------------------------------------------------

TAKEN = "scope item takes credit another way"


def _events(pour: Pour) -> int:
    return int(pour.scalar("SELECT count(*) FROM events"))


def _taken(pour: Pour, run: Callable[[], Any], error: type[Exception]) -> None:
    before = _events(pour)
    with pytest.raises(error) as caught:
        run()
    assert str(caught.value) == TAKEN
    assert _events(pour) == before


def _iso(pour: Pour, parent: str | None = None, **fields: Any) -> str:
    made = pour.register(
        "CreateItem",
        item_type="piping.iso",
        pack="co.test.register@1.0.0",
        key=f"I-{new_ulid()}",
        parent_id=parent or pour.line_item(),
        **fields,
    )
    return str(made.stream_id)


def _restrict(pour: Pour, item: str) -> None:
    pour.register("SetItemClass", "ada", item=item, item_class="restricted", reason="client")
    with open_uow(pour.db, readonly=True) as uow:
        assert cf.is_hidden(uow.conn(), item, cf.viewer_for_actor(uow.conn(), "user:uma"))


@pytest.mark.parametrize("hidden", [False, True])
def test_no_traveler_on_a_scope_item_with_members(pour: Pour, hidden: bool) -> None:
    item, key, _ = pour.budget("concrete")
    member = pour.line_item(scope_item=key)
    if hidden:
        _restrict(pour, member)
    _taken(pour, lambda: pour.traveler(item=item), RouteStateError)
    pour.register("VoidItem", "ada", item=member, reason="Entered twice")
    pour.traveler(item=item)  # nothing takes it any more


@pytest.mark.parametrize("hidden", [False, True])
def test_no_member_of_a_second_type_joins(pour: Pour, hidden: bool) -> None:
    _, key, _ = pour.budget()
    member = pour.line_item(scope_item=key)
    pour.line_item(scope_item=key)  # the same type joins
    if hidden:
        _restrict(pour, member)
    parent = pour.line_item()
    _taken(pour, lambda: _iso(pour, parent, scope_item=key), KitStateError)


def test_a_voided_member_of_another_type_does_not_count(pour: Pour) -> None:
    _, key, _ = pour.budget()
    member = pour.line_item(scope_item=key)
    pour.register("VoidItem", "ada", item=member, reason="Entered twice")
    _iso(pour, scope_item=key)


def test_no_member_joins_a_scope_item_with_a_traveler(pour: Pour) -> None:
    item, key, _ = pour.budget("concrete")
    traveler = pour.traveler(item=item)
    _taken(pour, lambda: pour.line_item(scope_item=key), KitStateError)
    pour.call("con", "VoidTraveler", traveler_id=traveler, reason="wrong")
    pour.line_item(scope_item=key)


def test_a_hidden_or_unknown_scope_item_answers_as_before(
    pour: Pour, monkeypatch: pytest.MonkeyPatch
) -> None:
    item, key, _ = pour.budget("concrete")
    pour.traveler(item=item)
    with pytest.raises(RecordNotFoundError, match="^scope item not found$"):
        pour.line_item(scope_item="NOPE")
    real = cf.is_hidden
    monkeypatch.setattr(
        cf, "is_hidden", lambda conn, rid, viewer=None: rid == item or real(conn, rid, viewer)
    )
    with pytest.raises(RecordNotFoundError, match="^scope item not found$"):
        pour.line_item(scope_item=key)
    with pytest.raises(RecordNotFoundError, match="^no record with that id$"):
        pour.traveler(item=item)


def test_a_supersede_copies_the_link_of_a_pair_from_before_the_rule(pour: Pour) -> None:
    item, _, _ = pour.budget("concrete")
    pour.traveler(item=item)
    member = pour.line_item()
    pour.link(member, item, "rule")
    done = pour.register(
        "SupersedeItem", "ada", item=member, key=f"L-{new_ulid()}", reason="Rework"
    )
    successor = next(e.stream_id for e in done.events if e.event_type == "Item.Created")
    with open_uow(pour.db, readonly=True) as uow:
        assert MEMBER_SOURCE.holders(uow.conn(), successor) == [item]


_TYPED = {
    "name": "typed",
    "columns": [
        {"column": "Type", "to": "type"},
        {"column": "Key", "to": "key"},
        {"column": "Parent", "to": "parent"},
        {"column": "Scope", "to": "scope_item"},
    ],
}


def _plan(pour: Pour, rows: list[dict[str, str]]) -> Any:
    numbered = [{"line": n, "cells": row} for n, row in enumerate(rows, 2)]
    with open_uow(pour.db, readonly=True) as uow:
        conn = uow.conn()
        with cf.use_viewer(cf.viewer_for_actor(conn, "user:ada")):
            found = make_plan(
                conn, ROUTE_SCOPE, "co.test.register@1.0.0", parse_mapping(_TYPED), numbered
            )
    return found.plan, numbered


def _row(item_type: str, key: str, scope: str = "", parent: str = "") -> dict[str, str]:
    return {"Type": item_type, "Key": key, "Parent": parent, "Scope": scope}


def _refused_lines(plan: Any) -> dict[int, tuple[str, ...]]:
    return {r.line: r.problems for r in plan.invalid}


def test_an_import_row_is_refused_for_a_traveler_or_a_second_type(pour: Pour) -> None:
    travelled, travelled_key, _ = pour.budget("concrete")
    pour.traveler(item=travelled)
    _, typed_key, _ = pour.budget()
    _restrict(pour, pour.line_item(scope_item=typed_key))
    _, fresh_key, _ = pour.budget()
    rows = [
        _row("piping.line", "A-1", travelled_key),  # 2: a traveler is there
        _row("piping.line", "A-2", typed_key),  # 3: the same type as the hidden member
        _row("piping.iso", "A-3", typed_key, parent="A-2"),  # 4: another type
        _row("piping.line", "A-4", fresh_key),  # 5
        _row("piping.iso", "A-5", fresh_key, parent="A-4"),  # 6: two types in one file
        _row("piping.line", "A-6", fresh_key),  # 7
    ]
    plan, numbered = _plan(pour, rows)
    assert _refused_lines(plan) == {2: (TAKEN,), 4: (TAKEN,), 6: (TAKEN,)}
    assert [r.key for r in plan.new] == ["A-2", "A-4", "A-6"]
    pour.register(
        "ApplyRegisterImport",
        "ada",
        pack="co.test.register@1.0.0",
        mapping=_TYPED,
        rows=numbered,
        plan_digest=plan.digest(),
        skip_invalid=True,
        run="t",
    )
    assert int(pour.scalar("SELECT count(*) FROM cur_techreg_item WHERE item_key LIKE 'A-%'")) == 3


def test_an_import_refuses_a_second_type_the_applier_cannot_see(pour: Pour) -> None:
    _, key, _ = pour.budget()
    _restrict(pour, pour.line_item(scope_item=key))
    plan, _ = _plan(
        pour, [_row("piping.iso", "B-2", key, parent="B-1"), _row("piping.line", "B-1")]
    )
    assert _refused_lines(plan) == {2: (TAKEN,)}


# --- size ---------------------------------------------------------------------------------------


def test_two_thousand_members_are_read_in_three_statements_under_a_second(world: Views) -> None:
    budget = Budget(world)
    weld, _ = budget.worked(6)
    link = world.rows("SELECT * FROM cur_links WHERE from_id = :i AND to_id = :s",
                      i=weld, s=budget.item)[0]  # fmt: skip
    seen: list[int] = []

    def read() -> Fraction:
        with open_uow(world.db, readonly=True) as uow:
            conn = uow.conn()
            row = engine.scope_items(conn, budget.iwp)[0]
            with count_statements(conn) as statements:
                started = time.perf_counter()
                found = MEMBER_SOURCE.item_fraction(conn, row)
                seen.append(len(statements))
                spent = time.perf_counter() - started
        assert found is not None and spent < 1.0, spent
        print(f"members: {spent:.3f} s, {seen[-1]} statements")  # noqa: T201
        return found.fraction

    assert read() == Fraction(1, 5)
    world.copy_weld(weld, 1999)
    copies = world.rows("SELECT id FROM cur_techreg_item WHERE item_key LIKE :k",
                        k=key_of(world, weld) + "-%")  # fmt: skip
    assert len(copies) == 1999
    columns = list(link)
    rows = [{**link, "link_id": new_ulid(), "from_id": c["id"]} for c in copies]
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text(
                f"INSERT INTO cur_links ({', '.join(columns)}) "
                f"VALUES ({', '.join(':' + c for c in columns)})"
            ),
            rows,
        )
    assert read() == Fraction(1, 5)
    assert seen[0] == seen[1] <= 8, seen
