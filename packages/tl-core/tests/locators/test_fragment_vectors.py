"""Provided test, P2-VP2 S1 (FRAG-0): the fragment parser reads the kit vector file."""

from __future__ import annotations

import json
import re
from decimal import Decimal
from pathlib import Path

import pytest
from tl_core.locators import fragment as fr

ROOT = next(
    p
    for p in Path(__file__).resolve().parents
    if (p / "docs").is_dir() and (p / "pyproject.toml").is_file()
)
VECTORS = ROOT / "docs/reference/viewer-contract/fragment-vectors.json"
DATA = json.loads(VECTORS.read_text(encoding="utf-8"))
TEXT = "That location is not available."


def test_header_and_the_eight_worked_examples() -> None:
    assert DATA["version"] == "tlf:1"
    assert {f"ex{i}" for i in range(1, 9)} <= {v["id"] for v in DATA["accept"]}


@pytest.mark.parametrize("v", DATA["accept"], ids=lambda v: v["id"])
def test_accepted_prints_canonical_and_is_idempotent(v: dict[str, str]) -> None:
    out = fr.print_fragment(fr.parse_fragment(v["input"]))
    assert out == v["canonical"]
    assert fr.print_fragment(fr.parse_fragment(out)) == out


@pytest.mark.parametrize("v", DATA["refuse"], ids=lambda v: v["id"])
def test_refused_with_one_text_and_the_reason_class(v: dict[str, str]) -> None:
    with pytest.raises(fr.FragmentError) as err:
        fr.parse_fragment(v["input"])
    assert err.value.reason == v["reason"]
    assert str(err.value) == TEXT


def test_every_reason_class_has_a_refused_vector() -> None:
    assert {v["reason"] for v in DATA["refuse"]} == set(fr.REASONS)


# r2 (plan check F14): numbers are strict. The one spelling is the only spelling; a second form is refused.  # noqa: E501
DOC = "01ARZ3NDEKTSV4RRFFQ69G5FAV"
BOX = "tlf:1/m/" + DOC + "@~?b={x},0,0,10,10,10"
REGION = "tlf:1/d/" + DOC + "@~?p=1&r={x},0,0.5,0.5"
CAMERA = "tlf:1/m/" + DOC + "@~?c=o,{x},0,150,0,0,100,0,1,0,45"
NOT_CANONICAL = [
    "1.50",
    "2.0",
    "0.0",
    "-0",
    "-0.0",
    "-0.00",
    "01",
    "00.5",
    "+1",
    "1e3",
    ".5",
    "1.",
    "1.12340",
    "12345678",
]
CANONICAL = ["0", "0.5", "-0.5", "1.25", "9", "-1", "1234567", "0.1234"]


@pytest.mark.parametrize("x", NOT_CANONICAL)
@pytest.mark.parametrize("shape", [BOX, REGION, CAMERA], ids=["box", "region", "camera"])
def test_a_second_spelling_of_a_number_is_refused(shape: str, x: str) -> None:
    if shape is REGION and x.startswith(("-", "+")):
        pytest.skip(
            "a region fraction is 0..1; its sign is refused by the range rule, not the spelling rule"  # noqa: E501
        )
    with pytest.raises(fr.FragmentError) as err:
        fr.parse_fragment(shape.format(x=x))
    assert err.value.reason == "bad_number" and str(err.value) == TEXT


@pytest.mark.parametrize("x", CANONICAL)
def test_the_one_spelling_prints_unchanged(x: str) -> None:
    text = BOX.format(x=x)
    if Decimal(x) >= 10:
        text = f"tlf:1/m/{DOC}@~?b={x},0,0,{Decimal(x) + 1},10,10"
    assert fr.print_fragment(fr.parse_fragment(text)) == text


def test_every_accepted_vector_is_already_canonical() -> None:
    assert all(v["input"] == v["canonical"] for v in DATA["accept"])


def test_the_vector_file_refuses_each_second_spelling_at_least_once() -> None:
    tokens = {
        t
        for v in DATA["refuse"]
        if v["reason"] == "bad_number"
        for t in re.split(r"[,=&?]", v["input"])
    }
    assert {"1.50", "2.0", "-0", "-0.0", "01", "1e3", "+1"} <= tokens
