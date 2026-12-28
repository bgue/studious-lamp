"""P2-REQ1-R2: `tl awp readiness` says which blocked check is waived, also past the cut."""

from __future__ import annotations

from tl_cli import awp_readiness_read as cli
from tl_core.readiness.types import CheckResult
from tl_mod_awp.readiness.views import ReadinessView

LONG = "0/1 material take-off lines covered; " + "x" * 80


def view(detail: str) -> ReadinessView:
    check = CheckResult(name="materials_reserved", version="2", state="blocked", detail=detail)
    return ReadinessView(
        iwp_id="i",
        evaluated_at="2026-11-07T00:00:00Z",
        today="2026-11-07",
        ready=True,
        facts_hash="0" * 64,
        checks=[check],
    )


def test_the_list_marks_a_waived_check() -> None:
    assert cli._ls_line("IWP-1", view("short; waived")).endswith("materials_reserved (waived)")
    assert cli._ls_line("IWP-1", view("short")).endswith("materials_reserved")


def test_the_cut_keeps_the_mark() -> None:
    shown = cli._detail("blocked", f"{LONG}; waived")
    assert shown.endswith("…; waived") and len(shown) == 80
    assert cli._detail("blocked", "waived") == "waived"
    assert cli._detail("blocked", LONG) == LONG[:79] + "…"
