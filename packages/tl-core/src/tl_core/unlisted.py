"""Record types that no generic read shows (P2-FIELD S2b, F3).

A channel binding is a record only so that its events have a stream. The record list, the search
and the feed never show one (no row, no card): its reads are the channel module's own views, for
an admin or the binding's own account (README D15). This is the one place the type is named for
those generic reads; ``tl_mod_channel.names.BINDING`` is the same string (a test holds them equal).
"""

from __future__ import annotations

from typing import Any, Final

UNLISTED_RECORD_TYPES: Final = frozenset({"channel.Binding"})


def not_unlisted(column: str, prefix: str = "unl") -> tuple[str, dict[str, Any]]:
    """A ``column NOT IN (...)`` clause over the unlisted types and its bound parameters."""
    names = {f"{prefix}{i}": t for i, t in enumerate(sorted(UNLISTED_RECORD_TYPES))}
    marks = ", ".join(f":{n}" for n in names)
    return f"{column} NOT IN ({marks})", names
