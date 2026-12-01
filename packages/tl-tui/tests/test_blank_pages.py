"""P2-UX1-U7b: a page built from blank data keeps an identity line and a state word, and says a
value once; the helpers behind it."""

from __future__ import annotations

from tl_tui import layout
from tl_tui.details.technical import _impact
from tl_tui.messages import NO_STATE


def test_stated_gives_a_word_to_a_blank_or_dash_state() -> None:
    for blank in ("", "  ", None, "-", layout.EMPTY, "●"):
        assert layout.stated(blank) == NO_STATE
    assert layout.stated("Awaiting response · since 2026-10-13") == (
        "Awaiting response · since 2026-10-13"
    )
    assert layout.stated("3") == "3"  # a coded or numeric state is a state
    assert layout.stated("v2") == "v2"
    assert any(char.isalpha() for char in NO_STATE)


def test_impact_without_any_answer_is_one_dash() -> None:
    assert _impact("", None) == layout.EMPTY
    assert _impact("", "") == layout.EMPTY
    assert _impact("yes", None) == "Raiser: Yes"
    assert _impact("", "no") == "Raiser: — · Answer: No"


def test_blank_page_identity_and_state_lines_are_never_empty() -> None:
    page = layout.Page(
        identity=layout.shown(layout.identity_line("", "")),
        state=layout.stated(layout.state_line("")),
    )
    assert layout.lint(page) == []
    assert layout.plain_lines(page)[:2] == [layout.EMPTY, NO_STATE]
