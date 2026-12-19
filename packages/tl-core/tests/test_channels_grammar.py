"""The grammar parse (P2-FIELD-T09; ADR-0037 d2, README D8, Sec-13)."""

from __future__ import annotations

import dataclasses

import pytest
from tl_core.channels import ReservedWordError, check_grammar_verbs, is_opt_out
from tl_core.channels.grammar import GRAMMAR_VERBS, Parsed, parse_line

CASES = [
    ("STOP", "opt_out", None),
    ("stop crane zone B", "opt_out", None),
    ("Stop.", "opt_out", None),
    ("\uff33\uff34\uff2f\uff30", "opt_out", None),
    ("ARRET", "opt_out", None),
    ("STOP-work now", "opt_out", None),
    ("HELP", "help", None),
    ("help me", "help", None),
    ("info", "help", None),
    ("START", "start", None),
    ("unstop", "start", None),
    ("HALT", "halt", None),
    ("halt B2", "halt", "B2"),
    ("Halt,  level 2   east.", "halt", "LEVEL 2 EAST"),
    ("HALT PI-311", "halt", "PI-311"),
    ("HALTER", "free", None),
    ("Y", "confirm", None),
    ("y.", "confirm", None),
    ("NO", "decline", None),
    ("no!", "decline", None),
    ("YES", "free", None),
    ("Y please", "free", None),
    ("NOPE", "free", None),
    ("no way", "free", None),
    ("PI-311", "key", "PI-311"),
    ("pi-311 fixed", "key", "PI-311"),
    ("Is PI-311 done?", "key", "PI-311"),
    ("hello there", "free", None),
    ("", "free", None),
    ("   ", "free", None),
    ("A-1B-2C-3D-4", "free", None),
]


@pytest.mark.parametrize(("text", "kind", "target"), CASES)
def test_parse(text: str, kind: str, target: str | None) -> None:
    assert parse_line(text) == Parsed(kind, target)  # pyright: ignore[reportArgumentType]


def test_an_adapter_word_is_an_opt_out_and_a_confirm_word_is_refused() -> None:
    assert parse_line("LEAVE") == Parsed("free")
    assert parse_line("leave", ("LEAVE",)) == Parsed("opt_out")
    for word in ("Y", "YES", "NO", "HALT"):
        with pytest.raises(ReservedWordError):
            parse_line("x", (word,))


def test_no_grammar_verb_collides_with_a_reserved_word() -> None:
    assert GRAMMAR_VERBS == ("HALT", "Y", "NO", "HELP", "START")
    check_grammar_verbs(GRAMMAR_VERBS, ("LEAVE",))
    with pytest.raises(ReservedWordError):
        check_grammar_verbs((*GRAMMAR_VERBS, "STOPWORK"))
    assert not any(is_opt_out(v, ("LEAVE",)) for v in GRAMMAR_VERBS)


def test_bounds_and_a_frozen_result() -> None:
    assert len(parse_line("HALT " + "X" * 500).target or "") == 120
    assert parse_line("A " * 5000) == Parsed("free")
    with pytest.raises(dataclasses.FrozenInstanceError):
        parse_line("Y").kind = "free"  # type: ignore[misc]
