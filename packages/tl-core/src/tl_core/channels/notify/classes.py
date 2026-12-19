"""Notice classes, channel kinds and routes (ADR-0038 d3, d4, d9)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final, Literal

NoticeClass = Literal["safety", "blocking", "fyi"]
ChannelKind = Literal["sms", "chat_direct"]
#: What a recipient was reached by: ``sms`` or ``chat``; ``held`` waits for the end of quiet hours;
#: ``feed_only`` was not sent (``reason`` says why); ``none`` is a recipient who may not read the
#: record, or whose notice was handled before (nothing is written for them). ``queued`` is a notice
#: counted and recorded whose send is still to come (the worker sends it outside the transaction).
RouteName = Literal["sms", "chat", "held", "queued", "feed_only", "none"]

#: The address kind of a binding to the channel kind its caps and meters are counted under.
KIND_OF_ADDRESS: Final = {"phone_e164": "sms", "chat_user_id": "chat_direct"}
#: The route word of a kind (d9).
ROUTE_OF_KIND: Final = {"sms": "sms", "chat_direct": "chat"}
#: A non-safety notice goes to the first active kind of this order (ADR-0038 d4).
PREFERRED_ORDER: Final[tuple[ChannelKind, ...]] = ("chat_direct", "sms")

#: Why a notice is feed-only. ``opted_out``, ``no_binding``, ``safety_cap`` and ``send_failed`` are
#: the four of d9; the others are the same idea for the other classes and stops.
REASONS: Final = frozenset(
    {
        "opted_out",
        "no_binding",
        "safety_cap",
        "send_failed",
        "blocked",
        "day_cap",
        "record_window",
        "quiet_hours",
        "budget",
        "kill_switch",
        "fyi",
        "no_match",
        "hidden",
        "no_key",
        "error",
        "unknown",
        "done",
    }
)
#: Words for the feed line of each reason.
REASON_TEXT: Final = {
    "opted_out": "opted out",
    "no_binding": "no bound address",
    "safety_cap": "the safety cap of the day is used",
    "send_failed": "the send failed",
    "blocked": "the address blocked messages",
    "day_cap": "the cap of the day is used",
    "record_window": "a notice about this record was sent a short time ago",
    "quiet_hours": "quiet hours",
    "budget": "the monthly spend or volume cap is reached",
    "kill_switch": "the channel kill switch is on",
    "fyi": "the web feed is this notice's only channel",
    "no_match": "the assignee did not match one account",
    "hidden": "the person may not read the record",
    "no_key": "the message key is not available",
    "error": "a fault stopped it",
    "unknown": "the outcome is not known, so it is not sent again",
    "done": "it was handled before",
}


@dataclass(frozen=True)
class Route:
    """What happened for one recipient (one route recorded per recipient, d9)."""

    recipient: str
    route: RouteName
    reason: str | None = None
    role: str | None = None
    #: Every route that went out (a safety notice may go by both kinds); empty when none did.
    routes: tuple[str, ...] = ()

    @property
    def reached(self) -> bool:
        """Whether a message went out by text or chat."""
        return self.route in ("sms", "chat")
