"""``empty_text``: the four states of an empty log or tab, one wording."""

from __future__ import annotations

import pytest
from tl_tui.messages import empty_text


@pytest.mark.parametrize(
    ("args", "kwargs", "want"),
    [
        (("none", "punch items"), {}, "No punch items yet."),
        (("none", "punch items"), {"can_create": True}, "No punch items yet."),  # no key, no line
        (("none", "grants"), {"create_key": "n"}, "No grants yet."),  # may not create
        (
            ("none", "grants"),
            {"can_create": True, "create_key": "n"},
            "No grants yet. Press n to add one.",
        ),
        (
            ("filter", "punch items"),
            {"filter_text": " rail "},
            'Nothing matches "rail". Esc clears the filter.',
        ),
        (("tab", "files"), {}, "No files."),
        (("tab", "links"), {}, "No links."),
        (
            ("chips", "punch items"),
            {"chips": [("s", "state Open"), ("m", "mine")]},
            "Nothing matches state Open, mine. s or m changes it.",
        ),
        (
            ("chips", "punch items"),
            {"chips": [("s", "state Open"), ("c", "category A"), ("m", "mine")]},
            "Nothing matches state Open, category A, mine. s, c or m changes it.",
        ),
        (
            ("chips", "punch items"),
            {"chips": [("o", "overdue")]},
            "Nothing matches overdue. o changes it.",
        ),
        (("chips", "punch items"), {"chips": []}, "No punch items yet."),
    ],
)
def test_the_four_states(args: tuple[str, ...], kwargs: dict[str, object], want: str) -> None:
    assert empty_text(*args, **kwargs) == want  # type: ignore[arg-type]
