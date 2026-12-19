# P2-FIELD-T02a: the fake-adapter harness protocol and the scripted base class

Status: ready (r2 2026-12-19; split from T2 by the checklist: one ticket would be about 650 lines)
Tier: haiku
Kind: ticket
Review: lite (test support with a specified test; no access, SQL, route or screen)
Labels: tests, testkit
Depends on: S1 merged (`packages/tl-core/src/tl_core/channels/*`, head `f9e3216ea`)
Branch: `p2/field-t02a-harness-base`
Worktree: `/home/user/wt/field-t02a`

## Haiku-ability check (`01-tiers.md` section 6), run r2
1 reads: types.py, one existing testkit module for style, this ticket: yes. 2 the contract types are in the tree (S1 merged): yes. 3 the test file is specified below: yes. 4 about 150 lines of code and 120 of test, 4 files: yes. 5 no Sonnet-table row (a test double, no engine, no auth): yes. 6 no schema, dependency or public interface change (testkit is dev-only, no uv.lock line): yes. 7 yes.

## Goal
`tl_testkit.channels` exists with the shared shape of the two fake adapters (T03 SMS, T04a chat): `harness.py` holds the `OutboxEntry` record and the `ScriptedAdapter` and `ScriptedChat` protocols that the conformance functions (T02b) and every demo clause use; `scripted.py` holds `ScriptedBase`, the common part of both fakes: a deterministic clock and id counter, the outbox, and the scripted failures (`fail_next`, `rate_limit`, `block`). Nothing in it opens a network or reads the wall clock (D14).

## Brief references (pasted; ADR-0035 d13, d14, README D1, D14)
In-process, no socket, no network, no secret; an outbox a test or demo reads; scripted `fail_next`, `rate_limit(retry_after)`, `block`; every inbound test goes through `parse_inbound` (helpers build a `ChannelRequest`); a redelivery repeats the `provider_message_id`; time comes from an injected clock, never the wall clock. A send answered "slow down" raises `RateLimited(retry_after_s)`; a blocked person raises `Blocked`; anything else raises `SendFailed(reason)`.

## Interfaces (the contract, verbatim from `tl_core.channels.types`; import from `tl_core.channels`)
`Address(kind, value, instance)`, `OutboundMessage`, `SendReceipt(adapter, provider_message_id, units, at)`, `InboundAttachment`, `DeliveryState = queued|sent|delivered|failed`, `ChannelRequest(method, path, headers, body)`, `ChannelAdapter` (Protocol: `name`, `capabilities`, `send`, `parse_inbound`, `parse_status`), errors `SendFailed(reason)` (reason matches `^[A-Za-z0-9._:-]{1,64}$`, else `ValueError`), `RateLimited(retry_after_s)` (1 to 3600, else `ValueError`, `bool` refused), `Blocked()`.

## Interfaces (to create; this is the whole public surface)
`packages/tl-testkit/src/tl_testkit/channels/harness.py`
```python
@dataclass
class OutboxEntry:
    message: OutboundMessage
    receipt: SendReceipt
    edits: list[OutboundMessage] = field(default_factory=list)

class ScriptedAdapter(ChannelAdapter, Protocol):
    outbox: list[OutboxEntry]
    def reset(self) -> None: ...
    def request_for_message(self, sender: Address, text: str, *, provider_message_id: str | None = None,
        room_id: str | None = None, thread_id: str | None = None, sender_is_bot: bool = False,
        attachments: tuple[InboundAttachment, ...] = ()) -> ChannelRequest: ...
    def request_for_status(self, provider_message_id: str, state: DeliveryState, *,
        error_code: str | None = None) -> ChannelRequest: ...
    def fail_next(self, reason: str, count: int = 1) -> None: ...
    def rate_limit(self, retry_after_s: int, count: int = 1) -> None: ...
    def block(self, address: Address) -> None: ...
    def unblock(self, address: Address) -> None: ...

class ScriptedChat(ScriptedAdapter, Protocol):
    def request_for_press(self, sender: Address, message_ref: str, action_id: str, *,
        provider_message_id: str | None = None) -> ChannelRequest: ...
    def request_for_reaction(self, sender: Address, message_ref: str, emoji_id: str, *,
        provider_message_id: str | None = None) -> ChannelRequest: ...
    def request_for_leave(self, sender: Address, room_id: str, *,
        provider_message_id: str | None = None) -> ChannelRequest: ...
```
`packages/tl-testkit/src/tl_testkit/channels/scripted.py`
```python
class ScriptedBase:
    outbox: list[OutboxEntry]
    def __init__(self, *, adapter_name: str, clock: Callable[[], datetime] | None = None) -> None: ...
    def now(self) -> datetime            # the injected clock; default: 2026-01-01T00:00:00Z plus 1 s per call
    def next_id(self) -> str             # f"{adapter_name}-{n:06d}", n from 1
    def fail_next(self, reason: str, count: int = 1) -> None
    def rate_limit(self, retry_after_s: int, count: int = 1) -> None
    def block(self, address: Address) -> None
    def unblock(self, address: Address) -> None
    def check_send(self, message: OutboundMessage) -> None   # raises the scripted error or returns
    def record(self, message: OutboundMessage, units: int) -> SendReceipt  # new id, now(), append OutboxEntry
    def reset(self) -> None              # outbox, scripts, blocks, id counter and default clock back to start
```
Rules of `check_send`: a message whose `to` is blocked raises `Blocked` every time (never consumed); else a pending rate limit raises `RateLimited(retry_after_s)` and consumes one count; else a pending failure raises `SendFailed(reason)` and consumes one count; else returns. `fail_next` and `rate_limit` validate their arguments at the call (a bad reason or retry value raises `ValueError` there, `count` below 1 raises `ValueError`). `record` does not call `check_send`; the fake calls both. `ScriptedBase` defines no `name`, `capabilities`, `send` or `parse_*` (the fakes do). `tl_testkit/channels/__init__.py` is empty except its docstring.

## Context (read these, nothing else)
`packages/tl-core/src/tl_core/channels/types.py` (the models and errors above), `packages/tl-core/tests/test_channels_registry.py` lines 1 to 60 (in-test adapter style), `packages/tl-testkit/src/tl_testkit/webhooks/scenario.py` (style of a testkit module), `packages/tl-testkit/AGENTS.md`, `docs/templates/haiku-report.md`.

## Allowed paths
`packages/tl-testkit/src/tl_testkit/channels/__init__.py`, `harness.py`, `scripted.py` (create); `packages/tl-core/tests/test_channels_scripted.py` (create; top-level file, so it lands in a gate part); `docs/reports/P2-FIELD/T02a.md`. Not allowed: `tl_core`, any pyproject, `uv.lock`, any fake adapter.

## Tests to add (`packages/tl-core/tests/test_channels_scripted.py`; a small in-test class `Dummy(ScriptedBase)` with `name`, `capabilities` and `send` that calls `check_send` then `record`)
- ids run `<name>-000001`, `-000002`, and restart after `reset()`; the default clock is aware, strictly increasing by one second per call, starts at 2026-01-01T00:00:00Z, restarts after `reset()`; an injected clock is used as given and never the wall clock (a clock returning a fixed time gives that time in the receipt).
- `fail_next("x", 2)` fails two sends with `SendFailed` reason `x`, the third passes and is in the outbox; a failed send leaves no outbox entry; a bad reason (`"has space"`), `count=0` raise `ValueError` at the call.
- `rate_limit(5, 1)` raises `RateLimited` with `retry_after_s == 5` once; `rate_limit(0)` and `rate_limit(3601)` raise `ValueError`.
- `block(addr)` raises `Blocked` on every send to that address and never to another; `unblock` lifts it; a block outranks a pending rate limit and a pending failure (the others are not consumed by a blocked send).
- order when two are pending for an unblocked address: the rate limit first, then the failure.
- `reset()` clears outbox, pending scripts and blocks.
- a static test that `harness.py` declares exactly `OutboxEntry`, `ScriptedAdapter`, `ScriptedChat` (names pinned) and that `scripted.py` imports none of `socket`, `http`, `urllib`, `time`, `random` (AST).

## Acceptance
```
just check
mkdir -p .gate && just gate packages/tl-core/tests/test_channels_scripted.py packages/tl-core/tests/test_channels_contract.py | tee .gate/summary.txt
```
Expected: `gate: PASS`. Commits `P2-FIELD-T02a: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-FIELD/T02a.md` (deviations first, at most 60 lines, at most 5 output lines per command).

## Decision envelope
D? `edits` of an entry is a list, default list. D? default clock epoch, default as stated.

## Escalation triggers
Stop and report *Blocked* if: a contract type does not fit (for example `SendReceipt.at` rejects the clock); `just check` wants a type stub the ticket does not allow; a file outside Allowed paths must change; two attempts at one failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
(supervisor writes here)
