"""The reserved opt-out words and the grammar collision check (P2-FIELD-S1; ADR-0037 d2)."""

from __future__ import annotations

import pytest
from tl_core.channels.reserved import (
    CHAT_OPT_OUT_WORDS,
    CONFIRM_WORDS,
    CORE_WORDS,
    FORBIDDEN_EXTRA_WORDS,
    OPT_OUT_WORDS,
    STOP_WORK_VERBS,
    ReservedWordError,
    check_grammar_verbs,
    first_word,
    is_opt_out,
    normalise_word,
    reserved_set,
)

CHAT = CHAT_OPT_OUT_WORDS
GRAMMAR = ("YES", "NO", "EDIT", "HALT", "CLEAR", "HELP", "START")
#: The verbs P2-SITEFORMS-S5 adds to the grammar (``YES`` was a confirm word already).
FORM_VERBS = ("FORMS", "FILL", "BACK", "SKIP", "SAVE")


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


# F4: an adapter may not declare a confirm word or the stop-work verb
@pytest.mark.parametrize(
    "word",
    ["Y", "y", "YES", "yes", "NO", "No.", "HALT", "halt", " Halt! ", "ＹＥＳ", "ｈａｌｔ", "Ｙ"],
)
def test_an_adapter_may_not_declare_a_confirm_word_or_the_stop_work_verb(word: str) -> None:
    for call in (
        lambda: reserved_set([word]),
        lambda: is_opt_out("Y", [word]),
        lambda: check_grammar_verbs(GRAMMAR, [word]),
    ):
        with pytest.raises(ReservedWordError, match="may not declare"):
            call()
    with pytest.raises(ReservedWordError):
        reserved_set(["LEAVE", word])


def test_the_forbidden_declared_words_are_the_confirm_words_and_halt() -> None:
    assert FORBIDDEN_EXTRA_WORDS == {"Y", "YES", "NO", "HALT"}
    assert CONFIRM_WORDS == ("Y", "YES", "NO") and STOP_WORK_VERBS == ("HALT",)
    # nothing else is refused: near words are fine
    assert "YESTERDAY" in reserved_set(["YESTERDAY"])
    assert "NOPE" in reserved_set(["nope"])
    assert not is_opt_out("Y", ["LEAVE"])


# F7: format characters and fullwidth letters do not hide an opt-out
@pytest.mark.parametrize(
    "text",
    [
        "ST\u200bOP", "\u200bSTOP", "STOP\u200b", "S\u200cT\u200dO\u2060P", "\ufeffSTOP now",
        "ST\u00adOP", "\u202eSTOP", "ＳＴ\u200bＯＰ", "ＳＴＯＰ", "\u200bｓｔｏｐ please",
        "ARR\u200bÊT",
    ],
)  # fmt: skip
def test_zero_width_and_fullwidth_stop_is_an_opt_out(text: str) -> None:
    assert is_opt_out(text)
    assert first_word(text) in OPT_OUT_WORDS


def test_a_format_character_is_stripped_from_a_verb_too() -> None:
    assert normalise_word("ST\u200bOP") == "STOP"
    with pytest.raises(ReservedWordError):
        check_grammar_verbs(["ST\u200bOP"])
    with pytest.raises(ReservedWordError):
        check_grammar_verbs(["\u200bCANCELLED"])
    check_grammar_verbs(["H\u200bALT"])


def test_the_known_gap_a_lookalike_letter_from_another_script_is_not_folded() -> None:
    # Cyrillic С, Т, О, Р look like Latin letters; not folded (recorded gap, S1 report).
    assert not is_opt_out("\u0421\u0422\u041e\u0420")


def test_stop_work_is_an_opt_out_by_design() -> None:
    # The first word is the first run of letters and digits (kept on purpose, S1 report).
    for text in ("Stop-work", "End-of-shift", "Cancel-all"):
        assert is_opt_out(text)


# P2-SITEFORMS-S5: the form verbs
def test_the_form_verbs_are_in_the_grammar_and_none_collides_with_a_reserved_word() -> None:
    from tl_core.channels.grammar import GRAMMAR_VERBS

    assert set(FORM_VERBS) <= set(GRAMMAR_VERBS)
    for verbs in (FORM_VERBS, GRAMMAR_VERBS):
        check_grammar_verbs(verbs)
        check_grammar_verbs(verbs, CHAT)  # (d) re-checked with the chat adapter's words
        check_grammar_verbs([v.lower() for v in verbs], CHAT)
        check_grammar_verbs([f" {v}. " for v in verbs])
        check_grammar_verbs([v.translate(FULL_WIDTH) for v in verbs])
    for verb in (*FORM_VERBS, "YES"):
        word = normalise_word(verb)
        assert not any(word == r or word.startswith(r) for r in reserved_set(CHAT)), verb
        assert not is_opt_out(verb, CHAT)
    assert reserved_set(CHAT).isdisjoint(GRAMMAR_VERBS_EXTRA)


GRAMMAR_VERBS_EXTRA = (*FORM_VERBS, "YES", "NO", "HALT")
FULL_WIDTH = {ord(c): chr(ord(c) + 0xFEE0) for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"}


@pytest.mark.parametrize("word", [*OPT_OUT_WORDS, "HELP", "INFO", "START", "UNSTOP", "LEAVE"])
def test_a_form_verb_that_began_with_a_reserved_word_would_fail_the_check(word: str) -> None:
    """(e) adding a colliding verb fails: the way the new verbs could have gone wrong."""
    from tl_core.channels.grammar import GRAMMAR_VERBS

    for bad in (word, f"{word}FORM", f"{word}S", word.lower()):
        if bad.upper() in ("HELP", "START"):
            continue  # the two core words pass exactly, by design
        with pytest.raises(ReservedWordError):
            check_grammar_verbs([*GRAMMAR_VERBS, bad], CHAT)


def test_form_message_verbs_match_the_grammar() -> None:
    """The publish check of the forms package and the grammar read the same words."""
    from tl_core.channels.grammar import GRAMMAR_VERBS
    from tl_core.forms.message import FORM_GRAMMAR_VERBS

    core = {"Y", "HELP", "START"}  # the grammar's own words, not a form's
    assert set(FORM_GRAMMAR_VERBS) == set(GRAMMAR_VERBS) - core
    assert set(FORM_GRAMMAR_VERBS) == {*FORM_VERBS, "NO", "YES", "HALT"}


def test_no_form_verb_is_an_opt_out_in_any_adapter_spelling() -> None:
    for verb in FORM_VERBS:
        for text in (verb, verb.lower(), f"{verb} 2", f"{verb}."):
            assert not is_opt_out(text, CHAT), text
