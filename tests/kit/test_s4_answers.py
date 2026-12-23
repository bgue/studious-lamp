"""S4: typed text to command inputs, for every ``InputKind``."""

from __future__ import annotations

from typing import Any

import pytest
from tl_core.kit.answers import AnswerError, parse_answers
from tl_mod_scaffold import _kit
from tl_schema.kit.ir import CommandIR, InputIR, InputKind

KIT = _kit.KIT


def _command(*inputs: InputIR) -> CommandIR:
    return CommandIR(
        name="Do", kind="custom", record="Thing", word="x.y", label="Do", doc="", inputs=inputs
    )


def _one(kind: InputKind, required: bool = False) -> CommandIR:
    return _command(
        InputIR(
            name="f",
            label="The field",
            kind=kind,
            required=required,
            choices=("a", "b") if kind == "choice" else (),
            max_length=3,
        )
    )


GOOD: list[tuple[InputKind, str, Any]] = [
    ("line", " as typed ", " as typed "),
    ("text", "two\nlines", "two\nlines"),
    ("int", " -12 ", -12),
    ("decimal", " 2.50 ", "2.50"),
    ("decimal", "-3", "-3"),
    ("bool", "yes", True),
    ("bool", " No ", False),
    ("date", "2026-02-28", "2026-02-28"),
    ("datetime", "2026-02-28T10:30:00+02:00", "2026-02-28T10:30:00+02:00"),
    ("datetime", "2026-02-28 10:30Z", "2026-02-28T10:30:00+00:00"),
    ("choice", "b", "b"),
    ("record", " P1-SCF-0001 ", "P1-SCF-0001"),
    ("json", '{"a": [1]}', {"a": [1]}),
]

BAD: list[tuple[InputKind, str]] = [
    ("int", "1.5zz"),
    ("int", "1_000"),
    ("int", "9" * 5000),
    ("decimal", "zz"),
    ("decimal", "NaN"),
    ("decimal", "Infinity"),
    ("decimal", "1_0"),
    ("bool", "true"),
    ("bool", "zz"),
    ("date", "2026-02-30"),
    ("date", "20260228"),
    ("date", "28.02.2026"),
    ("datetime", "2026-02-28T10:30:00"),
    ("datetime", "2026-02-28"),
    ("datetime", "zz"),
    ("choice", "zz"),
    ("json", "{zz"),
    ("json", "NaN"),
    ("json", "[" * 100_000),
]


@pytest.mark.parametrize(("kind", "typed", "value"), GOOD)
def test_a_good_answer(kind: InputKind, typed: str, value: Any) -> None:
    got = parse_answers(_one(kind), {"f": typed})
    assert got == {"f": value}
    assert type(got["f"]) is type(value)


@pytest.mark.parametrize(("kind", "typed"), BAD)
def test_a_bad_answer_names_the_label_and_never_the_value(kind: InputKind, typed: str) -> None:
    with pytest.raises(AnswerError) as refused:
        parse_answers(_one(kind), {"f": typed})
    message = str(refused.value)
    assert message.startswith("The field")
    assert typed not in message
    assert refused.value.__context__ is None or refused.value.__suppress_context__


def test_blank_missing_and_unknown() -> None:
    assert parse_answers(_one("int"), {"f": "  "}) == {}
    assert parse_answers(_one("line"), {}) == {}
    for answers in ({}, {"f": ""}, {"f": " \n"}):
        with pytest.raises(AnswerError, match="The field is required"):
            parse_answers(_one("line", required=True), answers)
    with pytest.raises(AnswerError) as refused:
        parse_answers(_one("line"), {"secret-name": "x"})
    assert "secret-name" not in str(refused.value)
    # the target and the expected version are not inputs
    with pytest.raises(AnswerError):
        parse_answers(KIT.command("DesignScaffold"), {"scaffold": "x"})


def test_length_is_left_to_the_model_and_the_result_builds_one() -> None:
    assert parse_answers(_one("line"), {"f": "x" * 50}) == {"f": "x" * 50}
    got = parse_answers(
        KIT.command("InspectScaffold"),
        {"result": "fail", "at": "2026-02-28T10:30Z", "note": ""},
    )
    model = _kit.InspectScaffold(
        actor="user:u", source="test", scope="project:P1", scaffold="s", **got
    )
    assert model.result == "fail" and model.at is not None
