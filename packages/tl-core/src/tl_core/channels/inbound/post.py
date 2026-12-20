"""A text from a bound person becomes a thread message as that person (ADR-0037 d17; Sec-12).

The post goes through :func:`tl_core.channels.act.act_as_person` with tier ``"A"`` and the one
allowed command ``PostThreadMessage``, so the binding, the consent and the account are read again
in the unit of work. The command runs on a runner of its own (:class:`_PostRunner`): the table
runner's handler cannot carry the message id, ``via`` or the binding id, and the person's right to
read the record is the one the thread handler checks (``readable_record`` as the person, the
confidentiality filters and the thread switch). It posts through ``post_message`` with ``via`` and
``binding_id`` and nothing else of the channel: no address, no provider id.

The id of the posted message is a hash of the replay id, so one provider message makes one
message even when its replay row is gone: :func:`already_posted` reads the thread inside the unit
before the post. The correlation id is ``channel:<provider message id>`` and never a dedupe key.
"""

from __future__ import annotations

import hashlib
import unicodedata
from dataclasses import dataclass
from typing import Any, Final

from sqlalchemy import Connection, text
from ulid import ULID

from tl_core import confidentiality
from tl_core.channels.act import act_as_person
from tl_core.channels.inbound.handlers import InboundContext
from tl_core.integration.contract import Access
from tl_core.services.commands import Command, CommandResult
from tl_core.threads.contract import MAX_MESSAGE_CHARS
from tl_core.threads.messages import PostThreadMessage, post_message
from tl_core.threads.visibility import can_read_record, readable_record
from tl_core.uow import UnitOfWork

#: The author of a system line (the thread service's own actor).
SYSTEM_ACTOR: Final = "svc:threads"
VIA_OF_ADDRESS: Final = {"phone_e164": "sms", "chat_user_id": "chat"}
POST_PART: Final = "post"
SYSTEM_PART: Final = "system"

_BY_KEY = text(
    "SELECT id, scope FROM cur_core_record WHERE key = :key AND voided = :no ORDER BY id"
)
_BY_ID = text("SELECT id, scope FROM cur_core_record WHERE id = :id AND voided = :no")
_POSTED = text("SELECT 1 FROM cur_thread_message WHERE message_id = :m")


@dataclass(frozen=True)
class Target:
    """A record the person may read, and its scope."""

    id: str
    scope: str


def message_id_for(replay: str, part: str = POST_PART) -> str:
    """The thread message id of a provider message: a ULID-shaped hash, the same every time."""
    digest = hashlib.sha256(f"{replay}|{part}".encode()).digest()
    return str(ULID.from_int(int.from_bytes(digest[:16], "big")))


def already_posted(conn: Connection, message_id: str) -> bool:
    return conn.execute(_POSTED, {"m": message_id}).first() is not None


def _readable(uow: UnitOfWork, account: str, rows: list[Any]) -> Target | None:
    """The one record of ``rows`` the account may read; none or several is no record."""
    readable = [
        Target(str(r.id), str(r.scope)) for r in rows if can_read_record(uow, str(r.id), account)
    ]
    return readable[0] if len(readable) == 1 else None


def find_by_key(uow: UnitOfWork, account: str, key: str) -> Target | None:
    """The record of a typed key as the person who typed it: hidden, missing and ambiguous alike
    answer ``None`` (hops 0: the key is read, nothing it links to)."""
    rows = uow.conn().execute(_BY_KEY, {"key": key, "no": False}).all()
    return _readable(uow, account, list(rows))


def find_by_id(uow: UnitOfWork, account: str, record_id: str) -> Target | None:
    rows = uow.conn().execute(_BY_ID, {"id": record_id, "no": False}).all()
    return _readable(uow, account, list(rows))


#: Bidirectional controls (they reorder the text a reader sees) and the two line separators.
_DROPPED: Final = frozenset("\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069\u2028\u2029")


def clean_body(raw: str) -> str:
    """The text as a thread body, before any database use.

    Dropped: every control character (``Cc``, the C0 and C1 ranges) except tab and newline, lone
    surrogates (``Cs``: a database refuses them), the line and paragraph separators and the bidi
    controls. Other format characters (zero width, joiners) stay. Then trimmed and cut.
    """
    kept = "".join(
        c
        for c in raw
        if c in "\t\n" or (c not in _DROPPED and unicodedata.category(c) not in ("Cc", "Cs"))
    )
    return kept.strip()[:MAX_MESSAGE_CHARS].strip()


class _PostRunner:
    """A ``CommandRunner`` for the one command ``PostThreadMessage``, carrying what it cannot."""

    def __init__(self, binding_id: str, message_id: str, via: str) -> None:
        self._binding_id = binding_id
        self._message_id = message_id
        self._via = via

    def model_of(self, command_type: str) -> type[Command] | None:
        return PostThreadMessage if command_type == "PostThreadMessage" else None

    def access_of(self, command_type: str) -> Access | None:
        return "user" if command_type == "PostThreadMessage" else None

    def run(self, uow: UnitOfWork, command: Command) -> CommandResult:
        if (
            type(command) is not PostThreadMessage
            or command.source != f"channel:{self._binding_id}"
        ):
            raise ValueError("this runner posts a channel message and nothing else")
        record = readable_record(uow, command.record_id, actor=command.actor, scope=command.scope)
        with confidentiality.use_viewer(
            confidentiality.viewer_for_actor(uow.conn(), command.actor)
        ):
            return post_message(
                uow,
                record=record,
                actor=command.actor,
                source=command.source,
                body=command.body,
                message_id=self._message_id,
                correlation_id=command.correlation_id,
                causation_id=command.causation_id,
                via=self._via,
                binding_id=self._binding_id,
            )


def post_as_person(uow: UnitOfWork, ctx: InboundContext, target: Target, body: str) -> bool:
    """Post ``body`` into the thread of ``target`` as the person; false when it was posted before.

    Raises whatever ``act_as_person`` or the thread refuses (the caller answers the one fixed
    line, never the reason, and rolls this call back with a savepoint).
    """
    message_id = message_id_for(ctx.replay_id)
    if already_posted(uow.conn(), message_id):
        return False
    command = PostThreadMessage(
        actor=ctx.account,
        source=f"channel:{ctx.binding.id}",
        scope=target.scope,
        record_id=target.id,
        body=body,
    )
    act_as_person(
        uow,
        ctx.binding.id,
        command,
        message_id=ctx.message_id,
        clock=ctx.env.clock,
        runner=_PostRunner(ctx.binding.id, message_id, VIA_OF_ADDRESS[ctx.binding.address_kind]),
        allowed=frozenset({PostThreadMessage}),
        tier="A",
    )
    return True


def post_system(uow: UnitOfWork, ctx: InboundContext, record_id: str, line: str) -> bool:
    """One ``system`` line in the thread of ``record_id``: what came in, never who or what text.

    Written by the thread service for a record the person may read; false when it exists already.
    """
    target = find_by_id(uow, ctx.account, record_id)
    if target is None:
        return False
    message_id = message_id_for(ctx.replay_id, SYSTEM_PART)
    if already_posted(uow.conn(), message_id):
        return False
    record = readable_record(uow, target.id, actor=ctx.account, scope=target.scope)
    post_message(
        uow,
        record=record,
        actor=SYSTEM_ACTOR,
        source=SYSTEM_ACTOR,  # a service line, not the person's act (the payload has the binding)
        body=line,
        kind="system",
        message_id=message_id,
        correlation_id=f"channel:{ctx.message_id}",
        via=VIA_OF_ADDRESS[ctx.binding.address_kind],
        binding_id=ctx.binding.id,
    )
    return True
