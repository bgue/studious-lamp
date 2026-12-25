"""``Channel.MessageSent`` carries ``status`` (P2-TOOLS-PV2): both sends of this module say
``sent``, a refused event leaves no binding behind and an old event without it still projects."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import pytest
from channel_support import SMS_A
from tl_adapters import _payload_check as pc
from tl_adapters.db import DbTarget, open_uow, rebuild_projections
from tl_core.ledger import NewEvent
from tl_core.util import new_ulid
from tl_testkit.channels.fake_sms import FakeSms

Run = Callable[..., Any]
Rows = Callable[..., list[Any]]
_SENT = "SELECT payload FROM events WHERE event_type = 'Channel.MessageSent' ORDER BY seq"


def _start(run: Run) -> Any:
    return run(
        "rgarcia",
        "StartBinding",
        address_kind="phone_e164",
        address=SMS_A,
        adapter_instance="fake-sms",
    )


def test_the_proof_and_the_told_change_say_sent(
    run: Run, bind: Callable[..., str], sms: FakeSms, sql: Rows
) -> None:
    binding = bind("rgarcia", sms)
    run("rgarcia", "EndBinding", binding_id=binding)  # tells the address first
    sent = [json.loads(str(row.payload)) for row in sql(_SENT)]
    assert len({p["template_id"] for p in sent}) == 2
    assert [p["status"] for p in sent] == ["sent"] * len(sent)


def test_a_refused_message_event_leaves_no_binding(
    run: Run, sql: Rows, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TL_PAYLOAD_VALIDATION", "enforce")
    refused = "Channel.MessageSent"
    monkeypatch.setattr(pc, "check", lambda t, v, p: [("x", "refused")] if t == refused else [])
    with pytest.raises(pc.PayloadInvalid):
        _start(run)
    assert sql("SELECT id FROM cur_channel_binding") == []
    assert sql("SELECT id FROM cur_core_record WHERE type = 'channel.Binding'") == []


def test_an_old_message_event_without_status_rebuilds(
    run: Run, db: DbTarget, sql: Rows, monkeypatch: pytest.MonkeyPatch
) -> None:
    binding = _start(run).stream_id
    monkeypatch.setenv("TL_PAYLOAD_VALIDATION", "off")  # the old form is what is under test
    (now,) = sql("SELECT version FROM cur_core_record WHERE id = :i", i=binding)
    old = {
        "message_id": new_ulid(),
        "binding_id": binding,
        "adapter": "fake-sms",
        "direction": "outbound",
        "template_id": "binding.proof",
        "channel_kind": "sms",
        "relay": False,
        "body_mac": "ab" * 32,
        "feed_policy": "none",
    }
    with open_uow(db) as uow:
        uow.append(
            stream_id=binding,
            stream_type="channel.Binding",
            scope="company",
            expected_version=int(now.version),
            events=[NewEvent(event_type="Channel.MessageSent", payload=old)],
            actor="user:rgarcia",
            source="test",
            correlation_id=new_ulid(),
        )
    statement = "SELECT * FROM cur_channel_binding"
    before = sql(statement)
    rebuild_projections(db)
    assert sql(statement) == before
