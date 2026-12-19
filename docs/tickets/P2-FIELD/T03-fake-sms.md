# P2-FIELD-T03: the fake SMS adapter

Status: ready (r2 2026-12-19; dispatch stacked on T02a)
Tier: haiku
Kind: ticket
Review: lite (a test double with its own tests; no access, SQL, route or screen)
Labels: tests, testkit
Depends on: T02a (the harness protocol and `ScriptedBase`; branch `p2/field-t02a-harness-base`), S1 merged
Branch: `p2/field-t03-fake-sms`
Worktree: `/home/user/wt/field-t03`

## Haiku-ability check (`01-tiers.md` section 6), run r2
1 reads: harness.py, scripted.py, the capability model in types.py, this ticket: yes. 2 contract and T02a files are in the branch it stacks on: yes. 3 the test is specified below: yes. 4 about 130 lines of code and 150 of test, 2 files: yes. 5 no Sonnet-table row (the double parses its own JSON, never a provider's): yes. 6 no schema, dependency or interface change (the entry point `fake-sms` exists since S1): yes. 7 yes.

## Goal
`tl_testkit.channels.fake_sms` holds `FakeSms`, an in-process SMS adapter that satisfies `ScriptedAdapter` and `ChannelAdapter`, and `provider()`, the entry-point callable of `throughline.channels` entry `fake-sms` (S1 wrote `fake-sms = "tl_testkit.channels.fake_sms:provider"`; nothing else in any pyproject changes). Every test and demo clause that needs SMS runs on it.

## Brief references (pasted; ADR-0035 d12, S1 spec)
SMS: `address_kind` phone_e164; direct messages only; no threads, no actions, no edit; segments 160 (GSM) and 70 (Unicode); a per-number rate limit; one MMS photo; no bot flag; no reserved words of its own (the carrier set is core's). Redelivery repeats the `provider_message_id`. The dedupe id is `<adapter>:<provider message id>` (core's `replay_id`).

## Interfaces (fixed here)
Capabilities of `FakeSms` (a module constant `CAPABILITIES`):
```python
ChannelCapabilities(address_kind="phone_e164", rooms=("direct",), threads=False, actions=(), edit=False,
    max_body_chars=1600, segment_chars=160, unicode_segment_chars=70,
    rate_limit=RateLimit(per="number", max_per_second=1), max_attachments=1, media_kinds=("image",),
    max_attachment_bytes=5_000_000, fetch_hosts=("media.fake-sms.invalid",), read_receipts=False,
    reports_bot_flag=False, reserved_optout_words=())
```
```python
class FakeSms(ScriptedBase):                       # no edit method: capabilities.edit is false
    name = "fake-sms"; capabilities = CAPABILITIES
    def __init__(self, *, clock: Callable[[], datetime] | None = None) -> None   # adapter_name "fake-sms"
    def send(self, message: OutboundMessage) -> SendReceipt
    def parse_inbound(self, request: ChannelRequest) -> InboundMessage | InboundInteraction | None
    def parse_status(self, request: ChannelRequest) -> DeliveryStatus | None
    def request_for_message(...) / request_for_status(...)   # as ScriptedAdapter
def provider() -> FakeSms    # the one process-wide instance, created on first call; the registry and the demo share its outbox
```
Behaviour of `send`: `check_send(message)` first (scripted errors), then, in this order, `SendFailed("direct_only")` when `room_id` is set, `SendFailed("actions_unsupported")` when `actions` is non-empty, `SendFailed("body_too_long")` when the body is over `max_body_chars`; `units` = segments: body all ASCII gives `ceil(len / 160)`, any non-ASCII character gives `ceil(len / 70)` (the double's own counting; the product rule is T8, never imported here); then `record(message, units)`. An outbound `to` must be a `phone_e164` address, else `SendFailed("wrong_address_kind")`.
Requests (JSON bodies with sorted keys, `method="POST"`, headers `()`): message `path="/fake-sms/inbound"` body `{"at": <iso>, "from": "+1...", "id": "<provider id>", "media": [{"media_type", "ref", "size_bytes"}], "text": "..."}`; status `path="/fake-sms/status"` body `{"at", "error", "id", "state"}`. `request_for_message` without a `provider_message_id` takes `next_id()`-style `in-<n>` ids from its own counter (reset by `reset()`); with one it repeats it (redelivery). It raises `ValueError` for `room_id`, `thread_id` or `sender_is_bot=True` (SMS cannot express them) and when `sender.kind` is not `phone_e164`. `parse_inbound` answers `None` (never raises) for another path, a body that is not a JSON object, or a field that fails the contract models; the parsed `InboundMessage` has `adapter="fake-sms"`, `room_kind="direct"`, `sender_is_bot=False`, `received_at` from the body `at`. `parse_status` answers `None` the same way for a message path.

## Context (read these, nothing else)
`packages/tl-testkit/src/tl_testkit/channels/harness.py`, `scripted.py` (from T02a), `packages/tl-core/src/tl_core/channels/types.py` (`ChannelCapabilities`, `InboundMessage`, `DeliveryStatus`, `ChannelRequest`; read, do not copy), `packages/tl-testkit/pyproject.toml` (the entry point, read only), `docs/templates/haiku-report.md`.

## Allowed paths
`packages/tl-testkit/src/tl_testkit/channels/fake_sms.py` (create); `packages/tl-core/tests/test_channels_fake_sms.py` (create); `docs/reports/P2-FIELD/T03.md`. Not allowed: `scripted.py` and `harness.py` (a defect there is Blocked), any pyproject, `uv.lock`, `tl_core`.

## Tests to add (`packages/tl-core/tests/test_channels_fake_sms.py`; builds `FakeSms()` directly, never through the registry)
- `isinstance(FakeSms(), ChannelAdapter)`; `capabilities` equals the constant; `supports_edit` is false and `hasattr(FakeSms(), "edit")` is false; `provider() is provider()`; `provider().name == "fake-sms"`.
- send: a 160-character ASCII body is 1 unit, 161 is 2; a body with one non-ASCII character of 70 characters is 1, 71 is 2; the receipt has adapter `fake-sms`, a fresh id and an aware time from the clock; the outbox holds the message and receipt; over 1600 characters, a `room_id`, an action, and a chat-kind address each fail with their code and add nothing to the outbox.
- scripted: `fail_next`, `rate_limit(5)` and `block` behave as T02a defines (one case each, through `send`).
- inbound: `parse_inbound(request_for_message(addr, "PI-311 handrail fixed"))` is an `InboundMessage` with the text, `sender == addr`, `address_kind == "phone_e164"`; a redelivery with the same `provider_message_id` parses to the same id twice; one with a photo in `attachments` keeps kind, size and media type; the request helpers raise `ValueError` for room, thread, bot flag and a chat-kind sender; `STOP` is an ordinary message here (the double does not interpret words).
- status: `request_for_status(id, "delivered")` parses to a `DeliveryStatus` with that state; a status request gives `None` from `parse_inbound` and a message request `None` from `parse_status`.
- garbage: an empty body, `b"[]"`, `b"\xff"`, a wrong path, a body of 65536 bytes and a JSON message with a bad phone number each give `None` without raising.
- the double imports no `socket`, `http`, `urllib`, `time`, `random` (AST of `fake_sms.py`).

## Acceptance
```
just check
mkdir -p .gate && just gate packages/tl-core/tests/test_channels_fake_sms.py packages/tl-core/tests/test_channels_scripted.py | tee .gate/summary.txt
```
Expected: `gate: PASS`. Do not run a test that loads the entry-point group (T02b does; the installed metadata may need `uv sync`). Commits `P2-FIELD-T03: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-FIELD/T03.md` (deviations first, at most 60 lines, at most 5 output lines per command).

## Decision envelope
D? `units` counting as stated, default yes. D? the instance created by `provider()` is never reset by the module, default yes (tests call `reset()`).

## Escalation triggers
Stop and report *Blocked* if: `ScriptedBase` or the protocol does not fit what this ticket needs; a contract model refuses a value the ticket says to build; a file outside Allowed paths must change; two attempts at one failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
(supervisor writes here)
