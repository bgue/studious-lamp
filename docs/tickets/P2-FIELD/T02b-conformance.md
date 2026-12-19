# P2-FIELD-T02b: the adapter conformance functions and the suite both fakes pass

Status: ready (r2 2026-12-19; dispatch after T03 and T04a merge; with them it is the G1 condition "both fakes pass one conformance suite", ADR-0035 d11)
Tier: haiku
Kind: ticket
Review: full (the bar every real adapter must also pass; a weak check here freezes a weak contract)
Labels: tests, testkit
Depends on: T02a, T03 and T04a merged (the protocol, `ScriptedBase`, `FakeSms`, `FakeChat`); T04b not needed
Branch: `p2/field-t02b-conformance`
Worktree: `/home/user/wt/field-t02b`

## Haiku-ability check (`01-tiers.md` section 6), run r2
1 reads: harness.py, the two fakes' ticket interfaces (the code is in the tree), reserved.py signatures, this ticket: 5, yes. 2 every interface exists after T02a, T03, T04a: yes. 3 the suite is specified rule by rule with its broken variants: yes. 4 about 200 lines of code and 220 of test, 2 files: borderline yes; split trigger: diff over 450 lines, stop and report (the supervisor splits the rules into two tickets). 5 no Sonnet-table row (checks over the public contract, no engine, no auth): yes. 6 no schema, dependency or interface change: yes. 7 yes (the full reviewer checks each rule against the table).

## Goal
`tl_testkit.channels.conformance` holds `check_adapter_conformance(factory)`: the one set of rules every channel adapter, fake or real, must pass (bounds, no provider field, address kinds, room and thread handling, edit, action events, rate limit and other send errors, opt-out signals, redelivery). `packages/tl-core/tests/test_channels_conformance.py` runs it on `FakeSms` and `FakeChat`, on both as loaded through the registry with the dev flag, and proves each rule catches a broken adapter. A real adapter later runs the same function.

## Brief references (pasted; ADR-0035 d13, d14, ADR-0037 d2)
"A conformance suite in core tests that every adapter, fake or real, must pass: bounds, no provider field, address kinds, room and thread handling, edit, action events, rate limit, opt-out signals, redelivery dedupe, and the reserved-word test of ADR-0037 d2 run against the words the adapter declares." Rate limits are data: "slow down" is `RateLimited(retry_after_s)`, not a failure. Reserved words: an opt-out word alone or followed by words is an opt-out; `HALT <key>` is not; `Y`, `YES`, `NO` are not reserved; an adapter may not declare `Y`, `YES`, `NO` or `HALT`.

## Interfaces (verbatim from the tree; import from `tl_core.channels` and `tl_testkit.channels.harness`)
`ChannelAdapter`, `ChannelCapabilities`, `OutboundMessage`, `ChannelAction`, `Address`, `InboundMessage`, `InboundInteraction`, `DeliveryStatus`, `ChannelRequest`, `SendFailed`, `RateLimited`, `Blocked`, `ChannelError`, `MAX_BODY_CHARS`, `MAX_REQUEST_BYTES`, `supports_edit`, `replay_id`, `is_opt_out`, `reserved_set`, `ReservedWordError`; `ScriptedAdapter`, `ScriptedChat` (T02a; the request helpers and `fail_next`, `rate_limit`, `block`, `unblock`, `reset`, `outbox`).

## Interfaces (to create)
`packages/tl-testkit/src/tl_testkit/channels/conformance.py`
```python
class ChannelConformanceViolation(AssertionError): ...   # message: "channel adapter <name>: <rule>: <what>"
RULES: tuple[str, ...] = ("protocol", "address_kind", "bounds", "rooms_threads", "redelivery", "bot_flag",
    "parse_none", "send_errors", "edit", "actions", "optout")
SAMPLE_ADDRESSES = {"phone_e164": ("+14165550101", "+14165550102"), "chat_user_id": ("u_1001", "u_1002")}
def check_rule(factory: Callable[[], ScriptedAdapter], rule: str) -> None   # a fresh adapter per rule
def check_adapter_conformance(factory: Callable[[], ScriptedAdapter]) -> tuple[str, ...]  # all rules, in order; returns RULES
```
Rules (a rule that does not apply to the capabilities passes by checking the negative):
- `protocol`: an instance of `ChannelAdapter`; `name` matches `^[a-z][a-z0-9-]{1,31}$`; `capabilities` is a `ChannelCapabilities`; `supports_edit(a)` equals `capabilities.edit`; `reserved_set(capabilities.reserved_optout_words)` does not raise; every harness method is callable.
- `address_kind`: a parsed message from a sample address of `capabilities.address_kind` is exactly `type(...) is InboundMessage` with `sender.kind` and `address_kind` equal to the capability, `adapter == name`, and `set(model_dump()) == set(InboundMessage.model_fields)` (no provider field).
- `bounds`: a body of `max_body_chars` is accepted with a receipt of `adapter == name`, `units >= 1`, an aware `at`; one character more, when still within `MAX_BODY_CHARS`, raises `SendFailed`; the failed send leaves the outbox as it was; a message to an address of the other kind raises `SendFailed`.
- `rooms_threads`: with `"room"` in `rooms`, a message with `room_id` parses to `room_kind == "room"` and the id kept; without it the helper raises `ValueError`; with `threads`, a `thread_id` is kept; without, the helper raises `ValueError`.
- `redelivery`: the same request parsed twice gives equal `provider_message_id`; two requests without ids give different ids; `replay_id(name, id)` does not raise.
- `bot_flag`: default `sender_is_bot` is false; with `reports_bot_flag`, a bot sender parses as true; without it the helper raises `ValueError` for a bot sender.
- `parse_none`: a status request parses with `parse_status` to a `DeliveryStatus` of the asked state and gives `None` from `parse_inbound`; a message request gives `None` from `parse_status`; an empty body, `b"[]"`, `b"\xff"`, a path no adapter owns and a body of `MAX_REQUEST_BYTES` bytes give `None` from both without raising.
- `send_errors`: `fail_next("boom")` raises `SendFailed` with reason `boom`; `rate_limit(7)` raises `RateLimited` with `retry_after_s == 7` and the next send passes; `block(addr)` raises `Blocked` for that address and not another; each leaves no outbox entry; a send raises no other exception type.
- `edit`: with `capabilities.edit`, a sent message edited keeps its `provider_message_id`, the entry's `edits` holds the new message, an edit of an id never sent raises `SendFailed`; without it the adapter has no `edit` attribute.
- `actions`: with `buttons` in `actions` (and `ScriptedChat`), a message with three actions keeps three on the outbox entry, and a press built with `request_for_press` on its receipt id parses to `InboundInteraction(kind="button")` with that action id and `message_ref`; with `reactions`, `request_for_reaction` parses to `kind="reaction"`; with `"room"` in `rooms` and chat, `request_for_leave` parses to `kind="left"` with no `action_id` and no `message_ref`; without actions, sending a message with an action raises `SendFailed`.
- `optout`: for every declared word `w` and the core words `STOP`, `QUIT`, `ARRET`: `is_opt_out(w, declared)` and `is_opt_out(f"{w} crane zone B", declared)` are true; `is_opt_out("HALT crane zone B", declared)`, `is_opt_out("Y")`, `YES` and `NO` are false; a message with text `STOP crane zone B` parses with its text unchanged (an adapter does not interpret words); `ReservedWordError` is raised by `reserved_set(("YES",))`.

## Context (read these, nothing else)
`packages/tl-testkit/src/tl_testkit/channels/harness.py`, `packages/tl-testkit/src/tl_testkit/contract/scan_card_harness.py` (the style: a violation class, rule words in messages), `packages/tl-core/src/tl_core/channels/reserved.py` (signatures only), `packages/tl-core/tests/test_channels_registry.py` lines 1 to 60, `docs/templates/haiku-report.md`. The two fakes are read through their tests `test_channels_fake_sms.py`, `test_channels_fake_chat.py`, not their code.

## Allowed paths
`packages/tl-testkit/src/tl_testkit/channels/conformance.py` (create); `packages/tl-core/tests/test_channels_conformance.py` (create); `docs/reports/P2-FIELD/T02b.md`. Not allowed: either fake, `scripted.py`, `harness.py`, `tl_core`, any pyproject, `uv.lock`. A fake that fails a rule is Blocked, not edited here.

## Tests to add (`packages/tl-core/tests/test_channels_conformance.py`)
- Parametrised over `FakeSms` and `FakeChat` (constructed directly): `check_adapter_conformance(lambda: FakeX())` returns `RULES`.
- Through the registry: `load_channels(allow_fakes=True)` holds `fake-sms` and `fake-chat`; `check_adapter_conformance(lambda: adapter_after_reset)` passes on each loaded instance (call `reset()` first); `load_channels(allow_fakes=False)` raises `ChannelLoadError` (the installed group names the fakes). If the group is empty because the installed metadata is stale, run `uv sync` once; report it.
- One broken adapter per rule, built as a small subclass of `FakeSms` or `FakeChat` in the test (an override of one method), each making `check_rule` raise `ChannelConformanceViolation` with the rule word in the message: `protocol` (name not matching), `address_kind` (parse returns the wrong sender kind), `bounds` (send does not refuse the over-long body), `rooms_threads` (drops the room id), `redelivery` (a fresh id on every parse), `bot_flag` (always false), `parse_none` (`parse_inbound` raises on an empty body), `send_errors` (`check_send` returns without raising for a block), `edit` (an edit that changes the id), `actions` (a press that parses as a reaction), `optout` (`parse_inbound` drops the first word of the text, so an adapter that interprets words is caught).
- `check_rule(factory, "nope")` raises `ValueError`; `RULES` is pinned as the tuple above.

## Acceptance
```
uv sync
just check
mkdir -p .gate && just gate packages/tl-core/tests/test_channels_conformance.py packages/tl-core/tests/test_channels_fake_sms.py packages/tl-core/tests/test_channels_fake_chat.py | tee .gate/summary.txt
```
Expected: `gate: PASS`. Commits `P2-FIELD-T02b: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-FIELD/T02b.md` (deviations first, at most 60 lines, at most 5 output lines per command; list each fake defect found as Blocked, never fixed).

## Decision envelope
D? a rule that cannot apply passes by its negative check, default yes. D? the sample addresses are the two per kind above, default yes.

## Escalation triggers
Stop and report *Blocked* if: a fake fails a rule and the fix is in the fake; a rule needs a contract change; the diff passes 450 lines; a file outside Allowed paths must change; two attempts at one failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
(supervisor writes here)
