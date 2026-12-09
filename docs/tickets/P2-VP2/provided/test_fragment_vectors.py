"""Provided test, P2-VP2 S1 (FRAG-0): the fragment parser reads the kit vector file."""

from __future__ import annotations

import json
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
