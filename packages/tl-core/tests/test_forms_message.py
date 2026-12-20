"""``message_problems`` and ``numbering_code_problem`` (P2-SITEFORMS S1; ADR-0080 decisions 6, 7)."""

from __future__ import annotations

import inspect
from pathlib import Path
from typing import Any

import pytest
import yaml
from tl_core.forms import message
from tl_core.forms.message import FORM_GRAMMAR_VERBS, message_problems, numbering_code_problem

REPO = Path(__file__).resolve().parents[3]
TEMPLATES = REPO / "schema" / "fixtures" / "forms" / "templates"
PATTERNS = REPO / "schema" / "fixtures" / "numbering" / "patterns.yaml"


def taken() -> set[str]:
    data = yaml.safe_load(PATTERNS.read_text(encoding="utf-8"))
    return {str(p["type_code"]) for p in data["patterns"]}


def f(fid: str, kind: str = "yes_no_na", *, required: bool = True, **kw: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": fid,
        "text": f"Is {fid} fine?",
        "kind": kind,
        "required": required,
        "unit": None,
        "min": None,
        "max": None,
        "choices": None,
        "fails_when": None,
        "section": None,
        "help": None,
        "visible_when": None,
    }
    base.update(kw)
    return base


def opts(n: int) -> list[str]:
    return [f"Option {i}" for i in range(n)]


def _fixture(name: str) -> list[dict[str, Any]]:
    return yaml.safe_load((TEMPLATES / f"{name}.yaml").read_text(encoding="utf-8"))["fields"]


def test_the_toolbox_talk_fixture_passes() -> None:
    assert message_problems(_fixture("toolbox-talk"), answer_class=None) == []


def test_the_pre_use_check_fixture_is_stopped_by_its_yes_no_labels() -> None:
    """The choice labels Yes, Yes with limits, No are grammar verbs: the form stays web only."""
    assert message_problems(_fixture("pre-use-check"), answer_class=None) == [
        "fit_for_use: a choice begins with a word the message line reads as a command"
    ]


def test_a_plain_form_passes() -> None:
    assert message_problems([f("a"), f("b", "number")], answer_class=None) == []


def test_sixteenth_field() -> None:
    fields = [f(f"q{i}") for i in range(1, 16)]
    assert message_problems(fields, answer_class=None) == []
    fields.append(f("q16"))
    assert message_problems(fields, answer_class=None) == [
        "q16: a message form has at most 15 fields"
    ]
    assert message_problems(fields, answer_class=None, max_fields=16) == []


def test_question_text_length() -> None:
    assert message_problems([f("a", text="x" * 160)], answer_class=None) == []
    assert message_problems([f("a", text="x" * 161)], answer_class=None) == [
        "a: question text is over 160 characters"
    ]


def test_answer_class_is_refused_when_set() -> None:
    assert message_problems([f("a")], answer_class="restricted") == [
        "form: a message form has no answer class, not restricted"
    ]
    assert message_problems([f("a")], answer_class=None) == []


def test_required_photo_and_signature() -> None:
    assert message_problems([f("a", "photo", required=False)], answer_class=None) == []
    assert message_problems([f("a", "photo")], answer_class=None) == [
        "a: a required photo cannot be answered by message"
    ]
    assert message_problems([f("a", "signature")], answer_class=None) == [
        "a: a required signature cannot be answered by message"
    ]
    assert message_problems([f("a", "signature", required=False)], answer_class=None) == []


def test_option_counts() -> None:
    assert message_problems([f("a", "choice", choices=opts(8))], answer_class=None) == []
    assert message_problems([f("a", "choice", choices=opts(9))], answer_class=None) == [
        "a: more than 8 options for a choice question"
    ]
    assert message_problems([f("a", "multi", choices=opts(9))], answer_class=None) == [
        "a: more than 8 options for a multi question"
    ]


def test_text_question_count() -> None:
    five = [f(f"t{i}", "text") for i in range(5)]
    assert message_problems(five, answer_class=None) == []
    six = [*five, f("t5", "text")]
    assert message_problems(six, answer_class=None) == [
        "t5: a message form has at most 5 text questions"
    ]
    assert message_problems(six, answer_class=None, max_text_fields=6) == []


@pytest.mark.parametrize(
    ("field", "where"),
    [
        (f("a", "choice", choices=["Stop work", "Carry on"]), "a: a choice"),
        (f("a", "choice", choices=["Carry on", "halt now"]), "a: a choice"),
        (f("a", "choice", choices=["Forms", "Other"]), "a: a choice"),
        (f("a", help="cancel this"), "a: help text"),
        (f("a", text="yes it is fine?"), "a: question text"),
        (f("a", text="  STOP-work now?"), "a: question text"),
        (f("a", text="Skip it?"), "a: question text"),
    ],
)
def test_first_word_rule_names_the_field(field: dict[str, Any], where: str) -> None:
    problems = message_problems([field], answer_class=None)
    assert len(problems) == 1
    assert problems[0].startswith(where)
    assert "reads as a command" in problems[0]


def test_a_word_that_merely_contains_a_reserved_word_passes() -> None:
    fields = [f("a", "choice", choices=["Stopper", "Endless", "Informal"], text="Backhoe parked?")]
    assert message_problems(fields, answer_class=None) == []


def test_first_word_is_not_the_whole_text() -> None:
    # a reserved word that is not first is fine, and one that is first needs no more text
    assert message_problems([f("a", text="Do not stop work?")], answer_class=None) == []
    assert message_problems([f("a", text="Stop")], answer_class=None) != []


def test_grammar_verbs_are_listed() -> None:
    assert set(FORM_GRAMMAR_VERBS) == {"FORMS", "FILL", "BACK", "SKIP", "SAVE", "NO", "YES", "HALT"}


def test_problems_name_the_field_not_the_answer_text() -> None:
    out = message_problems([f("a", "choice", choices=["Stop work secret", "x"])], answer_class=None)
    assert all("secret" not in p for p in out)


def test_numbering_code_clash_with_every_pattern_code() -> None:
    codes = taken()
    for code in ("PTW", "ISL", "GAS", "FRM", "TPL", "WO"):
        assert code in codes, code
        problem = numbering_code_problem(code, codes)
        assert problem == f"numbering code {code}: is the key code of another record type"


def test_numbering_code_shape() -> None:
    codes = taken()
    assert numbering_code_problem("PSC", codes) is None
    assert numbering_code_problem(None, codes) is None
    for bad in ("P", "ABCDE", "ab", "A1", "AB\n", "", "P-C"):
        assert numbering_code_problem(bad, codes) == "numbering code: two to four capital letters"


def test_numbering_code_problem_is_pure() -> None:
    source = inspect.getsource(message)
    for word in ("open(", "read_text", "load_numbering", "get_numbering", "import yaml", "pathlib"):
        assert word not in source
    assert numbering_code_problem("PTW", ["PTW"]) is not None
    assert numbering_code_problem("PTW", []) is None
