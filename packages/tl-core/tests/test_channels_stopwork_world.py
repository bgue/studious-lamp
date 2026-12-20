"""The world of the stop-work tests (P2-FIELD-S6b): the permits world, the two fakes, the inbox.

People (permits world): ``uma`` and ``rob`` are the senders (ordinary persons, so they hold the word
``permits.suspend`` as a person does); ``pam`` issued every permit; ``pam``, ``sue`` and ``dora``
hold ``permits.suspend`` as an explicit grant, so they are the notified parties. Bound: ``uma`` on
the fake SMS, ``rob`` on the fake chat, ``pam`` by SMS, ``sue`` by chat, ``dora`` by SMS. The clock
moves only when a test says so; nothing opens a network.
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import pytest  # noqa: E402
from sqlalchemy import text  # noqa: E402
from test_channels_inbound_world import (  # noqa: E402, I001
    CHAT_A,
    CHAT_B,
    PHONE_A,
    SMS_A,
    SMS_B,
    Clock,
    Inbox,
    Lab,
    chat,
    clock,
    db,
    sms,
)
from tl_adapters.db import open_uow  # noqa: E402
from tl_api.commands import TableCommandRunner  # noqa: E402
from tl_core.channels.grammar import Parsed  # noqa: E402
from tl_core.channels.inbound import (  # noqa: E402
    ACTION_CONFIRM,
    ACTION_DECLINE,
    By,
    InboundContext,
)
from tl_core.channels.notify.send import binding as bound_of  # noqa: E402
from tl_core.channels.stopwork import (  # noqa: E402
    handle_confirm,
    handle_decline,
    handle_halt,
    store,
)
from tl_core.channels.types import Address  # noqa: E402
from tl_mod_permits.handlers import common as common_handlers  # noqa: E402
from tl_mod_permits.handlers import permit as permit_handlers  # noqa: E402
from tl_testkit.permits.permit_world import World  # noqa: E402

__all__ = [
    "ACTION_CONFIRM",
    "ACTION_DECLINE",
    "CHAT_A",
    "CHAT_B",
    "HANDLERS",
    "build_field",
    "PHONE_A",
    "PHONE_B",
    "PHONE_C",
    "SMS_A",
    "SMS_B",
    "SMS_C",
    "Clock",
    "Field",
    "Lab",
    "chat",
    "clock",
    "db",
    "field",
    "sms",
]

SMS_C = "+1 416 555 0103"
PHONE_B = "+14165550102"
PHONE_C = "+14165550103"
AREA = "crane zone B"
#: What a test gives ``receive`` to run a stop-work: the three handlers and the real runner.
HANDLERS: dict[str, Any] = {
    "halt": handle_halt,
    "confirm": handle_confirm,
    "decline": handle_decline,
    "runner": TableCommandRunner(),
}


class Field(Inbox):
    """The inbox, wired to the stop-work handlers, and reads of the permits and the plan."""

    # --- texting as a person --------------------------------------------------------------

    def text(self, body: str, sender: str = PHONE_A, with_: Any = None, **kw: Any) -> Any:
        return self.sms(body, sender=sender, handlers={**HANDLERS, **(with_ or {})}, **kw)

    def ctext(self, body: str, sender: str = CHAT_B, with_: Any = None, **kw: Any) -> Any:
        return self.chat(body, sender=sender, handlers={**HANDLERS, **(with_ or {})}, **kw)

    def press(  # type: ignore[override]
        self, action_id: str, ref: str = "m-1", sender: str = CHAT_B, **handlers: Any
    ) -> Any:
        return super().press(action_id, ref, sender, **{**HANDLERS, **handlers})

    # --- permits and the plan ------------------------------------------------------------

    def permit(self, area: str = AREA, **more: Any) -> str:
        """An Active permit issued by ``pam`` (its id)."""
        permit = self.lab.world.active(area=area, **more)
        self.stamp(permit, self.lab.clock.now - timedelta(days=1))
        return permit

    def stamp(self, permit_id: str, when: datetime) -> None:
        """Put the permit's ``updated_at`` on the injected clock (the world writes wall time).

        The notices read the injected clock; the record's last change is compared with it, so a
        test moves the change onto that clock: before the notices (a new permit) or at a moment
        it chooses (``changed``)."""
        with open_uow(self.lab.db) as uow:
            uow.conn().execute(
                text("UPDATE cur_core_record SET updated_at = :t WHERE id = :i"),
                {"t": when.astimezone(UTC).isoformat(), "i": permit_id},
            )

    def changed(self, permit_id: str) -> None:
        """The permit was changed just now, as the injected clock sees it."""
        self.stamp(permit_id, self.lab.clock.now)

    def hidden_permit(self, area: str = "secret area") -> str:
        """An Active permit whose subject is a restricted record: only the cleared read it."""
        world = self.lab.world
        if not world.rows("SELECT 1 AS x FROM cur_account WHERE username = 'zed'"):
            for name in ("zed", "quinn"):  # cleared controllers: approve and issue what dora asks
                world.person(name, ("user", "document_controller"), grant="superuser")
        secret = world.hidden_record()
        permit = str(world.request("dora", for_record_id=secret, area=area))
        world.call("zed", "ApprovePermit", permit=permit)
        world.issue(permit, who="quinn")
        self.stamp(permit, self.lab.clock.now - timedelta(days=1))
        return permit

    def key(self, permit_id: str) -> str:
        return str(
            self.lab.rows("SELECT key FROM cur_core_record WHERE id = :i", i=permit_id)[0].key
        )

    def state(self, permit_id: str) -> str:
        return str(self.lab.world.state(permit_id))

    def suspended(self) -> list[Any]:
        return self.events("Permit.Suspended")

    def plan_row(self, binding_id: str) -> Any:
        rows = self.lab.rows("SELECT * FROM ch_session WHERE binding_id = :b", b=binding_id)
        return rows[0] if rows else None

    def binding(self, who: str) -> str:
        return str(
            self.lab.rows(
                "SELECT id FROM cur_channel_binding WHERE account = :a ORDER BY id", a=f"user:{who}"
            )[0].id
        )

    # --- what the fakes were handed ------------------------------------------------------

    def bodies(self, fake: Any) -> list[str]:
        return [e.message.body for e in fake.outbox]

    def echo_ref(self) -> str:
        """The provider ref of the last message the fake chat sent (the echo of ``rob``)."""
        return str(self.lab.chat.outbox[-1].receipt.provider_message_id)

    def clear(self) -> None:
        self.lab.sms.outbox.clear()
        self.lab.chat.outbox.clear()

    def sent(self) -> list[str]:
        """Every body handed to either fake, oldest first within each fake (SMS then chat)."""
        return self.bodies(self.lab.sms) + self.bodies(self.lab.chat)

    def safety(self) -> list[str]:
        return [b for b in self.sent() if "SAFETY" in b]

    def plan(self, who: str) -> Any:
        """The live plan of ``who``'s binding now (``store.live_plan``), or ``None``."""
        with open_uow(self.lab.db, readonly=True) as uow:
            return store.live_plan(uow.conn(), self.binding(who), self.lab.clock.now)

    def trace(self) -> list[tuple[str, str]]:
        """Wrap both fakes so the order of sends across them is kept: (adapter, body)."""
        log: list[tuple[str, str]] = []
        for fake in (self.lab.sms, self.lab.chat):
            real = fake.send

            def send(message: Any, real: Any = real, name: str = fake.adapter_name) -> Any:
                log.append((name, message.body))
                return real(message)

            fake.send = send  # type: ignore[method-assign]
        return log

    def call(self, which: str, who: str, parsed: Parsed, **ctx: Any) -> Any:
        """Call one handler directly for ``who``'s binding (no ``receive``), in its own unit."""
        binding_id = self.binding(who)
        handlers = {"halt": handle_halt, "confirm": handle_confirm, "decline": handle_decline}
        with open_uow(self.lab.db) as uow:
            conn = uow.conn()
            found = bound_of(conn, binding_id)
            assert found is not None
            account = str(
                conn.execute(
                    text("SELECT account FROM cur_channel_binding WHERE id = :i"), {"i": binding_id}
                ).scalar_one()
            )
            base: dict[str, Any] = {
                "env": self.env(**HANDLERS),
                "binding": found,
                "account": account,
                "address": Address(kind="phone_e164", value=PHONE_A),
                "message_id": "direct-1",
                "replay_id": "fake-sms:direct-1",
                "at": self.lab.clock.now,
                "focus": None,
                "interaction": None,
                "by": By(account, f"channel:{binding_id}", "channel:direct-1"),
            }
            return handlers[which](uow, InboundContext(**{**base, **ctx}), parsed)


def build_field(
    db: Any,
    clock: Clock,
    sms: Any,
    chat: Any,
    monkeypatch: pytest.MonkeyPatch,
    *,
    bind: bool = True,
) -> Field:
    """The world: people, the permit clock held at ``world.at``, the link base, and the bindings."""
    world = World(db)
    world.people()
    monkeypatch.setattr(permit_handlers, "now", lambda: world.at)
    monkeypatch.setattr(common_handlers, "now", lambda: world.at)
    from tl_core.channels.notify import send as service
    from tl_core.settings import resolver

    lab = Lab(db, world, clock, sms, chat)
    real = resolver.value_of

    def value_of(conn: Any, key: str, **kwargs: Any) -> Any:
        return lab.base if key == service.KEY_PUBLIC_BASE_URL else real(conn, key, **kwargs)

    monkeypatch.setattr("tl_core.channels.notify.send.value_of", value_of)
    if bind:
        lab.bind("uma", lab.sms, SMS_A)
        lab.bind("rob", lab.chat, CHAT_B)
        lab.bind("pam", lab.sms, SMS_B)
        lab.bind("sue", lab.chat, CHAT_A)
        lab.bind("dora", lab.sms, SMS_C)
    return Field(lab)


@pytest.fixture
def field(db: Any, clock: Clock, sms: Any, chat: Any, monkeypatch: pytest.MonkeyPatch) -> Field:
    return build_field(db, clock, sms, chat, monkeypatch)
