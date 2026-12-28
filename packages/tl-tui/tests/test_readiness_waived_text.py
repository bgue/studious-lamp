"""P2-REQ1-R2: the readiness words of the TUI and web say which blocked check is waived."""

from __future__ import annotations

from tl_api.routes.awp import CheckBody, ReadinessBody
from tl_tui.readiness_text import readiness_rows, readiness_summary

LONG = "0/1 material take-off lines covered; " + "word " * 20


def body(*details: str) -> ReadinessBody:
    checks = [
        CheckBody(
            name=f"check_{n}",
            version="1",
            state="blocked",
            detail=detail,
            resolve_via=[],
            count_ok=0,
            count_total=1,
        )
        for n, detail in enumerate(details)
    ]
    return ReadinessBody(
        iwp_id="i",
        evaluated_at="2026-11-07T00:00:00Z",
        today="2026-11-07",
        ready=all(d.endswith("waived") for d in details),
        checks=checks,
    )


def test_the_summary_says_how_many_blocked_are_waived() -> None:
    assert "1 blocked (1 waived)) · Ready: yes" in readiness_summary(body("short; waived"))
    assert "2 blocked (1 waived)" in readiness_summary(body("short; waived", "short"))
    assert "waived" not in readiness_summary(body("short"))


def test_the_cut_keeps_the_mark() -> None:
    ((cells, _),) = readiness_rows(body(f"{LONG}; waived"))
    assert cells[-1].endswith("; waived") and "Enter for all" in cells[-1]
    ((cells, _),) = readiness_rows(body("waived"))
    assert cells[-1] == "waived"
