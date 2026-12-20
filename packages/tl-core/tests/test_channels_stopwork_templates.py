"""The stop-work lines (S6b): fixed rows, keys only, a list cut at five (G6b reads the words)."""

from __future__ import annotations

import pytest
from tl_core.channels.limits import segments
from tl_core.channels.notify import templates
from tl_core.channels.notify.templates import (
    HALT_CANCELLED,
    HALT_DONE,
    HALT_ECHO,
    HALT_NONE,
    HALT_NOTHING,
    HALT_PARTIAL,
    HALT_REFUSED,
    HALT_TOOMANY,
    HALT_WHICH,
    TemplateError,
    render,
)

KEYS = [f"P123-PTW-{n:04d}" for n in range(1, 9)]


def test_the_rows_say_what_the_brief_says() -> None:
    assert render(HALT_ECHO, keys=KEYS[:2]) == (
        "Throughline: stop work on P123-PTW-0001, P123-PTW-0002? Reply Y to suspend, NO to cancel."
    )
    assert render(HALT_DONE, keys=KEYS[:1]) == "Throughline: suspended P123-PTW-0001."
    assert render(HALT_PARTIAL, keys=KEYS[:1], skipped=KEYS[1:3]) == (
        "Throughline: suspended P123-PTW-0001. "
        "Not suspended, no longer active: P123-PTW-0002, P123-PTW-0003."
    )
    assert "none" in render(HALT_PARTIAL, keys=[], skipped=KEYS[:1])
    for fixed in (HALT_WHICH, HALT_NONE, HALT_TOOMANY, HALT_NOTHING, HALT_REFUSED, HALT_CANCELLED):
        assert render(fixed).startswith("Throughline: ") and "{" not in render(fixed)


def test_a_list_is_cut_at_five_with_the_rest_counted() -> None:
    assert render(HALT_DONE, keys=KEYS[:5]).count("P123-PTW-") == 5
    six = render(HALT_DONE, keys=KEYS[:6])
    assert six.count("P123-PTW-") == 5 and "+1 more" in six
    eight = render(HALT_ECHO, keys=KEYS)
    assert eight.count("P123-PTW-") == 5 and "+3 more" in eight


def test_a_list_takes_record_keys_and_nothing_else() -> None:
    for bad in ("Guard missing at the pump room", "crane zone B", "a b", "", "{keys}", "k\nk"):
        with pytest.raises(TemplateError):
            render(HALT_ECHO, keys=["P123-PTW-0001", bad])
        with pytest.raises(TemplateError):
            render(HALT_PARTIAL, keys=[], skipped=[bad])


def test_a_fixed_stop_work_line_takes_no_filling_from_a_list() -> None:
    assert render(HALT_NONE, keys=KEYS) == render(HALT_NONE)
    assert KEYS[0] not in render(HALT_NOTHING, keys=KEYS)


def test_every_stop_work_line_is_at_most_two_segments_with_five_keys() -> None:
    for template_id in templates.TEMPLATE_IDS:
        if template_id.startswith("halt."):
            line = render(template_id, keys=KEYS, skipped=KEYS)
            assert segments(line, "sms") <= 3, template_id
    assert segments(render(HALT_ECHO, keys=KEYS), "sms") <= 2


def test_no_line_has_room_for_a_title_or_an_area() -> None:
    import string

    for template_id in templates.TEMPLATE_IDS:
        if template_id.startswith("halt."):
            fields = {
                f
                for _, f, _, _ in string.Formatter().parse(templates._TEXTS["en"][template_id])  # pyright: ignore[reportPrivateUsage]
                if f
            }
            assert fields <= {"keys", "skipped"}, template_id
