"""The closed table of notice sources (README D7): event type to class, template and recipient.

The record a notice is about is the event's stream (``row.stream_id``): the stored payload of an
event does not repeat it. A row is added here, in core, by a change a person reviews; no rule, setting or agent adds one.
The first row is ``PunchItem.Raised``: a punch item raised with an assignee puts one ``blocking``
line on that person.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Final

from tl_core.channels.notify.classes import NoticeClass
from tl_core.channels.notify.templates import NOTICE_BLOCKING


@dataclass(frozen=True)
class Source:
    """One event type that raises a notice."""

    event_type: str
    stream_type: str
    klass: NoticeClass
    template_id: str
    kind_word: str
    #: The recipient texts of the event (free text; the resolver of ADR-0036 d8 reads them).
    recipients: Callable[[Mapping[str, Any]], list[str]]


def _text(value: object) -> str | None:
    return value if isinstance(value, str) and value.strip() else None


def _assignee(payload: Mapping[str, Any]) -> list[str]:
    found = _text(payload.get("assignee"))
    return [] if found is None else [found]


SOURCES: Final[Mapping[str, Source]] = {
    "PunchItem.Raised": Source(
        event_type="PunchItem.Raised",
        stream_type="quality.PunchItem",
        klass="blocking",
        template_id=NOTICE_BLOCKING,
        kind_word="punch item",
        recipients=_assignee,
    )
}
