"""The readiness check materials_reserved (T03), with the Q7 pins."""

from __future__ import annotations

import inspect
from collections.abc import Callable
from pathlib import Path

import pytest
from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_testkit.materials import acc_t03

CHECKS: list[Callable[[], None]] = [
    f
    for n, f in inspect.getmembers(acc_t03, inspect.isfunction)
    if n.startswith("check_") and n not in {"check_object"} and not inspect.signature(f).parameters
]


def test_every_readiness_check_is_collected() -> None:
    assert len(CHECKS) == 9


@pytest.mark.parametrize("check", CHECKS, ids=lambda f: f.__name__)
def test_materials_reserved(
    check: Callable[[], None], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(acc_t03, "ROOT", tmp_path)
    check()


def test_a_quantity_that_grows_changes_the_blocked_answer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """P2-REQ1-R2: a waiver is of the answer, so a larger shortage must change it."""
    monkeypatch.setattr(acc_t03, "ROOT", tmp_path)
    w = acc_t03.fresh()
    _, iwp_id, line = acc_t03.flange_wp(w, qty="4.000")
    iwp = acc_t03.facts(w, iwp_id, "P1-IWP-0003")
    before = acc_t03.evaluate(w, iwp)
    with open_uow(w.target) as uow:
        uow.conn().execute(
            text("UPDATE cur_materials_mto_line SET qty = '400.000' WHERE id = :i"), {"i": line}
        )
    after = acc_t03.evaluate(w, iwp)
    assert before.state == after.state == "blocked"
    assert [r.record_id for r in before.resolve_via] == [r.record_id for r in after.resolve_via]
    assert before.detail.endswith("; quantity short 4")
    assert after.detail.endswith("; quantity short 400")
