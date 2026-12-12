# ADR-0039 — SMS provider and chat platform: selection criteria, one SMS adapter first, chat second

Status: proposed
Date: 2026-12-11
Deciders: owner (decides the provider; approver of every gate); orchestrator (draft). Spend, a licence or terms of
service, and a new connector: a human gate (§25.5, integration builder "review + staging test against sandbox").
Brief sections: §18 (integration), §25.5. Builds on ADR-0006 (dependency licences), ADR-0035. Spec:
`build-spec/specs/field-channel.md` (slate row ADR-H5; plan check F10, F12, F18 bind this draft). Owner answers
2026-12-11: FQ1 (criteria table and fake adapter now, provider picked before the pilot) and FQ2 (the chat platform the
pilot crews already use, after SMS) agreed.

## Context
The channel contract and the fake adapter (ADR-0035) let every slice before the provider pilot run with no provider.
The owner picks one SMS option before the pilot slice; this ADR fixes how. No vendor is named here: options are
categories, and the owner's shortlist is scored against the table at selection time.

## Decision
1. **One SMS adapter first, on the ADR-0035 contract; one chat adapter second**, after the SMS pilot (FQ2).
2. **The owner selects** from a shortlist scored on the criteria below, before the sandbox adapter is built. The
   choice, the score and the terms are recorded as an amendment to this ADR.
3. **Must-haves (a fail on any excludes an option):** signed callbacks the core verifier can check (ADR-0035 d5);
   delivery receipts by callback; a sandbox or test mode with no real sends; sender registration and consent
   features for each pilot country; a data-processing agreement and a stated data region; API terms that allow use
   from a connector package under ADR-0006.
4. **The sandbox test is the gate.** A staging test against the provider sandbox (§25.5) runs before any real send.
5. **Region and consent.** Destination country allowlist `channel.countries` (default: the pilot project's country
   only); no send to an unbound number except proof codes (ADR-0036 d2); consent rules per country checked by a
   legal review before the pilot.

| Criterion | What we check | Weight |
|---|---|---|
| Callback signing | Scheme, key rotation, timestamp in the signed bytes | Must |
| Delivery receipts | Delivered, failed and reason; price in the receipt | Must (price: high) |
| Sandbox | Test numbers, simulated inbound and receipts, no charge | Must |
| Region and data residency | Where bodies and numbers are stored and for how long | Must |
| Consent and registration | Sender registration, opt-out handling, country rules | Must |
| Cost | Per segment both directions, photo message multiple, number rental, minimums | High |
| Media | Photo inbound and outbound, size limit | High |
| Throughput and limits | Per-number rate, queueing, error codes | Medium |
| SIM-swap signal | Offered or not (option for ADR-0036 d7) | Low |
| Exit | Number porting, export of logs | Medium |

| Option category | For | Against |
|---|---|---|
| Global messaging API provider | Many countries, sandbox, receipts | Price per segment; data region may be fixed |
| Regional aggregator | Local rates and registration | Fewer features; signing varies |
| Self-hosted gateway (a phone or modem) | Cheapest per message | No receipts at scale, a device on site, weak signing; not for production |
| Chat: the work chat the crews use | Already installed | Workspace admin consent; per-tenant set-up |
| Chat: a consumer app's business messaging API | Everyone has it | Template approval rules, per-conversation pricing |
| Chat: an open federated protocol | No vendor lock | Few crews use it |
Recommendation: a global messaging API provider or a regional aggregator that passes every must-have; the
self-hosted gateway only for a lab demo. For chat, the platform the pilot crews already use (FQ2).

## Consequences
- Contracts changed: none (adapters sit on the frozen ADR-0035 contract); settings `channel.countries` and the
  per-segment price and media weight of ADR-0037 d13 get their pilot values from the chosen option.
- Gates affected: spend (contract and monthly cap, ADR-0037 d13), licence and terms review, sandbox test, legal review.

## Size and dependencies
- Size: 3 points for the criteria and selection support, plus about 8 per adapter (the SMS adapter in the pilot).
- Depends on: ADR-0035 (contract, verifier), ADR-0036 (consent), ADR-0037 (spend). The sandbox adapter can run beside
  replies, needing only the notices slice (plan check F12).

## Sec rows
| Threat | Control |
|---|---|
| Unsigned or weakly signed callbacks | Must-have signing checked by the core verifier (d3) |
| Data stored outside an agreed region | Must-have data region and agreement (d3) |
| Messaging fraud to premium numbers | Country allowlist, no sends to unbound numbers (d5) |
| Credentials | Held in `int_secret`, never in the repository or the adapter (ADR-0035 d3) |

## Not decided here
- Which provider and which chat platform (the owner, before the pilot and after it respectively).
- Per-segment price and photo weight values (from the chosen provider's price list).
- Whether a SIM-swap signal is used (only if the chosen provider offers one).
