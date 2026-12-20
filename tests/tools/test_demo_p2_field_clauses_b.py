"""The P2-FIELD driver clauses 4 to 6 (P2-FIELD-T13): names, and no door to the inbound path.

The module loads with TL_DB unset. It texts through ``p2_field_world`` and ``tl_testkit`` only
(the Sec-1 fence): its source must not name the inbound module.
"""

from __future__ import annotations

import importlib
from pathlib import Path

import pytest

DEMOS = Path(__file__).resolve().parents[2] / "dev" / "demos"
CLAUSE_B = DEMOS / "p2_field_demo_b.py"


@pytest.fixture
def demos(monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.delenv("TL_DB", raising=False)
    monkeypatch.syspath_prepend(str(DEMOS))
    return DEMOS


def test_clause_module_b_exposes_halt_thread_and_relay(demos: Path) -> None:
    module = importlib.import_module("p2_field_demo_b")
    assert set(module.CLAUSES) == {"halt", "thread", "relay"}
    assert all(callable(fn) for fn in module.CLAUSES.values())


def test_the_clause_file_does_not_reach_the_inbound_door() -> None:
    source = CLAUSE_B.read_text(encoding="utf-8")
    assert "tl_core.channels.inbound" not in source
    assert "parse_inbound" not in source
