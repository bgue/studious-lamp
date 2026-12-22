"""The world of the form-plan tests (P2-SITEFORMS-S5): the stop-work world, wired to the keyed
confirm, with a fake form run in place of U4b2's.

``FakeRun`` is the callback a form's confirm would call: it runs one ``RequestPermit`` as the person
through ``act_form_command`` (the one gated door), or answers ``changed``,
``refused`` or raises, as a test says. ``review`` saves a plan for a person and gives back its
typed code and press id, as U4b2's review line will.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
from functools import partial
from typing import Any

import pytest  # noqa: E402
from tl_adapters.db import open_uow  # noqa: E402
from tl_core.channels.formplan import (  # noqa: E402
    FormOutcome,
    act_form_command,
    code,
    handle_press,
    handle_yes,
    store,
)
from tl_core.channels.grammar import Parsed  # noqa: E402
from tl_core.channels.inbound import (  # noqa: E402
    ACTION_FORM_BACK,
    ACTION_FORM_DROP,
    ACTION_FORM_SEND,
    By,
    InboundContext,
)
from tl_core.channels.types import Address  # noqa: E402
from tl_core.schema_provider import use_provider  # noqa: E402

from tl_testkit.channels.stopwork_world import (  # noqa: E402, I001
    CHAT_A,
    CHAT_B,
    HANDLERS,
    PHONE_A,
    Clock,
    Field,
    bound_of,
    build_field,
    chat,
    clock,
    db,
    sms,
)

__all__ = [
    "CHAT_A",
    "CHAT_B",
    "PHONE_A",
    "Clock",
    "FakeRun",
    "FormField",
    "Review",
    "chat",
    "clock",
    "db",
    "form_field",
    "sms",
]

DIGEST = "ab" * 32
LIFE = timedelta(minutes=30)
PERMIT_FIELDS: dict[str, Any] = {
    "permit_kind": "general",
    "area": "A1",
    "location_text": "Pump room",
    "work_description": "Weld repair, rack 12",
    "holder": "Uma",
    "needed_from": "2026-12-01",
    "needed_until": "2026-12-31",
    "scope": "project:P123",
}


@dataclass
class FakeRun:
    """What U4b2 will supply. ``mode``: ``sent`` runs one ``RequestPermit``; ``changed``,
    ``refused`` answer so; ``raise`` raises after nothing was written."""

    mode: str = "sent"
    #: The schema provider of the permits world (the kind pack in force), set by the fixture.
    provider: Any = None
    rereview: bool = False
    calls: list[tuple[str, str, str]] = field(default_factory=lambda: [])
    backs: list[str] = field(default_factory=lambda: [])
    drops: list[str] = field(default_factory=lambda: [])

    def __call__(self, uow: Any, ctx: InboundContext, plan: store.FormPlan) -> FormOutcome:
        self.calls.append((ctx.binding.id, plan.fill, ctx.message_id))
        if self.mode == "raise":
            raise RuntimeError("the run broke: secret text must never reach the sender")
        if self.mode == "refused":
            return FormOutcome("refused")
        if self.mode == "changed":
            return FormOutcome("changed", rereview=self.rereview)
        model = ctx.env.runner.model_of("RequestPermit")
        assert model is not None
        with use_provider(self.provider):
            done = act_form_command(
                uow,
                ctx,
                model.model_validate({"actor": ctx.account, "source": "form", **PERMIT_FIELDS}),
            )
        return FormOutcome("sent", key=done.key)

    def back(self, uow: Any, ctx: InboundContext, plan: store.FormPlan) -> None:
        self.backs.append(plan.fill)

    def drop(self, uow: Any, ctx: InboundContext, plan: store.FormPlan) -> None:
        self.drops.append(plan.fill)


@dataclass(frozen=True)
class Review:
    """A saved plan with the code and the press id its review line would carry."""

    plan: store.FormPlan
    typed: str
    press: str
    echo: str | None

    def send(self) -> str:
        return f"{ACTION_FORM_SEND}:{self.press}"

    def back(self) -> str:
        return f"{ACTION_FORM_BACK}:{self.press}"

    def drop(self) -> str:
        return f"{ACTION_FORM_DROP}:{self.press}"


class FormField(Field):
    """The stop-work field, with the form handlers wired to a ``FakeRun``."""

    run: FakeRun

    def form_handlers(self) -> dict[str, Any]:
        run = self.run
        return {
            "form_confirm": partial(handle_yes, run=run),
            "form_press": partial(handle_press, run=run, back=run.back, drop=run.drop),
        }

    def text(self, body: str, sender: str = PHONE_A, with_: Any = None, **kw: Any) -> Any:
        return super().text(body, sender, {**self.form_handlers(), **(with_ or {})}, **kw)

    def ctext(self, body: str, sender: str = CHAT_B, with_: Any = None, **kw: Any) -> Any:
        return super().ctext(body, sender, {**self.form_handlers(), **(with_ or {})}, **kw)

    def press(  # type: ignore[override]
        self, action_id: str, ref: str = "m-1", sender: str = CHAT_B, **handlers: Any
    ) -> Any:
        return super().press(action_id, ref, sender, **{**self.form_handlers(), **handlers})

    # --- the plan -------------------------------------------------------------------------

    def review(
        self, who: str = "uma", fill: str = "fill-1", echo: str | None = None, digest: str = DIGEST
    ) -> Review:
        """Save a form plan for ``who`` now (a new nonce); ``echo`` records the review's message."""
        binding_id = self.binding(who)
        now = self.lab.clock.now
        with open_uow(self.lab.db) as uow:
            conn = uow.conn()
            plan = store.save(conn, binding_id, fill, digest, now, LIFE)
            assert plan is not None
            if echo is not None:
                store.set_echo_ref(conn, plan, echo)
                plan = store.live(conn, binding_id, now) or plan
            key = code.server_key_of(conn, binding_id, now)
            assert key is not None
            args = (key, binding_id, fill, digest, plan.nonce)
            return Review(plan, code.typed_code(*args), code.press_id(*args), echo)

    def form_plan(self, who: str) -> store.FormPlan | None:
        with open_uow(self.lab.db, readonly=True) as uow:
            return store.live(uow.conn(), self.binding(who), self.lab.clock.now)

    def wrong_code(self, review: Review) -> str:
        return f"{(int(review.typed) + 1) % 10000:04d}"

    def tries_today(self, who: str) -> int:
        rows = self.lab.rows(
            "SELECT try_count FROM ch_form_try WHERE binding_id = :b", b=self.binding(who)
        )
        return int(rows[0].try_count) if rows else 0

    def attempts(self, who: str) -> int:
        row = self.plan_row(self.binding(who))
        return 0 if row is None else int(row.attempts)

    def direct(self, fn: Any, who: str, parsed: Parsed, **ctx: Any) -> Any:
        """Call a form handler for ``who``'s binding with no ``receive``, in its own unit."""
        binding_id = self.binding(who)
        with open_uow(self.lab.db) as uow:
            conn = uow.conn()
            found = bound_of(conn, binding_id)
            assert found is not None
            account = f"user:{who}"
            base: dict[str, Any] = {
                "env": self.env(**HANDLERS, **self.form_handlers()),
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
            return fn(uow, InboundContext(**{**base, **ctx}), parsed)


@pytest.fixture
def form_field(
    db: Any, clock: Clock, sms: Any, chat: Any, monkeypatch: pytest.MonkeyPatch
) -> FormField:
    built = build_field(db, clock, sms, chat, monkeypatch)
    out = FormField(built.lab)
    out.run = FakeRun(provider=built.lab.world.provider)
    return out
