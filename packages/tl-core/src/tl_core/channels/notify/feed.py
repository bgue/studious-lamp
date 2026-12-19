"""The web feed entries of the notifier: a post by the notifier's service actor, tagging the record.

Every notice has one line in the project feed, and a failure, a cap, an opt-out or a stop says
why there. The line is a feed post (``Feed.Posted``, stream ``core.ActivityPost``) written in the
unit of work of the act, so a rollback takes it too. It names the record as a ``#key`` tag, so
the feed's own filter hides it with the record (ADR-0016). The tags are resolved as the system: a
record the viewer cannot read would not resolve, and its key would sit in an untagged line. No
link is suggested (the post is written without the ``SuggestLink`` step).

A post cannot be addressed to a role: an admin alert is a line that starts ``Alert for admins``
and reaches every reader of the project feed; it holds a role, a reason and a person's actor
text, never a record's title, an address or a message body.

A line about a record is posted only when its ``#key`` tag resolved to that record's id (F9). A tag
that did not (a key the system cannot read, a voided record) would leave the key as plain text that
the feed's filter could not hide, so a fixed line without the key is posted instead.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import text

from tl_core.confidentiality import system_view
from tl_core.feed.tags import record_ids_of, tags_to_payload
from tl_core.feed.types import FEED_POSTED
from tl_core.ledger import NewEvent
from tl_core.services.feed import POST_STREAM_TYPE, parse_post
from tl_core.uow import UnitOfWork
from tl_core.util import new_ulid

ACTOR = "svc:channel-notifier"
SOURCE = "svc:channel-notifier"
ALERT = "Alert for admins: "
#: The line posted in place of one whose record tag did not resolve: no key, no title.
WITHHELD = "A notice line about a record is withheld here."

_EXISTS = text(
    "SELECT 1 FROM cur_feed_items WHERE item_type = 'post' AND scope = :scope "
    "AND actor = :actor AND summary = :body"
)


def ref(kind_word: str, key: str) -> str:
    """``punch item #PI-311``: the key as a record tag, so the line is hidden with the record."""
    return f"{kind_word} #{key}"


def post(uow: UnitOfWork, scope: str, body: str, *, record_id: str | None = None) -> None:
    """One line in the feed of the project ``scope`` (nothing for a scope that is not a project).

    ``record_id`` is the record the line is about: it is posted only if its tag resolved to it.
    """
    if not scope.startswith("project:"):
        return
    with system_view():  # chips resolve whatever the viewer: a hidden record's key must be tagged
        tags = parse_post(uow, scope, body)
    if record_id is not None and record_id not in record_ids_of(tags):
        body = (ALERT if body.startswith(ALERT) else "") + WITHHELD
        tags = []
    post_id = new_ulid()
    payload: dict[str, Any] = {
        "post_id": post_id,
        "body": body,
        "author": ACTOR,
        "importance": "normal",
        "tags": tags_to_payload(tags),
        "record_ids": record_ids_of(tags),
    }
    uow.append(
        stream_id=post_id,
        stream_type=POST_STREAM_TYPE,
        scope=scope,
        expected_version=0,
        events=[NewEvent(event_type=FEED_POSTED, payload=payload)],
        actor=ACTOR,
        source=SOURCE,
        correlation_id=new_ulid(),
        causation_id=None,
    )


def post_once(uow: UnitOfWork, scope: str, body: str, *, record_id: str | None = None) -> bool:
    """Like :func:`post`, but not again while the same line is in the feed (a day's alert)."""
    found = uow.conn().execute(_EXISTS, {"scope": scope, "actor": ACTOR, "body": body}).first()
    if found is not None:
        return False
    post(uow, scope, body, record_id=record_id)
    return True


def alert(
    uow: UnitOfWork, scope: str, body: str, *, once: bool = False, record_id: str | None = None
) -> None:
    """A line for the project admins (see the module text)."""
    (post_once if once else post)(uow, scope, ALERT + body, record_id=record_id)
