"""The party rule of the verify commands, one predicate used by the handlers and the offer hook.

``VerifyInspection`` and ``VerifyPunchItem`` refuse the person who did the work (recorded the
result, cleared the item). The handler refuses and the hook withholds the offer from this function.
"""

from __future__ import annotations


def may_verify(done_by: str | None, actor: str) -> bool:
    """Verify: anyone but the person who recorded the inspection or cleared the punch item."""
    return actor != done_by


__all__ = ["may_verify"]
