"""The world of the notifier tests (P2-FIELD-S3): a ledger, people, bindings, the fakes, a clock.

Other ``test_channels_notify_*`` files import the fixtures and helpers from here. The clock moves
only when a test says so; the wait of a rate limit moves it too; nothing reads the wall clock.
Also the end-to-end notice: a punch item raised for a bound, opted-in assignee.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import Connection, text
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core import confidentiality as cf
from tl_core.auth.module_roles import require_command_access
from tl_core.channels.notify import send as service
from tl_core.channels.notify.worker import NoticeStats, NoticeWorker
from tl_core.channels.service import NoticeEnv
from tl_core.settings import resolver
from tl_core.settings.service import set_setting
from tl_mod_channel.handlers.common import use_services
from tl_mod_channel.module import CHANNEL_COMMANDS

from tl_testkit.channels.fake_chat import FakeChat
from tl_testkit.channels.fake_sms import FakeSms
from tl_testkit.quality.punch_world import World

NOW = datetime(2026, 3, 2, 15, 0, tzinfo=UTC)  # 10:00 in Toronto (EST)
SMS_A = "+1 416 555 0101"
SMS_B = "+1 416 555 0102"
CHAT_A = "u-1001"
CHAT_B = "u-1002"
LINK = "https://tl.example"
COMMANDS = {c.model.__name__: c for c in CHANNEL_COMMANDS}


class Clock:
    """The injected clock: it moves only when a test says so."""

    def __init__(self, now: datetime = NOW) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **delta: float) -> None:
        self.now += timedelta(**delta)

    def set(self, moment: datetime) -> None:
        self.now = moment


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def sms(clock: Clock) -> FakeSms:
    return FakeSms(clock=clock)


@pytest.fixture
def chat(clock: Clock) -> FakeChat:
    return FakeChat(clock=clock)


@pytest.fixture
def db(new_db: Callable[[], DbTarget]) -> DbTarget:
    target = new_db()
    create_schema(target)
    return target


@dataclass
class Lab:
    """Everything a notifier test touches."""

    db: DbTarget
    world: Any
    clock: Clock
    sms: FakeSms
    chat: FakeChat
    waits: list[float] = field(default_factory=lambda: [])
    zone: str = "America/Toronto"
    purged: list[datetime] = field(default_factory=lambda: [])
    base: str = LINK

    def env(self, **more: Any) -> NoticeEnv:
        def sleep(seconds: float) -> None:
            self.waits.append(seconds)
            self.clock.advance(seconds=seconds)

        return NoticeEnv(
            adapters={"fake-sms": self.sms, "fake-chat": self.chat},
            clock=self.clock,
            sleep=sleep,
            zone_of=lambda scope: self.zone,
            **more,
        )

    def worker(self, **more: Any) -> NoticeWorker:
        def factory(**kw: Any) -> Any:
            return open_uow(self.db, **kw)

        return NoticeWorker(factory, self.env(), **more)

    def run(self) -> NoticeStats:
        return self.worker().run_once()

    def command(self, who: str, name: str, **fields: Any) -> Any:
        row = COMMANDS[name]
        cmd = row.model(actor=f"user:{who}", source="test", scope="company", **fields)
        counter = {"n": 100000}

        def rng(limit: int) -> int:
            counter["n"] += 1
            return counter["n"] % limit

        with use_services(
            adapters=lambda: {"fake-sms": self.sms, "fake-chat": self.chat},
            clock=self.clock,
            rng=rng,
        ):
            with open_uow(self.db) as uow:
                conn = uow.conn()
                require_command_access(conn, cmd)
                with cf.use_viewer(cf.viewer_for_actor(conn, cmd.actor)):
                    return row.handler(uow, cmd)

    def bind(self, who: str, adapter: FakeSms | FakeChat, address: str | None = None) -> str:
        """Prove an address: start, read the code from the outbox, confirm. The binding id."""
        import re

        sms = adapter is self.sms
        started = self.command(
            who,
            "StartBinding",
            address_kind="phone_e164" if sms else "chat_user_id",
            address=address or (SMS_A if sms else CHAT_A),
            adapter_instance=adapter.name,
        )
        code = re.search(r"[0-9]{6}", adapter.outbox[-1].message.body)
        assert code is not None
        self.command(who, "ConfirmBinding", code=code.group(0))
        adapter.outbox.clear()
        return str(started.stream_id)

    def punch(self, assignee: str | None, who: str = "uma", **more: Any) -> str:
        """Raise a punch item (the record id)."""
        return self.world.raise_item(who, assignee=assignee, area="A1", **more)

    def set(self, key: str, value: Any, layer: str = "company") -> None:
        with open_uow(self.db) as uow:
            set_setting(
                uow,
                key=key,
                layer=layer,
                value=value,
                actor="user:ada",
                source="test",
                reason="test",
                accept_risk=True,
            )

    def rows(self, sql: str, **params: Any) -> list[Any]:
        with open_uow(self.db, readonly=True) as uow:
            return list(uow.conn().execute(text(sql), params).all())

    def feed(self) -> list[str]:
        """The text of every post in the project feed, oldest first."""
        return [
            str(r.summary)
            for r in self.rows(
                "SELECT summary FROM cur_feed_items WHERE item_type = 'post' "
                "AND actor = 'svc:channel-notifier' ORDER BY seq"
            )
        ]

    def notices(self) -> list[Any]:
        return self.rows("SELECT * FROM ch_notice ORDER BY created_at, notice_id")


@pytest.fixture
def lab(
    db: DbTarget, clock: Clock, sms: FakeSms, chat: FakeChat, monkeypatch: pytest.MonkeyPatch
) -> Lab:
    world = World(db)
    world.people()
    for name in ("rgarcia", "pnair", "lchen", "mokafor"):
        world.person(name, ("user",))
    made = Lab(db, world, clock, sms, chat)
    real = resolver.value_of

    def value_of(conn: Connection, key: str, **kwargs: Any) -> Any:
        # api.public_base_url is a platform default only: the lab holds the value the line reads
        return made.base if key == service.KEY_PUBLIC_BASE_URL else real(conn, key, **kwargs)

    monkeypatch.setattr("tl_core.channels.notify.send.value_of", value_of)
    return made


@contextmanager
def clock_at(clock: Clock, moment: datetime) -> Iterator[None]:
    before = clock.now
    clock.set(moment)
    try:
        yield
    finally:
        clock.set(before)


def at(hour: int, minute: int = 0, day: int = 3, month: int = 3) -> datetime:
    """A Toronto wall time in March 2026 (before the DST change of the 8th: UTC minus 5)."""
    return datetime(2026, month, day, tzinfo=UTC) + timedelta(hours=hour + 5, minutes=minute)


# --- the end to end notice -----------------------------------------------------------------------


def test_a_punch_item_for_a_bound_assignee_sends_one_fixed_line_and_a_feed_line(lab: Lab) -> None:
    lab.bind("rgarcia", lab.sms)
    item = lab.punch("user:rgarcia", subject="Guard missing at the pump room")
    stats = lab.run()
    assert stats.raised == 1
    (sent,) = lab.sms.outbox
    key = lab.rows("SELECT key FROM cur_core_record WHERE id = :i", i=item)[0].key
    assert (
        sent.message.body
        == f"Throughline: punch item {key} needs you. {LINK}/web/p/P123/records/{key}"
    )
    assert sent.message.to is not None and sent.message.to.value == "+14165550101"
    (notice,) = lab.notices()
    assert (notice.state, notice.kind, notice.template_id, notice.units) == (
        "sent",
        "sms",
        "notice.blocking",
        1,
    )
    assert lab.feed() == [f"Blocking notice about punch item #{key} sent to user:rgarcia by sms."]
    assert lab.chat.outbox == []


# --- shared by the other files -------------------------------------------------------------------


def key_of(lab: Lab, record_id: str) -> str:
    return str(lab.rows("SELECT key FROM cur_core_record WHERE id = :i", i=record_id)[0].key)


def notify(lab: Lab, record_id: str, recipient: str, klass: str = "blocking", **more: Any) -> Any:
    """``send_notice`` for a record, in its own unit of work: the route (no worker, no event)."""
    from tl_core.channels.notify.templates import NOTICE_BLOCKING, NOTICE_SAFETY
    from tl_core.channels.service import NoticeRequest, send_notice

    row = lab.rows("SELECT key, scope, type FROM cur_core_record WHERE id = :i", i=record_id)[0]
    req = NoticeRequest(
        record_id=record_id,
        record_key=str(row.key),
        kind_word="punch item",
        scope=str(row.scope),
        klass=klass,  # type: ignore[arg-type]
        template_id=NOTICE_SAFETY if klass == "safety" else NOTICE_BLOCKING,
    )
    with open_uow(lab.db) as uow:
        return send_notice(uow, lab.env(), req, recipient, **more)
