"""``tl_core.shown_state``: which hooks run, in what chunks, and how a broken one fails."""

from __future__ import annotations

import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from types import ModuleType
from typing import Any

import pytest
from sqlalchemy.exc import OperationalError
from tl_core import shown_state
from tl_core.modules import ModuleHookError, ModuleSpec, use_modules

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
TYPE = "fake.Thing"


class NoConn:
    """A connection that fails on any use."""

    def __getattr__(self, name: str) -> Any:
        raise AssertionError(f"the connection was used ({name})")


def _spec(ref: str, record_type: str = TYPE) -> ModuleSpec:
    return ModuleSpec(
        name="fake",
        record_types=frozenset({TYPE}),
        projectors=tuple,
        shown_states={record_type: ref},
    )


def _install(monkeypatch: pytest.MonkeyPatch, **attrs: Any) -> None:
    module = ModuleType("tl_mod_fake")
    for name, value in attrs.items():
        setattr(module, name, value)
    monkeypatch.setitem(sys.modules, "tl_mod_fake", module)


def test_no_hooked_type_imports_nothing_and_runs_no_statement() -> None:
    conn: Any = NoConn()
    with use_modules((_spec("tl_mod_absent_everywhere:hook"),)):
        assert shown_state.shown_states(conn, [("a", "core.Record")], NOW) == {}
        assert shown_state.shown_states(conn, [], NOW) == {}


def test_ids_are_asked_in_chunks_of_500(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[str]] = []

    def hook(conn: Any, record_ids: Sequence[str], now: datetime) -> dict[str, str]:
        assert now == NOW
        calls.append(list(record_ids))
        return {record_ids[0]: "Late"}

    _install(monkeypatch, hook=hook)
    ids = [f"r{i:04d}" for i in range(1001)]
    records = [(i, TYPE) for i in ids] + [("x", "core.Record"), (ids[0], TYPE)]
    with use_modules((_spec("tl_mod_fake:hook"),)):
        found = shown_state.shown_states(NoConn(), records, NOW)  # type: ignore[arg-type]
    assert [len(c) for c in calls] == [500, 500, 1]
    assert [i for c in calls for i in c] == ids
    assert found == {"r0000": "Late", "r0500": "Late", "r1000": "Late"}


@pytest.mark.parametrize(
    "ref",
    [
        "tl_mod_fake:missing",
        "tl_mod_fake:not_callable",
        "tl_mod_fake.absent:hook",
        "tl_mod_other:hook",
        "tl_core.util:utcnow",
        "tl_mod_fake",
    ],
)
def test_a_bad_ref_is_an_error(monkeypatch: pytest.MonkeyPatch, ref: str) -> None:
    _install(monkeypatch, hook=lambda conn, ids, now: {}, not_callable=1)
    with use_modules((_spec(ref),)), pytest.raises(ModuleHookError) as caught:
        shown_state.shown_states(NoConn(), [("a", TYPE)], NOW)  # type: ignore[arg-type]
    assert str(caught.value) == "module 'fake': hook 'shown_states' cannot be resolved"


def test_a_type_the_module_does_not_own_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    _install(monkeypatch, hook=lambda conn, ids, now: {})
    with use_modules((_spec("tl_mod_fake:hook", "core.Record"),)):
        with pytest.raises(ModuleHookError):
            shown_state.shown_states(NoConn(), [("a", "core.Record")], NOW)  # type: ignore[arg-type]


@pytest.mark.parametrize("fault", [LookupError("row a"), ValueError("row a")])
def test_a_hook_error_is_an_error_with_a_fixed_text(
    monkeypatch: pytest.MonkeyPatch, fault: Exception
) -> None:
    def hook(conn: Any, record_ids: Sequence[str], now: datetime) -> dict[str, str]:
        raise fault

    _install(monkeypatch, hook=hook)
    with use_modules((_spec("tl_mod_fake:hook"),)), pytest.raises(ModuleHookError) as caught:
        shown_state.shown_states(NoConn(), [("a", TYPE)], NOW)  # type: ignore[arg-type]
    assert str(caught.value) == "module 'fake': hook 'shown_states' failed"
    assert caught.value.__cause__ is fault


def test_a_database_error_of_the_hook_stays_one(monkeypatch: pytest.MonkeyPatch) -> None:
    def hook(conn: Any, record_ids: Sequence[str], now: datetime) -> dict[str, str]:
        raise OperationalError("SELECT 1", {}, Exception("gone"))

    _install(monkeypatch, hook=hook)
    with use_modules((_spec("tl_mod_fake:hook"),)), pytest.raises(OperationalError):
        shown_state.shown_states(NoConn(), [("a", TYPE)], NOW)  # type: ignore[arg-type]


def test_apply_puts_the_state_on_the_rows_that_have_one(monkeypatch: pytest.MonkeyPatch) -> None:
    _install(monkeypatch, hook=lambda conn, ids, now: {"a": "Late"})
    rows = [
        {"id": "a", "type": TYPE, "status": "Active"},
        {"id": "b", "type": TYPE, "status": "Active"},
    ]
    with use_modules((_spec("tl_mod_fake:hook"),)):
        shown_state.apply_to_envelopes(NoConn(), rows, NOW)  # type: ignore[arg-type]
    assert [r["status"] for r in rows] == ["Late", "Active"]
