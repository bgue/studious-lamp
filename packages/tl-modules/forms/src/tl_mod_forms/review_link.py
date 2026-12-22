"""The seam the web fill page redeems a one-use review link through (P2-SITEFORMS S7b).

``tl_web`` may not import the channel core (``packages/tl-web/tests/test_web_imports.py``), so the
page calls this one function and the module answers it with ``tl_core.channels.formfill.link``.
It adds nothing: the token is checked, hashed and claimed by ``link.redeem`` (hash only, one
conditional update, so of two reads at once one wins), in the unit of work the caller passes and
commits. ``None`` for every refusal alike; no answer or token is written anywhere here.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Any

from sqlalchemy import Connection
from tl_core.channels.formfill import link


def redeem_answers(
    conn: Connection,
    token: str,
    account: str,
    now: datetime,
    *,
    expect: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]] | None:
    """The answers of the fill ``token`` opens for ``account``, the link used up in the same unit
    as this read; ``None`` for every refusal (see ``link.redeem``)."""
    found = link.redeem(conn, token, account, now, expect=expect)
    return None if found is None else found.answers
