"""The package file publishes and is adopted (ADR-0090 d5; publish lint, R008 included)."""

from __future__ import annotations

from completions_world import CompletionsWorld
from tl_mod_completions.testing import PACKAGE_FILE
from tl_mod_schemareg.analysis import lint_errors, parse_content


def test_the_package_lints_clean_publishes_and_is_adopted(bare: CompletionsWorld) -> None:
    doc = parse_content(PACKAGE_FILE.read_text(encoding="utf-8"))
    assert lint_errors(doc) == []
    [route] = [r for r in doc.routes if r.id == "subsystem-turnover"]
    assert [(s.key, s.sign, s.evidence.form if s.evidence else None) for s in route.steps] == [
        ("mc", "completions.cert.sign", "mc-walkdown")
    ]
    package_id = bare.publish()
    state = bare.scalar("SELECT status FROM cur_core_record WHERE id = :i", i=package_id)
    assert state == "Published"
    found = bare.rows("SELECT form_code FROM cur_forms_template")
    assert "mc-walkdown" in {r["form_code"] for r in found}
