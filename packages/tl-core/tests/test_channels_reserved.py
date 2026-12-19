"""The reserved opt-out words and the grammar collision check (P2-FIELD-S1; ADR-0037 d2)."""

from __future__ import annotations

import pytest
from tl_core.channels.reserved import (
    CHAT_OPT_OUT_WORDS,
    CORE_WORDS,
    OPT_OUT_WORDS,
    ReservedWordError,
    check_grammar_verbs,
    first_word,
    is_opt_out,
    normalise_word,
    reserved_set,
)

CHAT = CHAT_OPT_OUT_WORDS
GRAMMAR = ("YES", "NO", "EDIT", "HALT", "CLEAR", "HELP", "START")


def test_the_sets_are_the_decided_words() -> None:
    assert OPT_OUT_WORDS == ("STOP", "STOPALL", "UNSUBSCRIBE", "CANCEL", "END", "QUIT", "ARRET")
    assert CHAT_OPT_OUT_WORDS == ("LEAVE",)
    assert CORE_WORDS == ("HELP", "INFO", "START", "UNSTOP")
    assert reserved_set() == frozenset((*OPT_OUT_WORDS, *CORE_WORDS))


def test_the_confirm_words_and_the_stop_work_verb_are_outside_the_set() -> None:
    reserved = reserved_set(CHAT)
    for word in ("Y", "YES", "NO", "HALT", "EDIT", "CLEAR"):
        assert word not in reserved
        assert not is_opt_out(word, CHAT)


# (a) every verb of a list is outside the set and does not begin with a member
def test_a_clean_verb_list_passes_in_any_spelling() -> None:
    check_grammar_verbs(GRAMMAR)
    check_grammar_verbs(GRAMMAR, CHAT)
    check_grammar_verbs([v.lower() for v in GRAMMAR])
    check_grammar_verbs([f" {v}. " for v in GRAMMAR])
    check_grammar_verbs(["ＹＥＳ", "ＨＡＬＴ", "ｈｅｌｐ"])
    check_grammar_verbs([])


@pytest.mark.parametrize(
    "verb",
    [
        "STOPCRANE", "ENDURE", "CANCELLED", "STARTOVER", "STOP", "stop", "ＳＴＯＰ", "Quit.",
        "STOPALL", "UNSUBSCRIBE", "CANCEL", "END", "QUIT", "ARRET", "arrêt", "ARRÊTER", "INFO",
        "INFORM", "UNSTOP", "HELPER", "HELP ME",
    ],
)  # fmt: skip
def test_a_colliding_verb_fails_the_check(verb: str) -> None:
    with pytest.raises(ReservedWordError):
        check_grammar_verbs([*GRAMMAR, verb])


def test_one_colliding_verb_among_many_fails() -> None:
    with pytest.raises(ReservedWordError, match="CANCELLED"):
        check_grammar_verbs(["YES", "NO", "CANCELLED"])


def test_an_empty_verb_fails() -> None:
    for verb in ("", "  ", "..."):
        with pytest.raises(ReservedWordError):
            check_grammar_verbs([verb])


def test_help_and_start_pass_only_exactly() -> None:
    check_grammar_verbs(["HELP", "START", "help", "Start!"])
    for verb in ("HELPDESK", "STARTING", "START NOW"):
        with pytest.raises(ReservedWordError):
            check_grammar_verbs([verb])


# (b) each opt-out word alone, with a trailing word, in lower case, with punctuation, is an opt-out
@pytest.mark.parametrize("word", [*OPT_OUT_WORDS])
def test_each_opt_out_word_is_an_opt_out_in_every_spelling(word: str) -> None:
    for text in (
        word,
        word.lower(),
        word.capitalize(),
        f"{word}.",
        f" {word.title()}! ",
        f"{word} crane zone B",
        f"{word.lower()}\ncrane",
        f"*{word}*",
        f"{word}, please",
    ):
        assert is_opt_out(text), text


@pytest.mark.parametrize(
    "text",
    ["stop", "STOP.", " Stop! ", "ＳＴＯＰ", "STOP crane zone B", "end", "quit", "ARRET", "arrêt",
     "ARRÊT", "Arrêt!", "Stop-work"],
)  # fmt: skip
def test_listed_spellings_are_opt_outs(text: str) -> None:
    assert is_opt_out(text)


def test_chat_words_are_opt_outs_only_when_declared() -> None:
    assert not is_opt_out("LEAVE")
    assert is_opt_out("LEAVE", CHAT)
    assert is_opt_out("leave the room", CHAT)
    assert is_opt_out("Leave.", ["leave"])


def test_core_words_are_reserved_but_not_opt_outs() -> None:
    for word in ("HELP", "INFO", "START", "UNSTOP"):
        assert word in reserved_set()
        assert not is_opt_out(word, CHAT)


def test_only_the_first_word_counts() -> None:
    for text in ("please stop", "HALT stop", "do not STOP", "", "   ", "...", "12 STOP"):
        assert not is_opt_out(text, CHAT), text
    assert first_word("  *Stop* now") == "STOP"
    assert first_word("") == ""
    assert first_word("ＳＴＯＰ.") == "STOP"
    assert first_word("arrêt") == "ARRET"


# (c) HALT <key> and HALT alone are not opt-outs
@pytest.mark.parametrize(
    "text", ["HALT", "halt", "HALT crane zone B", "HALT P123-PTW-0007", "Halt!"]
)
def test_the_stop_work_verb_is_never_an_opt_out(text: str) -> None:
    assert not is_opt_out(text, CHAT)


# (d) an adapter's declared words are added and re-checked
def test_an_adapter_word_joins_the_set_and_is_rechecked() -> None:
    assert "LEAVE" in reserved_set(CHAT) and "LEAVE" not in reserved_set()
    assert "ABANDON" in reserved_set(["abandon"])
    check_grammar_verbs(["LEAVE"])
    with pytest.raises(ReservedWordError):
        check_grammar_verbs(["LEAVE"], CHAT)
    with pytest.raises(ReservedWordError):
        check_grammar_verbs(["LEAVEHOME"], CHAT)
    with pytest.raises(ReservedWordError):
        check_grammar_verbs(["HALT"], ["halt"])
    check_grammar_verbs(GRAMMAR, ["ABANDON"])


def test_an_adapter_word_that_is_empty_is_ignored() -> None:
    assert reserved_set(["", "  ", "!!"]) == reserved_set()
    assert not is_opt_out("", [""])


# (e) a colliding verb fails the check (above); the check is the build gate for a grammar
def test_normalise_word_folds_width_case_accents_spaces_and_punctuation() -> None:
    assert normalise_word("  Stop!! ") == "STOP"
    assert normalise_word("ＳＴＯＰ") == "STOP"
    assert normalise_word("ARRÊT") == "ARRET"
    assert normalise_word("a   b") == "A B"
    assert normalise_word("...") == ""
    assert normalise_word("end.") == "END"
