"""Constants and the clock of the binding command tests (a conftest cannot be imported)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

PASSWORD = "correct horse battery"
NOW = datetime(2026, 3, 2, 15, 0, tzinfo=UTC)
SMS_A = "+1 416 555 0101"  # Toronto
SMS_B = "+1 212 555 0102"  # New York
SMS_C = "+1 604 555 0103"  # Vancouver
CHAT_A = "u-1001"


class Clock:
    """The injected clock: it moves only when a test says so."""

    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **delta: float) -> None:
        self.now += timedelta(**delta)
