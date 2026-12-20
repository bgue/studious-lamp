# ADR-0035 — Channel contract and adapter registry: one frozen interface, adapters as connectors, a fake first

Status: accepted
Accepted: 2026-12-19 by the owner (the amended draft). Each build piece of this ADR still passes its human gate at merge: schema merge, security review and spend, as named under Deciders.
Date: 2026-12-11
Amended 2026-12-19 (owner decision 2: chat is first class; the contract is proven by two fake adapters, SMS and chat)
Deciders: owner (decides; approver of every gate); orchestrator (draft). New core interface, new entry-point group,
new inbound signature verifier and a schema merge: a human gate (§25.5, schema steward, integration builder, and
"security-sensitive code always needs a named human reviewer").
Brief sections: §1, §18 (integration), §18.12, §18.13, §22, §25.5. Builds on ADR-0017 (integration layer),
ADR-0030 (`ScanCardProvider` pattern), ADR-0033 (frozen contract pattern). Spec: `build-spec/specs/field-channel.md`
(design memo; slate row ADR-H1; plan check F3, F7, F13 bind this draft).

## Context
The owner put SMS, and later one chat platform, on the roadmap as the edge of the field loop (roadmap row 4,
owner answers F1 and F2 confirmed 2026-12-11: notices first, replies second; first loop a punch or scaffold by QR
with a text). Nothing of the channel is built: `packages/tl-core/src/tl_core/channels/` does not exist. What exists
and is reused (built, checked on this branch):
- Inbound endpoints with verification, replay refusal and a pending cap: `tl_core/integration/inbound/`
  (`verify.py` with `verify_hmac` and `verify_jwt`; `gate.py` with the `int_replay` row and `ReplayError`).
- The kill switch `integration.kill_switch`, read per batch (`tl_core/integration/killswitch.py`, `kill_switch_on`).
- Outbound actions with egress checks and retrying jobs (`tl_core/integration/actions/`, `action_jobs.py`).
- Signing secrets held only in `int_secret` (`tl_core/integration/secrets.py`).
- The plugin pattern: `tl_core/qr/types.py` and `qr/registry.py`, entry-point group `throughline.scan_cards`.
Provider callbacks are signed with schemes that are neither Standard Webhooks HMAC nor JWT (plan check F3), so a
new verifier is needed. Idempotency keys (`services/idempotency.py`, P2-X1) are per actor and command, so they cannot
dedupe a provider's redelivery of one message (plan check F7).

## Decision
1. **One frozen contract in core, `tl_core/channels/types.py`** (designed). It defines `OutboundMessage`,
   `SendReceipt`, `InboundMessage`, `InboundInteraction`, `DeliveryStatus` and `ChannelCapabilities`, and a
   `ChannelAdapter` protocol with four required members and one optional:
   `send(OutboundMessage) -> SendReceipt`,
   `parse_inbound(request) -> InboundMessage | InboundInteraction | None`,
   `parse_status(request) -> DeliveryStatus | None`, `capabilities`, and `edit(SendReceipt, OutboundMessage)`
   (present only when `capabilities.edit` is true). Every type is bounded (lengths, counts) and carries no
   provider field; core never sees one. The contract is shaped for SMS and chat together (d12); it is not an SMS
   contract with chat added later.
2. **Registry by entry point.** Adapters register under `throughline.channels`, loaded as `qr/registry.py` loads
   scan cards; a plugin that does not satisfy the protocol fails at load with one error type.
3. **Adapters are connector packages, not core.** One package per provider, outside `tl-core`; path and package
   name are set at the increment plan. An adapter holds no secret: it receives one from `int_secret` per call.
4. **Inbound rides ADR-0017.** A provider callback is an inbound endpoint (`tl_core/integration/inbound/`) of the
   channel's integration app. The endpoint verifies first, then the adapter parses. A miss is the fixed 404.
   Some chat platforms deliver ordinary messages over a connection the client opens (a socket), not as a signed
   callback (unverified, ADR-0039). Then the adapter package runs a small **listener** that hands each event to the
   same inbound endpoint, signed with a local scheme from the verifier list (d5); core has one inbound path and
   no special case for chat.
5. **A new signature verifier is a Sec builder piece.** Core keeps the verifier list closed: the piece adds
   provider schemes to `inbound/verify.py` (including a detached public-key signature scheme if a chat platform
   signs button callbacks that way, unverified, and the local listener scheme of d4) (constant-time compare, fail closed, the fixed 401, the timestamp window
   of ADR-0017). An adapter names a scheme from the list; it never verifies on its own. Human gate: security review.
6. **Dedupe of provider message ids by the inbound replay row.** The replay id is `<adapter>:<provider message id>`,
   written to `int_replay` in the same transaction as the delivery (`gate.py`, `accept_delivery`). A channel
   endpoint keeps replay rows for `channel.inbound_dedupe_hours` (default 72, set above the chosen provider's
   redelivery horizon). A duplicate is answered 200 to the provider and writes nothing. P2-X1 keys are not used here.
7. **Outbound rides actions.** `send` runs inside an action job with the existing retries and egress check; a
   final failure raises the web feed fallback (ADR-0038). `external` stays outside agent delegation (ADR-0029 d7).
8. **Ledger, never bodies.** `Channel.MessageReceived`, `Channel.MessageSent`, `Channel.DeliveryUpdated` carry ids,
   direction, binding id, adapter, a body MAC and status. Bodies and addresses live in purgeable operational tables
   (ADR-0036, ADR-0037).
9. **Two fake adapters ship first and back every test and demo** (d12, d13): a fake SMS adapter and a fake chat
   adapter. Each writes to an in-process outbox a test or demo can read, accepts scripted inbound and status calls,
   and declares capabilities a test can vary. No test touches a network.
10. **Kill switch.** `channel.kill_switch` (platform, company, project) is read per batch beside
    `integration.kill_switch`; while on, nothing is sent and inbound is stored but not acted on.
11. **Freeze.** The contract freezes at its merge, as ADR-0033 froze the fragment grammar: any change after that is
    version 2 of the contract and an owner decision. It does not merge until both fakes pass the conformance
    suite of d13.
12. **Capabilities cover chat** (amended 2026-12-19). `ChannelCapabilities` states, besides length, segments, media
    kinds and size, read receipts:

    | Capability | SMS fake | Chat fake | Why core needs it |
    |---|---|---|---|
    | `address_kind` | `phone_e164` | `chat_user_id` | An address is an opaque id plus its kind; a user id is not a phone number (ADR-0036) |
    | `rooms` | direct only | `direct`, `room` | A room has many readers; only direct messages carry personal content (ADR-0036 d12) |
    | `threads` | no | yes or no, per fixture | A reply that expects an answer is tied to a thread when the platform has one, else to the record key |
    | `actions` | none | `buttons`, `reactions`, or both | Confirm by press instead of a typed code (ADR-0037 d14) |
    | `edit` | no | yes | Disable a used or expired confirm and mark a message stale |
    | `rate_limit` | per number, per second | per route and per bot, with `retry_after` | A limit is data the notifier reads, never a failure (d14) |
    | `max_attachments`, media kinds | MMS photo | files, images; fetched from named hosts only | Quarantine (ADR-0037 d11) |
    | `sender_is_bot` flag on inbound | no | yes | Bots and webhooks never act as a person (ADR-0036 d13) |
    | `reserved_optout_words` | the carrier set | the platform's leave and block words | The adapter declares its own opt-out words; core adds them to the reserved set that no stop-work keyword may touch (ADR-0037 d2) |

    `OutboundMessage` gains `actions` (at most 3 labelled buttons with opaque ids), `reply_to` and `thread`.
    `InboundMessage` gains `address_kind`, `room_kind` (`direct` or `room`), an opaque `room_id`, `thread_id` and
    `sender_is_bot`. `InboundInteraction` carries the sender address, the opaque action id, the message it acts on
    and `kind` (`button` or `reaction`). Names and ids that a platform shows (display names, handles, server names)
    are not in the contract.
13. **The fake chat adapter** (a ticket, with the fake SMS adapter):
    - **In-process**, no socket, no network, no secret. It keeps an outbox and a message store a test or demo reads,
      including edits and the `actions` attached to each message.
    - **Scripted inbound:** a test or demo calls `inject_message(user, room, text, attachments)`,
      `press_button(user, message, action)`, `add_reaction(user, message, emoji)`, `leave(user)`, `block_bot(user)`
      and `rate_limit(retry_after)`.
    - **Two payload dialects as fixtures**: one Discord-shaped and one Revolt-shaped set of JSON files (message,
      button press, reaction, attachment, user leaves, rate-limit reply), written from public knowledge and marked
      unverified (ADR-0039). The fake parses both through the same `parse_inbound`; a fixture is replaced by a
      captured real payload when a real adapter is built. This proves the contract fits two different platform
      shapes before either is chosen.
    - **A conformance suite** in core tests that every adapter, fake or real, must pass: bounds, no provider field,
      address kinds, room and thread handling, edit, action events, rate limit, opt-out signals, redelivery dedupe
      (d6), and the reserved-word test of ADR-0037 d2 run against the words the adapter declares. The SMS fake and the chat fake both pass it, and the real adapters run the same suite.
    - **Tests and the demo run on the fakes.** `dev/demos/P2-FIELD1.sh` and the F2 demo (ADR-0039 build order)
      run once per fake, with no outside service.
14. **Rate limits are data.** A send answered "slow down" raises one closed error type carrying `retry_after`. The
    action job waits and retries within its retry budget; it is not a failed send and does not trip the web feed
    fallback until the budget is spent (ADR-0038). Adapters report the limit they hit; core never guesses a
    platform's limits.

## Options considered
| Option | For | Against |
|---|---|---|
| Integration actions and endpoints only, no channel contract | Nothing new in core | Every provider re-implements parsing, capabilities and status; chat adds a second shape |
| **Frozen `tl_core/channels` contract, entry-point registry, adapters as connectors (recommended)** | One shape for SMS and chat; reuses ADR-0017 verification, replay, actions and kill switch | A new frozen interface to keep |
| One module per provider | Simple first step | Provider fields leak into core records; a second provider doubles the work |
| SMS contract first, chat added later (the draft of 2026-12-11) | Smaller first step | A contract shaped by phone numbers and 160 characters would be reshaped for chat after the freeze; the owner decided chat is first class (2026-12-19) |

## Consequences
- Contracts changed: new `tl_core/channels/types.py` (frozen at merge, after both fakes pass the conformance suite); new entry-point group `throughline.channels`;
  `inbound/verify.py` gains provider schemes; three `Channel.*` events and two settings in `schema/settings/platform.yaml`.
- Tickets: the two fake adapters, the fixtures and the conformance suite, CLI reads and docs are tickets; contract, registry and verifier are builder pieces
  (plan check F13).
- Gates affected: schema merge (events, settings), security review (verifier), core interface review.

## Size and dependencies
- Size: about 10 points (contract and registry 3, verifier piece 3, two fake adapters, fixtures and conformance suite 4). Up 2 from the draft of 2026-12-11.
- Depends on: ADR-0017 (built), ADR-0030 and ADR-0033 patterns. Needed by ADR-0036, 0037, 0038, 0039.

## Sec rows
| Threat | Control |
|---|---|
| Spoofed callback | Signature verified in core before parse (d4, d5); fixed 401 and 404 |
| Redelivery or replay | `int_replay` row keyed on the provider message id (d6); ADR-0017 timestamp window |
| Provider field or secret leaks into core or logs | Bounded contract types, no provider field (d1); secrets only in `int_secret` (d3) |
| Runaway sends | Kill switch per batch (d10); caps and spend stop in ADR-0038 and ADR-0037; rate limits honoured (d14) |
| Bot or webhook author treated as a person | `sender_is_bot` in the contract; core refuses it (d12; ADR-0036 d13) |
| Listener forges events into the inbound path | The listener signs with a local verifier scheme; the endpoint verifies like any callback (d4) |
| A fixture is wrong about a real platform | Fixtures marked unverified; replaced by captured payloads in the real adapter's sandbox test (d13) |

## Not decided here
- Which SMS provider or which chat platform (ADR-0039; the owner picks both). Identity and consent (ADR-0036). How text becomes a command
  (ADR-0037). The workflow binding of text steps (ADR-H7, after the pilot set). Package names and paths of adapters.

## Owner decisions 2026-12-19
Owner words: "the chat platform (discord / revolt) has to be first class or mocked to build and demo this thing".
- Chat is no longer second after SMS. The contract is proven by two adapters from the start: a fake SMS adapter and
  a fake chat adapter (d9, d12, d13).
- **Accepted 2026-12-19** by the owner. Each build piece (contract, verifier, fakes) still passes its human gate at
  merge: schema merge, security review of the verifier, core interface review.
- **Providers deferred** (owner: "We'll configure sms and chat platforms later"): the build proceeds on the two
  fakes only (ADR-0039 demo path A); no real adapter is built until the owner configures one.
- **Discussion log** (owner: "SMS into our chat platform will be the discussion log"; confirmed by the owner
  2026-12-19: yes, the record thread is the log; a thread message goes out as text or chat only under the message
  relay rules of ADR-0038, otherwise as a fixed notice). SMS and external chat are transports into Throughline's own record thread, not separate logs
  (ADR-0037 d17). The contract is unchanged by this: an `InboundMessage` is parsed and checked as before, and ADR-0037
  d17 decides what is appended to a thread. The message relay (option B, accepted 2026-12-19, "Sure let's do B") is a person-chosen, off-by-default send of a thread message, defined in ADR-0038; the contract needs nothing new for it, since a relay is an ordinary `OutboundMessage` to a bound address.
- A real chat adapter for Discord or Revolt is a first-class target (ADR-0039). Whichever is chosen must be
  buildable and demoable without outside services where the sandbox bars them, so the fakes carry tests and demos.
- Consequence for the plan: the contract does not freeze (d11) until both fakes pass the conformance suite.

## Plan notes 2026-12-19 (P2-FIELD plan check; orchestrator default, owner review pending)
- **d4, d5 (slice amendment).** The first build slice (P2-FIELD) receives inbound only in process, through `receive(adapter, request)`, on the two fakes. The HTTP callback route, the provider signature verifiers and the chat listener scheme are built with the first real adapter, not before; until then `receive()` is the only trust boundary and nothing may call it from `tl_api`, `tl_web`, `tl_mcp`, `tl_cli` or a module. No real inbound before route, verifier and listener are merged and reviewed (pre-live gate). DEFERRED row at DONE. The replay row (d6) of the slice uses an endpoint id per adapter instance and its own prune by `channel.inbound_dedupe_hours`.
- **d12 (contract delta).** `InboundInteraction.kind` also takes `left` (a user left a room or server), for which `action_id` and `message_ref` are optional; a `left` does not opt out a direct binding. A closed `Blocked` send error reports a blocked bot or closed direct messages (ADR-0036 d14). Taken only if the S1 piece merges to the integration branch; reopenable until DONE.
- **d9, d13 (fakes in production).** The fakes live in `tl-testkit`; `load_channels` refuses any adapter named `fake-*` unless a dev flag is on (default off), and no package source imports `tl_testkit`.
- **d10 (kill switch, S4; owner rule "STOP wins").** While `channel.kill_switch` is on, nothing is sent. In process, an opt-out word (or the stop press) from a bound sender is still applied: the binding is opted out, no confirmation is sent, nothing else is routed. Everything else, `HALT` included, returns `killed`: it is not read, stored or acted on, and no replay row is written, so the first slice relies on the provider's redelivery after the switch is off (there is no inbound store). "Stored but not acted on" in d10 applies to non-opt-out traffic only. **G8 precondition:** the future inbound route must not acknowledge the provider (a 2xx) for a message `receive` returned `killed` for; it answers a retryable status.
