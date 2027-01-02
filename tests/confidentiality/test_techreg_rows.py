"""Register item confidentiality row (P2-REGISTER S1): an item is its own source (ADR-0016,
ADR-0043).

``cur_techreg_item.class`` is NULL for an internal item and ``restricted`` otherwise; the module
adds no subject link. Five readers walk a restricted item and the items made under it: the
user with no clearance, the register controller (a module grant raises no clearance), the agent
token, a reader with no name (``LOWEST``) hidden; the cleared reader and the admin read it. Records
are made through the module's own command; the class by the item's own ``Item.ClassSet``, and in the
last part by ``SetItemClass`` over a whole subtree.
"""

from __future__ import annotations

import asyncio
import csv
import io
import json
import os
import re
from collections.abc import Callable, Iterator
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from unittest import mock

import pytest
from fastapi.testclient import TestClient
from mcp.server.mcpserver.exceptions import ToolError
from sqlalchemy import Engine, event, text
from textual.pilot import Pilot
from tl_adapters.backend import open_backend
from tl_adapters.db import DbTarget, create_schema, is_postgres, open_uow
from tl_api.app import create_app
from tl_api.errors import ApiError
from tl_api.routes import registers as routes
from tl_api.settings import ApiSettings
from tl_api.tokens import TokenStore
from tl_cli import session
from tl_cli.main import app as cli_app
from tl_core import confidentiality as cf
from tl_core.actions import allowed_actions
from tl_core.auth import accounts, sessions
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import holder_for_actor
from tl_core.insights.activity import record_activity
from tl_core.kit import reads, registry
from tl_core.kit.common import version_of
from tl_core.kit.errors import KitRuleError
from tl_core.ledger import NewEvent
from tl_core.modules import confidential_sources
from tl_core.services import queries
from tl_core.services.errors import RecordNotFoundError
from tl_core.services.links import AddLink, handle_add_link
from tl_core.services.workflow import TransitionWorkflow, handle_transition_workflow
from tl_core.util import new_ulid
from tl_mcp.server import build_server
from tl_mod_techreg.handlers.imports import make_plan
from tl_mod_techreg.imports.mapping import parse_mapping
from tl_mod_techreg.names import ITEM
from tl_mod_techreg.rules import ItemTypeRule, NumberingRule
from tl_mod_techreg.testing import PACK, RULES, ItemWorld, provider, use_rules
from tl_testkit.quality.punch_world import PASSWORD, SCOPE
from tl_testkit.tui.helpers import run_pilot, screen_text, settle
from tl_tui import kit_ui
from tl_tui.app import TlApp
from tl_tui.embedded import EmbeddedClient
from tl_tui.widgets.register_log import RegisterLogScreen
from typer.testing import CliRunner, Result

LOW = cf.Viewer(actor="user:vera", level=0, account="user:vera")
CONTROLLER = cf.Viewer(actor="user:con", level=0, account="user:con")  # a grant: no clearance
AGENT = cf.Viewer(actor="agent:bot", level=0, account="")
NOBODY = cf.LOWEST
CLEARED = cf.Viewer(actor="user:dora", level=1, account="user:dora")
ADMIN = cf.Viewer(actor="user:ada", level=1, account="user:ada")
LOWS = {"user": LOW, "controller": CONTROLLER, "agent": AGENT, "nobody": NOBODY}
READERS = {"cleared": CLEARED, "admin": ADMIN}


@pytest.fixture
def world(new_db: Callable[[], DbTarget], tmp_path: Path) -> Iterator[ItemWorld]:
    with provider(tmp_path):
        target = new_db()
        create_schema(target)
        made = ItemWorld(target)
        made.people()
        with use_rules(RULES):
            yield made


def hidden(world: ItemWorld, record: str, viewer: cf.Viewer) -> bool:
    with open_uow(world.db, readonly=True) as uow:
        return cf.is_hidden(uow.conn(), record, viewer)


def listing(
    world: ItemWorld, viewer: cf.Viewer, tail: str = "", limit: int | None = None
) -> list[str]:
    """The keys of the items a reader lists, the class filter in the statement (before LIMIT)."""
    with open_uow(world.db, readonly=True) as uow, cf.use_viewer(viewer):
        clause, params = cf.not_hidden("r.id", viewer)
        sql = f"SELECT r.item_key FROM cur_techreg_item r WHERE {clause} ORDER BY r.item_key {tail}"
        if limit is not None:
            sql += f" LIMIT {limit}"
        return [str(row[0]) for row in uow.conn().execute(text(sql), params)]


def test_the_row_is_a_source_not_a_subject_row() -> None:
    assert "techreg.Item" not in {link.record_type for link in cf.subject_links()}
    assert {s.table for s in confidential_sources()} >= {"cur_techreg_item"}
    assert cf._HOPS == 2  # pyright: ignore[reportPrivateUsage]


def test_a_restricted_item_is_absent_for_the_readers_without_clearance(world: ItemWorld) -> None:
    line = world.item("6-P-200", "piping.line")
    secret = world.item("200-1045-01", "piping.iso", line)
    world.set_class(secret, "restricted")
    plain = world.item("200-1045-02", "piping.iso", line)
    ghost = new_ulid()
    rows = world.rows("SELECT event_id, stream_id, stream_type, event_type, payload FROM events")
    own = {r["event_id"] for r in rows if r["stream_id"] == secret}
    assert len(own) == 3  # Record.Created, Item.Created and Item.ClassSet
    with open_uow(world.db, readonly=True) as uow:
        events = uow.ledger.read_after(0, scope=SCOPE, limit=1000)
    for name, viewer in LOWS.items():
        assert hidden(world, secret, viewer) and not hidden(world, plain, viewer), name
        with open_uow(world.db, readonly=True) as uow, cf.use_viewer(viewer):
            conn = uow.conn()
            assert queries.record_history(uow, secret) == queries.record_history(uow, ghost), name
            assert queries.get_record_by_id(uow, secret) is None
            with pytest.raises(RecordNotFoundError) as caught:
                cf.require_visible(conn, secret, viewer)
            assert str(caught.value) == f"no record {secret!r}"
            assert queries.get_record_by_id(uow, ghost) is None
            shown = {e.event_id for e in cf.filter_events(conn, events, viewer)}
            assert not own & shown, name
            assert cf.hidden_row_ids(conn, rows, viewer) & own == own, name
        assert listing(world, viewer) == ["200-1045-02", "6-P-200"], name
    for name, viewer in READERS.items():
        assert not hidden(world, secret, viewer), name
        assert listing(world, viewer) == ["200-1045-01", "200-1045-02", "6-P-200"], name
        with open_uow(world.db, readonly=True) as uow:
            shown = {e.event_id for e in cf.filter_events(uow.conn(), events, viewer)}
            assert own <= shown, name
    assert plain


def test_the_hidden_filter_runs_before_limit_and_before_a_count(world: ItemWorld) -> None:
    line = world.item("L-1", "piping.line")
    for n in range(1, 5):
        world.set_class(world.item(f"A-{n}", "piping.line"), "restricted")  # sorts before B
    for n in range(1, 4):
        world.item(f"B-{n}", "piping.line")
    for name, viewer in LOWS.items():
        assert listing(world, viewer, limit=2) == ["B-1", "B-2"], name
        with open_uow(world.db, readonly=True) as uow:
            clause, params = cf.not_hidden("r.id", viewer)
            counted = (
                uow.conn()
                .execute(text(f"SELECT COUNT(*) FROM cur_techreg_item r WHERE {clause}"), params)
                .scalar_one()
            )
        assert counted == 4, name  # L-1 and the three B items
    assert listing(world, CLEARED, limit=2) == ["A-1", "A-2"]
    assert line


def test_everything_made_under_a_restricted_item_is_restricted_and_hidden(world: ItemWorld) -> None:
    line = world.item("6-P-200", "piping.line")
    iso = world.item("200-1045-01", "piping.iso", line)
    world.set_class(iso, "restricted")
    weld = world.create("dora", item_type="piping.weld", pack=PACK, parent_id=iso)
    for name, viewer in LOWS.items():
        assert hidden(world, weld.stream_id, viewer), name
        assert listing(world, viewer) == ["6-P-200"], name
    assert not hidden(world, weld.stream_id, CLEARED)
    assert not hidden(world, weld.stream_id, ADMIN)
    # the allocation of the weld's number names the weld, so it is hidden with it
    rows = world.rows("SELECT event_id, stream_id, stream_type, event_type, payload FROM events")
    allocated = {r["event_id"] for r in rows if r["event_type"] == "Numbering.Allocated"}
    assert len(allocated) == 1
    with open_uow(world.db, readonly=True) as uow:
        for name, viewer in LOWS.items():
            assert cf.hidden_row_ids(uow.conn(), rows, viewer) >= allocated, name
        assert not cf.hidden_row_ids(uow.conn(), rows, CLEARED) & allocated


def test_an_item_with_no_class_is_internal_and_a_bogus_or_privileged_one_is_hidden_from_all(
    world: ItemWorld,
) -> None:
    open_item = world.item("6-P-200", "piping.line")
    privileged = world.item("6-P-201", "piping.line")
    bogus = world.item("6-P-202", "piping.line")
    world.run_sql("UPDATE cur_techreg_item SET class = 'privileged' WHERE id = :i", i=privileged)
    world.run_sql("UPDATE cur_techreg_item SET class = 'secret' WHERE id = :i", i=bogus)
    assert world.item_row(open_item)["class"] is None
    for viewer in (*LOWS.values(), CLEARED, ADMIN):  # the register has no clearance table
        assert not hidden(world, open_item, viewer)
        assert hidden(world, privileged, viewer) and hidden(world, bogus, viewer)


def test_an_item_whose_row_is_missing_is_hidden(world: ItemWorld) -> None:
    line = world.item("6-P-200", "piping.line")
    world.run_sql("DELETE FROM cur_techreg_item WHERE id = :i", i=line)
    for viewer in (*LOWS.values(), CLEARED, ADMIN):
        assert hidden(world, line, viewer)


def test_a_reader_who_cannot_read_a_restricted_item_cannot_tell_it_from_a_missing_one(
    world: ItemWorld,
) -> None:
    from tl_core.services.errors import DuplicateKeyError

    line = world.item("6-P-200", "piping.line")
    secret = world.item("200-1045-01", "piping.iso", line)
    world.set_class(secret, "restricted")
    ghost = new_ulid()
    texts = set()
    for parent in (secret, ghost):  # as a parent
        with pytest.raises(RecordNotFoundError) as caught:
            world.create("uma", item_type="piping.weld", pack=PACK, parent_id=parent)
        texts.add(str(caught.value))
    assert texts == {"parent not found"}
    taken = world.item("200-1045-02", "piping.iso", line)  # a key, as the key of a visible item
    keys = set()
    for key in ("200-1045-01", "200-1045-02"):
        with pytest.raises(DuplicateKeyError) as caught:
            world.item(key, "piping.iso", line)
        keys.add(str(caught.value))
    assert keys == {"key not available"} and taken


# --- the walk over the register's own reads (P2-REGISTER S2a) -------------------------------------

SLUG = "technical-items"
EVERY = {**LOWS, **READERS}
PEOPLE = {
    "user": "user:vera",
    "controller": "user:con",
    "cleared": "user:dora",
    "admin": "user:ada",
}


def _register() -> registry.Register:
    found = registry.find_register(SLUG)
    assert found is not None
    return found


def _listed(world: ItemWorld, viewer: cf.Viewer, **filters: str) -> reads.KitPage:
    with open_uow(world.db, readonly=True) as uow, cf.use_viewer(viewer):
        return reads.list_register(
            uow.conn(),
            _register().record,
            SCOPE,
            today="2026-12-23",
            filters=filters,
            viewer=viewer,
        )


def _shown(world: ItemWorld, viewer: cf.Viewer, key: str) -> reads.KitDetail | None:
    with open_uow(world.db, readonly=True) as uow, cf.use_viewer(viewer):
        register = _register()
        return reads.read_register(
            uow.conn(), register.kit, register.record, SCOPE, key, viewer=viewer
        )


def _offered(world: ItemWorld, viewer: cf.Viewer) -> set[str]:
    command = next(c for c in _register().creates if c.name == "CreateItem")
    wanted = next(i for i in command.inputs if i.name == "parent_id")
    with open_uow(world.db, readonly=True) as uow, cf.use_viewer(viewer):
        found = reads.record_options(
            uow.conn(), wanted, SCOPE, types={"techreg.Item"}, viewer=viewer
        )
    return {o.key for o in found}


def _sign_in(target: DbTarget, who: str, env: dict[str, str]) -> None:
    """A database server takes ``--actor`` only from that person's own session (ADR-0009): sign
    ``who`` in as ``tl login`` would. A ledger file needs none; an agent has no password."""
    name = who.removeprefix("user:")
    if not is_postgres(target) or name == who:
        return
    with mock.patch.dict(os.environ, env):
        principal, token = sessions.sign_in(
            session.open_backend(target), username=name, password=PASSWORD
        )
        session.save(
            session.StoredSession(
                target=session.db_target(target),
                username=name,
                actor=principal.actor,
                expires_at=session.expires_at_from(sessions.SESSION_TTL),
                token=token,
            )
        )


def _cli(world: ItemWorld, tmp: Path, who: str, *argv: str) -> Result:
    env = {"TL_ENV": "dev", "TL_DB": str(world.db), "TL_SESSION_FILE": str(tmp / "session.json")}
    _sign_in(world.db, who, env)
    return CliRunner().invoke(
        cli_app, ["techreg", *argv, "--project", "P123", "--actor", who], env=env
    )


def _key(world: ItemWorld, record: str) -> str:
    return str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=record))


@dataclass
class Made:
    weld: str  # made under I-1 before I-1 was restricted: visible, its parent not
    lone: str  # restricted by its own act under the open I-2
    under: str  # made under I-1 afterwards: restricted with it


@pytest.fixture
def made(world: ItemWorld) -> Made:
    line = world.item("L-1", "piping.line")
    secret = world.item("I-1", "piping.iso", line)
    plain = world.item("I-2", "piping.iso", line)

    def weld(parent: str, who: str = "uma") -> str:
        return str(
            world.create(who, item_type="piping.weld", pack=PACK, parent_id=parent).stream_id
        )

    first = weld(secret)
    lone = weld(plain)
    world.set_class(secret, "restricted")
    world.set_class(lone, "restricted")
    under = weld(secret, "dora")
    return Made(_key(world, first), _key(world, lone), _key(world, under))


def test_the_list_total_and_detail_leave_a_restricted_item_out(
    world: ItemWorld, made: Made
) -> None:
    visible = sorted(["L-1", "I-2", made.weld])
    for name, viewer in EVERY.items():
        page = _listed(world, viewer)
        keys = [r["key"] for r in page.rows]
        cleared = name in READERS
        hidden_keys = ["I-1", made.lone, made.under]
        assert keys == sorted([*visible, *(hidden_keys if cleared else [])]), name
        assert page.total == len(keys), name
        for key in hidden_keys:
            found = _shown(world, viewer, key)
            assert (found is not None) == cleared, (name, key)
            if not cleared:
                assert found == _shown(world, viewer, "never-made"), (name, key)


def test_the_child_list_and_the_parent_column_and_filter(world: ItemWorld, made: Made) -> None:
    for name, viewer in LOWS.items():
        detail = _shown(world, viewer, "I-2")
        assert detail is not None and detail.children["items"] == [], name
        line = _shown(world, viewer, "L-1")
        assert line is not None and [r["key"] for r in line.children["items"]] == ["I-2"], name
        row = next(r for r in _listed(world, viewer).rows if r["key"] == made.weld)
        assert row["parent_key"] is None, name
        hidden = _listed(world, viewer, parent_key="I-1")
        assert hidden == _listed(world, viewer, parent_key="never-made"), name
        assert (hidden.rows, hidden.total) == ([], 0), name
    for name, viewer in READERS.items():
        detail = _shown(world, viewer, "I-2")
        assert detail is not None and [r["key"] for r in detail.children["items"]] == [made.lone]
        found = _listed(world, viewer, parent_key="I-1")
        assert [r["key"] for r in found.rows] == sorted([made.weld, made.under]), name
        assert {r["parent_key"] for r in found.rows} == {"I-1"}, name


def test_the_options_offer_no_restricted_item(world: ItemWorld, made: Made) -> None:
    for name, viewer in EVERY.items():
        offered = _offered(world, viewer)
        assert ("I-1" in offered) == (name in READERS), name
        assert (made.lone in offered) == (name in READERS), name
        assert "I-2" in offered, name


@pytest.mark.parametrize("name", PEOPLE)
def test_the_command_line_leaves_a_restricted_item_out(
    world: ItemWorld, made: Made, tmp_path: Path, name: str
) -> None:
    who, cleared = PEOPLE[name], name in READERS
    listed = _cli(world, tmp_path, who, "list", "--json")
    assert listed.exit_code == 0, listed.output
    keys = {r["key"] for r in json.loads(listed.output)["rows"]}
    assert ("I-1" in keys, made.lone in keys) == (cleared, cleared)
    assert json.loads(listed.output)["total"] == len(keys)
    missing = _cli(world, tmp_path, who, "show", "never-made")
    found = _cli(world, tmp_path, who, "show", "I-1")
    assert (found.exit_code == 0) == cleared
    if not cleared:
        assert (found.exit_code, found.output) == (missing.exit_code, missing.output)
    under = _cli(world, tmp_path, who, "list", "--filter", "parent_key=I-1")
    unknown = _cli(world, tmp_path, who, "list", "--filter", "parent_key=never-made")
    assert unknown.output == "no technical items\n"
    assert (under.output == unknown.output) != cleared
    exported = _cli(world, tmp_path, who, "export")
    if name in ("user", "cleared"):  # no export word
        assert exported.exit_code != 0 and "techreg.export needs" in exported.output
        assert "I-2" not in exported.output
        return
    assert exported.exit_code == 0, exported.output
    rows = {r["key"]: r for r in csv.DictReader(io.StringIO(exported.output))}
    assert ("I-1" in rows, made.lone in rows, made.under in rows) == (cleared,) * 3
    assert rows[made.weld]["parent_key"] == ("I-1" if cleared else "")


def test_an_agent_is_refused_on_every_register_read(
    world: ItemWorld, made: Made, tmp_path: Path
) -> None:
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
    for argv in (["list"], ["reconfiguration"], ["show", "I-2"], ["export"]):
        done = _cli(world, tmp_path, "agent:bot", *argv)
        assert done.exit_code != 0, argv
        # on a database server the agent is stopped earlier, with no session to act from
        assert is_postgres(world.db) or routes.MSG_AGENT in done.output, argv
        assert "I-2" not in done.output, argv
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        holder = holder_for_actor(conn, "agent:bot")
        viewer = cf.viewer_for_actor(conn, "agent:bot")
        assert SLUG not in [r.slug for r in routes.summaries(conn, holder, SCOPE)]
        page = {"list_name": "all", "filters": (), "viewer": viewer}
        for call in (
            lambda: routes.list_rows(conn, holder, SCOPE, SLUG, limit=10, offset=0, **page),
            lambda: routes.record_detail(conn, holder, SCOPE, SLUG, "I-2", viewer=viewer),
            lambda: routes.record_choices(
                conn, holder, SCOPE, SLUG, "CreateItem", "parent_id", query="", viewer=viewer
            ),
        ):
            with pytest.raises(ForbiddenError):
                call()
        with pytest.raises(ApiError, match="no such register"):
            routes.export_text(conn, holder, SCOPE, SLUG, fmt="csv", **page)
    factory = open_backend(world.db)
    try:
        server = build_server(factory, actor="agent:bot")
        for tool, extra in (("list_register", {}), ("get_register_record", {"key": "I-2"})):
            with pytest.raises(ToolError, match="unknown register"):
                asyncio.run(server.call_tool(tool, {"project": "P123", "register": SLUG, **extra}))
    finally:
        factory.close()


# --- children made first, their parent raised by SetItemClass (P2-REGISTER S5) --------------------

#: A key no other key or text of these tests holds: it stands in the key of every child.
PARENT = "200-1045-77"
SPOOL = ItemTypeRule("piping.spool", ("piping.iso",), NumberingRule("composed"))
CLEAR_NAMES = ("cleared", "admin")


@dataclass
class Raised:
    parent: str  # ids
    children: list[str]
    keys: list[str]  # of the children: the composed one and the field weld


@pytest.fixture
def raised(world: ItemWorld) -> Iterator[Raised]:
    """A composed child and a field weld made while their iso is internal, one of them flagged for
    reconfiguration and linked from a visible item; then the iso is raised by the command."""
    with use_rules((*RULES, SPOOL)):
        line = world.item("L-1", "piping.line")
        parent = world.item(PARENT, "piping.iso", line)
        other = world.item("I-2", "piping.iso", line)
        spool = world.item(f"{PARENT}-S01", "piping.spool", parent, local_no="S01")
        weld = str(
            world.create("uma", item_type="piping.weld", pack=PACK, parent_id=parent).stream_id
        )
        with cf.system_view(), open_uow(world.db) as uow:
            conn = uow.conn()
            uow.append(
                stream_id=weld,
                stream_type="techreg.Item",
                scope=SCOPE,
                expected_version=version_of(conn, weld),
                events=[
                    NewEvent(
                        event_type="Item.ReconfigFlagged",
                        payload={
                            "record_id": weld,
                            "traveler_id": new_ulid(),
                            "inputs": ["psets.weld.size_in"],
                            "feed_policy": "none",
                        },
                    )
                ],
                actor="user:con",
                source="test",
                correlation_id=new_ulid(),
                causation_id=None,
            )
            handle_add_link(
                uow,
                AddLink(
                    actor="user:con",
                    source="test",
                    scope=SCOPE,
                    from_id=other,
                    to_id=spool,
                    relation="belongs_to",
                    link_source="rule",
                ),
                by_module=True,
            )
        world.run("ada", "SetItemClass", item=parent, item_class="restricted", reason="held")
        children = [spool, weld]
        yield Raised(parent, children, [_key(world, c) for c in children])


def test_children_made_first_are_hidden_from_the_reads_once_the_parent_is_raised(
    world: ItemWorld, raised: Raised
) -> None:
    assert all(key.startswith(f"{PARENT}-") for key in raised.keys)
    with open_uow(world.db, readonly=True) as uow:
        events = uow.ledger.read_after(0, scope=SCOPE, limit=1000)
    for name, viewer in EVERY.items():
        clear = name in CLEAR_NAMES
        for list_name in ("all", "reconfiguration"):
            with open_uow(world.db, readonly=True) as uow, cf.use_viewer(viewer):
                page = reads.list_register(
                    uow.conn(),
                    _register().record,
                    SCOPE,
                    today="2026-12-23",
                    list_name=list_name,
                    viewer=viewer,
                )
                exported = reads.export_register(_register().record, page, "csv")
            assert page.total == len(page.rows), name
            assert (PARENT in exported) == clear, (name, list_name)
            assert (PARENT in json.dumps(page.rows, default=str)) == clear, (name, list_name)
        line = _shown(world, viewer, "L-1")
        other = _shown(world, viewer, "I-2")
        assert line is not None and other is not None
        assert (PARENT in json.dumps([line.children, other.children], default=str)) == clear, name
        assert all((_shown(world, viewer, k) is None) != clear for k in raised.keys), name
        assert bool(_listed(world, viewer, parent_key=PARENT).rows) == clear, name
        assert any(PARENT in key for key in _offered(world, viewer)) == clear, name
        ghost = new_ulid()
        with open_uow(world.db, readonly=True) as uow, cf.use_viewer(viewer):
            for child in raised.children:
                same = queries.record_history(uow, child) == queries.record_history(uow, ghost)
                assert same != clear, name
                assert (queries.get_record_by_id(uow, child) is None) != clear, name
            shown = cf.filter_events(uow.conn(), events, viewer)
            said = json.dumps([[e.stream_id, e.payload] for e in shown], default=str)
            assert (PARENT in said) == clear, name
            assert all((child in said) == clear for child in raised.children), name


def _api_paths(ids: dict[str, str], keys: dict[str, str]) -> list[str]:
    register = f"/projects/P123/registers/{SLUG}"
    scope = "scope=project:P123"
    record = f"/records/{ids['child']}"
    return [
        "/projects/P123/registers",
        register,
        f"{register}?list=reconfiguration",
        f"{register}?filter=parent_key:{keys['parent']}",
        f"{register}/export",
        f"{register}/records/{keys['child']}",
        f"{register}/records/I-2",
        f"{register}/records/L-1",
        f"{register}/options/CreateItem/parent_id",
        record,
        f"{record}/history",
        f"{record}/links",
        f"{record}/trace",
        f"{record}/actions",
        f"/records/{ids['other']}/links",
        f"/records/{ids['other']}/trace",
        f"/records/{ids['other']}/history",
        f"/records?{scope}&limit=200",
        f"/records/lookup?{scope}&key={keys['child']}",
        f"/links/counts?ids={ids['other']}&ids={ids['child']}",
        f"/events?{scope}&limit=1000",
        f"/events?{scope}&record_id={ids['child']}",
        f"/feed?{scope}",
        f"/feed?{scope}&record_id={ids['child']}",
    ]


def test_children_made_first_are_hidden_from_every_api_get(
    world: ItemWorld, raised: Raised, tmp_path: Path
) -> None:
    with open_uow(world.db) as uow:
        bot = accounts.create_account(
            uow,
            username="bot",
            display_name="Bot",
            kind="agent",
            roles=["user"],
            password=None,
            by="svc:test",
        )
        _, token = accounts.issue_agent_token(
            uow, account_id=bot.account_id, label="walk", expires_at=None, by="svc:test"
        )
    factory = open_backend(world.db)
    tokens = tmp_path / "tokens.json"
    settings = ApiSettings(db_path=world.db, tokens_path=tokens)  # type: ignore[arg-type]
    app = create_app(factory, settings=settings, tokens=TokenStore(tokens))
    other = world.item_id("I-2")
    seen: dict[str, set[int]] = {}
    try:
        client = TestClient(app, follow_redirects=False)
        readers = {"user": "vera", "controller": "con", "cleared": "dora", "admin": "ada"}
        bearers = {
            name: client.post("/auth/sign-in", json={"username": who, "password": PASSWORD}).json()[
                "token"
            ]
            for name, who in readers.items()
        }
        for name, bearer in {**bearers, "agent": token}.items():
            clear = name in CLEAR_NAMES
            header = {"Authorization": f"Bearer {bearer}"}
            for child, key in zip(raised.children, raised.keys, strict=True):
                ghost, never = new_ulid(), "never-made"
                real = _api_paths(
                    {"child": child, "other": other}, {"child": key, "parent": PARENT}
                )
                unknown = _api_paths(
                    {"child": ghost, "other": other}, {"child": never, "parent": never}
                )
                for path, twin in zip(real, unknown, strict=True):
                    found = client.get(path, headers=header)
                    assert found.status_code < 500, (name, path)
                    seen.setdefault(name, set()).add(found.status_code)
                    if clear:
                        continue
                    missing = client.get(twin, headers=header)
                    said = found.text.replace(child, ghost).replace(key, never)
                    said = said.replace(PARENT, never)
                    assert (found.status_code, _plain(said)) == (
                        missing.status_code,
                        _plain(missing.text),
                    ), (name, path)
                    assert child not in missing.text and PARENT not in missing.text, (name, path)
            if not clear:  # the one write: a hidden item answers as an id never made
                for item in (raised.parent, *raised.children):
                    answers = []
                    for wanted in (item, new_ulid()):
                        said = client.post(
                            "/commands/SetItemClass",
                            headers=header,
                            json={
                                "scope": SCOPE,
                                "item": wanted,
                                "item_class": "internal",
                                "reason": "open again",
                            },
                        )
                        assert PARENT not in said.text, name
                        answers.append((said.status_code, _plain(said.text)))
                    assert answers[0] == answers[1], name
                    assert answers[0][0] == (404 if name == "controller" else 403), answers
            if clear:  # the walk reaches what is there
                page = client.get(f"/projects/P123/registers/{SLUG}", headers=header)
                assert page.status_code == 200 and all(k in page.text for k in raised.keys)
                events = client.get("/events?scope=project:P123&limit=1000", headers=header)
                assert all(child in events.text for child in raised.children)
    finally:
        factory.close()
    assert all(200 in codes for codes in seen.values()), seen


def _plain(body: str) -> str:
    """An answer without what differs from call to call."""
    return re.sub(r'"(request_id|trace_id)":\s*"[^"]*"', "", body)


@pytest.mark.parametrize("who", ["vera", "con", "dora", "ada"])
def test_children_made_first_are_hidden_from_the_web_and_the_terminal(
    world: ItemWorld, raised: Raised, tmp_path: Path, who: str
) -> None:
    clear = who in ("dora", "ada")
    factory = open_backend(world.db)
    tokens = tmp_path / "tokens.json"
    settings = ApiSettings(db_path=world.db, tokens_path=tokens)  # type: ignore[arg-type]
    app = create_app(factory, settings=settings, tokens=TokenStore(tokens))
    log = f"/web/p/P123/registers/{SLUG}"
    origin = "http://127.0.0.1"
    try:
        client = TestClient(app, base_url=origin, follow_redirects=False)
        answer = client.post(
            "/web/sign-in",
            data={"username": who, "password": PASSWORD},
            headers={"Origin": origin},
        )
        client.headers["Cookie"] = answer.headers["set-cookie"].split(";")[0]
        visible = world.item_id("I-2")
        line = world.item_id("L-1")
        pages = [log, f"{log}?list=reconfiguration", f"{log}/panel/I-2", f"{log}/panel/L-1"]
        for record in (visible, line):
            pages += [f"/web/p/P123/records/{record}{tail}" for tail in ("", "/links", "/trace")]
        for url in pages:
            found = client.get(url)
            assert found.status_code < 500, url
            if not clear:
                assert PARENT not in found.text, url
                assert not any(child in found.text for child in raised.children), url
        assert (PARENT in client.get(log).text) == clear
        for child, key in zip(raised.children, raised.keys, strict=True):
            for url, twin in (
                (f"{log}/panel/{key}", f"{log}/panel/never-made"),
                (f"/web/p/P123/records/{child}", f"/web/p/P123/records/{new_ulid()}"),
            ):
                found, missing = client.get(url), client.get(twin)
                assert (found.status_code == 200) == clear, url
                if not clear:
                    assert found.status_code == missing.status_code == 404, url
                    assert PARENT not in found.text, url

        seen: list[str] = []
        terminal = EmbeddedClient(factory, actor=f"user:{who}")

        async def go(pilot: Pilot[Any]) -> None:
            await settle(pilot)
            screens.push_screen(RegisterLogScreen(terminal, "P123", SLUG))
            await settle(pilot)
            seen.append(screen_text(screens))
            await pilot.press("enter")
            await settle(pilot)
            seen.append(screen_text(screens))

        screens = TlApp(terminal, scope=SCOPE, actor=f"user:{who}")
        run_pilot(screens, go, size=(160, 44))
    finally:
        factory.close()
    assert "I-2" in seen[0]
    assert (PARENT in "".join(seen)) == clear


@pytest.mark.parametrize("name", PEOPLE)
def test_the_command_line_after_a_raise(
    world: ItemWorld, raised: Raised, tmp_path: Path, name: str
) -> None:
    who, clear = PEOPLE[name], name in CLEAR_NAMES
    for argv in (["list"], ["reconfiguration"]):
        done = _cli(world, tmp_path, who, *argv, "--all-columns")
        assert done.exit_code == 0, done.output
        assert (PARENT in done.output) == clear, argv
    for key in raised.keys:
        found = _cli(world, tmp_path, who, "show", key)
        missing = _cli(world, tmp_path, who, "show", "never-made")
        assert (found.exit_code == 0) == clear
        if not clear:
            assert (found.exit_code, found.output) == (missing.exit_code, missing.output)
    create = ["create", "--item-type", "piping.weld", "--pack", PACK, "--parent-id"]
    before = len(world.rows("SELECT event_id FROM events"))
    if clear:
        return
    for parent in (PARENT, *raised.keys, raised.parent):
        found = _cli(world, tmp_path, who, *create, parent)
        missing = _cli(world, tmp_path, who, *create, new_ulid())
        assert found.exit_code != 0, parent
        assert (found.exit_code, found.output) == (missing.exit_code, missing.output), parent
    assert len(world.rows("SELECT event_id FROM events")) == before


def test_a_superseded_item_restricted_afterwards_is_hidden(world: ItemWorld) -> None:
    line = world.item("L-1", "piping.line")
    old = world.item(PARENT, "piping.iso", line)
    with cf.system_view(), open_uow(world.db) as uow:
        handle_transition_workflow(
            uow,
            TransitionWorkflow(
                actor="user:con",
                source="test",
                scope=SCOPE,
                stream_id=old,
                expected_version=version_of(uow.conn(), old),
                transition="supersede",
                reason="replaced",
            ),
            by_module=True,
        )
    assert world.state(old) == "Superseded"
    assert [r["key"] for r in _listed(world, LOW).rows] == [PARENT, "L-1"]
    world.run("ada", "SetItemClass", item=old, item_class="restricted", reason="held")
    for name, viewer in EVERY.items():
        clear = name in CLEAR_NAMES
        with open_uow(world.db, readonly=True) as uow, cf.use_viewer(viewer):
            history = queries.record_history(uow, old)
            assert (queries.get_record_by_id(uow, old) is not None) == clear, name
            assert bool(history) == clear, name
        assert (PARENT in [r["key"] for r in _listed(world, viewer).rows]) == clear, name
        assert (_shown(world, viewer, PARENT) is not None) == clear, name


def test_the_record_pages_ask_before_they_set_a_class(world: ItemWorld, raised: Raised) -> None:
    """The web form and the terminal offer the act to a controller, with its question."""
    del raised
    for who, offered in (("con", True), ("uma", False)):
        with open_uow(world.db, readonly=True) as uow:
            viewer = cf.viewer_for_actor(uow.conn(), f"user:{who}")
            with cf.use_viewer(viewer):
                found = allowed_actions(
                    uow,
                    world.item_id("I-2"),
                    actor=f"user:{who}",
                    holds=lambda level: False,
                    holder=holder_for_actor(uow.conn(), f"user:{who}"),
                )
        acts = ["SetItemClass", "ReviseRegisterItem", "SupersedeItem", "VoidItem"]
        assert [a.command for a in found.actions] == (acts if offered else [])
    entry = kit_ui.find_action("SetItemClass")
    assert entry is not None
    assert entry.confirm == "Set the class of this item and of every item under it?"
    assert [f.label for f in entry.fields] == ["Class", "Reason"]


def test_set_class_on_the_command_line(world: ItemWorld, raised: Raised, tmp_path: Path) -> None:
    lower = ["set-class", PARENT, "--item-class", "internal", "--reason", "open again"]
    for who in ("user:con", "user:uma"):
        found = _cli(world, tmp_path, who, *lower, "--yes")
        missing = _cli(world, tmp_path, who, *["set-class", "never-made", *lower[2:]], "--yes")
        assert found.exit_code != 0 and PARENT not in found.output
        assert (found.exit_code, found.output) == (missing.exit_code, missing.output)
    asked = _cli(world, tmp_path, "user:ada", *lower)  # no terminal to confirm on
    assert asked.exit_code != 0 and "--yes" in asked.output
    done = _cli(world, tmp_path, "user:ada", *lower, "--yes")
    assert done.exit_code == 0 and done.output.startswith(f"set-class {PARENT}"), done.output
    shown = _cli(world, tmp_path, "user:con", "show", raised.keys[0])
    assert shown.exit_code == 0, shown.output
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
    refused = _cli(world, tmp_path, "agent:bot", *lower, "--yes")
    assert refused.exit_code != 0 and PARENT not in refused.output


def test_an_external_key_outside_the_subtree_is_not_covered(world: ItemWorld) -> None:
    """A key a person typed on another item may hold the key of a restricted one: the rule is
    about the subtree, and nothing here changes that."""
    line = world.item("L-1", "piping.line")
    parent = world.item(PARENT, "piping.iso", line)
    world.item(f"{PARENT}-SPARE", "piping.iso", line)
    world.run("ada", "SetItemClass", item=parent, item_class="restricted", reason="held")
    keys = [r["key"] for r in _listed(world, LOW).rows]
    assert keys == [f"{PARENT}-SPARE", "L-1"]


# --- ReviseRegisterItem, SupersedeItem, VoidItem (P2-REGISTER S6a) --------------------------------

ACT_FIELDS: dict[str, dict[str, Any]] = {
    "ReviseRegisterItem": {"revision": "B"},
    "SupersedeItem": {"reason": "r", "key": "200-1045-90"},
    "VoidItem": {"reason": "r"},
}


def _answer(response: Any, item: str) -> tuple[int, str]:
    return response.status_code, _plain(response.text).replace(item, "ID")


def test_a_hidden_items_three_commands_answer_as_for_ids_never_made(
    world: ItemWorld, raised: Raised, tmp_path: Path
) -> None:
    factory = open_backend(world.db)
    tokens = tmp_path / "tokens.json"
    settings = ApiSettings(db_path=world.db, tokens_path=tokens)  # type: ignore[arg-type]
    app = create_app(factory, settings=settings, tokens=TokenStore(tokens))
    before = len(world.rows("SELECT event_id FROM events"))
    try:
        client = TestClient(app, follow_redirects=False)
        for who in ("vera", "uma", "con"):
            signed = client.post("/auth/sign-in", json={"username": who, "password": PASSWORD})
            header = {"Authorization": f"Bearer {signed.json()['token']}"}
            for name, fields in ACT_FIELDS.items():
                for item in (raised.parent, *raised.children):
                    answers = []
                    for wanted in (item, new_ulid()):
                        said = client.post(
                            f"/commands/{name}",
                            headers=header,
                            json={"scope": SCOPE, "item": wanted, **fields},
                        )
                        assert PARENT not in said.text, (who, name)
                        answers.append(_answer(said, wanted))
                    assert answers[0] == answers[1], (who, name)
                    assert answers[0][0] == (404 if who == "con" else 403), (who, name, answers)
    finally:
        factory.close()
    assert len(world.rows("SELECT event_id FROM events")) == before


def test_a_hidden_successor_is_named_to_no_reader_without_clearance(
    world: ItemWorld, tmp_path: Path
) -> None:
    """An internal item replaced under a restricted parent stays readable; what replaced it does
    not."""
    line = world.item("L-1", "piping.line")
    old = world.item("200-1045-01", "piping.iso", line)
    closed = world.item("L-9", "piping.line")
    world.run("ada", "SetItemClass", item=closed, item_class="restricted", reason="held")
    done = world.run("ada", "SupersedeItem", item=old, key=PARENT, parent_id=closed, reason="moved")
    new = world.item_row(old)["superseded_by"]
    assert new and done.stream_id == old
    with open_uow(world.db, readonly=True) as uow:
        events = uow.ledger.read_after(0, scope=SCOPE, limit=1000)
    for name, viewer in EVERY.items():
        clear = name in CLEAR_NAMES
        row = next(r for r in _listed(world, viewer).rows if r["key"] == "200-1045-01")
        assert row["superseded_by_key"] == (PARENT if clear else None), name
        detail = _shown(world, viewer, "200-1045-01")
        assert detail is not None
        assert detail.row["superseded_by_key"] == (PARENT if clear else None), name
        with open_uow(world.db, readonly=True) as uow, cf.use_viewer(viewer):
            history = queries.record_history(uow, old)
            shown = cf.filter_events(uow.conn(), events, viewer)
        seen = [*history, *shown]
        assert (PARENT in json.dumps([e.payload for e in seen], default=str)) == clear, name
        if not clear:  # an item event that names a hidden record is not given (SX1 F1)
            named = {e.event_type for e in seen if new in json.dumps(e.payload, default=str)}
            assert named == set(), name
            assert new not in {e.stream_id for e in seen}, name

    factory = open_backend(world.db)
    tokens = tmp_path / "tokens.json"
    settings = ApiSettings(db_path=world.db, tokens_path=tokens)  # type: ignore[arg-type]
    app = create_app(factory, settings=settings, tokens=TokenStore(tokens))
    try:
        client = TestClient(app, follow_redirects=False)
        for who in ("vera", "con"):
            signed = client.post("/auth/sign-in", json={"username": who, "password": PASSWORD})
            header = {"Authorization": f"Bearer {signed.json()['token']}"}
            for path in _api_paths({"child": old, "other": line}, {"child": "200-1045-01",
                                                                  "parent": "L-9"}):  # fmt: skip
                found = client.get(path, headers=header)
                assert found.status_code < 500, (who, path)
                assert PARENT not in found.text, (who, path)
                assert new not in found.text, (who, path)
    finally:
        factory.close()


# --- the register import (P2-REGISTER S6b) ----------------------------------------------------

_IMPORT_MAP = {
    "name": "walk",
    "columns": [
        {"column": "Type", "to": "type"},
        {"column": "Key", "to": "key"},
        {"column": "Parent", "to": "parent"},
        {"column": "Rev", "to": "revision"},
        {"column": "Scope", "to": "scope_item"},
    ],
}


def _file(iso: str) -> list[dict[str, Any]]:
    """The iso, a weld it holds and a new one, a weld with no parent in the register."""
    cells = [
        ("piping.iso", iso, "L-1", "B"),
        ("piping.weld", f"{iso}-W1", iso, "B"),
        ("piping.weld", f"{iso}-W2", iso, "B"),
        ("piping.iso", "I-PLAIN", "L-1", "B"),
    ]
    return [
        {"line": n, "cells": {"Type": t, "Key": k, "Parent": p, "Rev": r, "Scope": None}}
        for n, (t, k, p, r) in enumerate(cells, 2)
    ]


def _planned(world: ItemWorld, viewer: cf.Viewer, rows: list[dict[str, Any]]) -> Any:
    with open_uow(world.db, readonly=True) as uow, cf.use_viewer(viewer):
        return make_plan(uow.conn(), SCOPE, PACK, parse_mapping(_IMPORT_MAP), rows).plan


def test_the_import_plan_reads_a_hidden_item_as_one_never_made(world: ItemWorld) -> None:
    line = world.item("L-1", "piping.line")
    secret = world.item("I-HIDDEN", "piping.iso", line)
    world.item("I-PLAIN", "piping.iso", line)
    welds = [
        {"line": n, "cells": {"Type": "piping.weld", "Key": f"I-HIDDEN-{w}", "Parent": "I-HIDDEN",
                              "Rev": "A", "Scope": None}}
        for n, w in ((2, "W1"), (3, "W9"))
    ]  # fmt: skip
    world.run(
        "ada",
        "ApplyRegisterImport",
        pack=PACK,
        mapping=_IMPORT_MAP,
        rows=welds,
        plan_digest=_planned(world, ADMIN, welds).digest(),
        run="welds",
    )
    world.set_class(secret, "restricted")
    for key in ("I-HIDDEN-W1", "I-HIDDEN-W9"):
        world.set_class(world.item_id(key), "restricted")
    never = [  # the same file about an iso that was never made, its key taken by nobody
        {**r, "cells": dict(r["cells"])} for r in _file("I-NEVER")
    ]
    never[0]["cells"]["Parent"] = "L-NEVER"
    for name, viewer in (("controller", CONTROLLER), ("user", LOW), ("nobody", NOBODY)):
        found = _planned(world, viewer, _file("I-HIDDEN"))
        missing = _planned(world, viewer, never)
        texts = {r.line: r.problems for r in found.invalid}
        assert texts[2] == ("key not available",), name
        assert texts[3] == texts[4] == ("parent not found",), name
        assert {r.line: r.problems for r in missing.invalid}[3] == texts[3], name
        assert [c.key for c in found.changed] == ["I-PLAIN"], name
        assert found.removed == (), name
        assert "I-HIDDEN-W9" not in json.dumps(asdict(found)), name
    seen = _planned(world, CLEARED, _file("I-HIDDEN"))
    assert [c.key for c in seen.changed] == ["I-HIDDEN", "I-HIDDEN-W1", "I-PLAIN"]
    assert seen.removed == ("I-HIDDEN-W9",) and [r.key for r in seen.new] == ["I-HIDDEN-W2"]

    # the apply reads as the applier: the controller writes nothing under the hidden iso
    plan = _planned(world, CONTROLLER, _file("I-HIDDEN"))
    before = world.count("cur_techreg_item")
    done = world.run(
        "con",
        "ApplyRegisterImport",
        pack=PACK,
        mapping=_IMPORT_MAP,
        rows=_file("I-HIDDEN"),
        plan_digest=plan.digest(),
        skip_invalid=True,
        run="walk",
    )
    assert {e.stream_id for e in done.events} == {world.item_id("I-PLAIN")}
    assert world.count("cur_techreg_item") == before


def test_a_hidden_scope_item_answers_as_one_never_made_in_the_plan(
    world: ItemWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.item("L-1", "piping.line")
    held = world.record("awp.ScopeItem", "P123-SCI-000009")
    real = cf.not_hidden

    def without_it(expr: str, viewer: cf.Viewer | None = None) -> tuple[str, dict[str, Any]]:
        clause, params = real(expr, viewer)
        return f"{clause} AND {expr} <> '{held}'", params

    monkeypatch.setattr(cf, "not_hidden", without_it)
    rows = [
        {"line": n, "cells": {"Type": "piping.iso", "Key": f"I-{n}", "Parent": "L-1", "Rev": "A",
                              "Scope": scope}}
        for n, scope in ((2, "P123-SCI-000009"), (3, "P123-SCI-NEVER"))
    ]  # fmt: skip
    found = _planned(world, CONTROLLER, rows)
    assert [r.problems for r in found.invalid] == [("scope item not found",)] * 2


@pytest.mark.parametrize("parent_restricted", [True, False])
def test_an_event_that_names_a_restricted_successor_is_given_by_no_door(
    world: ItemWorld, parent_restricted: bool
) -> None:
    """The successor restricted with the replacement (its parent is restricted) and after it (by
    its own event): events, history, activity, the stream and a webhook's judge agree."""
    line = world.item("L-1", "piping.line")
    old = world.item("200-1045-01", "piping.iso", line)
    closed = world.item("L-9", "piping.line")
    world.run("ada", "SetItemClass", item=closed, item_class="restricted", reason="held")
    parent = closed if parent_restricted else line
    world.run("ada", "SupersedeItem", item=old, key=PARENT, parent_id=parent, reason="moved")
    new = world.item_row(old)["superseded_by"]
    if not parent_restricted:
        world.set_class(new, "restricted")
    with open_uow(world.db, readonly=True) as uow:
        events = uow.ledger.read_after(0, scope=SCOPE, limit=1000)
    (superseded,) = [e for e in events if e.event_type == "Item.Superseded"]
    assert new in json.dumps(superseded.payload)
    for name, viewer in EVERY.items():
        clear = name in CLEAR_NAMES
        with open_uow(world.db, readonly=True) as uow, cf.use_viewer(viewer):
            conn = uow.conn()
            history = queries.record_history(uow, old)
            shown = cf.filter_events(conn, events, viewer)  # the events route and the stream
            activity = record_activity(uow, old)
            judged = cf.names_hidden_record(conn, ITEM, superseded.payload, viewer)
        for given in (history, shown):
            assert (superseded.event_id in {e.event_id for e in given}) == clear, name
            if not clear:
                assert new not in json.dumps([e.payload for e in given], default=str), name
        assert ("Item.Superseded" in {r.event.event_type for r in activity.rows}) == clear, name
        assert judged != clear, name
        assert old in {e.stream_id for e in shown}, name  # the old item itself is still read


def _weld(world: ItemWorld, parent: str, who: str = "uma") -> str:
    made = world.create(who, item_type="piping.weld", pack=PACK, parent_id=parent)
    return str(made.stream_id)


def _replaced(world: ItemWorld, old: str, key: str) -> str:
    world.run("ada", "SupersedeItem", item=old, key=key, reason="redrawn")
    return str(world.item_row(old)["superseded_by"])


def _raise(world: ItemWorld, item: str, who: str = "ada", to: str = "restricted") -> None:
    world.run(who, "SetItemClass", item=item, item_class=to, reason="held")


def _refused_for_the_replaced(world: ItemWorld, item: str) -> None:
    before = len(world.rows("SELECT event_id FROM events"))
    with pytest.raises(KitRuleError) as said:
        _raise(world, item)
    assert str(said.value) == "restrict the item it replaced first"
    assert len(world.rows("SELECT event_id FROM events")) == before


def test_a_successor_is_restricted_only_after_the_item_it_replaced(world: ItemWorld) -> None:
    line = world.item("L-1", "piping.line")
    old = world.item("200-1045-01", "piping.iso", line)
    old_weld = _weld(world, old)
    new = _replaced(world, old, PARENT)
    new_weld = _weld(world, new)
    _refused_for_the_replaced(world, new)
    _raise(world, old)
    _raise(world, new)
    for name, viewer in EVERY.items():
        for record in (old, old_weld, new, new_weld):
            assert hidden(world, record, viewer) != (name in CLEAR_NAMES), name
    _raise(world, new, to="internal")  # lowering is as before, in either order
    assert not hidden(world, new, LOW) and hidden(world, old, LOW)
    _raise(world, new)  # the actor reads the old one, which is restricted: nothing to refuse
    _raise(world, old, to="internal")
    _raise(world, new, to="internal")
    assert not hidden(world, old_weld, LOW) and not hidden(world, new_weld, LOW)


def test_a_chain_of_replacements_is_restricted_from_its_first_item(world: ItemWorld) -> None:
    line = world.item("L-1", "piping.line")
    first = world.item("A-1", "piping.iso", line)
    second = _replaced(world, first, "A-2")
    third = _replaced(world, second, "A-3")
    _refused_for_the_replaced(world, third)
    _refused_for_the_replaced(world, second)
    for item in (first, second, third):
        _raise(world, item)
    assert all(hidden(world, item, LOW) for item in (first, second, third))


def test_an_item_above_is_refused_for_a_successor_and_not_when_both_are_under_it(
    world: ItemWorld,
) -> None:
    line = world.item("L-1", "piping.line")
    other = world.item("L-2", "piping.line")
    old = world.item("A-1", "piping.iso", line)
    world.run("ada", "SupersedeItem", item=old, key="A-2", parent_id=other, reason="moved")
    _refused_for_the_replaced(world, other)  # the successor is under it, the replaced one not
    _raise(world, line)
    _raise(world, other)
    assert hidden(world, old, LOW) and hidden(world, other, LOW)
    top = world.item("L-3", "piping.line")
    both = world.item("B-1", "piping.iso", top)
    new = _replaced(world, both, "B-2")
    _raise(world, top)
    assert hidden(world, both, LOW) and hidden(world, new, LOW)


def test_an_actor_who_cannot_read_the_replaced_item_gets_no_new_answer(world: ItemWorld) -> None:
    line = world.item("L-1", "piping.line")
    old = world.item("A-1", "piping.iso", line)
    new = _replaced(world, old, "A-2")
    _raise(world, old)
    assert hidden(world, old, CONTROLLER)
    with pytest.raises(ForbiddenError):  # the answer of any item, not "restrict the old one first"
        _raise(world, new, "con")
    assert not hidden(world, new, CONTROLLER)


def test_the_replaced_items_are_read_in_bulk(world: ItemWorld) -> None:
    line = world.item("L-1", "piping.line")
    for n in range(6):
        iso = world.item(f"A-{n}", "piping.iso", line)
        _replaced(world, iso, f"B-{n}")
    said: list[str] = []

    def note(_c: Any, _cur: Any, statement: str, *_rest: Any) -> None:
        said.append(statement)

    event.listen(Engine, "before_cursor_execute", note)
    try:
        _raise(world, line)
    finally:
        event.remove(Engine, "before_cursor_execute", note)
    assert len([s for s in said if "superseded_by IN" in s]) == 1
