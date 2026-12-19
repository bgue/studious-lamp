"""Thread read model: `via`, the binding id of a channel message, and the kind `system` (S7)."""

from __future__ import annotations

import json
from typing import Any

import pytest
from sqlalchemy import text
from thread_world import P1, make_record
from tl_adapters.db import DbTarget, open_uow, rebuild_projections
from tl_core.ledger import NewEvent
from tl_core.threads.contract import (
    THREAD_MESSAGE_POSTED,
    THREAD_STREAM_TYPE,
    ThreadMessageView,
)
from tl_core.threads.errors import MessageNotEditableError
from tl_core.threads.messages import (
    EditThreadMessage,
    PostThreadMessage,
    RetractThreadMessage,
    handle_edit_thread_message,
    handle_post_thread_message,
    handle_retract_thread_message,
    load_message,
    post_message,
    thread_stream_id,
    thread_version,
)
from tl_core.threads.queries import read_thread
from tl_core.threads.visibility import readable_record
from tl_core.util import new_ulid

BINDING = "01J9Z6Q4W3X2Y1V0T9S8R7Q6B1"


def append_posted(db: DbTarget, rid: str, body: str, **extra: Any) -> str:
    """Append a `Thread.MessagePosted` with the payload as given (`post_message` has no `via`)."""
    mid = new_ulid()
    payload: dict[str, Any] = {
        "message_id": mid,
        "record_id": rid,
        "author": "user:rgarcia",
        "body": body,
        "mentions": [],
        "record_refs": [],
        "kind": "message",
        **extra,
    }
    with open_uow(db) as uow:
        uow.append(
            stream_id=thread_stream_id(rid),
            stream_type=THREAD_STREAM_TYPE,
            scope=P1,
            expected_version=thread_version(uow, rid),
            events=[NewEvent(event_type=THREAD_MESSAGE_POSTED, payload=payload)],
            actor="user:rgarcia",
            source="channel:test",
            correlation_id=new_ulid(),
        )
    return mid


def page(db: DbTarget, rid: str) -> Any:
    with open_uow(db, readonly=True) as uow:
        return read_thread(uow, rid, actor="user:x")


def row_of(db: DbTarget, mid: str) -> Any:
    with open_uow(db, readonly=True) as uow:
        return (
            uow.conn()
            .execute(
                text("SELECT via, binding_id FROM cur_thread_message WHERE message_id = :m"),
                {"m": mid},
            )
            .one()
        )


def loaded(db: DbTarget, rid: str, mid: str) -> Any:
    with open_uow(db, readonly=True) as uow:
        return load_message(uow, rid, mid, P1)


def test_a_message_with_via_and_a_binding_keeps_both_in_the_row_and_the_load(
    db: DbTarget,
) -> None:
    rid = make_record(db, "REC-1")
    mid = append_posted(db, rid, "PI-311 handrail fixed", via="sms", binding_id=BINDING)
    row = row_of(db, mid)
    assert (row.via, row.binding_id) == ("sms", BINDING)
    message = loaded(db, rid, mid)
    assert (message.via, message.binding_id) == ("sms", BINDING)


def test_the_page_view_shows_via_and_never_the_binding_id(db: DbTarget) -> None:
    rid = make_record(db, "REC-1")
    append_posted(db, rid, "by text", via="chat", binding_id=BINDING)
    shown = page(db, rid)
    assert shown.messages[0].via == "chat"
    body = shown.model_dump_json()
    assert BINDING not in body and "binding" not in body
    assert "binding_id" not in ThreadMessageView.model_fields
    assert "binding_id" not in json.dumps(ThreadMessageView.model_json_schema())


def test_a_web_posted_message_has_no_via(db: DbTarget) -> None:
    rid = make_record(db, "REC-1")
    result = handle_post_thread_message_as(db, rid, "from the web")
    assert "via" not in result.events[0].payload
    row = row_of(db, str(result.key))
    assert (row.via, row.binding_id) == (None, None)
    assert page(db, rid).messages[0].via is None
    message = loaded(db, rid, str(result.key))
    assert (message.via, message.binding_id) == (None, None)


def handle_post_thread_message_as(db: DbTarget, rid: str, body: str, **extra: Any) -> Any:
    cmd = PostThreadMessage(
        actor="user:rgarcia", source="test", scope=P1, record_id=rid, body=body, **extra
    )
    with open_uow(db) as uow:
        return handle_post_thread_message(uow, cmd)


def test_a_payload_with_one_of_the_two_fields_does_not_invent_the_other(db: DbTarget) -> None:
    rid = make_record(db, "REC-1")
    only_via = append_posted(db, rid, "a", via="sms")
    only_binding = append_posted(db, rid, "b", binding_id=BINDING)
    a, b = row_of(db, only_via), row_of(db, only_binding)
    assert (a.via, a.binding_id) == ("sms", None)
    assert (b.via, b.binding_id) == (None, BINDING)
    assert [m.via for m in page(db, rid).messages] == ["sms", None]


def test_a_retracted_message_keeps_via(db: DbTarget) -> None:
    rid = make_record(db, "REC-1")
    mid = append_posted(db, rid, "by text", via="sms", binding_id=BINDING)
    cmd = RetractThreadMessage(
        actor="user:rgarcia", source="t", scope=P1, record_id=rid, message_id=mid, reason="oops"
    )
    with open_uow(db) as uow:
        handle_retract_thread_message(uow, cmd)
    shown = page(db, rid).messages[0]
    assert shown.retracted and shown.body == "" and shown.via == "sms"
    assert loaded(db, rid, mid).via == "sms"


def test_a_message_without_via_never_gets_one_when_edited(db: DbTarget) -> None:
    rid = make_record(db, "REC-1")
    result = handle_post_thread_message_as(db, rid, "one")
    edit = EditThreadMessage(
        actor="user:rgarcia",
        source="t",
        scope=P1,
        record_id=rid,
        message_id=str(result.key),
        body="two",
    )
    with open_uow(db) as uow:
        handle_edit_thread_message(uow, edit)
    assert page(db, rid).messages[0].via is None
    assert tuple(row_of(db, str(result.key))) == (None, None)


def test_an_old_client_body_still_validates_and_the_new_key_is_optional() -> None:
    old = {
        "message_id": "m",
        "record_id": "r",
        "author": "user:a",
        "body": "x",
        "posted_at": "2026-01-01T00:00:00Z",
    }
    assert ThreadMessageView.model_validate(old).via is None
    assert ThreadMessageView.model_validate({**old, "via": "sms"}).via == "sms"
    with pytest.raises(ValueError):
        ThreadMessageView.model_validate({**old, "via": "email"})
    required = ThreadMessageView.model_json_schema()["required"]
    assert "via" not in required


def test_a_rebuild_from_the_ledger_gives_the_same_rows(db: DbTarget) -> None:
    rid = make_record(db, "REC-1")
    append_posted(db, rid, "by text", via="sms", binding_id=BINDING)
    append_posted(db, rid, "by chat", via="chat", binding_id=BINDING)
    handle_post_thread_message_as(db, rid, "web")
    query = text("SELECT * FROM cur_thread_message ORDER BY seq")
    with open_uow(db, readonly=True) as uow:
        before = [tuple(r) for r in uow.conn().execute(query).all()]
    rebuild_projections(db)
    with open_uow(db, readonly=True) as uow:
        after = [tuple(r) for r in uow.conn().execute(query).all()]
    assert before == after and len(before) == 3
    assert [m.via for m in page(db, rid).messages] == ["sms", "chat", None]


def post_system(db: DbTarget, rid: str, body: str) -> Any:
    with open_uow(db) as uow:
        record = readable_record(uow, rid, actor="user:a")
        return post_message(
            uow, record=record, actor="svc:channel", source="channel:test", body=body, kind="system"
        )


def test_a_system_line_posts_shows_and_counts(db: DbTarget) -> None:
    rid = make_record(db, "REC-1")
    handle_post_thread_message_as(db, rid, "a person")
    result = post_system(db, rid, "Got it: PI-311 handrail fixed")
    shown = page(db, rid)
    assert shown.kinds == ["message", "system"]
    assert shown.message_count == 2
    assert shown.messages[1].body == "Got it: PI-311 handrail fixed"
    assert loaded(db, rid, str(result.key)).kind == "system"
    assert shown.messages[1].via is None


def test_a_system_line_is_history_and_not_editable_by_anyone(db: DbTarget) -> None:
    rid = make_record(db, "REC-1")
    result = post_system(db, rid, "echo")
    edit = EditThreadMessage(
        actor="svc:channel",
        source="t",
        scope=P1,
        record_id=rid,
        message_id=str(result.key),
        body="x",
    )
    with open_uow(db) as uow, pytest.raises(MessageNotEditableError):
        handle_edit_thread_message(uow, edit)


def test_no_command_can_post_the_kind_system(db: DbTarget) -> None:
    from tl_core.threads import messages

    for name in ("PostThreadMessage", "EditThreadMessage", "RetractThreadMessage"):
        assert "kind" not in getattr(messages, name).model_fields
    rid = make_record(db, "REC-1")
    result = handle_post_thread_message_as(db, rid, "sneaky", kind="system", via="sms")
    assert result.events[0].payload["kind"] == "message"
    assert "via" not in result.events[0].payload
    assert page(db, rid).kinds == ["message"]
