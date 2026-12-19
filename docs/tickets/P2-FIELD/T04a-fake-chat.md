# P2-FIELD-T04a: the fake chat adapter

Status: ready (r2 2026-12-19; split from T4 by the checklist: adapter and 12 fixtures are about 750 lines and 15 files; dispatch stacked on T02a)
Tier: haiku
Kind: ticket
Review: lite (a test double with its own tests; no access, SQL, route or screen)
Labels: tests, testkit
Depends on: T02a (harness protocol and `ScriptedBase`; branch `p2/field-t02a-harness-base`), S1 merged
Branch: `p2/field-t04a-fake-chat`
Worktree: `/home/user/wt/field-t04a`

## Haiku-ability check (`01-tiers.md` section 6), run r2
1 reads: harness.py, scripted.py, the models in types.py, T03's `fake_sms.py` as the model, this ticket: yes (5). 2 contract and T02a are in the branch it stacks on: yes. 3 the test is specified below: yes. 4 about 230 lines of code and 220 of test, 3 files plus the report: borderline yes (split trigger: over 450 lines of diff, stop and report). 5 no Sonnet-table row (a double reading its own JSON): yes. 6 no schema, dependency or interface change (entry point `fake-chat` exists since S1): yes. 7 yes.

## Goal
`tl_testkit.channels.fake_chat` holds `FakeChat`, an in-process chat adapter that satisfies `ScriptedChat`, and `provider()`, the callable of the existing entry `fake-chat`. `dialects.py` holds the empty registry the two platform-shaped fixture sets (T04b) fill. Chat clauses of the demo and the chat side of the conformance suite run on it.

## Brief references (pasted; ADR-0035 d12, d13)
Chat: `address_kind` chat_user_id; rooms `direct` and `room`; threads; buttons and reactions; edit; a per-route rate limit with `retry_after`; files and images fetched from named hosts only; a `sender_is_bot` flag; declares its own opt-out word `LEAVE`. In-process, keeps an outbox and a message store including edits and the actions on each message. A press, a reaction and a leave reach core as `InboundInteraction` (kinds `button`, `reaction`, `left`); `left` has no `action_id` or `message_ref` and only reports. A person who blocked the bot raises `Blocked`.

## Interfaces (fixed here)
```python
CAPABILITIES = ChannelCapabilities(address_kind="chat_user_id", rooms=("direct", "room"), threads=True,
    actions=("buttons", "reactions"), edit=True, max_body_chars=2000, rate_limit=RateLimit(per="route",
    max_per_second=5), max_attachments=4, media_kinds=("image", "file"), max_attachment_bytes=8_000_000,
    fetch_hosts=("files.fake-chat.invalid",), read_receipts=False, reports_bot_flag=True,
    reserved_optout_words=("LEAVE",))
class FakeChat(ScriptedBase):   # name "fake-chat"; ScriptedChat
    def __init__(self, *, clock: Callable[[], datetime] | None = None) -> None
    def send(self, message: OutboundMessage) -> SendReceipt
    def edit(self, receipt: SendReceipt, message: OutboundMessage) -> SendReceipt
    def parse_inbound(self, request: ChannelRequest) -> InboundMessage | InboundInteraction | None
    def parse_status(self, request: ChannelRequest) -> DeliveryStatus | None
    # request_for_message / _status / _press / _reaction / _leave as ScriptedChat
def provider() -> FakeChat   # the one process-wide instance, created on first call
```
`dialects.py` (create; T04b fills it):
```python
Parser = Callable[[dict[str, Any], datetime], InboundMessage | InboundInteraction | None]
DIALECTS: dict[str, Parser] = {}      # "discord", "revolt" once T04b merges
```
`send`: `check_send` first; then `SendFailed("wrong_address_kind")` when `to` is a phone address (the 2000-character bound is the model's); units 1; `record(message, 1)`. Presses and reactions are built for direct messages (no room id). The outbox entry keeps the message with its `actions`. `edit(receipt, message)`: `check_send` first; `SendFailed("unknown_message")` when no outbox entry has `receipt.provider_message_id`; else append the message to that entry's `edits`, return a new receipt with the same `provider_message_id`, units 1 and `at=now()`.
Requests (JSON, sorted keys, `method="POST"`): path `/fake-chat/canonical`, body `{"kind": "message"|"press"|"reaction"|"leave", "id": "<provider id>", "sender": "<chat user id>", "bot": bool, "at": <iso>, ...}` with message `text`, `room_id` (absent for a direct message), `thread_id`, `attachments` (list of `{kind, ref, size_bytes, media_type}`); press `message_ref`, `action_id`; reaction `message_ref`, `emoji_id` (becomes `action_id`); leave `room_id`. Status path `/fake-chat/status`, body `{"at","error","id","state"}`. A path `/fake-chat/<name>` where `<name>` is a key of `DIALECTS` is parsed by that parser with the JSON body and `now()`; any other path gives `None`. `request_for_*` without a provider id take `in-<n>` ids from the fake's own counter (reset by `reset()`); with one they repeat it (redelivery). A press, reaction or leave from a bot sender is built with `bot` true and parsed with `sender_is_bot` true. `parse_*` answer `None`, never raise, for a bad path, non-object body or a field the contract models refuse. Sender chat ids go in `Address(kind="chat_user_id", value=...)`.

## Context (read these, nothing else)
`packages/tl-testkit/src/tl_testkit/channels/harness.py`, `scripted.py`, `packages/tl-testkit/src/tl_testkit/channels/fake_sms.py` (the model; from T03, or read its ticket `docs/tickets/P2-FIELD/T03-fake-sms.md` if not yet merged), `packages/tl-core/src/tl_core/channels/types.py` (read, do not copy), `docs/templates/haiku-report.md`.

## Allowed paths
`packages/tl-testkit/src/tl_testkit/channels/fake_chat.py`, `dialects.py` (create); `packages/tl-core/tests/test_channels_fake_chat.py` (create); `docs/reports/P2-FIELD/T04a.md`. Not allowed: `scripted.py`, `harness.py`, `fake_sms.py`, any pyproject, `uv.lock`, `tl_core`.

## Tests to add (`packages/tl-core/tests/test_channels_fake_chat.py`; builds `FakeChat()` directly)
- `isinstance(FakeChat(), ChannelAdapter)`; `supports_edit` true; `capabilities` equals the constant; `provider() is provider()`; the capability set passes `reserved_set(capabilities.reserved_optout_words)`.
- send: direct and room destinations; three actions kept on the outbox entry; 2000 passes and 2001 is refused by the model (the fake adds no second bound); a phone-kind `to` fails `wrong_address_kind`; scripted `fail_next`, `rate_limit(5)` and `block` (one case each); `edit` appends to `edits`, keeps the id, fails `unknown_message` for an id not sent, fails when scripted.
- inbound through `parse_inbound(request_for_*)`: a direct message (`room_kind == "direct"`, no room id), a room message (`room_kind == "room"`, room id kept), a thread id kept, a bot sender (`sender_is_bot` true; false by default), two attachments kept; a press is `InboundInteraction(kind="button")` with the action id and `message_ref` (the id of a message the test sent first); a reaction is `kind="reaction"` with `action_id == emoji_id`; a leave is `kind="left"` with no `action_id` and no `message_ref`, `room_kind == "room"`; a redelivered request parses to the same `provider_message_id` twice; two requests without ids get different ids.
- dialect hook: with `DIALECTS` monkeypatched to `{"x": parser}` a request on `/fake-chat/x` returns the parser's result and the parser received the decoded body and an aware time; an unknown dialect path gives `None`.
- status as T03; garbage as T03 (empty body, `b"[]"`, `b"\xff"`, wrong path, 65536-byte body, bad field) all `None`.
- the AST check of T03 on `fake_chat.py` and `dialects.py`.

## Acceptance
```
just check
mkdir -p .gate && just gate packages/tl-core/tests/test_channels_fake_chat.py packages/tl-core/tests/test_channels_scripted.py | tee .gate/summary.txt
```
Expected: `gate: PASS`. No test loads the entry-point group here. Commits `P2-FIELD-T04a: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-FIELD/T04a.md` (deviations first, at most 60 lines, at most 5 output lines per command).

## Decision envelope
D? the leave interaction's `room_kind` is `room`, default yes. D? the message store is the outbox (no second store), default yes.

## Escalation triggers
Stop and report *Blocked* if: `ScriptedBase` or the protocol does not fit; a contract model refuses a value the ticket says to build; the diff passes 450 lines; a file outside Allowed paths must change; two attempts at one failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
(supervisor writes here)
