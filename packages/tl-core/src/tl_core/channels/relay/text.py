"""The one line of a relay: ``<key>: <body, cut>… <link>`` (ADR-0038 B).

The record key and the link are the only words the system adds; there is no name, address, phone
number, attachment or chat user id. The whole line is held to ``channel.relay.max_segments``
segments counted as text messages (``segments(text, "sms")``), whatever the recipient's kind: one
line serves every recipient, and a chat message is never longer than a text would be. The cut falls
between two characters, with ``…`` where it fell; a body that fits is sent whole. Runs of white
space become one space, so a line is one line.
"""

from __future__ import annotations

from typing import Final

from tl_core.channels.limits import segments

RELAY_TEMPLATE: Final = "relay.text"
ELLIPSIS: Final = "…"


class TextTooLong(ValueError):
    """Even an empty body, the key and the link do not fit the segments allowed."""


def relay_text(key: str, body: str, link: str, *, max_segments: int) -> str:
    """The line for ``body`` about the record ``key``; ``link`` is ``""`` when there is none."""
    one_line = " ".join(body.split())
    head, tail = f"{key}: ", f" {link}" if link else ""

    def fits(line: str) -> bool:
        return segments(line, "sms") <= max_segments

    whole = f"{head}{one_line}{tail}"
    if fits(whole):
        return whole
    if not fits(f"{head}{ELLIPSIS}{tail}"):
        raise TextTooLong("the key and the link leave no room")

    def cut(n: int) -> str:
        return f"{head}{one_line[:n].rstrip()}{ELLIPSIS}{tail}"

    low, high = 0, len(one_line)  # cut(low) fits, cut(high) is a longer body than fits
    while high - low > 1:
        mid = (low + high) // 2
        if fits(cut(mid)):
            low = mid
        else:
            high = mid
    return cut(low)
