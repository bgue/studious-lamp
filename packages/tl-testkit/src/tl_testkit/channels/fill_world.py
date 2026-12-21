"""The world of the form-fill tests (P2-SITEFORMS-S6, S7): the form-plan world, wired to the fill
and the keyed confirm handlers over the forms module's own catalog, ``forms.message.enabled`` on.

People: the permits world (``uma`` on the fake SMS, ``rob`` on the fake chat, ``pam``, ``sue``,
``dora``), and ``ada`` the administrator who publishes templates and distributes them. ``uma`` and
``rob`` are the audience of the forms ``distribute`` makes. A fill is read back from
``ch_form_fill`` with ``fill_row``. The clock moves only when a test says so.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest  # noqa: E402
from tl_core.channels.formfill import bind, bind_confirm  # noqa: E402
from tl_core.schema_provider import use_provider  # noqa: E402
from tl_core.settings import resolver  # noqa: E402
from tl_mod_forms import message_catalog  # noqa: E402

from tl_testkit.channels.formplan_world import (  # noqa: E402, I001
    CHAT_A,
    CHAT_B,
    PHONE_A,
    Clock,
    FakeRun,
    FormField,
    chat,
    clock,
    db,
    sms,
)
from tl_testkit.channels.stopwork_world import build_field  # noqa: E402
from tl_testkit.forms import forms_world  # noqa: E402

__all__ = [
    "CHAT_A",
    "CHAT_B",
    "PHONE_A",
    "Clock",
    "FillField",
    "chat",
    "clock",
    "db",
    "fill_field",
    "form_fields",
    "sms",
]


def form_fields() -> list[dict[str, Any]]:
    """One question of each kind a message can answer, and an optional photo (skipped)."""
    f = forms_world.field
    return [
        f("ok", "yes_no_na", text="Is the area clear?"),
        f("count", "number", text="How many crew?", min=0, max=99, unit="people"),
        f("colour", "choice", text="Which tag colour?", choices=["Red", "Green", "Blue"]),
        f("tools", "multi", text="Which tools?", choices=["Saw", "Drill", "Ladder"]),
        f("day", "date", text="What day?"),
        f("at", "time", text="What time?"),
        f("photo", "photo", text="Photo of the area?", required=False),
        f("note", "text", text="Anything else?", required=False),
    ]


#: The setting the link base is read from (the agent-path scan keeps this file off core's notify).
_PUBLIC_BASE_URL = "api.public_base_url"


class FillField(FormField):
    """The form-plan world, wired to the fill handlers and the forms catalog."""

    def form_handlers(self) -> dict[str, Any]:
        handlers = bind(message_catalog.catalog())
        confirm = bind_confirm(message_catalog.catalog())
        return {
            **super().form_handlers(),
            "form_verb": handlers.form_verb,
            "form_answer": handlers.form_answer,
            "form_confirm": confirm.form_confirm,
            "form_press": confirm.form_press,
        }

    # --- the forms ------------------------------------------------------------------------

    def forms(self) -> forms_world.World:
        return forms_world.World(self.lab.db)

    def template(
        self, code: str = "daily-prestart", fields: list[dict[str, Any]] | None = None, **more: Any
    ) -> str:
        more.setdefault("channels", ["web", "message"])
        return self.forms().template(form_code=code, fields=fields or form_fields(), **more)

    def distribute(self, code: str = "daily-prestart", **more: Any) -> str:
        day = (self.lab.clock.now - timedelta(days=1)).date().isoformat()
        base: dict[str, Any] = {
            "form_code": code,
            "audience": ["account:uma", "account:rob"],
            "cadence": "daily",
            "active_from": day,
            "heading": "Daily pre-start",
            "surfaces": ["web", "message"],
        }
        return str(self.forms().call("ada", "DistributeForm", **{**base, **more}).key)

    def ready(self, **more: Any) -> str:
        """A published message template and a distribution of it: the template id."""
        template = self.template()
        self.distribute(**more)
        return template

    # --- the fill -------------------------------------------------------------------------

    def fill_row(self, who: str = "uma") -> Any:
        rows = self.lab.rows(
            "SELECT * FROM ch_form_fill WHERE binding_id = :b", b=self.binding(who)
        )
        return rows[0] if rows else None

    def answered(self, who: str = "uma") -> dict[str, Any]:
        import json

        row = self.fill_row(who)
        return {} if row is None else {a["q"]: a["value"] for a in json.loads(row.answers_json)}

    def last(self, fake: Any = None) -> str:
        return self.bodies(fake or self.lab.sms)[-1]

    def draft_count(self) -> int:
        return len(self.events("Submission.DraftSaved"))


@pytest.fixture
def fill_field(
    db: Any,
    clock: Clock,
    sms: Any,
    chat: Any,
    monkeypatch: pytest.MonkeyPatch,
    request: pytest.FixtureRequest,
) -> Iterator[FillField]:
    built = build_field(db, clock, sms, chat, monkeypatch)
    real = resolver.value_of

    def value_of(conn: Any, key: str, **kwargs: Any) -> Any:  # the link base of the lab
        return built.lab.base if key == _PUBLIC_BASE_URL else real(conn, key, **kwargs)

    monkeypatch.setattr("tl_core.channels.formfill.lines.value_of", value_of)
    out = FillField(built.lab)
    out.run = FakeRun(provider=built.lab.world.provider)
    out.lab.set("forms.message.enabled", True)  # off by default: the tests of "off" turn it off
    if not getattr(request.module, "KEEP_DEFAULT_DAY_CAP", False):
        # the prompts of a fill count toward the day, so a long fill meets the other lines' cap
        out.lab.set("channel.notices.per_person_per_day", 100)
    with use_provider(built.lab.world.provider):  # the permit kinds in force (the keyed forms)
        yield out
