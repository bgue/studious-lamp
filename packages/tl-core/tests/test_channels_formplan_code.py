"""The keyed code of a form's review (P2-SITEFORMS-S5; ADR-0037 d5, d14; plan row Sec-2)."""

from __future__ import annotations

import re
from collections import Counter

import pytest
from tl_core.channels.formplan import FormOutcome, code
from tl_core.channels.formplan.store import FormPlan

KEY = bytes(range(32))
ARGS = ("B1", "fill-1", "ab" * 32, "nonce-1")


def test_a_code_is_four_digits_and_the_same_input_gives_the_same_code() -> None:
    first = code.typed_code(KEY, *ARGS)
    assert re.fullmatch(r"[0-9]{4}", first)
    assert code.typed_code(KEY, *ARGS) == first
    assert code.press_id(KEY, *ARGS) == code.press_id(KEY, *ARGS)


@pytest.mark.parametrize("position", range(4))
def test_each_input_field_changes_the_code(position: int) -> None:
    base = code.typed_code(KEY, *ARGS)
    changed = {
        code.typed_code(KEY, *[*ARGS[:position], f"x{n}", *ARGS[position + 1 :]]) for n in range(20)
    }
    assert len(changed | {base}) > 10  # a 4-digit code: a few collisions, but the input is read
    assert code.press_id(KEY, *ARGS) != code.press_id(
        KEY, *[*ARGS[:position], "x", *ARGS[position + 1 :]]
    )


def test_the_server_key_is_part_of_the_code() -> None:
    other = bytes(reversed(KEY))
    assert code.press_id(KEY, *ARGS) != code.press_id(other, *ARGS)
    assert len({code.typed_code(bytes([n]) * 32, *ARGS) for n in range(40)}) > 20


def test_fields_do_not_run_together() -> None:
    """Length-prefixed input: moving a character between two fields is a different input."""
    assert code.press_id(KEY, "ab", "c", "d" * 64, "n") != code.press_id(
        KEY, "a", "bc", "d" * 64, "n"
    )


def test_leading_zeros_are_kept() -> None:
    codes = [code.typed_code(KEY, "B1", "f", "ab" * 32, str(n)) for n in range(2000)]
    zeros = [c for c in codes if c.startswith("0")]
    assert zeros and all(len(c) == 4 for c in codes)


def test_the_digits_are_uniform_at_each_position() -> None:
    total = 20_000
    seen = [Counter[str]() for _ in range(4)]
    for n in range(total):
        text = code.typed_code(KEY, "B1", "fill-1", "ab" * 32, f"nonce-{n}")
        for i, digit in enumerate(text):
            seen[i][digit] += 1
    expected = total / 10
    for position, counts in enumerate(seen):
        for digit in "0123456789":
            assert abs(counts[digit] - expected) <= expected * 0.05, (position, digit)


def test_the_press_id_is_sixteen_hex_and_never_the_typed_code_input() -> None:
    press = code.press_id(KEY, *ARGS)
    assert re.fullmatch(r"[0-9a-f]{16}", press)
    assert code.press_id(KEY, *ARGS) != code.typed_code(KEY, *ARGS)
    # a second label: the same bytes under the two labels differ
    assert code.LABEL_CODE != code.LABEL_PRESS
    ids = {code.press_id(KEY, "B1", "f", "ab" * 32, str(n)) for n in range(500)}
    assert len(ids) == 500  # no collision across 500 nonces


def test_the_compare_is_exact_and_never_raises() -> None:
    right = code.typed_code(KEY, *ARGS)
    assert code.check(right, right)
    wrong = f"{(int(right) + 1) % 10000:04d}"
    for supplied in (
        wrong,
        "",
        "abcd",
        "12",
        "1" * 1000,
        right + "0",
        " " + right,
        right[:3],
        "\u0663" * 4,
        "\ud800",
        "x\x00y",
        right + "\x00",
    ):
        assert code.check(supplied, right) is False, supplied
    assert code.check("\x00" * 4, "\x00" * 4) is True  # equal strings are equal


def test_no_secret_is_in_the_repr_of_a_plan_an_outcome_or_a_binding() -> None:
    plan = FormPlan("B1", "fill-1", "ref-1", "cd" * 32, "NONCE-SECRET-VALUE")
    text = repr(plan) + repr(FormOutcome("sent", key="F-1"))
    assert "NONCE-SECRET-VALUE" not in text and "cd" * 32 not in text
    assert code.typed_code(KEY, *ARGS) not in text
