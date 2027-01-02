"""``CreateTravelers`` (P2-REGISTER S4c, D40): the travelers of an item and of everything under
it, on the piping pack 1.1.0."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.auth.errors import ForbiddenError
from tl_core.kit.errors import KitRuleError
from tl_core.services.errors import (
    NoChangesError,
    RecordNotFoundError,
    UnsupportedRecordTypeError,
)
from tl_core.util import new_ulid
from tl_mod_assign.walk_world import count_statements
from tl_mod_route import errors as route_errors
from tl_mod_route.handlers import create as route_create
from tl_mod_techreg import errors as e
from tl_mod_techreg.handlers import travelers as act
from tl_testkit.kit.world import LEAD

from . import test_travelers as base
from .test_travelers import PACK, Register

register = base.register  # the fixture: the project on pack 1.1.0

NO_ROUTE_RIGHT = "noroute"
NO_REGISTER_RIGHT = "noregister"


def _make(register: Register, under: str, who: str = LEAD) -> Any:
    return register.call("CreateTravelers", who=who, under=under)


def _subjects(register: Register) -> dict[str, str]:
    """``{item id: traveler id}`` of every traveler in the ledger."""
    rows = register.rows("SELECT id, subject_id FROM cur_route_traveler")
    return {str(r["subject_id"]): str(r["id"]) for r in rows}


def _spool(register: Register, iso: str) -> str:
    key = f"{_key(register, iso)}-S1"
    return register.item("piping.spool", parent_id=iso, key=key, local_no="S1")


def _restrict(register: Register, item: str) -> None:
    register.call("SetItemClass", who="ada", item=item, item_class="restricted", reason="client")


def _refused(
    register: Register, run: Callable[[], Any], error: type[Exception], message: str
) -> None:
    before = register.event_count()
    with pytest.raises(error) as caught:
        run()
    assert str(caught.value) == message
    assert register.event_count() == before


def _key(register: Register, item: str) -> str:
    return str(register.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=item))


def test_welds_under_an_iso_and_under_its_spool_get_travelers_once(register: Register) -> None:
    scope_item, iwp = register.record("awp.ScopeItem"), register.record("awp.IWP")
    register.link(scope_item, iwp)
    iso = register.iso()
    spool = _spool(register, iso)
    welds = [register.weld(iso), register.weld(spool), register.weld(spool)]
    for weld in welds:
        register.link(weld, scope_item)
    version = register.scalar("SELECT version FROM cur_core_record WHERE id = :i", i=iso)
    result = _make(register, iso)
    assert (result.stream_id, result.key) == (iso, _key(register, iso))
    assert result.version == version  # nothing is appended to ``under``
    assert sorted(_subjects(register)) == sorted(welds)
    for weld, traveler in _subjects(register).items():
        row = register.rows("SELECT * FROM cur_route_traveler WHERE id = :i", i=traveler)[0]
        assert (row["route_package"], row["route_id"], row["route_version"]) == (
            PACK,
            "cs-butt-weld",
            1,
        )
        (inspection,) = register.inspections(traveler)
        assert inspection["for_iwp_id"] == iwp, weld
    assert len({e.correlation_id for e in result.events}) == 1
    _refused(register, lambda: _make(register, iso), NoChangesError, e.MSG_NO_TRAVELERS)


def test_only_an_item_without_a_live_traveler_gets_one(register: Register) -> None:
    iso = register.iso()
    first, second = register.weld(iso), register.weld(iso)
    made = register.traveler(first)
    _make(register, iso)
    assert _subjects(register)[first] == made and second in _subjects(register)


def test_under_itself_counts(register: Register) -> None:
    weld = register.weld()
    _make(register, weld)
    assert list(_subjects(register)) == [weld]


@pytest.mark.parametrize("who", [NO_ROUTE_RIGHT, NO_REGISTER_RIGHT])
def test_both_permissions_are_needed(register: Register, who: str) -> None:
    register._person(who, ("user",))  # pyright: ignore[reportPrivateUsage]
    module = "route" if who == NO_ROUTE_RIGHT else "techreg"
    register._grant(who, module, "viewer")  # pyright: ignore[reportPrivateUsage]
    real = register.iso()
    register.weld(real)
    hidden = register.iso()
    register.weld(hidden)
    _restrict(register, hidden)
    before = register.event_count()
    answers = set()
    for under in (real, hidden, new_ulid()):
        with open_uow(register.db, readonly=True) as uow:
            with count_statements(uow.conn()) as statements:
                with pytest.raises(ForbiddenError) as caught:
                    _make(register, under, who=who)
        assert not [s for s in statements if "cur_techreg_item" in s], "an item was read"
        answers.add(str(caught.value))
    # the refusal names the command and the module whose word is missing
    name, module = (
        ("CreateTraveler", "route") if who == NO_ROUTE_RIGHT else ("CreateTravelers", "techreg")
    )
    assert answers == {f"{name} needs the user access word for {module} on {register.scope}"}
    assert register.event_count() == before


def test_a_restricted_iso_is_as_if_it_were_not_there(
    register: Register, monkeypatch: pytest.MonkeyPatch
) -> None:
    lines = [register.line(), register.line()]
    for line in lines:
        iso = register.item("piping.iso", key=f"I-{new_ulid()[-12:]}", parent_id=line)
        register.weld(iso)
        register.weld(iso)
    secret = register.item("piping.iso", key=f"I-{new_ulid()[-12:]}", parent_id=lines[0])
    held = [register.weld(secret), register.weld(_spool(register, secret))]
    _restrict(register, secret)
    for under in (secret, new_ulid()):
        _refused(register, lambda u=under: _make(register, u), RecordNotFoundError, e.MSG_ITEM)
    with monkeypatch.context() as patched:  # the count of the refusal: visible items only
        patched.setattr(act, "MAX_TRAVELERS", 1)
        texts = set()
        for line in lines:
            with pytest.raises(KitRuleError) as caught:
                _make(register, line)
            texts.add(str(caught.value))
        assert texts == {e.MSG_TOO_MANY_TRAVELERS.format(count=2, most=1)}
    with_it, without = _make(register, lines[0]), _make(register, lines[1])
    assert [x.event_type for x in with_it.events] == [x.event_type for x in without.events]
    assert len(_subjects(register)) == 4 and not set(held) & set(_subjects(register))


def test_more_than_the_cap_is_refused_with_the_count_and_nothing_written(
    register: Register,
) -> None:
    assert act.MAX_TRAVELERS == 30
    big, edge = register.iso(), register.iso()
    for _ in range(101):
        register.weld(big)
    welds = [register.weld(edge) for _ in range(31)]
    for under, count in ((big, 101), (edge, 31)):
        _refused(
            register,
            lambda u=under: _make(register, u),
            KitRuleError,
            e.MSG_TOO_MANY_TRAVELERS.format(count=count, most=30),
        )
    assert _subjects(register) == {}
    register.call("VoidItem", item=welds[0], reason="twice")
    _make(register, edge)  # exactly the cap
    assert len(_subjects(register)) == 30


def test_a_refusal_at_the_last_item_leaves_no_traveler_and_names_it(register: Register) -> None:
    iso = register.iso()
    register.weld(iso)
    register.weld(iso)
    bad = register.weld(iso, weld_type=None)  # the last in key order
    key = _key(register, bad)
    assert key.endswith("-FW03")
    _refused(
        register,
        lambda: _make(register, iso),
        UnsupportedRecordTypeError,
        f"{key}: {e.MSG_REQUIRED_VALUES.format(names='weld.weld_type')}",
    )
    assert _subjects(register) == {}
    assert register.rows("SELECT id FROM cur_quality_inspection") == []


def test_superseded_and_void_items_are_left_out_but_not_what_is_under_them(
    register: Register,
) -> None:
    iso = register.iso()
    kept = register.weld(iso)
    void, replaced = register.weld(iso), register.weld(iso)
    register.call("VoidItem", item=void, reason="twice")
    successor = register.call("SupersedeItem", item=replaced, reason="cut out")
    spool = _spool(register, iso)
    under_void = register.weld(spool)
    register.call("VoidItem", item=spool, reason="redrawn")
    _make(register, iso)
    made = _subjects(register)
    assert kept in made and under_void in made
    assert void not in made and replaced not in made
    assert len(made) == 3 and successor.stream_id == replaced  # the third is its successor


def test_an_item_whose_pack_is_gone_refuses_the_act(register: Register) -> None:
    iso = register.iso()
    register.weld(iso)
    gone = register.weld(iso)
    with open_uow(register.db) as uow:
        uow.conn().exec_driver_sql(
            "UPDATE cur_techreg_item SET pack = 'co.gone@1.0.0' WHERE id = "
            f"'{gone}'"  # an id this test made
        )
    _refused(
        register,
        lambda: _make(register, iso),
        UnsupportedRecordTypeError,
        f"{_key(register, gone)}: {e.MSG_PACK_GONE}",
    )


def test_the_statements_of_the_walk_do_not_grow_with_the_items_of_a_level(
    register: Register,
) -> None:
    small, large = register.iso(), register.iso()
    register.weld(small)
    for _ in range(8):
        register.weld(large)
    counts = []
    for under, items in ((small, 1), (large, 8)):
        with open_uow(register.db, readonly=True) as uow:
            conn = uow.conn()
            with cf.use_viewer(cf.viewer_for_actor(conn, f"user:{LEAD}")):
                with count_statements(conn) as statements:
                    assert len(act.plan_travelers(conn, register.scope, under)) == items
        counts.append(len(statements))
    assert counts[0] == counts[1], counts


def test_a_version_adopted_during_the_act_makes_no_traveler_at_all(
    register: Register, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Another process adopts between the plan and the second traveler. The route version was
    chosen from the first pack, so the act stops: never two versions, never a wrong route."""
    iso = register.iso()
    for _ in range(3):
        register.weld(iso)
    answers = iter([PACK, f"{base.NAME}@1.2.0"])
    monkeypatch.setattr(route_create, "adopted_package", lambda scope, name: next(answers))
    before = register.event_count()
    with pytest.raises(route_errors.RouteRuleError) as caught:
        _make(register, iso)
    assert str(caught.value).endswith(f": {route_errors.MSG_ROUTE_NOT_IN_FORCE}")
    assert register.event_count() == before
    assert register.rows("SELECT id FROM cur_route_traveler") == []
