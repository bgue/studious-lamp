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
    ("YES", "yes", None),
    ("Y please", "free", None),
    ("NOPE", "free", None),
    ("no way", "free", None),
    # P2-SITEFORMS-S5: the form verbs. FORMS BACK SKIP SAVE are verbs only as the whole message
    ("FORMS", "forms", None),
    ("forms.", "forms", None),
    ("  Forms! ", "forms", None),
    ("\uff26\uff2f\uff32\uff2d\uff33", "forms", None),
    ("BACK", "back", None),
    ("back", "back", None),
    ("Back!", "back", None),
    ("SKIP", "skip", None),
    ("skip.", "skip", None),
    ("\uff33\uff2b\uff29\uff30", "skip", None),
    ("SAVE", "save", None),
    ("save?", "save", None),
    ("forms please", "free", None),
    ("back to the shop", "free", None),
    ("skip the guard", "free", None),
    ("save time", "free", None),
    ("BACKUP", "free", None),
    ("FILL", "fill", None),
    ("fill", "fill", None),
    ("FILL 2", "fill", "2"),
    ("fill  hot work", "fill", "HOT WORK"),
    ("Fill PTW-GEN P123-PTW-0007", "fill", "PTW-GEN P123-PTW-0007"),
    ("FILLING", "free", None),
    ("YES 4821", "yes", "4821"),
    ("yes 4821.", "yes", "4821"),
    ("Yes, 0042!", "yes", "0042"),
    ("\uff39\uff25\uff33 4821", "yes", "4821"),
    ("YES 4821 now", "yes", None),
    ("YES now please", "yes", None),
    ("YES " + "A1" * 8, "yes", "A1" * 8),
    ("YES " + "A1" * 9, "yes", None),
    ("YES 48-21", "yes", None),
    ("YESTERDAY", "free", None),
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
    assert GRAMMAR_VERBS == (
        "HALT",
        "Y",
        "NO",
        "HELP",
        "START",
        "FORMS",
        "FILL",
        "BACK",
        "SKIP",
        "SAVE",
        "YES",
    )
    check_grammar_verbs(GRAMMAR_VERBS, ("LEAVE",))
    with pytest.raises(ReservedWordError):
        check_grammar_verbs((*GRAMMAR_VERBS, "STOPWORK"))
    assert not any(is_opt_out(v, ("LEAVE",)) for v in GRAMMAR_VERBS)


def test_bounds_and_a_frozen_result() -> None:
    assert len(parse_line("HALT " + "X" * 500).target or "") == 120
    assert parse_line("A " * 5000) == Parsed("free")
    with pytest.raises(dataclasses.FrozenInstanceError):
        parse_line("Y").kind = "free"  # type: ignore[misc]


def test_fill_target_is_folded_and_cut() -> None:
    assert len(parse_line("FILL " + "x" * 500).target or "") == 120
    assert parse_line("fill é") == Parsed("fill", "E")


@pytest.mark.parametrize(
    "text",
    ["FORMS", "FILL 2", "BACK", "SKIP", "SAVE", "YES 4821", "YES"],
)
def test_the_reserved_check_runs_before_every_form_verb(text: str) -> None:
    for word in ("STOP", "CANCEL", "END", "QUIT", "ARRET", "stop", "Stop."):
        for message in (f"{word} {text}", f"{word}", f"{word.lower()} {text.lower()}"):
            assert parse_line(message) == Parsed("opt_out"), message
    assert parse_line(f"leave {text}", ("LEAVE",)) == Parsed("opt_out")
    assert parse_line("STOP valve swap").kind == "opt_out"
