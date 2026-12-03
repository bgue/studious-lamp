"""The party rules of permit commands, one predicate each, used by the handlers and the offer hook.

The handler refuses and the hook withholds the offer from the same function, so they cannot drift.
"""

from __future__ import annotations


def may_decide(requested_by: str | None, actor: str) -> bool:
    """Approve, reject and issue: anyone but the person who requested the permit."""
    return actor != requested_by


def is_party(requested_by: str | None, actor: str, controller: bool) -> bool:
    """Revalidate and hand back: the person who requested the permit, or a controller."""
    return actor == requested_by or controller


__all__ = ["is_party", "may_decide"]
