"""The shared check for text with control or text-direction characters."""

from __future__ import annotations

import pytest
from tl_core.text import (
    FORBIDDEN_TEXT,
    MESSAGE,
    MSG_RECORD_ID,
    agent_refused_character,
    clean_optional_text,
    clean_text,
    has_forbidden_text,
    refuse_record_ids,
)

FORBIDDEN = [
    *(chr(c) for c in range(0x00, 0x20)),  # C0, tab and newline included
    *(chr(c) for c in range(0x7F, 0xA0)),  # DEL and C1 (U+0085 NEL among them)
    chr(0x061C),
    chr(0x200E),
    chr(0x200F),
    chr(0x2028),
    chr(0x2029),
    *(chr(c) for c in range(0x202A, 0x202F)),
    *(chr(c) for c in range(0x2066, 0x206A)),
    chr(0xFEFF),
]


@pytest.mark.parametrize("char", FORBIDDEN, ids=[f"U+{ord(c):04X}" for c in FORBIDDEN])
def test_every_forbidden_character_is_refused_anywhere_in_the_text(char: str) -> None:
    for text in (char, f"a{char}", f"{char}a", f"ab{char}cd"):
        with pytest.raises(ValueError, match="control"):
            clean_text(text)
        assert has_forbidden_text(text)


def test_the_message_does_not_repeat_the_value() -> None:
    with pytest.raises(ValueError) as caught:
        clean_text("secret" + chr(0x202E) + "text")
    assert str(caught.value) == MESSAGE and "secret" not in str(caught.value)


@pytest.mark.parametrize(
    "text",
    ["", "4210-PIP", "Pipe installation (revised)", "café", "€ 100", "مرحبا", "a b", " ", "​", "‐"],
)
def test_ordinary_text_and_other_scripts_pass_unchanged(text: str) -> None:
    assert clean_text(text) == text and not has_forbidden_text(text)


def test_the_optional_form_lets_none_through() -> None:
    assert clean_optional_text(None) is None
    assert clean_optional_text("ok") == "ok"
    with pytest.raises(ValueError):
        clean_optional_text("a\nb")


def test_the_pattern_covers_exactly_the_listed_characters() -> None:
    found = [c for c in map(chr, range(0x3000)) if FORBIDDEN_TEXT.search(c)]
    assert sorted(found) == sorted(set(c for c in FORBIDDEN if ord(c) < 0x3000))


AN_ID = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"


@pytest.mark.parametrize(
    "text",
    [
        AN_ID,
        f"see {AN_ID}.",
        f"https://site.example/web/p/P123/records/{AN_ID}?tab=1",
        f"rec_{AN_ID}",
        "0" * 25 + "A",
        "A" + "0" * 25,
    ],
)
def test_text_that_holds_a_record_id_is_refused_and_not_echoed(text: str) -> None:
    with pytest.raises(ValueError) as caught:
        refuse_record_ids(text)
    assert str(caught.value) == MSG_RECORD_ID


@pytest.mark.parametrize(
    "text",
    [
        "0" * 26,  # a barcode: no letter
        "P123-NCR-0042",
        "A" * 25,
        "A" * 27,
        "0" * 26 + "A",
        f"x{AN_ID}",
        f"{AN_ID}9",
        AN_ID.lower(),  # the hiding scan does not match it either
    ],
)
def test_keys_barcodes_and_longer_words_pass(text: str) -> None:
    assert refuse_record_ids(text) == text


#: What S3b adds to the unseen characters (F5).
MORE_UNSEEN = [
    "\u00ad", "\u115f", "\u1160", "\u2065", "\u206a", "\u206f", "\u2800", "\u3164", "\uffa0",
    "\ufff9", "\ufffb", "\ufe00", "\ufe0d", "\U000e0100", "\U000e01ef",
]  # fmt: skip


@pytest.mark.parametrize("char", MORE_UNSEEN, ids=[f"U+{ord(c):04X}" for c in MORE_UNSEEN])
def test_more_unseen_characters(char: str) -> None:
    assert agent_refused_character(f"a{char}b", multi_line=True) == char


@pytest.mark.parametrize("selector", ["\ufe0e", "\ufe0f"])
def test_one_emoji_selector_passes_after_a_visible_character(selector: str) -> None:
    for fine in (f"ok \u2764{selector}", f"1{selector}\u20e3"):
        assert agent_refused_character(fine, multi_line=False) is None
    for bad in (f"{selector}a", f"a {selector}", f"\u2764{selector}{selector}"):
        assert agent_refused_character(bad, multi_line=False) == selector
