"""The shared world of the P2-FIELD demo drivers (P2-FIELD-T12): one process, the ledger in TL_DB,
two fakes made here (the outbox is process-local, D30), the app on a TestClient, an injected clock.

Each driver (``p2_field_demo_a`` now; T13 and T14 later) imports this module and nothing else of
the channel code. The world texts through ``tl_testkit.channels.inbox`` (the Sec-1 fence scans
``dev/**``): it never reaches the receive path itself. Read-only SQL goes through
``rows`` and ``one``; writes go through the JSON API, the web pages or the module handlers.
"""

from __future__ import annotations

import os
import random
import re
import secrets
from contextlib import ExitStack
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import text
from starlette.testclient import TestClient
from tl_adapters.backend import open_backend
from tl_adapters.db import as_target, open_uow
from tl_api.app import create_app
from tl_api.ratelimit import SourceLimiter
from tl_api.settings import ApiSettings
from tl_api.tokens import TokenStore
from tl_core import confidentiality as cf
from tl_core.auth import sessions
from tl_core.auth.module_roles import require_command_access
from tl_core.channels import limits
from tl_core.channels.notify import fanout
from tl_core.channels.notify.templates import NOTICE_BLOCKING, NOTICE_SAFETY
from tl_core.channels.notify.worker import NoticeStats, NoticeWorker
from tl_core.channels.service import NoticeEnv, NoticeRequest, send_notice
from tl_core.channels.types import Address
from tl_core.settings.service import set_setting
from tl_mod_channel.handlers.common import use_services
from tl_mod_channel.handlers.purge import purge_due
from tl_mod_channel.module import CHANNEL_COMMANDS
from tl_testkit.channels import inbox
from tl_testkit.channels.fake_chat import FakeChat
from tl_testkit.channels.fake_sms import FakeSms

PROJECT = "P200"
SCOPE = f"project:{PROJECT}"
COMPANY = "company"
BASE = "https://tl.demo.example"
ZONE = "America/Toronto"
BASE_HTTP = "http://127.0.0.1"
NUMBERS = {"rgarcia": "+14165550101", "lchen": "+14165550102"}
CHAT_IDS = {"pnair": "pn-2001", "lchen": "lc-2002", "mokafor": "mo-2003"}
DEFAULT_NOW = datetime(
    2026, 11, 6, 20, 0, tzinfo=UTC
)  # Friday 15:00 Toronto (EST), outside quiet hours
PLATFORM_FILE = Path(__file__).resolve().parents[2] / "schema" / "settings" / "platform.yaml"
BASE_ADDRESS = '  - key: api.public_base_url\n    type: string\n    default: ""\n'
COMMANDS = {c.model.__name__: c for c in CHANNEL_COMMANDS}
CODE = re.compile(r"[0-9]{6}")


class Clock:
    """The injected clock: it moves only when a driver says so (or a wait sleeps)."""

    def __init__(self, now: datetime = DEFAULT_NOW) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **delta: float) -> None:
        self.now += timedelta(**delta)

    def set(self, moment: datetime) -> None:
        self.now = moment


def _body(resp: Any) -> Any:
    try:
        return resp.json()
    except ValueError:
        return resp.text


class Api:
    """The JSON API as one person (a bearer token, in process)."""

    def __init__(self, app: Any, token: str) -> None:
        self.client = TestClient(app, base_url=BASE_HTTP)
        self.client.headers["Authorization"] = f"Bearer {token}"

    def get(self, path: str, **query: Any) -> tuple[int, Any]:
        resp = self.client.get(path, params=query)
        return resp.status_code, _body(resp)

    def command(self, name: str, scope: str = COMPANY, **fields: Any) -> tuple[int, Any]:
        resp = self.client.post(f"/commands/{name}", json={"scope": scope, **fields})
        return resp.status_code, _body(resp)

    def ok(self, name: str, scope: str = COMPANY, **fields: Any) -> Any:
        status, got = self.command(name, scope, **fields)
        if status != 200:
            raise AssertionError(f"{name}: answered {status} {str(got)[:200]}")
        return got


class Web:
    """A browser signed in as one person; the CSRF token is the one of that session's pages."""

    def __init__(self, app: Any) -> None:
        self.client = TestClient(app, base_url=BASE_HTTP, follow_redirects=False)
        self.csrf = ""

    def get(self, path: str) -> tuple[int, str]:
        resp = self.client.get(path)
        return resp.status_code, resp.text

    def post(self, path: str, **fields: Any) -> tuple[int, str, dict[str, str]]:
        resp = self.client.post(
            path, data={"csrf": self.csrf, **fields}, headers={"Origin": BASE_HTTP}
        )
        return resp.status_code, resp.text, dict(resp.headers)


class World:
    """The ledger, the two fakes, the services seam and the app, for one clause process."""

    def __init__(self) -> None:
        os.environ["TL_WEB"] = "on"
        workdir = Path(os.environ["P2_FIELD_WORKDIR"])
        shipped = PLATFORM_FILE.read_text(encoding="utf-8")
        if shipped.count(BASE_ADDRESS) != 1:
            raise AssertionError("the base-address entry is not where expected")
        scratch = (
            workdir / "platform-web.yaml"
        )  # the link base: a scratch copy, read before any setting
        scratch.write_text(
            shipped.replace(
                BASE_ADDRESS, BASE_ADDRESS.replace('default: ""', f'default: "{BASE}"')
            ),
            "utf-8",
        )
        os.environ["TL_SETTINGS_PLATFORM_FILE"] = str(scratch)
        self.password = os.environ["P2_FIELD_PASSWORD"]
        self.target = as_target(os.environ["TL_DB"])
        self.backend = open_backend(self.target)
        self.run = secrets.token_hex(
            4
        )  # inbound message ids are unique per World (replay rows persist)
        self.seq = 0
        self.clock = Clock()
        self.sms = FakeSms(clock=self.clock)
        self.chat = FakeChat(clock=self.clock)
        self.waits: list[float] = []
        self._stack = ExitStack()
        adapters = {"fake-sms": self.sms, "fake-chat": self.chat}
        rng = random.Random(2026).randrange
        self._stack.enter_context(
            use_services(adapters=lambda: adapters, clock=self.clock, rng=rng)
        )
        settings = ApiSettings.from_env()
        self.app = create_app(
            self.backend,
            settings=settings,
            tokens=TokenStore(settings.tokens_path),
            source_limiter=SourceLimiter(10_000),
        )
        self.receive_env = inbox.receive_env(
            lambda **kw: open_uow(self.target, **kw), self.notice_env()
        )
        self._apis: dict[str, Api] = {}
        self._webs: dict[str, Web] = {}

    def close(self) -> None:
        self._stack.close()
        self.backend.close()

    # --- reads -----------------------------------------------------------------------------------

    def rows(self, sql: str, **params: Any) -> list[dict[str, Any]]:
        with self.backend(True) as uow:
            return [dict(r._mapping) for r in uow.conn().execute(text(sql), params).all()]

    def one(self, sql: str, **params: Any) -> dict[str, Any]:
        found = self.rows(sql, **params)
        if not found:
            raise AssertionError(f"no row for {sql} {params}")
        return found[0]

    def scalar(self, sql: str, **params: Any) -> Any:
        return next(iter(self.one(sql, **params).values()))

    def feed(self) -> list[str]:
        """Summaries of the notifier's feed posts, oldest first."""
        return [
            str(r["summary"])
            for r in self.rows(
                "SELECT summary FROM cur_feed_items WHERE item_type = 'post' "
                "AND actor = 'svc:channel-notifier' ORDER BY seq"
            )
        ]

    def permits(self) -> list[tuple[str, str]]:
        """(record id, key) of the two crane zone B permits, ordered by key."""
        sql = (
            "SELECT r.id AS id, r.key AS key FROM cur_core_record r "
            "JOIN cur_permits_permit p ON p.id = r.id WHERE p.area = :a ORDER BY r.key"
        )
        return [(str(r["id"]), str(r["key"])) for r in self.rows(sql, a="crane zone B")]

    def lines(self, adapter: str, to: str | None = None, since: int = 0) -> list[str]:
        """Bodies of the fake's outbox from index ``since``, to one address value when given."""
        fake = self.sms if adapter == "fake-sms" else self.chat
        return [
            e.message.body
            for e in fake.outbox[since:]
            if to is None or (e.message.to is not None and e.message.to.value == to)
        ]

    def segments(self, body: str) -> int:
        return limits.segments(body, "sms")

    # --- people and commands ---------------------------------------------------------------------

    def api(self, person: str) -> Api:
        if person not in self._apis:
            token = sessions.sign_in(self.backend, username=person, password=self.password)[1]
            self._apis[person] = Api(self.app, token)
        return self._apis[person]

    def web(self, person: str) -> Web:
        if person not in self._webs:
            web = Web(self.app)
            resp = web.client.post(
                "/web/sign-in",
                data={"username": person, "password": self.password},
                headers={"Origin": BASE_HTTP},
            )
            token = resp.headers.get("set-cookie", "").split(";")[0].partition("=")[2]
            check(
                resp.status_code == 303 and token != "", f"the {person} sign-in: {resp.status_code}"
            )
            web.client.headers["Cookie"] = f"tl_session={token}"
            _, page = web.get("/web/me/channels")
            found = re.search(r'name="csrf" value="([^"]+)"|csrf-token" content="([^"]+)"', page)
            check(found is not None, f"the channels page of {person} carries a CSRF token")
            web.csrf = next(g for g in found.groups() if g)  # type: ignore[union-attr]
            self._webs[person] = web
        return self._webs[person]

    def module_command(self, actor: str, name: str, **fields: Any) -> Any:
        """A channel module command as ``actor`` (any actor text); a refusal propagates."""
        row = COMMANDS[name]
        cmd = row.model(actor=actor, source="demo", scope=COMPANY, **fields)
        with open_uow(self.target) as uow:
            conn = uow.conn()
            require_command_access(conn, cmd)
            with cf.use_viewer(cf.viewer_for_actor(conn, cmd.actor)):
                return row.handler(uow, cmd)

    def ensure_bound(self, person: str, adapter: str, address: str | None = None) -> str:
        """The active (or notices-only) binding of the person on the adapter; made when none."""
        live = self.rows(
            "SELECT id FROM cur_channel_binding WHERE account = :a AND adapter = :d "
            "AND state IN ('active', 'notices_only') ORDER BY id",
            a=f"user:{person}",
            d=adapter,
        )
        if live:
            return str(live[0]["id"])
        sms = adapter == "fake-sms"
        fake = self.sms if sms else self.chat
        who = self.api(person)
        made = who.ok(
            "StartBinding",
            address_kind="phone_e164" if sms else "chat_user_id",
            address=address or (NUMBERS if sms else CHAT_IDS)[person],
            adapter_instance=adapter,
        )
        code = CODE.search(fake.outbox[-1].message.body)
        if code is None:
            raise AssertionError(f"no code reached the {adapter} outbox for {person}")
        who.ok("ConfirmBinding", code=code.group(0))
        return str(made["stream_id"])

    def quiet_outboxes(self) -> None:
        self.sms.outbox.clear()
        self.chat.outbox.clear()

    def raise_punch(
        self, assignee: str, by: str = "hsato", subject: str = "Guard missing"
    ) -> tuple[str, str]:
        """A punch item raised by ``by``; (record id, key)."""
        made = self.api(by).ok(
            "RaisePunchItem", scope=SCOPE, subject=subject, area="Level 2", assignee=assignee
        )
        rid = str(made["stream_id"])
        return rid, str(self.one("SELECT key FROM cur_core_record WHERE id = :i", i=rid)["key"])

    def set_setting(self, key: str, value: Any, layer: str = COMPANY) -> None:
        with open_uow(self.target) as uow:
            set_setting(
                uow, key=key, layer=layer, value=value, actor="user:mokafor", source="demo",
                reason="demo", accept_risk=True,
            )  # fmt: skip

    def enable_threads(self) -> None:
        self.set_setting("threads.enabled", True)
        self.set_setting("threads.enabled_types", ["quality.PunchItem"])

    # --- notices ---------------------------------------------------------------------------------

    def notice_env(self) -> NoticeEnv:
        def sleep(seconds: float) -> None:
            self.waits.append(seconds)
            self.clock.advance(seconds=seconds)

        adapters = {"fake-sms": self.sms, "fake-chat": self.chat}
        return NoticeEnv(adapters=adapters, clock=self.clock, sleep=sleep, zone_of=lambda _: ZONE)

    def worker(self) -> NoticeWorker:
        return NoticeWorker(
            lambda **kw: open_uow(self.target, **kw), self.notice_env(), purge=purge_due
        )

    def work(self) -> NoticeStats:
        """Run the worker until it has read every event after the cursor (raised adds up)."""
        worker = self.worker()
        stats = worker.run_once(clock=self.clock)
        raised = stats.raised
        while stats.read > 0:
            stats = worker.run_once(clock=self.clock)
            raised += stats.raised
        return replace(stats, raised=raised)

    def notify(self, record_id: str, recipient: str, klass: str = "blocking") -> Any:
        """``send_notice`` for a record in its own unit of work (the route; no worker)."""
        row = self.one("SELECT key, scope FROM cur_core_record WHERE id = :i", i=record_id)
        safety = klass == "safety"
        req = NoticeRequest(
            record_id=record_id,
            record_key=str(row["key"]),
            kind_word="punch item",
            scope=str(row["scope"]),
            klass=klass,  # type: ignore[arg-type]
            template_id=NOTICE_SAFETY if safety else NOTICE_BLOCKING,
        )
        with open_uow(self.target) as uow:
            return send_notice(uow, self.notice_env(), req, recipient)

    def safety(self, permit_ids: list[str], actor: str) -> Any:
        with open_uow(self.target) as uow:
            return fanout.safety(uow, self.notice_env(), permit_ids, actor)

    # --- texts in --------------------------------------------------------------------------------

    def inbound(
        self, adapter: str, sender: str, text_: str, *, message_id: str | None = None
    ) -> Any:
        """A text from ``sender`` (a phone number or a chat id) through ``receive``; its answer."""
        self.seq += 1
        mid = message_id or f"{self.run}-{self.seq:04d}"
        fake = self.sms if adapter == "fake-sms" else self.chat
        request = inbox.message_request(fake, sender, text_, provider_message_id=mid)
        return inbox.deliver(self.receive_env, adapter, request)

    def press(self, sender: str, ref: str, action_id: str) -> Any:
        """A button press on the chat message ``ref``; its answer.

        The press carries a provider message id unique to this World: the fake's own counter
        restarts at ``in-1`` in each clause process, and the ledger's replay rows outlive a
        process, so a second clause's first press would be taken for a replay and left unanswered.
        """
        self.seq += 1
        request = self.chat.request_for_press(
            Address(kind="chat_user_id", value=sender),
            ref,
            action_id,
            provider_message_id=f"{self.run}-{self.seq:04d}",
        )
        return inbox.deliver(self.receive_env, "fake-chat", request)


def check(cond: bool, text_: str) -> None:
    """Print ``ok <text>`` for a passed check; raise ``AssertionError`` with the text otherwise."""
    if not cond:
        raise AssertionError(text_)
    print(f"ok {text_}")
