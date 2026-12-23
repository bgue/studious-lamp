"""``act_as_person`` (P2-FIELD-S6a, Sec-8): the one gated path that runs a command as a person.

Real bindings are made with the channel commands on the fake adapters; the runner is the API's
command table (the test may import it, ``act.py`` may not).
"""

from __future__ import annotations

import ast
import hashlib
import itertools
import re
import threading
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_api.commands import command_runner
from tl_core import confidentiality as cf
from tl_core.auth import accounts
from tl_core.auth.password import prepare_password
from tl_core.auth.queries import find_account
from tl_core.channels import act as act_module
from tl_core.channels.act import (
    MESSAGE_FILL_COMMANDS,
    REFUSALS,
    ActAsPersonRefused,
    act_as_person,
    message_fill_allowed,
)
from tl_core.integration.errors import CommandAccessError
from tl_core.integration.rules.service import CreateRule
from tl_core.intent import Intent
from tl_core.services.commands import Command, CreateRecord, UpdateRecord
from tl_core.services.errors import ReservedIdentifierError
from tl_core.services.reserved import refuse_reserved
from tl_mod_channel.handlers.common import use_services
from tl_mod_channel.module import CHANNEL_COMMANDS
from tl_mod_channel.optout import apply_opt_out
from tl_testkit.channels.fake_sms import FakeSms

NOW = datetime(2026, 3, 2, 15, 0, tzinfo=UTC)
SMS = "+1 416 555 0101"
PASSWORD = "correct horse battery"
ALLOWED: frozenset[type[Command]] = frozenset({CreateRecord})
ROOT = Path(__file__).resolve().parents[3]
RUNNER = command_runner()


class Clock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def db(new_db: Callable[[], DbTarget]) -> DbTarget:
    target = new_db()
    create_schema(target)
    return target


@pytest.fixture
def people(db: DbTarget) -> dict[str, str]:
    """``ada`` admin; ``rgarcia``, ``pnair`` users; ``simu`` a sim; ``scout`` an agent."""
    made = {
        "ada": ("person", ("admin",)),
        "rgarcia": ("person", ("user",)),
        "pnair": ("person", ("user",)),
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
    return {n: ("agent:" if k == "agent" else "user:") + n for n, (k, _) in made.items()}


@pytest.fixture
def sms() -> FakeSms:
    return FakeSms()


@pytest.fixture
def run(
    db: DbTarget, people: dict[str, str], clock: Clock, sms: FakeSms
) -> Iterator[Callable[..., Any]]:
    """``run(who, "OptOut", ...)``: a channel command as that person, one unit of work."""
    rows = {c.model.__name__: c for c in CHANNEL_COMMANDS}
    state = {"n": 100000}

    def rng(limit: int) -> int:
        state["n"] += 1
        return state["n"] % limit

    def call(who: str, name: str, **fields: Any) -> Any:
        row = rows[name]
        cmd = row.model(actor=people[who], source="test", scope="company", **fields)
        with open_uow(db) as uow:
            with cf.use_viewer(cf.viewer_for_actor(uow.conn(), cmd.actor)):
                return row.handler(uow, cmd)

    with use_services(adapters=lambda: {"fake-sms": sms}, clock=clock, rng=rng):
        yield call


@pytest.fixture
def bind(run: Callable[..., Any], sms: FakeSms) -> Callable[..., str]:
    def prove(who: str, address: str = SMS) -> str:
        started = run(
            who,
            "StartBinding",
            address_kind="phone_e164",
            address=address,
            adapter_instance="fake-sms",
        )
        found = re.search(r"[0-9]{6}", sms.outbox[-1].message.body)
        assert found is not None
        run(who, "ConfirmBinding", code=found.group(0))
        return str(started.stream_id)

    return prove


def fingerprint(db: DbTarget) -> tuple[int, str]:
    """The ledger's length and one digest over every event's hash."""
    with open_uow(db, readonly=True) as uow:
        rows = uow.conn().execute(text("SELECT hash FROM events ORDER BY seq")).all()
    return len(rows), hashlib.sha256("".join(str(r.hash) for r in rows).encode()).hexdigest()


_KEYS = itertools.count(1)


def create(**over: Any) -> CreateRecord:
    base: dict[str, Any] = {
        "key": f"T-{next(_KEYS):04d}",
        "actor": "user:someone-else",
        "source": "cli",
        "scope": "company",
        "correlation_id": "mine",
        "idempotency_key": "client-key",
        "record_type": "core.Record",
        "title": "Raised by text",
    }
    return CreateRecord(**{**base, **over})


def act_in(uow: Any, binding: str, cmd: Command | None = None, **over: Any) -> Any:
    kwargs: dict[str, Any] = {
        "message_id": "m-1",
        "clock": lambda: NOW,
        "runner": RUNNER,
        "allowed": ALLOWED,
    }
    return act_as_person(uow, binding, cmd or create(), **{**kwargs, **over})


def act(db: DbTarget, binding: str, cmd: Command | None = None, **over: Any) -> Any:
    with open_uow(db) as uow:
        return act_in(uow, binding, cmd, **over)


def refused(db: DbTarget, binding: str, reason: str, **over: Any) -> None:
    """The act is refused with ``reason``; the unit then COMMITS (the refusal is caught inside the
    block), and the ledger (length and hash) is as it was: a refusal wrote nothing."""
    before = fingerprint(db)
    with open_uow(db) as uow:
        with pytest.raises(ActAsPersonRefused) as raised:
            act_in(uow, binding, **over)
    assert raised.value.reason == reason
    assert str(raised.value) == REFUSALS[raised.value.reason]  # type: ignore[index]
    assert fingerprint(db) == before


# --- it runs as the person, with the two ids -----------------------------------------------------


def test_the_command_runs_as_exactly_the_person_with_the_two_ids(
    db: DbTarget, bind: Callable[..., str], sms: FakeSms
) -> None:
    binding = bind("rgarcia")
    done = act(db, binding)
    assert done.stream_id
    with open_uow(db, readonly=True) as uow:
        row = (
            uow.conn()
            .execute(
                text(
                    "SELECT actor, source, correlation_id FROM events "
                    "WHERE stream_id = :s AND event_type = 'Record.Created'"
                ),
                {"s": done.stream_id},
            )
            .one()
        )
    assert (row.actor, row.source, row.correlation_id) == (
        "user:rgarcia",
        f"channel:{binding}",
        "channel:m-1",
    )


def test_what_the_caller_put_on_the_command_is_never_run(
    db: DbTarget, bind: Callable[..., str]
) -> None:
    binding = bind("rgarcia")
    sent = create(actor="user:ada", source="channel:other", correlation_id="x")
    done = act(db, binding, sent)
    assert done.events[0].actor == "user:rgarcia"
    assert sent.actor == "user:ada"  # the caller's own object is not changed
    with open_uow(db, readonly=True) as uow:
        keys = uow.conn().execute(text("SELECT count(*) FROM events WHERE actor = 'user:ada'"))
        assert keys.scalar_one() == 0


def test_the_callers_causation_intent_and_key_are_dropped_and_a_text_may_set_channel_ids(
    db: DbTarget, bind: Callable[..., str]
) -> None:
    binding = bind("rgarcia")
    sent = create(causation_id="chain-of-the-caller", intent=Intent(why="the caller's reason"))
    done = act(db, binding, sent)
    with open_uow(db, readonly=True) as uow:
        row = (
            uow.conn()
            .execute(
                text(
                    "SELECT causation_id, intent FROM events "
                    "WHERE stream_id = :s AND event_type = 'Record.Created'"
                ),
                {"s": done.stream_id},
            )
            .one()
        )
    assert row.causation_id is None
    # the runner never reads ``intent`` (the API door does), so look at what it is handed
    seen: list[Command] = []

    class Spy:
        def run(self, uow: Any, command: Command) -> Any:
            seen.append(command)
            return RUNNER.run(uow, command)

    act(db, binding, create(causation_id="c", intent=Intent(why="r")), runner=Spy())
    (handed,) = seen
    assert (handed.causation_id, handed.intent, handed.idempotency_key) == (None, None, None)
    # F1: a client may not carry the channel correlation or source; the text's own run may
    for client in (create(correlation_id="channel:m-1"), create(source=f"channel:{binding}")):
        with pytest.raises(ReservedIdentifierError):
            refuse_reserved(client)
    with open_uow(db, readonly=True) as uow:
        made = uow.conn().execute(
            text("SELECT correlation_id FROM events WHERE stream_id = :s"), {"s": done.stream_id}
        )
        assert {str(r.correlation_id) for r in made} == {"channel:m-1"}  # it ran, and was allowed


def test_a_person_without_the_command_access_is_refused_by_the_command(
    db: DbTarget, bind: Callable[..., str]
) -> None:
    binding = bind("rgarcia")
    rule = CreateRule.model_construct(  # an admin command; the person holds only ``user``
        actor="x", source="x", scope="company", name="r"
    )
    before = fingerprint(db)
    with pytest.raises(CommandAccessError):
        act(db, binding, rule, allowed=frozenset({CreateRule}))
    assert fingerprint(db) == before
    with open_uow(db, readonly=True) as uow:  # and the person's own account is what decided
        assert find_account(uow.conn(), username="rgarcia").roles == ["user"]  # type: ignore[union-attr]


# --- the closed refusals leave the ledger as it was ----------------------------------------------


def test_an_ended_binding_is_refused(
    db: DbTarget, bind: Callable[..., str], run: Callable[..., Any]
) -> None:
    binding = bind("rgarcia")
    run("rgarcia", "EndBinding", binding_id=binding)
    refused(db, binding, "binding_state")


def test_a_notices_only_binding_is_refused(
    db: DbTarget, bind: Callable[..., str], run: Callable[..., Any]
) -> None:
    binding = bind("rgarcia")
    run("rgarcia", "SetNoticesOnly", binding_id=binding)
    refused(db, binding, "binding_state")


def test_a_pending_binding_is_refused(db: DbTarget, run: Callable[..., Any]) -> None:
    started = run(
        "rgarcia",
        "StartBinding",
        address_kind="phone_e164",
        address=SMS,
        adapter_instance="fake-sms",
    )
    refused(db, str(started.stream_id), "binding_state")


def test_an_unknown_binding_and_a_junk_id_are_refused_alike(db: DbTarget) -> None:
    refused(db, "01J9Z6Q4W3X2Y1V0T9S8R7Q6B1", "binding_state")
    refused(db, "no such binding\x00", "binding_state")


def test_an_opted_out_binding_is_refused_and_an_opt_in_restores_it(
    db: DbTarget, bind: Callable[..., str], run: Callable[..., Any]
) -> None:
    binding = bind("rgarcia")
    run("rgarcia", "OptOut", binding_id=binding)
    refused(db, binding, "opted_out")
    run("rgarcia", "OptIn", binding_id=binding)
    assert act(db, binding).stream_id


def test_a_disabled_account_is_refused_and_enabled_again_acts(
    db: DbTarget, bind: Callable[..., str]
) -> None:
    binding = bind("rgarcia")
    with open_uow(db) as uow:
        found = find_account(uow.conn(), username="rgarcia")
        assert found is not None
        accounts.disable(uow, account_id=found.account_id, by="svc:test", reason="test")
    refused(db, binding, "account_disabled")
    with open_uow(db) as uow:
        accounts.enable(uow, account_id=found.account_id, by="svc:test", reason="test")
    assert act(db, binding).stream_id


@pytest.mark.parametrize(
    ("account_text", "reason"),
    [
        ("agent:scout", "account_kind"),  # an agent account
        ("user:scout", "account_kind"),  # the agent's name under the person prefix
        ("user:simu", "account_kind"),  # a sim account
        ("sim:simu", "account_kind"),
        ("agent:rgarcia", "account_kind"),  # a person's name under the agent prefix
        ("user:", "account_kind"),
        ("user:nobody", "account_disabled"),  # no such account
        ("user:RGarcia", "account_disabled"),  # a normalised twin of a real name is not exact
    ],
)
def test_an_agent_a_sim_or_an_unknown_account_is_refused(
    db: DbTarget, bind: Callable[..., str], account_text: str, reason: str
) -> None:
    binding = bind("rgarcia")
    with open_uow(db) as uow:  # a test-only edit of the projection: bind refuses these accounts
        uow.conn().execute(
            text("UPDATE cur_channel_binding SET account = :a WHERE id = :i"),
            {"a": account_text, "i": binding},
        )
    refused(db, binding, reason)


def test_a_command_the_caller_did_not_list_is_refused_even_as_a_subclass(
    db: DbTarget, bind: Callable[..., str]
) -> None:
    binding = bind("rgarcia")
    other = UpdateRecord(
        actor="x", source="x", scope="company", stream_id="s", expected_version=1, changes={}
    )
    refused(db, binding, "not_allowed", cmd=other)
    refused(db, binding, "not_allowed", allowed=frozenset())

    class Sub(CreateRecord):
        pass

    refused(db, binding, "not_allowed", cmd=Sub(**create().model_dump()))
    # the list is checked before anything is read: a dead binding answers not_allowed too
    refused(db, "no-such-binding", "not_allowed", allowed=frozenset())


# --- the closed list of a form's confirm (P2-SITEFORMS-S5; ADR-0080 d9) -----------------------

OUTSIDE_THE_LIST = (
    "IssuePermit",
    "ApprovePermit",
    "ClosePermit",
    "RevalidatePermit",
    "SuspendPermit",
    "DistributeForm",
    "PublishFormTemplate",
)


def test_the_message_fill_list_is_exactly_these_five_names_in_order() -> None:
    assert MESSAGE_FILL_COMMANDS == (
        "SubmitForm",
        "SaveFormDraft",
        "RequestPermit",
        "SignOnPermit",
        "HandBackPermit",
    )
    assert not set(MESSAGE_FILL_COMMANDS) & set(OUTSIDE_THE_LIST)


def test_the_allowed_set_is_the_runners_models_of_those_names_and_no_others() -> None:
    allowed = message_fill_allowed(RUNNER)
    assert {m.__name__ for m in allowed} <= set(MESSAGE_FILL_COMMANDS)
    assert allowed == frozenset(
        m for n in MESSAGE_FILL_COMMANDS if (m := RUNNER.model_of(n)) is not None
    )
    for name in OUTSIDE_THE_LIST:
        model = RUNNER.model_of(name)
        assert model is None or model not in allowed, name

    class Unknown:  # a runner that knows none of them allows none
        def model_of(self, name: str) -> None:
            return None

    assert message_fill_allowed(Unknown()) == frozenset()  # type: ignore[arg-type]


@pytest.mark.parametrize("name", OUTSIDE_THE_LIST)
def test_a_command_outside_the_list_is_refused_not_allowed_and_writes_nothing(
    db: DbTarget, bind: Callable[..., str], name: str
) -> None:
    binding = bind("rgarcia")
    real = RUNNER.model_of(name)
    stand_in = real or type(name, (Command,), {})
    fields: dict[str, Any] = {"actor": "x", "source": "x", "scope": "company"}
    cmd = stand_in.model_construct(**fields)
    assert type(cmd).__name__ == name
    refused(db, binding, "not_allowed", cmd=cmd, allowed=message_fill_allowed(RUNNER))


def test_a_bad_message_id_is_a_caller_error_and_writes_nothing(
    db: DbTarget, bind: Callable[..., str]
) -> None:
    binding = bind("rgarcia")
    before = fingerprint(db)
    for bad in ("", "has space", "x" * 129, "\u00e9", "line\nbreak"):
        with pytest.raises(ValueError):
            act(db, binding, message_id=bad)
    assert fingerprint(db) == before


# --- the cool-off hook (tier B; no tier B act exists, so a fake tier proves the mechanics) -------


def test_tier_a_never_waits_and_tier_b_waits_out_the_cooloff(
    db: DbTarget, bind: Callable[..., str]
) -> None:
    binding = bind("rgarcia")
    ends = NOW + timedelta(hours=24)
    hook: Callable[[Any, str], datetime | None] = lambda uow, b: ends  # noqa: E731
    assert act(db, binding, cooloff_ends=hook).stream_id  # tier A: the hook is not even asked
    refused(db, binding, "cooloff", tier="B", cooloff_ends=hook)
    refused(db, binding, "cooloff", tier="B", cooloff_ends=hook, clock=lambda: ends - timedelta(1))
    assert act(db, binding, tier="B", cooloff_ends=hook, clock=lambda: ends).stream_id
    assert act(db, binding, tier="B", cooloff_ends=lambda uow, b: None).stream_id


@pytest.mark.parametrize("tier", ["C", "b", "a", "", None, "AB", 1])
def test_any_tier_but_exactly_a_or_b_is_refused_as_cooloff(
    db: DbTarget, bind: Callable[..., str], tier: Any
) -> None:
    binding = bind("rgarcia")
    refused(db, binding, "cooloff", tier=tier)
    refused(db, binding, "cooloff", tier=tier, cooloff_ends=lambda uow, b: None)


def test_tier_b_with_no_cooloff_rule_is_refused(db: DbTarget, bind: Callable[..., str]) -> None:
    refused(db, bind("rgarcia"), "cooloff", tier="B")


# --- state is read again in the unit the command runs in -----------------------------------------


def test_an_opt_out_made_earlier_in_the_same_unit_is_seen(
    db: DbTarget, bind: Callable[..., str], run: Callable[..., Any]
) -> None:
    binding = bind("rgarcia")
    with open_uow(db) as uow:
        apply_opt_out(uow, binding, "word", _Acts("user:rgarcia"))  # not committed yet
        with pytest.raises(ActAsPersonRefused) as raised:
            act_as_person(
                uow,
                binding,
                create(),
                message_id="m",
                clock=lambda: NOW,
                runner=RUNNER,
                allowed=ALLOWED,
            )
        assert raised.value.reason == "opted_out"


def test_a_unit_that_opens_after_the_opt_out_commits_refuses(
    db: DbTarget, bind: Callable[..., str], run: Callable[..., Any]
) -> None:
    binding = bind("rgarcia")
    with open_uow(db) as first:  # opened while the binding is active
        assert act_as_person(
            first,
            binding,
            create(),
            message_id="m-1",
            clock=lambda: NOW,
            runner=RUNNER,
            allowed=ALLOWED,
        ).stream_id
    run("rgarcia", "OptOut", binding_id=binding)
    refused(db, binding, "opted_out", message_id="m-2")


def test_two_units_racing_an_opt_out_agree_on_one_order(
    db: DbTarget, bind: Callable[..., str]
) -> None:
    """The act and the opt-out race; the writer lock gives them an order and the act obeys it."""
    binding = bind("rgarcia")
    outcome: dict[str, Any] = {}
    go = threading.Barrier(2)

    def acting() -> None:
        go.wait()
        with open_uow(db) as uow:
            try:
                outcome["act"] = act_in(uow, binding).stream_id
            except ActAsPersonRefused as exc:
                outcome["act"] = exc.reason

    def opting_out() -> None:
        go.wait()
        with open_uow(db) as uow:
            apply_opt_out(uow, binding, "word", _Acts("user:rgarcia"))

    threads = [threading.Thread(target=acting), threading.Thread(target=opting_out)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(30)
    assert not any(t.is_alive() for t in threads)
    with open_uow(db, readonly=True) as uow:
        seqs = {
            str(r.event_type): int(r.seq)
            for r in uow.conn().execute(
                text(
                    "SELECT event_type, seq FROM events WHERE event_type = 'Binding.OptedOut' "
                    "OR (event_type = 'Record.Created' AND source LIKE 'channel:%')"
                ),
            )
        }
    assert "Binding.OptedOut" in seqs
    if outcome["act"] == "opted_out":  # the act read the opt-out: nothing was run
        assert "Record.Created" not in seqs
    else:  # the act came first: its event precedes the opt-out and nothing follows it
        assert seqs["Record.Created"] < seqs["Binding.OptedOut"]
    refused(db, binding, "opted_out", message_id="after")


class _Acts:
    def __init__(self, actor: str) -> None:
        self.actor = actor
        self.source = "test"
        self.correlation_id: str | None = None
        self.causation_id: str | None = None
        self.intent = None


# --- no address, code, token or id in an error; no web, API, MCP or CLI import --------------------


def test_every_refusal_text_is_fixed_and_holds_no_address_code_or_id(
    db: DbTarget, bind: Callable[..., str], run: Callable[..., Any], sms: FakeSms
) -> None:
    binding = bind("rgarcia")
    code = re.search(r"[0-9]{6}", sms.outbox[-1].message.body)
    assert code is not None
    run("rgarcia", "OptOut", binding_id=binding)
    seen = []
    cases: list[tuple[str, dict[str, Any]]] = [
        (binding, {}),
        ("x" + binding, {}),
        (binding, {"allowed": frozenset()}),
    ]
    for bound, over in cases:
        with open_uow(db) as uow:
            with pytest.raises(ActAsPersonRefused) as raised:
                act_in(uow, bound, **over)
        seen.append(raised.value)
    for exc in seen:
        shown = f"{exc} {exc!r} {exc.args}"
        assert exc.reason in REFUSALS
        for secret in (SMS, "4165550101", code.group(0), binding, "rgarcia", PASSWORD, "m-1"):
            assert secret not in shown
    assert set(REFUSALS) == {
        "binding_state",
        "opted_out",
        "account_disabled",
        "account_kind",
        "cooloff",
        "not_allowed",
    }
    assert len(set(REFUSALS.values())) == len(REFUSALS)


def imports_of(path: Path) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
            found.update(f"{node.module}.{a.name}" for a in node.names)
    return found


def test_the_module_imports_no_entry_point_and_no_adapter() -> None:
    found = imports_of(Path(act_module.__file__))
    for name in found:
        top = name.split(".")[0]
        assert top not in {"tl_api", "tl_web", "tl_mcp", "tl_cli", "tl_tui", "tl_adapters"}, name
        assert not top.startswith("tl_mod_"), name
        assert top != "tl_testkit", name
    assert "tl_core.integration.contract" in found  # the runner is a protocol it is handed


_DYNAMIC = {"import_module", "__import__", "getattr", "vars", "find_spec", "import_string"}
_NAMING = {"act", "channels", "tl_core.channels", "tl_core.channels.act", "act_as_person"}


def flagged_lines(source: str) -> list[int]:
    """Lines that name ``act_as_person`` or the module ``tl_core.channels.act``, however spelled:
    an import (absolute or relative, the module or the name from the package), an attribute path
    ``channels.act``, a string, or a dynamic lookup (``importlib``, ``__import__``, ``getattr``,
    ``vars``) given a constant that names the package, the module or the function."""
    hits: list[int] = []
    for node in ast.walk(ast.parse(source)):
        names: list[str] = []
        if isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            names = [mod, *(a.name for a in node.names)]
            package = mod == "tl_core.channels" or (node.level > 0 and mod.endswith("channels"))
            if package and any(a.name == "act" for a in node.names):
                names.append("tl_core.channels.act")
            if node.level > 0 and mod.endswith("channels.act"):
                names.append("tl_core.channels.act")
        elif isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.Attribute):
            names = [node.attr]
            inner = node.value
            if node.attr == "act" and (
                (isinstance(inner, ast.Name) and inner.id == "channels")
                or (isinstance(inner, ast.Attribute) and inner.attr == "channels")
            ):
                names.append("tl_core.channels.act")
        elif isinstance(node, ast.Name):
            names = [node.id]
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            names = [node.value]
        elif isinstance(node, ast.Call):
            func = node.func
            called = func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")
            if called in _DYNAMIC:
                consts = [a.value for a in node.args if isinstance(a, ast.Constant)]
                if any(isinstance(c, str) and c in _NAMING for c in consts):
                    names.append("tl_core.channels.act")
        if any(
            "act_as_person" in n
            or n == "tl_core.channels.act"
            or n.startswith("tl_core.channels.act.")
            for n in names
        ):
            hits.append(getattr(node, "lineno", 0))
    return hits


@pytest.mark.parametrize(
    "source",
    [
        "from tl_core.channels.act import act_as_person",
        "from tl_core.channels import act",
        "from tl_core.channels import act as a",
        "from ..channels import act",
        "from ..channels.act import ActAsPersonRefused",
        "import tl_core.channels.act",
        "import tl_core.channels.act as a",
        "import tl_core.channels\ntl_core.channels.act",
        "from tl_core import channels\nchannels.act.go()",
        "x = f.act_as_person",
        "importlib.import_module('tl_core.channels.act')",
        "importlib.import_module('tl_core.channels').act",
        "getattr(channels, 'act_as_person')",
        "__import__('tl_core.channels', fromlist=['act'])",
        "vars(m)['act_as_person']",
        "REF = 'tl_core.channels.act:act_as_person'",
    ],
)
def test_the_scan_catches_each_way_to_name_the_function(source: str) -> None:
    assert flagged_lines(source) != [], source


@pytest.mark.parametrize(
    "source",
    ["from tl_core.channels import grammar", "import tl_core.channels.types", "x = action.act"],
)
def test_the_scan_leaves_unrelated_code_alone(source: str) -> None:
    assert flagged_lines(source) == []


def test_only_the_channel_package_of_core_names_act_as_person() -> None:
    """Sec-1 and Sec-8: no other package source, no other core module and nothing under ``dev``
    names the function. A convention fence, not a sandbox: code can still be built at run time from
    pieces. It stops the honest slip and the obvious spellings; the review reads the rest."""
    allowed_dir = ROOT / "packages/tl-core/src/tl_core/channels"
    scanned = [*ROOT.glob("packages/**/src/**/*.py"), *ROOT.glob("dev/**/*.py")]
    assert len(scanned) > 500
    offenders = [
        f"{path.relative_to(ROOT)}:{line}"
        for path in sorted(scanned)
        if allowed_dir not in path.parents
        for line in flagged_lines(path.read_text(encoding="utf-8"))
    ]
    assert offenders == []
    assert (allowed_dir / "act.py").exists()


def test_the_package_init_does_not_re_export_it() -> None:
    from tl_core import channels

    assert not hasattr(channels, "act_as_person")


# --- the read of a module table by name is pinned ------------------------------------------------


def test_the_binding_read_matches_the_modules_table_columns_and_words(db: DbTarget) -> None:
    """Core reads ``cur_channel_binding`` by name; a rename in the module fails here, loudly."""
    from tl_mod_channel import names

    assert names.BINDING_TABLE == "cur_channel_binding"
    assert act_module._ACTIVE == names.ACTIVE  # pyright: ignore[reportPrivateUsage]
    assert act_module._OPTED_IN == names.CONSENT_OPTED_IN  # pyright: ignore[reportPrivateUsage]
    assert names.BINDING_TABLE in act_module._BINDING  # pyright: ignore[reportPrivateUsage]
    with open_uow(db, readonly=True) as uow:
        columns = uow.conn().execute(
            text("SELECT id, account, state, consent FROM cur_channel_binding WHERE 1 = 0")
        )
        assert list(columns.keys()) == ["id", "account", "state", "consent"]
