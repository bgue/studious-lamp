"""Register item confidentiality row (P2-REGISTER S1): an item is its own source (ADR-0016,
ADR-0043).

``cur_techreg_item.class`` is NULL for an internal item and ``restricted`` otherwise; the module
adds no ``SUBJECT_LINKS`` row. Five readers walk a restricted item and the items made under it: the
user with no clearance, the register controller (a module grant raises no clearance), the agent
token, a reader with no name (``LOWEST``) hidden; the cleared reader and the admin read it. Records
are made through the module's own command; the class by the item's own ``Item.ClassSet``.
"""

from __future__ import annotations

import asyncio
import csv
import io
import json
import os
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from unittest import mock

import pytest
from mcp.server.mcpserver.exceptions import ToolError
from sqlalchemy import text
from tl_adapters.backend import open_backend
from tl_adapters.db import DbTarget, create_schema, is_postgres, open_uow
from tl_api.errors import ApiError
from tl_api.routes import registers as routes
from tl_cli import session
from tl_cli.main import app as cli_app
from tl_core import confidentiality as cf
from tl_core.auth import accounts, sessions
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import holder_for_actor
from tl_core.kit import reads, registry
from tl_core.modules import confidential_sources
from tl_core.services import queries
from tl_core.services.errors import RecordNotFoundError
from tl_core.util import new_ulid
from tl_mcp.server import build_server
from tl_mod_techreg.testing import PACK, RULES, ItemWorld, provider, use_rules
from tl_testkit.quality.punch_world import PASSWORD, SCOPE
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
    assert "techreg.Item" not in {row[0] for row in cf.SUBJECT_LINKS}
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
