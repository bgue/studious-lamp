# ADR-0035 — Channel contract and adapter registry: one frozen interface, adapters as connectors, a fake first

Status: proposed
Date: 2026-12-11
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
   `SendReceipt`, `InboundMessage`, `DeliveryStatus` and `ChannelCapabilities` (max characters, segments, media
   kinds and size, buttons, read receipts, threading), and a `ChannelAdapter` protocol with four members:
   `send(OutboundMessage) -> SendReceipt`, `parse_inbound(request) -> InboundMessage | None`,
   `parse_status(request) -> DeliveryStatus | None`, `capabilities`. Every type is bounded (lengths, counts) and
   carries no provider field; core never sees one.
2. **Registry by entry point.** Adapters register under `throughline.channels`, loaded as `qr/registry.py` loads
   scan cards; a plugin that does not satisfy the protocol fails at load with one error type.
3. **Adapters are connector packages, not core.** One package per provider, outside `tl-core`; path and package
   name are set at the increment plan. An adapter holds no secret: it receives one from `int_secret` per call.
4. **Inbound rides ADR-0017.** A provider callback is an inbound endpoint (`tl_core/integration/inbound/`) of the
   channel's integration app. The endpoint verifies first, then the adapter parses. A miss is the fixed 404.
5. **A new signature verifier is a Sec builder piece.** Core keeps the verifier list closed: the piece adds
   provider schemes to `inbound/verify.py` (constant-time compare, fail closed, the fixed 401, the timestamp window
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
9. **The fake adapter ships first and backs every test.** It writes to an in-process outbox a test or demo can read,
   accepts scripted inbound and status calls, and declares capabilities a test can vary. No test touches a network.
10. **Kill switch.** `channel.kill_switch` (platform, company, project) is read per batch beside
    `integration.kill_switch`; while on, nothing is sent and inbound is stored but not acted on.
11. **Freeze.** The contract freezes at its merge, as ADR-0033 froze the fragment grammar: any change after that is
    version 2 of the contract and an owner decision.

## Options considered
| Option | For | Against |
|---|---|---|
| Integration actions and endpoints only, no channel contract | Nothing new in core | Every provider re-implements parsing, capabilities and status; chat adds a second shape |
| **Frozen `tl_core/channels` contract, entry-point registry, adapters as connectors (recommended)** | One shape for SMS and chat; reuses ADR-0017 verification, replay, actions and kill switch | A new frozen interface to keep |
| One module per provider | Simple first step | Provider fields leak into core records; a second provider doubles the work |

## Consequences
- Contracts changed: new `tl_core/channels/types.py` (frozen at merge); new entry-point group `throughline.channels`;
  `inbound/verify.py` gains provider schemes; three `Channel.*` events and two settings in `schema/settings/platform.yaml`.
- Tickets: the fake adapter, CLI reads and docs are tickets; contract, registry and verifier are builder pieces
  (plan check F13).
- Gates affected: schema merge (events, settings), security review (verifier), core interface review.

## Size and dependencies
- Size: about 8 points (contract and registry 3, verifier piece 3, fake adapter and tests 2).
- Depends on: ADR-0017 (built), ADR-0030 and ADR-0033 patterns. Needed by ADR-0036, 0037, 0038, 0039.

## Sec rows
| Threat | Control |
|---|---|
| Spoofed callback | Signature verified in core before parse (d4, d5); fixed 401 and 404 |
| Redelivery or replay | `int_replay` row keyed on the provider message id (d6); ADR-0017 timestamp window |
| Provider field or secret leaks into core or logs | Bounded contract types, no provider field (d1); secrets only in `int_secret` (d3) |
| Runaway sends | Kill switch per batch (d10); caps and spend stop in ADR-0038 and ADR-0037 |

## Not decided here
- Which SMS provider or chat platform (ADR-0039). Identity and consent (ADR-0036). How text becomes a command
  (ADR-0037). The workflow binding of text steps (ADR-H7, after the pilot set). Package names and paths of adapters.
