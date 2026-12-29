"""One instant for a test's writes and reads (P2-CI-FX1).

A test that reads the day or the time at import and compares it with records stamped by the real
clock fails when midnight, or a shift boundary, passes in between.
"""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
from datetime import datetime, tzinfo

import pytest
from tl_core import util


@contextmanager
def pinned_clock(at: datetime) -> Generator[None]:
    """Every ``tl_core.util.utcnow`` in the block gives ``at`` (timezone-aware): the ledger's
    ``recorded_at`` and the handlers' "today" included. A direct ``datetime.now`` is not changed."""

    class _Pinned(datetime):
        @classmethod
        def now(cls, tz: tzinfo | None = None) -> _Pinned:
            moment = at.astimezone(tz)
            return cls.combine(moment.date(), moment.timetz())

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(util, "datetime", _Pinned)
        yield
