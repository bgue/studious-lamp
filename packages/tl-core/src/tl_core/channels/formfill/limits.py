"""The ``forms.message.*`` settings of a fill, read per message (P2-SITEFORMS-S7; README D7, D20).

One reader for every caller: ``receive`` (through ``store.state``), the two handlers and the purge
all ask here, so none of them can disagree with another about whether a fill is live. A value that
is not an in-range int (a damaged row) falls back to the platform default; nothing here raises.
"""

from __future__ import annotations

from typing import Final

from sqlalchemy import Connection

from tl_core.settings.resolver import value_of

KEY_ENABLED: Final = "forms.message.enabled"
KEY_MAX_FIELDS: Final = "forms.message.max_fields"
KEY_MAX_TEXT_FIELDS: Final = "forms.message.max_text_fields"
KEY_IDLE_MINUTES: Final = "forms.message.idle_minutes"
KEY_REVIEW_SEGMENTS: Final = "forms.message.review_segments"
#: The platform defaults (``schema/settings/platform.yaml``), used only for a damaged value.
DEFAULT_IDLE_MINUTES: Final = 30
DEFAULT_REVIEW_SEGMENTS: Final = 2


def _int(conn: Connection, key: str, fallback: int) -> int:
    got = value_of(conn, key)
    return got if isinstance(got, int) and not isinstance(got, bool) and got >= 0 else fallback


def enabled(conn: Connection) -> bool:
    """Whether a form may be filled by message at all (default off)."""
    return value_of(conn, KEY_ENABLED) is True


def idle_minutes(conn: Connection) -> int:
    return max(1, _int(conn, KEY_IDLE_MINUTES, DEFAULT_IDLE_MINUTES))


def review_segments(conn: Connection) -> int:
    return max(1, _int(conn, KEY_REVIEW_SEGMENTS, DEFAULT_REVIEW_SEGMENTS))


def max_fields(conn: Connection) -> int:
    return _int(conn, KEY_MAX_FIELDS, 15)


def max_text_fields(conn: Connection) -> int:
    return _int(conn, KEY_MAX_TEXT_FIELDS, 5)
