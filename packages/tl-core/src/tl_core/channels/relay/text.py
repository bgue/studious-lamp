"""The one line of a relay: ``<key>: <body, cut>... <link>`` (ADR-0038 B).

The record key and the link are the only words the system adds; there is no name, address, phone
number, attachment or chat user id. The whole line is held to ``channel.relay.max_segments``
segments counted as text messages (``segments(text, "sms")``), whatever the recipient's kind: one
line serves every recipient, and a chat message is never longer than a text would be. The cut falls
between two characters, with ``...`` where it fell (``…`` when other characters already make the
line UCS-2); a body that fits is sent whole. Runs of white
space become one space, so a line is one line.
"""

from __future__ import annotations

import re
from typing import Final

from tl_core.channels.limits import is_basic_text, segments
from tl_core.text import FORBIDDEN_TEXT

RELAY_TEMPLATE: Final = "relay.text"
ELLIPSIS: Final = "…"
#: The mark of a cut when the line is 7 bit (GSM) text: it does not turn the line into UCS-2.
PLAIN_ELLIPSIS: Final = "..."


#: What is dropped from a body before it is cut: the control, line-break and direction characters
#: that ``tl_core.text`` refuses, and the zero-width and format ones (a joiner, the word joiner, the
#: soft hyphen). Nothing is dropped that a reader sees as a letter, an accent, an emoji or CJK.
_DROPPED: Final = re.compile(
    FORBIDDEN_TEXT.pattern[:-1] + r"\u00ad\u200b-\u200d\u2060\u180e\ufff9-\ufffb\ud800-\udfff]"
)


def clean_body(body: str) -> str:
    """``body`` as one line of plain text: white space (a newline, a tab, U+0085, U+2028) becomes
    one space, then control, direction and zero-width characters go. The line cut and counted is
    the line sent."""
    return _DROPPED.sub("", " ".join(body.split()))


class TextTooLong(ValueError):
    """Even an empty body, the key and the link do not fit the segments allowed."""


def relay_text(key: str, body: str, link: str, *, max_segments: int) -> str:
    """The line for ``body`` about the record ``key``; ``link`` is ``""`` when there is none."""
    one_line = clean_body(body).strip()
    head, tail = f"{key}: ", f" {link}" if link else ""

    def fits(line: str) -> bool:
        return segments(line, "sms") <= max_segments

    whole = f"{head}{one_line}{tail}"
    if fits(whole):
        return whole

    def cut(n: int) -> str:
        kept = one_line[:n].rstrip()
        # three dots while the line is 7 bit text; the single mark only where other characters
        # already force UCS-2 (segments of 70)
        mark = PLAIN_ELLIPSIS if is_basic_text(f"{head}{kept}{tail}") else ELLIPSIS
        return f"{head}{kept}{mark}{tail}"

    if not fits(cut(0)):
        raise TextTooLong("the key and the link leave no room")
    low, high = 0, len(one_line)  # cut(low) fits, cut(high) is a longer body than fits
    while high - low > 1:
        mid = (low + high) // 2
        if fits(cut(mid)):
            low = mid
        else:
            high = mid
    return cut(low)
