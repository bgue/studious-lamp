"""The register report as its readers see it (P2-REGISTER T03, ADR-0016): a restricted iso, its
welds and their travelers are in no row of a reader without clearance, whose output is byte for
byte that of a ledger where they were never made; a restricted parent of an open child is not
named; a reader without the export word, and every agent, is refused before a line or an item read.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from sqlalchemy import Connection
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core import confidentiality as cf
from tl_core.auth import accounts, module_roles
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.queries import find_account
from tl_core.modules import module_reports
from tl_core.report_out import render
from tl_mod_assign.walk_world import count_statements
from tl_mod_techreg.testing import PACK, ROUTED, ItemWorld, provider, use_rules
from tl_testkit.quality.punch_world import SCOPE

NAME = "technical-register"
REFUSED = f"techreg.export needs the controller access word for techreg on {SCOPE}"


def people(world: ItemWorld) -> None:
    world.people()
    world._grant("dora", "techreg", "superuser")  # pyright: ignore[reportPrivateUsage]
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
    with open_uow(world.db, readonly=True) as uow:
        bot = find_account(uow.conn(), username="bot")
    assert bot is not None
    # a grant of the controller's role to an agent, which the grant command refuses
    world.run_sql(
        "INSERT INTO cur_account_module_role "
        "(account_id, project, module, role, granted_by, granted_at, seq) "
        "VALUES (:a, :p, 'techreg', 'superuser', 'svc:test', '2026-12-01T00:00:00Z', 0)",
        a=bot.account_id,
        p=SCOPE,
    )


def build(db: DbTarget, *, secret: bool) -> ItemWorld:
    """A line with an open iso and welds; with ``secret`` also a restricted iso with welds, made
    last so the keys of everything else are the same with and without it."""
    create_schema(db)
    world = ItemWorld(db)
    people(world)
    line = world.item("L-1", "piping.line")
    isos = [("I-1", False)] + ([("I-9", True)] if secret else [])
    for key, hide in isos:
        iso = world.item(key, "piping.iso", line)
        for _ in range(2):
            world.create("uma", item_type="piping.weld", pack=PACK, parent_id=iso)
        world.run("uma", "CreateTravelers", under=iso)
        if hide:
            world.run("ada", "SetItemClass", item=iso, item_class="restricted", reason="held")
    return world


@pytest.fixture
def schema(tmp_path: Path) -> Iterator[None]:
    with provider(tmp_path), use_rules(ROUTED):
        yield


@pytest.fixture
def pair(new_db: Callable[[], DbTarget], schema: None) -> tuple[ItemWorld, ItemWorld]:
    return build(new_db(), secret=True), build(new_db(), secret=False)


def viewer_of(conn: Connection, actor: str) -> cf.Viewer:
    """The viewer an entry point makes: an account's own; an agent's (named, never cleared here);
    the dev ledger's ``user:dev`` with no account (``session_viewer``)."""
    if actor == "user:dev":
        return cf.Viewer(actor=actor, level=1, account=actor)
    if actor.startswith("agent:"):
        return cf.Viewer(actor=actor, level=0, account="")
    return cf.viewer_for_actor(conn, actor) if actor else cf.LOWEST


def output(world: ItemWorld, actor: str, fmt: str = "csv") -> str:
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        viewer = viewer_of(conn, actor)
        return "".join(render(module_reports()[NAME], conn, SCOPE, viewer, fmt))


def table(body: str) -> dict[str, dict[str, str]]:
    return {row["key"]: row for row in csv.DictReader(io.StringIO(body))}


@pytest.mark.parametrize("who", ["user:dora", "user:ada"])
def test_a_cleared_reader_with_the_word_sees_all(
    pair: tuple[ItemWorld, ItemWorld], who: str
) -> None:
    rows = table(output(pair[0], who))
    hidden = {k for k in rows if k == "I-9" or k.startswith("I-9-")}
    assert len(rows) == 7 and len(hidden) == 3
    assert {rows[k]["parent"] for k in hidden - {"I-9"}} == {"I-9"}
    assert [rows[k]["steps_total"] for k in sorted(hidden - {"I-9"})] == ["1", "1"]


@pytest.mark.parametrize("fmt", ["csv", "jsonl"])
def test_without_clearance_a_restricted_iso_was_never_made(
    pair: tuple[ItemWorld, ItemWorld], fmt: str
) -> None:
    with_secret, without = pair
    found = output(with_secret, "user:con", fmt)
    assert found == output(without, "user:con", fmt)
    assert "I-9" not in found and "I-1" in found


def test_the_steps_are_read_for_the_viewer_passed_in(pair: tuple[ItemWorld, ItemWorld]) -> None:
    """Outside ``render`` the ambient viewer is not the one asked for."""
    world = pair[0]
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        viewer = cf.viewer_for_actor(conn, "user:dora")
        with cf.use_viewer(cf.LOWEST):
            rows = list(module_reports()[NAME].rows(conn, SCOPE, viewer))
    assert sum(row["steps_total"] == 1 for row in rows) == 4


def test_a_restricted_parent_of_an_open_child_is_not_named(
    new_db: Callable[[], DbTarget], schema: None
) -> None:
    world = build(new_db(), secret=False)
    parent = world.item("L-7", "piping.line")
    world.item("CHILD-1", "piping.iso", parent)
    world.set_class(parent, "restricted")  # the parent alone
    low = output(world, "user:con")
    assert table(low)["CHILD-1"]["parent"] == "" and "L-7" not in low
    assert table(output(world, "user:dora"))["CHILD-1"]["parent"] == "L-7"


@pytest.mark.parametrize("who", ["user:vera", "user:dev", "agent:bot", ""])
def test_a_reader_who_may_not_export_is_refused_before_any_line_or_item(
    pair: tuple[ItemWorld, ItemWorld], who: str
) -> None:
    world = pair[0]
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        viewer = viewer_of(conn, who)
        assert viewer.actor == who
        written: list[str] = []
        with count_statements(conn) as seen:
            with pytest.raises(ForbiddenError) as caught:
                for line in render(module_reports()[NAME], conn, SCOPE, viewer):
                    written.append(line)
    assert str(caught.value) == REFUSED
    assert written == []
    tables = ("cur_techreg", "cur_route", "cur_core_record")
    assert [q for q in seen if any(t in q for t in tables)] == []


def test_an_agent_is_refused_even_if_the_role_table_gave_it_the_word(
    pair: tuple[ItemWorld, ItemWorld], monkeypatch: pytest.MonkeyPatch
) -> None:
    world = pair[0]
    table_now = module_roles.load_role_table()
    wide = replace(table_now, agent_roles=(*table_now.agent_roles, "superuser"))
    monkeypatch.setattr(module_roles, "load_role_table", lambda: wide)
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        holder = module_roles.holder_for_actor(conn, "agent:bot")
        assert holder.kind == "agent"
        assert module_roles.holds_word(
            conn, holder, scope=SCOPE, module="techreg", word="controller"
        )
    with pytest.raises(ForbiddenError) as caught:
        output(world, "agent:bot")
    assert str(caught.value) == REFUSED
