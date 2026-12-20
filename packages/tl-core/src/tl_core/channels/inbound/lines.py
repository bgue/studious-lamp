"""The fixed lines inbound adds to the notifier's set (ADR-0037 d9, d10; README D13).

The closed set of ``notify/templates.py`` is S3's and holds the opt-out line, ``HELP`` and the one
line of a key nobody may read (``unknown_key``). The few lines below are inbound's own: each is a
constant with no filling (no key, title, name or address), so a reply can never carry record text.
``text_of`` answers a template id of either set.

The system lines are the one line a grammar act leaves in the thread of the record in focus (S7's
kind ``system``): they say that an act came in by text and nothing else.
"""

from __future__ import annotations

from typing import Final

from tl_core.channels.notify.templates import render

#: A reply to a message about a notice older than ``channel.reply_max_hours``.
REPLY_STALE: Final = "reply.stale"
#: ``START`` from a number whose binding has ended.
START_ENDED: Final = "start.ended"
#: ``START`` from a binding: messages are on again.
START_CONFIRM: Final = "start.confirm"

LINES: Final[dict[str, str]] = {
    REPLY_STALE: (
        "Throughline: that notice is too old to reply to. Start your message with the record key."
    ),
    START_ENDED: "Throughline: this number is no longer linked. Link it again on the web.",
    START_CONFIRM: "Throughline: messages are on again. Reply STOP to stop them.",
}

SYSTEM_HALT: Final = "A stop-work request came in by text."
SYSTEM_CONFIRM: Final = "A confirmation came in by text."
SYSTEM_DECLINE: Final = "A decline came in by text."
SYSTEM_LINES: Final[dict[str, str]] = {
    "halt": SYSTEM_HALT,
    "confirm": SYSTEM_CONFIRM,
    "decline": SYSTEM_DECLINE,
}


def text_of(template_id: str) -> str:
    """The body of a fixed line: inbound's own, or a template of the notifier's set."""
    own = LINES.get(template_id)
    return own if own is not None else render(template_id)
