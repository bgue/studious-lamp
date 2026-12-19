"""The channel adapter conformance suite (P2-FIELD-T02b; ADR-0035 d11, d13, d14; ADR-0037 d2).

``check_adapter_conformance(factory)`` runs every rule in ``RULES`` on a fresh adapter from
``factory`` and returns ``RULES``. A rule that does not apply to an adapter's capabilities passes by
checking the negative (for example, a chat-only helper must raise ``ValueError`` on an SMS adapter).

It imports no test framework: a broken rule raises :class:`ChannelConformanceViolation` (an
``AssertionError``), and the message is ``channel adapter <name>: <rule>: <what>``. No network, no
wall clock: the adapters under test answer from their scripts.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, NoReturn

from tl_core.channels import (
    Address,
    Blocked,
    ChannelAction,
    ChannelAdapter,
    ChannelCapabilities,
    ChannelRequest,
    DeliveryStatus,
    InboundInteraction,
    InboundMessage,
    OutboundMessage,
    RateLimited,
    ReservedWordError,
    SendFailed,
    SendReceipt,
    is_opt_out,
    replay_id,
    reserved_set,
    supports_edit,
)
from tl_core.channels.types import ADAPTER_NAME_PATTERN, MAX_BODY_CHARS, MAX_REQUEST_BYTES

from tl_testkit.channels.harness import ScriptedAdapter

RULES: tuple[str, ...] = (
    "protocol",
    "address_kind",
    "bounds",
    "rooms_threads",
    "redelivery",
    "bot_flag",
    "parse_none",
    "send_errors",
    "edit",
    "actions",
    "optout",
)

#: Two sample addresses per kind; the first is the sender or recipient, the second a stranger.
SAMPLE_ADDRESSES = {
    "phone_e164": ("+14165550101", "+14165550102"),
    "chat_user_id": ("u_1001", "u_1002"),
}

_ROOM_ID = "room-1"
_THREAD_ID = "thread-1"
_UNOWNED_PATH = "/conformance/unowned"
_CORE_OPT_OUTS = ("STOP", "QUIT", "ARRET")
_ACTIONS = (
    ChannelAction(id="yes", label="Yes"),
    ChannelAction(id="no", label="No"),
    ChannelAction(id="later", label="Later"),
)
_CHAT_METHODS = ("request_for_press", "request_for_reaction", "request_for_leave")
_HARNESS_METHODS = (
    "reset",
    "request_for_message",
    "request_for_status",
    "fail_next",
    "rate_limit",
    "block",
    "unblock",
)


class ChannelConformanceViolation(AssertionError):  # noqa: N818  (the name is the contract's)
    """A channel adapter broke a conformance rule; the message names the rule."""


class _Rule:
    """One rule run against one adapter; a broken expectation raises the violation."""

    def __init__(self, rule: str, adapter: Any) -> None:
        self.rule = rule
        self.adapter = adapter
        self.name = str(getattr(adapter, "name", "<unnamed>"))

    def fail(self, what: str) -> NoReturn:
        raise ChannelConformanceViolation(f"channel adapter {self.name}: {self.rule}: {what}")

    def ensure(self, condition: bool, what: str) -> None:
        if not condition:
            self.fail(what)


def _sample(kind: Any, index: int = 0) -> Address:
    return Address(kind=kind, value=SAMPLE_ADDRESSES[kind][index])


def _other_kind(kind: Any) -> str:
    return "chat_user_id" if kind == "phone_e164" else "phone_e164"


def _is_chat(adapter: Any) -> bool:
    return bool(adapter.capabilities.address_kind == "chat_user_id")


def _message_id(parsed: object) -> str | None:
    return parsed.provider_message_id if type(parsed) is InboundMessage else None


def _entry_for(adapter: Any, receipt: SendReceipt) -> Any:
    return next(
        (e for e in adapter.outbox if e.receipt.provider_message_id == receipt.provider_message_id),
        None,
    )


def _expect_error(
    rule: _Rule, call: Callable[[], object], expected: type[Exception], what: str
) -> Any:
    """Run ``call``; it must raise ``expected`` and nothing else. Returns the exception."""
    try:
        call()
    except expected as exc:
        return exc
    except Exception as exc:
        rule.fail(f"{what} raised {type(exc).__name__}, expected {expected.__name__}")
    rule.fail(f"{what} was accepted, expected {expected.__name__}")


def _rule_protocol(r: _Rule) -> None:
    adapter = r.adapter
    r.ensure(isinstance(adapter, ChannelAdapter), "it is not a ChannelAdapter")
    r.ensure(
        isinstance(adapter.name, str)
        and re.fullmatch(ADAPTER_NAME_PATTERN, adapter.name) is not None,
        "name does not match ^[a-z][a-z0-9-]{1,31}$",
    )
    r.ensure(
        isinstance(adapter.capabilities, ChannelCapabilities),
        "capabilities is not a ChannelCapabilities",
    )
    caps = adapter.capabilities
    r.ensure(
        bool(supports_edit(adapter)) == caps.edit, "supports_edit differs from capabilities.edit"
    )
    try:
        reserved_set(caps.reserved_optout_words)
    except ReservedWordError as exc:
        r.fail(f"reserved_optout_words: {exc}")
    methods: list[str] = list(_HARNESS_METHODS)
    if _is_chat(adapter):
        methods.extend(_CHAT_METHODS)
    for method in methods:
        r.ensure(callable(getattr(adapter, method, None)), f"{method} is not callable")


def _rule_address_kind(r: _Rule) -> None:
    adapter = r.adapter
    kind = adapter.capabilities.address_kind
    parsed = adapter.parse_inbound(adapter.request_for_message(_sample(kind), "hello"))
    r.ensure(
        type(parsed) is InboundMessage,
        f"a message from a {kind} address parsed as {type(parsed).__name__}",
    )
    r.ensure(parsed.sender.kind == kind, "the sender kind differs from address_kind")
    r.ensure(parsed.address_kind == kind, "address_kind differs from the capability")
    r.ensure(parsed.adapter == r.name, "the adapter field is not the adapter name")
    r.ensure(
        set(parsed.model_dump()) == set(InboundMessage.model_fields),
        "the parsed message has a field outside the contract",
    )


def _rule_bounds(r: _Rule) -> None:
    adapter = r.adapter
    caps = adapter.capabilities
    to = _sample(caps.address_kind)
    limit = caps.max_body_chars
    receipt = adapter.send(OutboundMessage(to=to, body="a" * limit))
    r.ensure(receipt.adapter == r.name, "the receipt adapter is not the adapter name")
    r.ensure(receipt.units >= 1, "the receipt holds no billable unit")
    r.ensure(receipt.at.utcoffset() is not None, "the receipt time is not aware")
    if limit < MAX_BODY_CHARS:
        before = len(adapter.outbox)
        _expect_error(
            r,
            lambda: adapter.send(OutboundMessage(to=to, body="a" * (limit + 1))),
            SendFailed,
            "a body one character over max_body_chars",
        )
        r.ensure(len(adapter.outbox) == before, "a refused over-long send changed the outbox")
    other = _sample(_other_kind(caps.address_kind))
    _expect_error(
        r,
        lambda: adapter.send(OutboundMessage(to=other, body="hi")),
        SendFailed,
        "a message to an address of the other kind",
    )


def _rule_rooms_threads(r: _Rule) -> None:
    adapter = r.adapter
    caps = adapter.capabilities
    sender = _sample(caps.address_kind)
    if "room" in caps.rooms:
        parsed = adapter.parse_inbound(adapter.request_for_message(sender, "hi", room_id=_ROOM_ID))
        r.ensure(
            type(parsed) is InboundMessage
            and parsed.room_kind == "room"
            and parsed.room_id == _ROOM_ID,
            "a message in a room did not keep its room id",
        )
    else:
        _expect_error(
            r,
            lambda: adapter.request_for_message(sender, "hi", room_id=_ROOM_ID),
            ValueError,
            "a room id on an adapter without rooms",
        )
    if caps.threads:
        parsed = adapter.parse_inbound(
            adapter.request_for_message(sender, "hi", thread_id=_THREAD_ID)
        )
        r.ensure(
            type(parsed) is InboundMessage and parsed.thread_id == _THREAD_ID,
            "a message in a thread did not keep its thread id",
        )
    else:
        _expect_error(
            r,
            lambda: adapter.request_for_message(sender, "hi", thread_id=_THREAD_ID),
            ValueError,
            "a thread id on an adapter without threads",
        )


def _rule_redelivery(r: _Rule) -> None:
    adapter = r.adapter
    sender = _sample(adapter.capabilities.address_kind)
    request = adapter.request_for_message(sender, "hi")
    first = _message_id(adapter.parse_inbound(request))
    second = _message_id(adapter.parse_inbound(request))
    r.ensure(first is not None and first == second, "one request parsed twice gave two ids")
    one = _message_id(adapter.parse_inbound(adapter.request_for_message(sender, "hi")))
    two = _message_id(adapter.parse_inbound(adapter.request_for_message(sender, "hi")))
    r.ensure(one is not None and two is not None and one != two, "two requests gave one id")
    replay_id(r.name, str(first))


def _rule_bot_flag(r: _Rule) -> None:
    adapter = r.adapter
    caps = adapter.capabilities
    sender = _sample(caps.address_kind)
    default = adapter.parse_inbound(adapter.request_for_message(sender, "hi"))
    r.ensure(
        type(default) is InboundMessage and default.sender_is_bot is False,
        "a message with no bot flag is not a human sender",
    )
    if caps.reports_bot_flag:
        bot = adapter.parse_inbound(adapter.request_for_message(sender, "hi", sender_is_bot=True))
        r.ensure(
            type(bot) is InboundMessage and bot.sender_is_bot is True,
            "a bot sender did not parse as a bot",
        )
    else:
        _expect_error(
            r,
            lambda: adapter.request_for_message(sender, "hi", sender_is_bot=True),
            ValueError,
            "a bot flag on an adapter that does not report one",
        )


def _rule_parse_none(r: _Rule) -> None:
    adapter = r.adapter
    sender = _sample(adapter.capabilities.address_kind)
    message_request = adapter.request_for_message(sender, "hi")
    status_request = adapter.request_for_status("conf-000001", "delivered")
    status = adapter.parse_status(status_request)
    r.ensure(
        type(status) is DeliveryStatus and status.state == "delivered",
        "a status request did not parse to a delivered DeliveryStatus",
    )
    r.ensure(adapter.parse_inbound(status_request) is None, "a status request parsed as a message")
    r.ensure(adapter.parse_status(message_request) is None, "a message request parsed as a status")
    paths = {message_request.path, status_request.path, _UNOWNED_PATH}
    bodies = (b"", b"[]", b"\xff", b"x" * MAX_REQUEST_BYTES)
    for body in bodies:
        for path in sorted(paths):
            request = ChannelRequest(method="POST", path=path, headers=(), body=body)
            r.ensure(
                adapter.parse_inbound(request) is None,
                f"parse_inbound did not answer None for a {len(body)}-byte body on {path}",
            )
            r.ensure(
                adapter.parse_status(request) is None,
                f"parse_status did not answer None for a {len(body)}-byte body on {path}",
            )


def _rule_send_errors(r: _Rule) -> None:
    adapter = r.adapter
    sender = _sample(adapter.capabilities.address_kind)
    message = OutboundMessage(to=sender, body="hi")
    baseline = len(adapter.outbox)

    adapter.fail_next("boom")
    failed = _expect_error(r, lambda: adapter.send(message), SendFailed, "a scripted failure")
    r.ensure(failed.reason == "boom", "the scripted failure lost its reason")
    r.ensure(len(adapter.outbox) == baseline, "a failed send left an outbox entry")

    adapter.rate_limit(7)
    limited = _expect_error(r, lambda: adapter.send(message), RateLimited, "a rate limit")
    r.ensure(limited.retry_after_s == 7, "the rate limit lost its retry_after_s")
    r.ensure(len(adapter.outbox) == baseline, "a rate-limited send left an outbox entry")
    adapter.send(message)
    r.ensure(len(adapter.outbox) == baseline + 1, "the send after a rate limit did not pass")

    adapter.block(sender)
    _expect_error(r, lambda: adapter.send(message), Blocked, "a blocked address")
    r.ensure(len(adapter.outbox) == baseline + 1, "a blocked send left an outbox entry")
    other = _sample(sender.kind, 1)
    adapter.send(OutboundMessage(to=other, body="hi"))
    r.ensure(len(adapter.outbox) == baseline + 2, "a block reached another address")


def _rule_edit(r: _Rule) -> None:
    adapter = r.adapter
    sender = _sample(adapter.capabilities.address_kind)
    if not adapter.capabilities.edit:
        r.ensure(not hasattr(adapter, "edit"), "an adapter without edit has an edit attribute")
        return
    r.ensure(callable(getattr(adapter, "edit", None)), "capabilities.edit is true but no edit")
    sent = adapter.send(OutboundMessage(to=sender, body="v1"))
    later = OutboundMessage(to=sender, body="v2")
    edited = adapter.edit(sent, later)
    r.ensure(
        edited.provider_message_id == sent.provider_message_id,
        "an edit changed the provider message id",
    )
    entry = _entry_for(adapter, sent)
    r.ensure(
        entry is not None and bool(entry.edits) and entry.edits[-1] == later,
        "an edit did not reach the outbox entry",
    )
    ghost = SendReceipt(
        adapter=sent.adapter,
        provider_message_id="ghost-000001",
        units=1,
        at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    _expect_error(r, lambda: adapter.edit(ghost, later), SendFailed, "an edit of an unsent id")


def _rule_actions(r: _Rule) -> None:
    adapter = r.adapter
    caps = adapter.capabilities
    sender = _sample(caps.address_kind)
    chat = _is_chat(adapter)
    if "buttons" in caps.actions:
        r.ensure(chat, "buttons are declared but the adapter has no press helper")
        sent = adapter.send(OutboundMessage(to=sender, body="pick", actions=_ACTIONS))
        entry = _entry_for(adapter, sent)
        r.ensure(
            entry is not None and entry.message.actions == _ACTIONS,
            "a message with three actions lost one on the outbox entry",
        )
        press = adapter.parse_inbound(
            adapter.request_for_press(sender, sent.provider_message_id, "yes")
        )
        r.ensure(
            type(press) is InboundInteraction
            and press.kind == "button"
            and press.action_id == "yes"
            and press.message_ref == sent.provider_message_id,
            "a button press did not parse to its interaction",
        )
    else:
        _expect_error(
            r,
            lambda: adapter.send(OutboundMessage(to=sender, body="pick", actions=_ACTIONS[:1])),
            SendFailed,
            "an action on an adapter without buttons",
        )
    if "reactions" in caps.actions:
        r.ensure(chat, "reactions are declared but the adapter has no reaction helper")
        sent = adapter.send(OutboundMessage(to=sender, body="react"))
        reaction = adapter.parse_inbound(
            adapter.request_for_reaction(sender, sent.provider_message_id, "thumbs_up")
        )
        r.ensure(
            type(reaction) is InboundInteraction
            and reaction.kind == "reaction"
            and reaction.message_ref == sent.provider_message_id,
            "a reaction did not parse to its interaction",
        )
    if chat and "room" in caps.rooms:
        left = adapter.parse_inbound(adapter.request_for_leave(sender, _ROOM_ID))
        r.ensure(
            type(left) is InboundInteraction
            and left.kind == "left"
            and left.action_id is None
            and left.message_ref is None,
            "a departure did not parse to a left interaction with no action",
        )


def _rule_optout(r: _Rule) -> None:
    adapter = r.adapter
    declared = tuple(adapter.capabilities.reserved_optout_words)
    for word in (*declared, *_CORE_OPT_OUTS):
        r.ensure(is_opt_out(word, declared), f"{word} alone is not an opt-out")
        r.ensure(
            is_opt_out(f"{word} crane zone B", declared),
            f"{word} followed by words is not an opt-out",
        )
    r.ensure(not is_opt_out("HALT crane zone B", declared), "HALT is read as an opt-out")
    for word in ("Y", "YES", "NO"):
        r.ensure(not is_opt_out(word), f"{word} is read as an opt-out")
    sender = _sample(adapter.capabilities.address_kind)
    parsed = adapter.parse_inbound(adapter.request_for_message(sender, "STOP crane zone B"))
    r.ensure(
        type(parsed) is InboundMessage and parsed.text == "STOP crane zone B",
        "the adapter changed the text of a message",
    )


_RULE_FUNCS: dict[str, Callable[[_Rule], None]] = {
    "protocol": _rule_protocol,
    "address_kind": _rule_address_kind,
    "bounds": _rule_bounds,
    "rooms_threads": _rule_rooms_threads,
    "redelivery": _rule_redelivery,
    "bot_flag": _rule_bot_flag,
    "parse_none": _rule_parse_none,
    "send_errors": _rule_send_errors,
    "edit": _rule_edit,
    "actions": _rule_actions,
    "optout": _rule_optout,
}


def check_rule(factory: Callable[[], ScriptedAdapter], rule: str) -> None:
    """Run one rule on a fresh adapter from ``factory``; raise the violation if it breaks.

    An unknown rule word raises ``ValueError``. Any exception an adapter raises where the rule did
    not expect one is reported as a violation of that rule.
    """
    if rule not in _RULE_FUNCS:
        raise ValueError(f"unknown conformance rule {rule!r}; the rules are {', '.join(RULES)}")
    adapter = factory()
    check = _Rule(rule, adapter)
    try:
        _RULE_FUNCS[rule](check)
    except ChannelConformanceViolation:
        raise
    except Exception as exc:
        raise ChannelConformanceViolation(
            f"channel adapter {check.name}: {rule}: the adapter raised {type(exc).__name__}"
        ) from exc


def check_adapter_conformance(factory: Callable[[], ScriptedAdapter]) -> tuple[str, ...]:
    """Run every rule in order, each on a fresh adapter; return :data:`RULES` when all pass."""
    for rule in RULES:
        check_rule(factory, rule)
    return RULES
