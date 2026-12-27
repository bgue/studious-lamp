"""The depth check (ADR-0080 decision 2; design section 7; Sec-11, F14).

The hidden statement (``tl_core.confidentiality``) follows a record's subject ``GOVERNED_HOPS``
(two) times and lets the record reached on the last hop govern. A form about a record whose own
subject has a subject of its own (a gas test, whose permit is about a work item; an assignment,
whose traveler is about a scope item; an intake item, whose code is about a record) would be
governed by the middle record, and the reader of the last one never asked. So ``SaveFormDraft``
and ``SubmitForm`` refuse such a subject, after the readable check, with one fixed text
(``MSG_NOT_A_SUBJECT``).

The count is ``tl_core.subject_chain.chain_depth``, the one rule of every writer of a link. It
follows the data, so it refuses a subject only when its chain really is that deep: a permit with
no work item, an isolation with no point and an assignment with no traveler are their own roots
and are not refused. A traveler that is not long counts as a root.
"""

from __future__ import annotations

from typing import Final

from sqlalchemy import Connection
from tl_core.services.commands import Command
from tl_core.subject_chain import chain_depth, link_rows, require_depth
from tl_core.uow import UnitOfWork

from tl_mod_forms.errors import MSG_NOT_A_SUBJECT, FormRuleError

#: The hops the hidden statement follows (``confidentiality._HOPS``; a test keeps them equal), the
#: first being from the submission to its subject.
GOVERNED_HOPS: Final = 2


def subject_hops(record_type: str) -> int | None:
    """How many hops a record of ``record_type`` takes to its subject at least: ``1`` when
    ``confidentiality.subject_links()`` has a row for the type, ``None`` when it has none (such a
    record is its own root). Whether the subject has one of its own is data: ``chain_hops``."""
    return 1 if any(row[0] == record_type for row in link_rows()) else None


def chain_hops(conn: Connection, record_id: str) -> int:
    """The hops from ``record_id`` to the last record of its subject chain (``0`` for a root), as
    ``subject_chain.chain_depth`` counts them."""
    return chain_depth(conn, record_id)


def require_subject_depth(uow: UnitOfWork, cmd: Command, subject_id: str | None) -> None:
    """Refuse (``FormRuleError``, ``MSG_NOT_A_SUBJECT``) a subject whose chain makes the form need
    more than ``GOVERNED_HOPS`` hops (the first is form to subject). Call after ``require_subject``:
    an unreadable or absent subject has been answered ``MSG_UNKNOWN`` by then."""
    if subject_id is None:
        return
    require_depth(
        uow.conn(),
        subject_id,
        room=GOVERNED_HOPS - 1,
        refuse=lambda: FormRuleError(MSG_NOT_A_SUBJECT),
    )
