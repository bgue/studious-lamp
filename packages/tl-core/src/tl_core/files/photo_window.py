"""The late window of a command that carries photos (P2-VP2 S9; ADR-0033 decision 7a(b); ADR-0070
decision 8).

A queued create that is delivered with at least one upload may be older than the 72 hours every
other queued item keeps: ``forms.late_accept_hours_with_photo`` (default 168) for the three
``Raise`` commands in ``WINDOWED``. The setting is used only while it is at least 72 and below
``idempotency.retention_days`` x 24 (both read live); otherwise the window is 72. Age is measured
from the instant the person pressed Submit (``captured_at``) to receipt. With no upload, or no
``captured_at``, nothing here refuses: the 72 hour rule of a create without photos is ADR-0031's.

``captured_at`` is used for this check only; it is not stored (no event field carries it).

``RecordStep`` is in ``WINDOWED`` too (P2-RT2A S9) but never calls ``check_window``: its handler
asks ``late_window_hours`` itself, and gives the longer window to a ``done_at`` only when the fact
cites a photo whose bytes the actor still holds unclaimed (``uploads.holds_unclaimed``).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy import Connection

from tl_core.settings.resolver import value_of
from tl_core.util import utcnow

BASE_HOURS = 72
SETTING_WINDOW = "forms.late_accept_hours_with_photo"
SETTING_RETENTION = "idempotency.retention_days"
#: The commands that may carry a longer window when they carry an upload.
WINDOWED = frozenset({"RaisePunchItem", "RaiseTechnical", "RaiseRequisition", "RecordStep"})
TOO_LATE = "This was raised too long ago to be accepted. Raise it again."

#: The one clock of this module; a test replaces it with ``monkeypatch.setattr``.
CLOCK: Callable[[], datetime] = utcnow


class TooLate(Exception):
    """The create is older than its window: refused whole, the uploads it names are freed."""

    reason = "too_late"

    def __init__(self) -> None:
        super().__init__(TOO_LATE)


def now() -> datetime:
    """The receipt instant (UTC)."""
    return CLOCK()


def late_window_hours(conn: Connection, command_name: str) -> int:
    """Hours a ``command_name`` that carries an upload may be old."""
    if command_name not in WINDOWED:
        return BASE_HOURS
    hours = int(value_of(conn, SETTING_WINDOW))
    retention_hours = int(value_of(conn, SETTING_RETENTION)) * 24
    return hours if BASE_HOURS <= hours < retention_hours else BASE_HOURS


def check_window(
    conn: Connection, command_name: str, *, captured_at: datetime | None, uploads: int
) -> None:
    """Raise ``TooLate`` when ``captured_at`` is older than the window (exactly the window passes).

    Nothing is refused without an upload or without ``captured_at``. ``captured_at`` carries an
    offset; a future instant is an age of zero.
    """
    if captured_at is None or uploads < 1:
        return
    age = max(timedelta(0), now() - captured_at.astimezone(UTC))
    if age > timedelta(hours=late_window_hours(conn, command_name)):
        raise TooLate
