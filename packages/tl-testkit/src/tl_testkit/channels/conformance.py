"""The channel adapter conformance suite (P2-FIELD-T02b; ADR-0035 d11, d13, d14; ADR-0037 d2).

``check_adapter_conformance(factory)`` runs every rule in ``RULES`` on a fresh adapter from
``factory`` and returns ``RULES``. A rule that does not apply to an adapter's capabilities passes by
checking the negative (for example, a chat-only helper must raise ``ValueError`` on an SMS adapter).

It imports no test framework: a broken rule raises :class:`ChannelConformanceViolation` (an
``AssertionError``), and the message is ``channel adapter <name>: <rule>: <what>``, where ``what``
names the failed check and the call that raised, if one did. No network, no wall clock: the
adapters under test answer from their scripts.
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
    InboundAttachment,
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
from tl_core.channels.types import (
    ADAPTER_NAME_PATTERN,
    MAX_ATTACHMENTS,
    MAX_BODY_CHARS,
    MAX_INBOUND_CHARS,
    MAX_REQUEST_BYTES,
)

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
_CONFIRM_OR_HALT = ("Y", "YES", "NO", "HALT")
_ACTIONS = (
    ChannelAction(id="yes", label="Yes"),
    ChannelAction(id="no", label="No"),
    ChannelAction(id="later", label="Later"),
)
_PARSED_TYPES = (InboundMessage, InboundInteraction, DeliveryStatus)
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

    def call(self, label: str, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        """Call an adapter method; an exception becomes a violation that names ``label``."""
        try:
            return fn(*args, **kwargs)
        except Exception as exc:
            self.fail(f"{label} raised {type(exc).__name__}")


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


def _expect_none(r: _Rule, label: str, fn: Callable[..., Any], request: ChannelRequest) -> None:
    result = r.call(label, fn, request)
    r.ensure(result is None, f"{label} answered a result for a request that is not its own")


def _expect_bounded(r: _Rule, label: str, fn: Callable[..., Any], request: ChannelRequest) -> None:
    """A hostile body: None, or a parsed model within its bounds. Never an exception."""
    result = r.call(label, fn, request)
    if result is None:
        return
    r.ensure(type(result) in _PARSED_TYPES, f"{label} answered {type(result).__name__}")
    if type(result) is InboundMessage:
        r.ensure(
            len(result.text) <= MAX_INBOUND_CHARS and len(result.attachments) <= MAX_ATTACHMENTS,
            f"{label} answered a message over its bounds",
        )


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
    request = r.call("request_for_message", adapter.request_for_message, _sample(kind), "hello")
    parsed = r.call("parse_inbound", adapter.parse_inbound, request)
    r.ensure(
        type(parsed) is InboundMessage,
        f"a message from a {kind} address parsed as {type(parsed).__name__}",
    )
    r.ensure(parsed.sender.kind == kind, "the sender kind differs from address_kind")
    r.ensure(parsed.sender == _sample(kind), "the sender is not the sample address")
    r.ensure(parsed.text == "hello", "the text is not the text that was sent")
    r.ensure(parsed.address_kind == kind, "address_kind differs from the capability")
    r.ensure(parsed.adapter == r.name, "the adapter field is not the adapter name")


def _rule_bounds(r: _Rule) -> None:
    adapter = r.adapter
    caps = adapter.capabilities
    to = _sample(caps.address_kind)
    limit = caps.max_body_chars
    receipt = r.call("send", adapter.send, OutboundMessage(to=to, body="a" * limit))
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
        request = adapter.request_for_message(sender, "hi", room_id=_ROOM_ID)
        parsed = r.call("parse_inbound", adapter.parse_inbound, request)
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
        request = adapter.request_for_message(sender, "hi", thread_id=_THREAD_ID)
        parsed = r.call("parse_inbound", adapter.parse_inbound, request)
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
    first = _message_id(r.call("parse_inbound", adapter.parse_inbound, request))
    second = _message_id(r.call("parse_inbound", adapter.parse_inbound, request))
    r.ensure(first is not None and first == second, "one request parsed twice gave two ids")
    one = _message_id(
        r.call("parse_inbound", adapter.parse_inbound, adapter.request_for_message(sender, "hi"))
    )
    two = _message_id(
        r.call("parse_inbound", adapter.parse_inbound, adapter.request_for_message(sender, "hi"))
    )
    r.ensure(one is not None and two is not None and one != two, "two requests gave one id")
    explicit = adapter.request_for_message(sender, "hi", provider_message_id="explicit-000001")
    r.ensure(
        _message_id(r.call("parse_inbound", adapter.parse_inbound, explicit)) == "explicit-000001",
        "an explicit provider message id did not survive the parse",
    )
    replay_id(r.name, str(first))


def _rule_bot_flag(r: _Rule) -> None:
    adapter = r.adapter
    caps = adapter.capabilities
    sender = _sample(caps.address_kind)
    default = r.call(
        "parse_inbound", adapter.parse_inbound, adapter.request_for_message(sender, "hi")
    )
    r.ensure(
        type(default) is InboundMessage and default.sender_is_bot is False,
        "a message with no bot flag is not a human sender",
    )
    if caps.reports_bot_flag:
        request = adapter.request_for_message(sender, "hi", sender_is_bot=True)
        bot = r.call("parse_inbound", adapter.parse_inbound, request)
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
    status = r.call("parse_status", adapter.parse_status, status_request)
    r.ensure(
        type(status) is DeliveryStatus and status.state == "delivered",
        "a status request did not parse to a delivered DeliveryStatus",
    )
    failed_request = adapter.request_for_status("conf-000002", "failed", error_code="carrier_down")
    failed = r.call("parse_status", adapter.parse_status, failed_request)
    r.ensure(
        type(failed) is DeliveryStatus
        and failed.state == "failed"
        and failed.error_code == "carrier_down"
        and failed.provider_message_id == "conf-000002"
        and failed.adapter == r.name,
        "a failed status did not keep its state, error code, id and adapter",
    )
    message_path, status_path = message_request.path, status_request.path
    # A valid body on the wrong path, and no-path bodies, are none of the adapter's requests.
    # A crossed body is probed on every path except its own: a real adapter with one webhook path
    # answers its own requests on that path, so the same path is not a crossed pair.
    crossed = (
        (status_path, message_request.body, message_path),
        (_UNOWNED_PATH, message_request.body, message_path),
        (message_path, status_request.body, status_path),
        (_UNOWNED_PATH, status_request.body, status_path),
    )
    for path, body, own_path in crossed:
        if path == own_path:
            continue
        request = ChannelRequest(method="POST", path=path, headers=(), body=body)
        _expect_none(r, f"parse_inbound on {path}", adapter.parse_inbound, request)
        _expect_none(r, f"parse_status on {path}", adapter.parse_status, request)
    garbage = (b"", b"[]", b"\xff", b"x" * MAX_REQUEST_BYTES)
    for path in (message_path, status_path, _UNOWNED_PATH):
        for body in garbage:
            request = ChannelRequest(method="POST", path=path, headers=(), body=body)
            _expect_none(
                r, f"parse_inbound on {len(body)} bytes at {path}", adapter.parse_inbound, request
            )
            _expect_none(
                r, f"parse_status on {len(body)} bytes at {path}", adapter.parse_status, request
            )
    # Hostile but well-formed-looking bodies: None, or a bounded model, never an exception.
    # A body the adapter refuses to build is not a probe: skip it, never a violation.
    hostile: list[bytes] = [b"{}", b"null", b'{"id": "trunc']
    try:
        hostile.append(adapter.request_for_message(sender, "x" * (MAX_INBOUND_CHARS + 1)).body)
    except ValueError:
        pass
    try:
        many = tuple(
            InboundAttachment(kind="image", ref=f"ref-{n}", size_bytes=1, media_type="image/png")
            for n in range(MAX_ATTACHMENTS + 1)
        )
        hostile.append(adapter.request_for_message(sender, "hi", attachments=many).body)
    except ValueError:
        pass
    for path in (message_path, status_path):
        for body in hostile:
            request = ChannelRequest(method="POST", path=path, headers=(), body=body)
            _expect_bounded(
                r, f"parse_inbound of a hostile body on {path}", adapter.parse_inbound, request
            )
            _expect_bounded(
                r, f"parse_status of a hostile body on {path}", adapter.parse_status, request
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
    r.call("send", adapter.send, message)
    r.ensure(len(adapter.outbox) == baseline + 1, "the send after a rate limit did not pass")

    adapter.block(sender)
    _expect_error(r, lambda: adapter.send(message), Blocked, "a blocked address")
    r.ensure(len(adapter.outbox) == baseline + 1, "a blocked send left an outbox entry")
    other = _sample(sender.kind, 1)
    r.call("send", adapter.send, OutboundMessage(to=other, body="hi"))
    r.ensure(len(adapter.outbox) == baseline + 2, "a block reached another address")


def _rule_edit(r: _Rule) -> None:
    adapter = r.adapter
    caps = adapter.capabilities
    sender = _sample(caps.address_kind)
    if not caps.edit:
        r.ensure(not hasattr(adapter, "edit"), "an adapter without edit has an edit attribute")
        return
    r.ensure(callable(getattr(adapter, "edit", None)), "capabilities.edit is true but no edit")
    sent = r.call("send", adapter.send, OutboundMessage(to=sender, body="v1"))
    later = OutboundMessage(to=sender, body="v2")
    before = len(adapter.outbox)
    edited = r.call("edit", adapter.edit, sent, later)
    r.ensure(
        edited.provider_message_id == sent.provider_message_id,
        "an edit changed the provider message id",
    )
    r.ensure(edited.adapter == r.name, "the edit receipt adapter is not the adapter name")
    r.ensure(len(adapter.outbox) == before, "an edit added an outbox entry")
    entry = _entry_for(adapter, sent)
    r.ensure(entry is not None, "the edited message is not in the outbox")
    r.ensure(entry.message.body == "v1", "an edit changed the first message on the outbox entry")
    r.ensure(
        bool(entry.edits) and entry.edits[-1] == later, "an edit did not reach the outbox entry"
    )
    if caps.max_body_chars < MAX_BODY_CHARS:
        too_long = OutboundMessage(to=sender, body="a" * (caps.max_body_chars + 1))
        _expect_error(r, lambda: adapter.edit(sent, too_long), SendFailed, "an over-long edit")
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
        sent = r.call(
            "send", adapter.send, OutboundMessage(to=sender, body="pick", actions=_ACTIONS)
        )
        entry = _entry_for(adapter, sent)
        r.ensure(
            entry is not None and entry.message.actions == _ACTIONS,
            "a message with three actions lost one on the outbox entry",
        )
        ref = sent.provider_message_id
        press_request = adapter.request_for_press(
            sender, ref, "yes", provider_message_id="press-000001"
        )
        press = r.call("parse_inbound", adapter.parse_inbound, press_request)
        r.ensure(
            type(press) is InboundInteraction
            and press.kind == "button"
            and press.action_id == "yes"
            and press.message_ref == ref
            and press.sender == sender
            and press.adapter == r.name,
            "a button press did not parse to its interaction",
        )
        again = r.call("parse_inbound", adapter.parse_inbound, press_request)
        r.ensure(
            press.provider_message_id == "press-000001"
            and again.provider_message_id == press.provider_message_id,
            "a press parsed twice did not keep one provider message id",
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
        sent = r.call("send", adapter.send, OutboundMessage(to=sender, body="react"))
        request = adapter.request_for_reaction(sender, sent.provider_message_id, "thumbs_up")
        reaction = r.call("parse_inbound", adapter.parse_inbound, request)
        r.ensure(
            type(reaction) is InboundInteraction
            and reaction.kind == "reaction"
            and reaction.action_id == "thumbs_up"
            and reaction.message_ref == sent.provider_message_id
            and reaction.sender == sender
            and reaction.adapter == r.name,
            "a reaction did not parse to its interaction",
        )
    if chat and "room" in caps.rooms:
        request = adapter.request_for_leave(sender, _ROOM_ID)
        left = r.call("parse_inbound", adapter.parse_inbound, request)
        r.ensure(
            type(left) is InboundInteraction
            and left.kind == "left"
            and left.action_id is None
            and left.message_ref is None
            and left.room_id == _ROOM_ID
            and left.room_kind == "room",
            "a departure did not parse to a left interaction in its room with no action",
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
    for word in _CONFIRM_OR_HALT:
        _expect_error(
            r,
            lambda w=word: reserved_set((w,)),
            ReservedWordError,
            f"an adapter that declares {word}",
        )
    sender = _sample(adapter.capabilities.address_kind)
    for word in (*declared, *_CORE_OPT_OUTS, "HALT"):
        text = f"{word} crane zone B"
        request = adapter.request_for_message(sender, text)
        parsed = r.call("parse_inbound", adapter.parse_inbound, request)
        r.ensure(
            type(parsed) is InboundMessage and parsed.text == text,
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

    An unknown rule word raises ``ValueError``. Any exception an adapter raises outside a named
    call is reported as a violation of that rule.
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
