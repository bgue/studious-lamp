"""P2-REGISTER-S6a: the reference lookup of a register read is bounded, and an action may lack a
terminal form only for a json input."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Connection, event
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core import confidentiality as cf
from tl_core.kit import reads, registry
from tl_core.util import new_ulid
from tl_mod_scaffold._kit import KIT as SCAFFOLD_KIT
from tl_mod_techreg.testing import RULES, ItemWorld, provider, use_rules
from tl_testkit.kit.conformance import check
from tl_testkit.quality.punch_world import SCOPE
from tl_tui import kit_ui

from dev.tools import hidden_sql_headroom as headroom
from tests.kit.test_s13_suite import FULL

LOW = cf.Viewer(actor="user:vera", level=0, account="user:vera")


@pytest.fixture
def items(new_db: Callable[[], DbTarget], tmp_path: Path) -> Iterator[ItemWorld]:
    with provider(tmp_path):
        target = new_db()
        create_schema(target)
        made = ItemWorld(target)
        made.people()
        with use_rules(RULES):
            yield made


@contextmanager
def statements(conn: Connection) -> Iterator[list[str]]:
    seen: list[str] = []

    def keep(*args: Any) -> None:
        seen.append(args[2])

    event.listen(conn, "before_cursor_execute", keep)
    try:
        yield seen
    finally:
        event.remove(conn, "before_cursor_execute", keep)


def _record() -> Any:
    register = registry.find_register("technical-items")
    assert register is not None
    return register.record


def test_the_lookup_of_500_ids_stays_under_the_statement_cap_and_changes_no_answer(
    items: ItemWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    ids: list[str] = []
    keys: dict[str, str | None] = {}
    for n in range(12):  # visible and hidden ones spread over the sorted list
        ids += [new_ulid() for _ in range(40)]
        made = items.item(f"L-{n:02}", "piping.line")
        if n % 2:
            items.set_class(made, "restricted")
        keys[made] = None if n % 2 else f"L-{n:02}"
        ids.append(made)
    ids += [new_ulid() for _ in range(500 - len(ids))]
    assert len(set(ids)) == 500
    columns = [c for c in _record().columns if c.name == "parent_key"]

    def looked_up() -> tuple[list[dict[str, Any]], list[str]]:
        rows: list[dict[str, Any]] = [{"parent_key": i} for i in ids]
        with open_uow(items.db, readonly=True) as uow, cf.use_viewer(LOW):
            with statements(uow.conn()) as seen:
                reads._look_up(uow.conn(), [(rows, columns)], LOW, SCOPE)  # pyright: ignore[reportPrivateUsage]
        return rows, seen

    rows, seen = looked_up()
    assert max(len(s.encode()) for s in seen) < 20_000
    assert [r["parent_key"] for r in rows] == [keys.get(i) for i in ids]
    assert len(seen) == 6  # five hidden sets of at most 100 and the references
    with open_uow(items.db, readonly=True) as uow:
        dialect = uow.conn().dialect.name
    # the headroom tool reports this statement: its figure is the one measured here
    assert max(len(s.encode()) for s in seen) == headroom.lookup_size(LOW, dialect)
    # ... and its figure for the same kind of viewer (an account, level 0) includes it
    assert headroom.sizes()[("user:treyes", 0)] >= headroom.lookup_size(LOW, dialect)
    monkeypatch.setattr(reads, "_HIDDEN_CHUNK", 10_000)
    whole, seen = looked_up()
    assert whole == rows and len(seen) == 2


def test_a_page_with_both_reference_columns_filled_is_five_statements(items: ItemWorld) -> None:
    line = items.item("L-1", "piping.line")
    old = items.item("I-1", "piping.iso", line)
    items.run("ada", "SupersedeItem", item=old, key="I-2", reason="key change")
    with open_uow(items.db, readonly=True) as uow, cf.use_viewer(LOW):
        with statements(uow.conn()) as seen:
            page = reads.list_register(uow.conn(), _record(), SCOPE, today="2026-12-23", viewer=LOW)
    assert {r["superseded_by_key"] for r in page.rows} == {None, "I-2"}
    assert {r["parent_key"] for r in page.rows} == {None, "L-1"}
    assert len(seen) == 5, seen


def test_an_action_with_no_form_and_no_json_input_fails_the_screens_rule(
    new_db: Callable[[], DbTarget], monkeypatch: pytest.MonkeyPatch
) -> None:
    assert not any(i.kind == "json" for c in SCAFFOLD_KIT.commands for i in c.inputs)
    monkeypatch.setattr(kit_ui, "action_rows", lambda register: {})
    with pytest.raises(AssertionError, match="DesignScaffold has no form"):
        check(FULL, "screens", new_db())
