"""``send_notice``, the one door to the notifier (ADR-0038); the code is ``notify/send.py``.

This file imports no database or network name, as the fence of ``test_channels_contract.py``
requires of every file of this package; the send path lives one level down.
"""

from tl_core.channels.notify.send import (
    DEFAULT_ZONE,
    Bound,
    Held,
    NoticeEnv,
    NoticeRequest,
    attempt,
    held_notices,
    release,
    send_notice,
)

__all__ = [
    "DEFAULT_ZONE",
    "Bound",
    "Held",
    "NoticeEnv",
    "NoticeRequest",
    "attempt",
    "held_notices",
    "release",
    "send_notice",
]
