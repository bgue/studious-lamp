"""The state and the words of a command that runs off the UI thread (P2-UX1-U2). No ``textual``.

One status line, three states, each a word plus a mark: ``Working: Verify PL-0042...``,
``Done: Verify PL-0042`` and ``! Could not verify PL-0042: <reason>``. ``BusyState`` is the single
flight of the whole app: while one command runs a second answers ``Still working: ...`` and does
nothing.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from tl_core.services.errors import LockTimeoutError

BUSY_RETRY = "Busy, try again"
UNEXPECTED = "something went wrong"  # fixed text: the detail (SQL, paths) goes to the log


class Phase(StrEnum):
    IDLE = "idle"
    WORKING = "working"
    DONE = "done"
    FAILED = "failed"


def working_text(label: str) -> str:
    return f"Working: {label}..."


def still_working_text(label: str) -> str:
    return f"Still working: {label}..."


def done_text(label: str) -> str:
    return f"Done: {label}"


def failed_text(label: str, reason: str) -> str:
    """``! Could not verify PL-0042: reason`` (the label's first word reads as a verb)."""
    return f"! Could not {label[:1].lower()}{label[1:]}: {reason}"


def reason_of(exc: BaseException, describe: str) -> str:
    """The reason to show: a lock that stayed busy past the timeout reads ``Busy, try again``."""
    return BUSY_RETRY if isinstance(exc, LockTimeoutError) else describe


@dataclass
class BusyState:
    """What the app is doing for the person: nothing, a command, or the last answer (held until
    the next key or a timer). ``token`` tells a late answer it was superseded."""

    phase: Phase = Phase.IDLE
    label: str = ""
    line: str = ""  # the held status text of the phase, "" when idle
    token: int = field(default=0)

    @property
    def working(self) -> bool:
        return self.phase is Phase.WORKING

    def begin(self, label: str) -> int | None:
        """Start a command; ``None`` (and nothing changes) while another one is running."""
        if self.working:
            return None
        self.token += 1
        self.phase, self.label, self.line = Phase.WORKING, label, working_text(label)
        return self.token

    def done(self, token: int) -> bool:
        if token != self.token or not self.working:
            return False
        self.phase, self.line = Phase.DONE, done_text(self.label)
        return True

    def failed(self, token: int, reason: str) -> bool:
        if token != self.token or not self.working:
            return False
        self.phase, self.line = Phase.FAILED, failed_text(self.label, reason)
        return True

    def release(self) -> bool:
        """Drop a held Done or failure (the next key, or the timer). Never drops Working."""
        if self.phase in (Phase.DONE, Phase.FAILED):
            self.phase, self.line = Phase.IDLE, ""
            return True
        return False
