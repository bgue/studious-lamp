"""The common part of the fake channel adapters: a clock, ids, an outbox and scripted failures.

Nothing here opens a network or reads the wall clock. The default clock counts from 2026-01-01
UTC, one second per call; a test may inject its own clock (ADR-0035 d13, D14).
"""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from tl_core.channels import (
    Address,
    Blocked,
    OutboundMessage,
    RateLimited,
    SendFailed,
    SendReceipt,
)
from tl_core.channels.types import REASON_PATTERN

from tl_testkit.channels.harness import OutboxEntry

DEFAULT_EPOCH = datetime(2026, 1, 1, tzinfo=UTC)
_REASON = re.compile(REASON_PATTERN)


class ScriptedBase:
    """The state a fake adapter keeps between sends; the adapter supplies name and send."""

    outbox: list[OutboxEntry]

    def __init__(self, *, adapter_name: str, clock: Callable[[], datetime] | None = None) -> None:
        self.adapter_name = adapter_name
        self._clock = clock
        self.outbox = []
        self._calls = 0
        self._count = 0
        self._failures: list[str] = []
        self._limits: list[int] = []
        self._blocked: list[Address] = []

    def now(self) -> datetime:
        """The injected clock, or the default: 2026-01-01T00:00:00Z plus one second per call."""
        if self._clock is not None:
            return self._clock()
        moment = DEFAULT_EPOCH + timedelta(seconds=self._calls)
        self._calls += 1
        return moment

    def next_id(self) -> str:
        """The next provider message id: ``<adapter name>-000001``, counting from 1."""
        self._count += 1
        return f"{self.adapter_name}-{self._count:06d}"

    def fail_next(self, reason: str, count: int = 1) -> None:
        """The next ``count`` sends (not blocked, not rate limited) raise ``SendFailed``."""
        if not isinstance(reason, str) or _REASON.fullmatch(reason) is None:
            raise ValueError("reason must be a code of 1 to 64 of A-Za-z0-9._:-")
        _check_count(count)
        self._failures.extend([reason] * count)

    def rate_limit(self, retry_after_s: int, count: int = 1) -> None:
        """The next ``count`` sends raise ``RateLimited``; the value is checked at the call."""
        RateLimited(retry_after_s)  # validates the value; raises ValueError when out of range
        _check_count(count)
        self._limits.extend([retry_after_s] * count)

    def block(self, address: Address) -> None:
        """Every send to ``address`` raises :class:`Blocked` until :meth:`unblock`."""
        self._blocked.append(address)

    def unblock(self, address: Address) -> None:
        """Lift a block placed by :meth:`block`."""
        self._blocked = [blocked for blocked in self._blocked if blocked != address]

    def check_send(self, message: OutboundMessage) -> None:
        """Raise the scripted error for this send, or return. A block is never consumed."""
        if message.to is not None and message.to in self._blocked:
            raise Blocked()
        if self._limits:
            raise RateLimited(self._limits.pop(0))
        if self._failures:
            raise SendFailed(self._failures.pop(0))

    def record(self, message: OutboundMessage, units: int) -> SendReceipt:
        """Append an accepted send to the outbox and return its receipt. Checks no script."""
        receipt = SendReceipt(
            adapter=self.adapter_name,
            provider_message_id=self.next_id(),
            units=units,
            at=self.now(),
        )
        self.outbox.append(OutboxEntry(message=message, receipt=receipt))
        return receipt

    def reset(self) -> None:
        """Clear the outbox, the scripts, the blocks, the id counter and the default clock."""
        self.outbox.clear()
        self._failures.clear()
        self._limits.clear()
        self._blocked.clear()
        self._count = 0
        self._calls = 0


def _check_count(count: int) -> None:
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        raise ValueError("count must be an integer of 1 or more")
