"""The world of the relay tests (P2-FIELD-S5): the notifier's lab, threads, the relay commands.

``rgarcia`` sends; ``lchen``, ``pnair`` and ``mokafor`` read and may opt in to relay on the fake
under test (``fake``: the fake SMS and the fake chat, one run of each test). A thread message is
posted by the real command; a message with ``via`` (a channel post, which S4 will write) is appended
as the event it will be. The relay command runs as the dispatcher runs it: the access word first,
then the handler as that person.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import pytest  # noqa: E402
from test_channels_notify_world import (  # noqa: E402
    COMMANDS,
    Clock,
    Lab,
    at,
    chat,
    clock,
    db,
    key_of,
    lab,
    sms,
)
from tl_adapters.db import open_uow  # noqa: E402
from tl_core import confidentiality as cf  # noqa: E402
from tl_core.auth import accounts  # noqa: E402
from tl_core.auth.module_roles import require_command_access  # noqa: E402
from tl_core.auth.password import prepare_password  # noqa: E402
from tl_core.channels.notify.send import NoticeEnv  # noqa: E402
from tl_core.channels.relay import (  # noqa: E402
    RelayRequest,
    candidates,
    relay,
    relay_text,
    source_of,
)
from tl_core.ledger import NewEvent  # noqa: E402
from tl_core.services.commands import Command  # noqa: E402
from tl_core.threads.contract import THREAD_MESSAGE_POSTED, THREAD_STREAM_TYPE  # noqa: E402
from tl_core.threads.messages import (  # noqa: E402
    PostThreadMessage,
    RetractThreadMessage,
    handle_post_thread_message,
    handle_retract_thread_message,
    post_message,
    thread_stream_id,
    thread_version,
)
from tl_core.threads.visibility import readable_record  # noqa: E402
from tl_core.util import new_ulid  # noqa: E402
from tl_mod_channel.handlers.common import use_services  # noqa: E402
from tl_mod_correspondence.handlers.confidentiality import (  # noqa: E402
    SetCorrespondenceConfidentiality,
    handle_set_confidentiality,
)
from tl_mod_correspondence.handlers.create import create_item  # noqa: E402
from tl_mod_correspondence.handlers.models import Recipient  # noqa: E402
from tl_mod_correspondence.testing import frozen_today  # noqa: E402
from tl_testkit.channels.fake_chat import FakeChat  # noqa: E402
from tl_testkit.channels.fake_sms import FakeSms  # noqa: E402
from tl_testkit.quality.punch_world import PASSWORD, SCOPE  # noqa: E402

Fake = FakeSms | FakeChat
__all__ = [
    "LINK",
    "SCOPE",
    "SENDER",
    "Clock",
    "at",
    "chat",
    "clock",
    "db",
    "key_of",
    "lab",
    "sms",
]

SENDER = "user:rgarcia"
LINK = "https://tl.example"


@pytest.fixture(params=["fake-sms", "fake-chat"])
def fake(request: pytest.FixtureRequest, lab: Lab) -> FakeSms | FakeChat:
    """The fake under test: every test that takes it runs once on each."""
    return lab.sms if request.param == "fake-sms" else lab.chat


def address_of(fake: FakeSms | FakeChat, n: int) -> str:
    """A distinct valid address of the kind of ``fake`` (a Toronto number, a chat user id)."""
    return f"+1 416 555 01{n:02d}" if fake.name == "fake-sms" else f"u-{1000 + n}"


def switch_on(lab: Lab, relay: bool = True) -> None:
    """Threads for punch items, and (by default) relay for the project."""
    lab.set("threads.enabled", True)
    kinds = ["quality.PunchItem", "correspondence.Correspondence", "awp.IWP"]
    lab.set("threads.enabled_types", kinds)
    if relay:
        lab.set("channel.relay.enabled", True, layer="project:P123")


def join(lab: Lab, who: str, fake: FakeSms | FakeChat, n: int, *, relay: bool = True) -> str:
    """Bind ``who`` on ``fake`` and (by default) opt in to relay; the binding id."""
    binding = lab.bind(who, fake, address_of(fake, n))
    if relay:
        lab.command(who, "OptInRelay")
    return binding


def person_agent(lab: Lab, name: str = "scout") -> str:
    """An agent account; its actor text."""
    with open_uow(lab.db) as uow:
        accounts.create_account(
            uow,
            username=name,
            display_name=name.title(),
            kind="agent",
            roles=["user"],
            password=None,
            by="svc:test",
        )
    return f"agent:{name}"


def person_account(lab: Lab, name: str, kind: str = "person") -> str:
    with open_uow(lab.db) as uow:
        accounts.create_account(
            uow,
            username=name,
            display_name=name.title(),
            kind=kind,  # type: ignore[arg-type]
            roles=["user"],
            password=None if kind == "agent" else prepare_password(PASSWORD, username=name),
            by="svc:test",
        )
    return f"user:{name}"


def post(lab: Lab, who: str, record: str, body: str, scope: str = SCOPE) -> str:
    """A thread message by the real command; its id."""
    cmd = PostThreadMessage(actor=who, source="test", scope=scope, record_id=record, body=body)
    with open_uow(lab.db) as uow:
        with cf.use_viewer(cf.viewer_for_actor(uow.conn(), who)):
            return str(handle_post_thread_message(uow, cmd).key)


def post_system(lab: Lab, who: str, record: str, body: str) -> str:
    """A thread line of the kind ``system`` (the server's echo lines)."""
    with open_uow(lab.db) as uow:
        rec = readable_record(uow, record, actor=who, scope=SCOPE)
        return str(
            post_message(uow, record=rec, actor=who, source="test", body=body, kind="system").key
        )


def post_via(lab: Lab, who: str, record: str, body: str, via: str = "sms") -> str:
    """A message posted from a channel: the event S4 will append, with ``via`` and a binding id."""
    mid = new_ulid()
    payload: dict[str, Any] = {
        "message_id": mid,
        "record_id": record,
        "author": who,
        "body": body,
        "mentions": [],
        "record_refs": [],
        "kind": "message",
        "via": via,
        "binding_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6B1",
    }
    with open_uow(lab.db) as uow:
        uow.append(
            stream_id=thread_stream_id(record),
            stream_type=THREAD_STREAM_TYPE,
            scope=SCOPE,
            expected_version=thread_version(uow, record),
            events=[NewEvent(event_type=THREAD_MESSAGE_POSTED, payload=payload)],
            actor=who,
            source="channel:test",
            correlation_id=new_ulid(),
        )
    return mid


def retract(lab: Lab, who: str, record: str, message: str) -> None:
    cmd = RetractThreadMessage(
        actor=who, source="test", scope=SCOPE, record_id=record, message_id=message, reason="oops"
    )
    with open_uow(lab.db) as uow:
        with cf.use_viewer(cf.viewer_for_actor(uow.conn(), who)):
            handle_retract_thread_message(uow, cmd)


def correspondence_item(lab: Lab) -> str:
    """An internal correspondence item (the record of a class that can be raised): its id."""
    cmd = Command(actor="user:dora", source="test", scope=SCOPE)
    with cf.system_view(), frozen_today("2026-10-19"), open_uow(lab.db) as uow:
        made = create_item(
            uow,
            cmd,
            subject="Letter",
            direction="in",
            medium="letter",
            received_via="manual",
            to=[Recipient(name="Someone")],
            body="Body",
            received_on="2026-10-19",
            received=True,
        )
    return str(made.stream_id)


def reclass(lab: Lab, item: str, to_class: str, grant: list[str] | None = None) -> None:
    """Make the item ``restricted`` or ``privileged`` as the document controller ``dora``."""
    with cf.system_view(), frozen_today("2026-10-19"), open_uow(lab.db) as uow:
        handle_set_confidentiality(
            uow,
            SetCorrespondenceConfidentiality(
                actor="user:dora",
                source="test",
                scope=SCOPE,
                stream_id=item,
                to_class=to_class,  # type: ignore[arg-type]
                reason="test",
                grant=grant or [],
            ),
        )


def relay_command(
    lab: Lab,
    actor: str,
    record: str,
    message: str,
    name: str = "RelayThreadMessage",
    *,
    access: bool = True,
    **more: Any,
) -> Any:
    """A relay command as the dispatcher runs it: the access word, then the handler as the actor."""
    row = COMMANDS[name]
    fields: dict[str, Any] = (
        {"record_id": record, "message_id": message} if name == "RelayThreadMessage" else {}
    )
    scope = more.pop("scope", SCOPE if name == "RelayThreadMessage" else "company")
    cmd = row.model(actor=actor, source="test", scope=scope, **fields, **more)
    adapters = {"fake-sms": lab.sms, "fake-chat": lab.chat}
    with use_services(adapters=lambda: adapters, clock=lab.clock):
        with open_uow(lab.db) as uow:
            conn = uow.conn()
            if access:
                require_command_access(conn, cmd)
            with cf.use_viewer(cf.viewer_for_actor(conn, cmd.actor)):
                return row.handler(uow, cmd)


def events(lab: Lab, event_type: str | None = None) -> list[Any]:
    sql = "SELECT event_type, payload, actor, source FROM events"
    if event_type is not None:
        return lab.rows(sql + " WHERE event_type = :t ORDER BY seq", t=event_type)
    return lab.rows(sql + " ORDER BY seq")


def relayed(lab: Lab) -> list[dict[str, Any]]:
    """Every ``Channel.MessageSent`` with ``relay: true``, as its payload."""
    found = [json.loads(e.payload) for e in events(lab, "Channel.MessageSent")]
    return [p for p in found if p.get("relay") is True]


def stale_relay(lab: Lab, record: str, message: str, between: Any) -> Any:
    """The candidates are chosen, ``between()`` happens, then the send: the check at send time."""
    env = NoticeEnv(adapters={"fake-sms": lab.sms, "fake-chat": lab.chat}, clock=lab.clock)
    with open_uow(lab.db) as uow:
        source = source_of(uow, actor=SENDER, scope=SCOPE, record_id=record, message_id=message)
        chosen = candidates(uow, source, SENDER, env.adapters)
        assert chosen, "the choice itself must have had someone to send to"
        line = relay_text("K-1", source.message.body, "", max_segments=2)
    between()
    request = RelayRequest(
        record_id=record,
        record_key="K-1",
        kind_word="punch item",
        scope=SCOPE,
        message_id=message,
        sender=SENDER,
        line=line,
    )
    with open_uow(lab.db) as uow:
        return relay(uow, env, request, chosen)


def bodies(fake: FakeSms | FakeChat) -> list[str]:
    return [m.message.body for m in fake.outbox]


def recipients_of(fake: FakeSms | FakeChat) -> list[str]:
    """The addresses the fake was asked to send to, in order."""
    return [str(m.message.to.value) for m in fake.outbox if m.message.to is not None]


def sent_to(fake: FakeSms | FakeChat, n: int) -> str:
    """The address of person ``n`` as the fake records it (a number is stored in E.164)."""
    return address_of(fake, n).replace(" ", "")


@contextmanager
def at_time(lab: Lab, moment: Any) -> Iterator[None]:
    before = lab.clock.now
    lab.clock.set(moment)
    try:
        yield
    finally:
        lab.clock.set(before)


def settle(lab: Lab, fake: FakeSms | FakeChat) -> tuple[str, str, str]:
    """The usual stage: relay on, ``lchen`` opted in on ``fake``; a punch item with a message by
    ``rgarcia``. ``(record id, message id, binding id of lchen)``. The outbox is empty."""
    switch_on(lab)
    binding = join(lab, "lchen", fake, 1)
    record = lab.punch(None)
    message = post(lab, SENDER, record, "The guard is back at the pump room")
    fake.outbox.clear()
    return record, message, binding
