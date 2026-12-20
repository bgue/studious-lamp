"""The P2-FIELD driver clauses 7 to 10 (P2-FIELD-T14): the module's shape, no ledger, no demo.

The module is loaded with TL_DB unset (it opens the ledger only when a clause runs). It must not
open the receive path: it texts through the world, which texts through ``tl_testkit`` (Sec-1).
"""

from __future__ import annotations

import importlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DEMOS = ROOT / "dev" / "demos"
CLAUSE_C = DEMOS / "p2_field_demo_c.py"


@pytest.fixture
def demos(monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.delenv("TL_DB", raising=False)
    monkeypatch.syspath_prepend(str(DEMOS))
    return DEMOS


def test_clause_module_c_exposes_hidden_quiet_caps_and_feed(demos: Path) -> None:
    module = importlib.import_module("p2_field_demo_c")
    assert set(module.CLAUSES) == {"hidden", "quiet", "caps", "feed"}
    assert all(callable(fn) for fn in module.CLAUSES.values())


def test_clause_module_c_has_the_toronto_instants_of_the_brief(demos: Path) -> None:
    module = importlib.import_module("p2_field_demo_c")
    spring = module.toronto(2027, 3, 13, 22)
    assert spring.utcoffset() is not None and spring.utcoffset().total_seconds() == -5 * 3600
    assert module.toronto(2026, 12, 22, 6).utcoffset().total_seconds() == -5 * 3600


def test_clause_module_c_does_not_open_the_receive_path() -> None:
    source = CLAUSE_C.read_text(encoding="utf-8")
    assert "channels.inbound" not in source
    assert "parse_inbound" not in source
    assert "from tl_core.channels import inbound" not in source
