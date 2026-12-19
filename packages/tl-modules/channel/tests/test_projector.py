"""BindingProjector: the binding row from hand-written events (P2-FIELD S2a)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import Engine, text
from tl_core.ledger import Event
from tl_core.projection.record import RecordProjector
from tl_mod_channel.names import BINDING, BINDING_TABLE
from tl_mod_channel.projectors import BindingProjector

BASE = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
STREAM = "01J9Z6Q4W3X2Y1V0T9S8R7Q6B1"
INSTANCE = "01J9Z6Q4W3X2Y1V0T9S8R7Q6B2"
MESSAGE = "01J9Z6Q4W3X2Y1V0T9S8R7Q6B3"
HASH = "c" * 64


class Feed:
    def __init__(self) -> None:
        self.seq = 0
        self.version = 0

    def make(self, event_type: str, payload: dict[str, Any]) -> Event:
        self.seq += 1
        self.version += 1
        at = BASE + timedelta(minutes=self.seq)
        return Event(
            event_type=event_type,
            payload=payload,
            seq=self.seq,
            event_id=f"EVT{self.seq:06d}",
            stream_id=STREAM,
            stream_type=BINDING,
            stream_version=self.version,
            scope="company",
            actor="user:rgarcia",
            recorded_at=at,
            effective_at=at,
            correlation_id="corr-1",
            causation_id=None,
            source="test",
            prev_hash=None,
            hash=f"hash-{self.seq}",
        )

    def created(self) -> list[Event]:
        return [
            self.make(
                "Record.Created",
                {
                    "record_type": BINDING,
                    "key": "BND-1",
                    "title": "Binding",
                    "description": "",
                    "psets": {},
                },
            ),
            self.make(
                "Binding.Created",
                {
                    "binding_id": STREAM,
                    "account": "user:rgarcia",
                    "adapter": "fake-sms",
                    "adapter_instance": INSTANCE,
                    "address_kind": "phone_e164",
                    "address_hash": HASH,
                    "feed_policy": "none",
                },
            ),
        ]

    def act(self, kind: str, **fields: Any) -> Event:
        return self.make(kind, {"binding_id": STREAM, "feed_policy": "none", **fields})


def apply(engine: Engine, *events: Event) -> None:
    record, binding = RecordProjector(), BindingProjector()
    for event in events:
        with engine.begin() as conn:
            (binding if event.event_type in binding.handles else record).apply(conn, event)


def row(engine: Engine) -> dict[str, Any]:
    with engine.connect() as conn:
        found = conn.execute(text(f"SELECT * FROM {BINDING_TABLE}")).mappings().all()
    assert len(found) == 1
    return dict(found[0])


def envelope_version(engine: Engine) -> int:
    with engine.connect() as conn:
        return int(conn.execute(text("SELECT version FROM cur_core_record")).scalar_one())


def test_created_makes_a_pending_row_with_no_consent_and_no_relay(engine: Engine) -> None:
    apply(engine, *Feed().created())
    got = row(engine)
    assert got["state"] == "pending" and got["consent"] == "none" and not got["relay_opt_in"]
    assert got["account"] == "user:rgarcia" and got["adapter"] == "fake-sms"
    assert got["adapter_instance"] == INSTANCE and got["address_kind"] == "phone_e164"
    assert got["address_hash"] == HASH and got["scope"] == "company"
    assert got["consent_version"] is None and got["opt_out_reason"] is None


def test_replay_created_activated_opted_in_opted_out_ended(engine: Engine) -> None:
    feed = Feed()
    apply(engine, *feed.created())
    apply(engine, feed.act("Binding.Activated"))
    assert row(engine)["state"] == "active"
    apply(engine, feed.act("Binding.OptedIn", consent_version="v1"))
    got = row(engine)
    assert (got["consent"], got["consent_version"], got["state"]) == ("opted_in", "v1", "active")
    apply(engine, feed.act("Binding.OptedOut", reason="word"))
    got = row(engine)
    assert (got["consent"], got["opt_out_reason"], got["state"]) == ("opted_out", "word", "active")
    apply(engine, feed.act("Binding.Ended", reason="self"))
    got = row(engine)
    assert got["state"] == "ended" and got["consent"] == "opted_out"
    assert got["last_seq"] == feed.seq
    assert envelope_version(engine) == feed.version


@pytest.mark.parametrize("reason", ["word", "press", "blocked", "web"])
def test_opted_out_keeps_each_reason(engine: Engine, reason: str) -> None:
    feed = Feed()
    apply(engine, *feed.created())
    apply(engine, feed.act("Binding.OptedOut", reason=reason))
    assert row(engine)["opt_out_reason"] == reason


def test_opting_in_again_clears_the_reason_and_start_after_stop_works(engine: Engine) -> None:
    feed = Feed()
    apply(engine, *feed.created())
    apply(engine, feed.act("Binding.OptedOut", reason="press"))
    apply(engine, feed.act("Binding.OptedIn", consent_version="v2"))
    got = row(engine)
    assert (got["consent"], got["consent_version"], got["opt_out_reason"]) == (
        "opted_in",
        "v2",
        None,
    )


def test_notices_only_and_the_relay_flag(engine: Engine) -> None:
    feed = Feed()
    apply(engine, *feed.created())
    apply(engine, feed.act("Binding.NoticesOnly"))
    assert row(engine)["state"] == "notices_only"
    apply(engine, feed.act("Binding.RelayOptedIn"))
    assert row(engine)["relay_opt_in"]
    apply(engine, feed.act("Binding.RelayOptedOut"))
    assert not row(engine)["relay_opt_in"]


def test_a_message_event_changes_no_column_but_moves_the_version(engine: Engine) -> None:
    feed = Feed()
    apply(engine, *feed.created())
    before = row(engine)
    apply(
        engine,
        feed.make(
            "Channel.MessageReceived",
            {
                "message_id": MESSAGE,
                "binding_id": STREAM,
                "adapter": "fake-sms",
                "direction": "inbound",
                "body_mac": "d" * 64,
                "status": "received",
                "channel_kind": "sms",
                "feed_policy": "none",
            },
        ),
    )
    after = row(engine)
    assert {k: v for k, v in after.items() if k != "last_seq"} == {
        k: v for k, v in before.items() if k != "last_seq"
    }
    assert after["last_seq"] == feed.seq and envelope_version(engine) == feed.version


def test_an_event_for_a_missing_binding_is_refused(engine: Engine) -> None:
    feed = Feed()
    apply(engine, feed.created()[0])
    with pytest.raises(LookupError):
        apply(engine, feed.act("Binding.Activated"))


def test_reset_clears_the_binding_rows_and_leaves_the_operational_tables(engine: Engine) -> None:
    apply(engine, *Feed().created())
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO ch_cursor (name, seq) VALUES ('notifier', 7)"))
        BindingProjector().reset(conn)
    with engine.connect() as conn:
        assert conn.execute(text(f"SELECT COUNT(*) FROM {BINDING_TABLE}")).scalar_one() == 0
        assert conn.execute(text("SELECT seq FROM ch_cursor")).scalar_one() == 7


def _created_with(feed: Feed, **extra: Any) -> list[Event]:
    first, second = feed.created()
    second.payload.update(extra)
    return [first, second]


def test_hash_key_id_defaults_to_one_when_absent(engine: Engine) -> None:
    apply(engine, *Feed().created())
    assert row(engine)["hash_key_id"] == 1


def test_a_null_hash_key_id_reads_as_key_one(engine: Engine) -> None:
    apply(engine, *_created_with(Feed(), hash_key_id=None))
    assert row(engine)["hash_key_id"] == 1


def test_hash_key_id_is_stored_when_present(engine: Engine) -> None:
    apply(engine, *_created_with(Feed(), hash_key_id=2))
    assert row(engine)["hash_key_id"] == 2
