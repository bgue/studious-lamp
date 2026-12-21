"""P2-REGISTER T01 (provided): the piping pack's form templates and the weld visual checklist.

No network, no database: the fixtures are read from the repository (like ``test_forms_surveyjs``).
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from tl_core.forms.rules import validate_questions
from tl_core.forms.types import FORMAT_2, KEYS_2

FIXTURES = Path(__file__).resolve().parents[3] / "schema" / "fixtures"
FORMS = {
    "weld-fitup-record": {"joint_fit", "gap_mm", "fitup_photo"},
    "weld-record": {"welder_stamp", "wps", "filler_batch"},
    "nde-report-record": {"method", "result", "report_ref"},
}
HEADER = ("title", "format_version", "form_code", "bound_record_type", "answer_class")


@pytest.mark.parametrize("code", sorted(FORMS))
def test_a_form_template_is_publishable_and_has_its_answers(code: str) -> None:
    data = yaml.safe_load((FIXTURES / "forms" / "templates" / f"{code}.yaml").read_text("utf-8"))
    assert all(k in data for k in HEADER)
    assert data["form_code"] == code and data["format_version"] == FORMAT_2
    assert data["bound_record_type"] is None and data["answer_class"] is None
    assert validate_questions(data["fields"], fmt=FORMAT_2) == []
    assert all(set(q) == set(KEYS_2) for q in data["fields"])
    assert FORMS[code] <= {q["id"] for q in data["fields"]}
    assert 3 <= len(data["fields"]) <= 8


def test_the_weld_visual_checklist_has_the_checklist_shape() -> None:
    data = yaml.safe_load(
        (FIXTURES / "quality" / "checklists" / "weld-visual.yaml").read_text("utf-8")
    )
    assert data["discipline"] == "piping" and 6 <= len(data["questions"]) <= 10
    ids = [q["id"] for q in data["questions"]]
    assert len(ids) == len(set(ids))
    for q in data["questions"]:
        assert set(q) == {
            "id",
            "text",
            "kind",
            "required",
            "unit",
            "min",
            "max",
            "choices",
            "fails_when",
        }
        assert q["kind"] in {"yes_no_na", "number", "text", "choice"}
        assert q["fails_when"] in {None, "no", "out_of_range"}
