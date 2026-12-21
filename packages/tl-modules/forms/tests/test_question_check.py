"""``question_problems``: the definition page's check (P2-SITEFORMS T1), pure, no I/O."""

from __future__ import annotations

from typing import Any

from tl_mod_forms.question_check import question_problems


def question(fid: str, label: str, kind: str, **more: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": fid, "text": label, "kind": kind, "required": True, "unit": None, "min": None,
        "max": None, "choices": None, "fails_when": None, "section": None, "help": None,
        "visible_when": None,
    }  # fmt: skip
    base.update(more)
    return base


def test_a_clean_question_list_has_no_problems() -> None:
    fields = [question("topic", "What is the topic?", "text")]
    assert question_problems(fields, fmt=3, answer_class=None, message=False) == []


def test_a_record_question_without_a_lookup_names_its_question() -> None:
    fields = [question("scaffold", "Which scaffold?", "record")]
    found = question_problems(fields, fmt=3, answer_class=None, message=False)
    assert found and any("scaffold" in text for text in found)


def test_message_problems_are_added_only_when_message_is_on() -> None:
    fields = [question("action", "What will you do?", "choice", choices=["Stop work", "Carry on"])]
    assert question_problems(fields, fmt=3, answer_class=None, message=False) == []
    found = question_problems(fields, fmt=3, answer_class=None, message=True)
    assert any("action" in text for text in found)
