"""Fixtures of the channel module tests.

The root conftest gives ``new_engine``, ``new_db`` and ``dialect`` (SQLite; Postgres under parity).
"""

from __future__ import annotations

import re
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, text
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core import confidentiality as cf
from tl_core.auth import accounts
from tl_core.auth.module_roles import require_command_access
from tl_core.auth.password import prepare_password
from tl_core.projection.record import RecordProjector
from tl_mod_channel.handlers.common import use_services
from tl_mod_channel.module import CHANNEL_COMMANDS
from tl_mod_channel.projectors import BindingProjector
from tl_testkit.channels.fake_chat import FakeChat
from tl_testkit.channels.fake_sms import FakeSms


@pytest.fixture
def engine(new_engine: Callable[[], Engine], dialect: str) -> Iterator[Engine]:
    """An empty database with the envelope table and every table of the channel module."""
    eng = new_engine()
    with eng.begin() as conn:
        for stmt in RecordProjector().ddl(dialect) + BindingProjector().ddl(dialect):
            conn.execute(text(stmt))
    yield eng


# --- the binding commands (P2-FIELD S2b): a ledger, people, the fakes, an injected clock --------
_HERE = str(Path(__file__).parent)
if _HERE not in sys.path:  # pytest runs in importlib mode: the helper module sits beside us
    sys.path.insert(0, _HERE)
from channel_support import SMS_A, Clock  # noqa: E402

PASSWORD = "correct horse battery"


@pytest.fixture
def db(new_db: Callable[[], DbTarget]) -> DbTarget:
    """An empty ledger of the adapter under test with every table of the platform's modules."""
    target = new_db()
    create_schema(target)
    return target


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def sms() -> FakeSms:
    return FakeSms()


@pytest.fixture
def chat() -> FakeChat:
    return FakeChat()


@pytest.fixture
def counter() -> Iterator[Callable[[int], int]]:
    """A random source that counts: 100001, 100002, ... (the codes of a test are known)."""
    state = {"n": 100000}

    def rng(limit: int) -> int:
        state["n"] += 1
        return state["n"] % limit

    yield rng


@pytest.fixture
def people(db: DbTarget) -> dict[str, str]:
    """``ada`` admin; ``rgarcia``, ``pnair``, ``lchen`` users; ``simu`` a sim; ``scout`` an agent.

    Each name maps to its actor text."""
    made = {
        "ada": ("person", ("admin",)),
        "rgarcia": ("person", ("user",)),
        "pnair": ("person", ("user",)),
        "lchen": ("person", ("user",)),
        "simu": ("sim", ("user",)),
        "scout": ("agent", ("user",)),
    }
    for name, (kind, roles) in made.items():
        with open_uow(db) as uow:
            accounts.create_account(
                uow,
                username=name,
                display_name=name.title(),
                kind=kind,  # type: ignore[arg-type]
                roles=list(roles),
                password=None if kind == "agent" else prepare_password(PASSWORD, username=name),
                by="svc:test",
            )
    return {
        name: ("agent:" if kind == "agent" else "user:") + name for name, (kind, _) in made.items()
    }


@pytest.fixture
def run(
    db: DbTarget,
    people: dict[str, str],
    clock: Clock,
    sms: FakeSms,
    chat: FakeChat,
    counter: Callable[[int], int],
) -> Iterator[Callable[..., Any]]:
    """``run(who, "StartBinding", ...)``: the access word first, then the handler as that person,
    one unit of work, as the dispatcher runs it. ``access=False`` skips the word (a handler's
    own refusals are then what answers)."""
    rows = {c.model.__name__: c for c in CHANNEL_COMMANDS}

    def call(who: str, name: str, *, access: bool = True, **fields: Any) -> Any:
        row = rows[name]
        cmd = row.model(actor=people[who], source="test", scope="company", **fields)
        with open_uow(db) as uow:
            conn = uow.conn()
            if access:
                require_command_access(conn, cmd)
            viewer = cf.viewer_for_actor(conn, cmd.actor)
            with cf.use_viewer(viewer):
                return row.handler(uow, cmd)

    adapters = {"fake-sms": sms, "fake-chat": chat}
    with use_services(adapters=lambda: adapters, clock=clock, rng=counter):
        yield call


@pytest.fixture
def sql(db: DbTarget) -> Callable[..., list[Any]]:
    """``sql("SELECT ...", name=value)``: rows read in their own unit of work."""

    def read(statement: str, **params: Any) -> list[Any]:
        with open_uow(db, readonly=True) as uow:
            return list(uow.conn().execute(text(statement), params).all())

    return read


@pytest.fixture
def code_of() -> Callable[[Any], str]:
    """``code_of(adapter)``: the six digits of the newest message in an adapter's outbox."""

    def find(adapter: Any) -> str:
        found = re.search(r"[0-9]{6}", adapter.outbox[-1].message.body)
        assert found is not None
        return found.group(0)

    return find


@pytest.fixture
def bind(run: Callable[..., Any], code_of: Callable[[Any], str]) -> Callable[..., str]:
    """``bind(who, adapter, address)``: start, then the right code; the binding's id."""

    def prove(who: str, adapter: Any, address: str = SMS_A) -> str:
        kind = "phone_e164" if adapter.name == "fake-sms" else "chat_user_id"
        started = run(
            who, "StartBinding", address_kind=kind, address=address, adapter_instance=adapter.name
        )
        run(who, "ConfirmBinding", code=code_of(adapter))
        return str(started.stream_id)

    return prove
