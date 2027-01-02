"""P2-REGISTER-S2a: the suite hides a record with its own class together with the classed records
below it, counts them exactly, and lets a create lack a form only for a ``json`` input."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from sqlalchemy import text
from tl_adapters.db import DbTarget, open_uow
from tl_core.util import new_ulid
from tl_mod_techreg.testing import CASE, PACK, case_world
from tl_testkit.kit import conformance
from tl_testkit.kit.conformance import (
    KitCase,
    _installed,  # pyright: ignore[reportPrivateUsage]
    check,
)
from tl_testkit.kit.world import KitWorld
from tl_tui import kit_ui

from tests.kit.register_before_s6a import BEFORE
from tests.kit.test_s13_suite import FULL

NewDb = Callable[[], DbTarget]
Suite = conformance._Suite  # pyright: ignore[reportPrivateUsage]
STILL = "a child of a hidden record is still readable"


@pytest.fixture(autouse=True)
def item_rules(tmp_path: Path) -> Iterator[None]:
    """``CASE`` walks ``CreateTravelers``, which makes nothing without a routed weld."""
    with case_world(tmp_path):
        yield


def alone(s: conformance._Suite, record_id: str) -> tuple[str, ...]:  # pyright: ignore[reportPrivateUsage]
    """The suite before this rule: the one record, nothing below it."""
    return (record_id,) if s.world.hide(record_id) else ()


def lined(world: KitWorld) -> str:
    """A line with one iso under it: the child's key does not hold its parent's."""
    line = str(
        world.call(
            "CreateItem", item_type="piping.line", pack=PACK, key=f"L-{new_ulid()[-12:]}"
        ).stream_id
    )
    world.call(
        "CreateItem", item_type="piping.iso", pack=PACK, key=f"I-{new_ulid()[-12:]}", parent_id=line
    )
    return line


#: A line takes no parent, so the ``SupersedeItem`` answers of ``CASE`` (an iso's) do not fit it.
LINED = replace(
    BEFORE, make=lined, exempt={**BEFORE.exempt, "Item.parent_key": "the line made has no parent"}
)


@pytest.mark.parametrize("case", [CASE, LINED], ids=["welded", "lined"])
def test_the_register_passes(new_db: NewDb, case: KitCase) -> None:
    check(case, "hidden_left_out", new_db())


def test_the_whole_subtree_is_hidden_with_its_top(new_db: NewDb) -> None:
    with _installed(CASE, new_db(), ledger=True, partial=False) as s:
        iso, other = s.make(), s.make()
        line = str(s.world.scalar("SELECT parent_id FROM cur_techreg_item WHERE id = :i", i=iso))
        hidden = s.hide(line)
        assert len(hidden) == 3 and hidden[:2] == (line, iso)
        assert not any(s.world.readable(x) for x in hidden) and s.world.readable(other)


def test_a_child_left_readable_under_a_hidden_parent_fails(
    new_db: NewDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Suite, "hide", alone)
    with pytest.raises(AssertionError, match=STILL):
        check(LINED, "hidden_left_out", new_db())


def test_a_key_left_in_the_export_by_a_child_key_fails(
    new_db: NewDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Suite, "hide", alone)
    with pytest.raises(AssertionError, match="an export holds a hidden one"):
        check(CASE, "hidden_left_out", new_db())


def test_a_total_that_drops_by_another_number_fails(
    new_db: NewDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = Suite.hide

    def understated(s: conformance._Suite, record_id: str) -> tuple[str, ...]:  # pyright: ignore[reportPrivateUsage]
        return real(s, record_id)[:1]

    monkeypatch.setattr(Suite, "hide", understated)
    with pytest.raises(AssertionError, match="the total counts a hidden record"):
        check(CASE, "hidden_left_out", new_db())


def test_records_that_are_under_themselves_fail_in_plain_words(new_db: NewDb) -> None:
    with _installed(CASE, new_db(), ledger=True, partial=False) as s:
        iso = s.make()
        line = s.world.scalar("SELECT parent_id FROM cur_techreg_item WHERE id = :i", i=iso)
        with open_uow(s.world.db) as uow:
            uow.conn().execute(
                text("UPDATE cur_techreg_item SET parent_id = :p WHERE id = :i"),
                {"p": iso, "i": line},
            )
        with pytest.raises(AssertionError, match="is under itself"):
            s.hide(iso)


@pytest.mark.parametrize(
    ("case", "missing"),
    [(BEFORE, None), (CASE, "CreateTravelers"), (FULL, "RegisterScaffold")],
    ids=["json input", "json inputs and one without", "no json input"],
)
def test_a_missing_form_passes_only_for_a_json_input(
    new_db: NewDb, monkeypatch: pytest.MonkeyPatch, case: KitCase, missing: str | None
) -> None:
    monkeypatch.setattr(kit_ui, "create_rows", lambda register: ())
    # ``CreateItem`` and ``ApplyRegisterImport`` have json inputs, ``CreateTravelers`` has none
    if missing is None:
        check(case, "screens", new_db())
        return
    with pytest.raises(AssertionError, match=f"{missing} has no form"):
        check(case, "screens", new_db())
