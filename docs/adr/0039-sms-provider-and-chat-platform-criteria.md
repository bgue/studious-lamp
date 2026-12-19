# ADR-0039 — SMS provider and chat platform: selection criteria, two fakes first, chat first class

Status: proposed
Date: 2026-12-11
Amended 2026-12-19, again the same day with the owner's answers: providers deferred, pilot country Canada and the
United States, weights left as drafted (owner decision 2: chat is first class, so "chat second" is replaced; adds the Discord and Revolt
comparison, three demo paths, the build order and the open owner questions)
Deciders: owner (decides the SMS provider, the chat platform and the demo path; approver of every gate);
orchestrator (draft). Spend, a licence or terms of service, and a new connector: a human gate (§25.5, integration
builder "review + staging test against sandbox").
Brief sections: §18 (integration), §25.5. Builds on ADR-0006 (dependency licences), ADR-0035. Spec:
`build-spec/specs/field-channel.md` (slate row ADR-H5; plan check F10, F12, F18 bind this draft). Owner answers
2026-12-11: FQ1 (criteria table and fake adapter now, provider picked before the pilot); FQ2 (chat platform: the one
the pilot crews already use) is **superseded** by owner decision 2 of 2026-12-19, below.

**Reading the provider facts.** No outside lookup was possible while drafting. Every statement about Discord, Revolt
or an SMS vendor below is written from the repository and general knowledge and is marked **(U)**, unverified. Check
each (U) fact against the provider's own documentation before the owner relies on it. Nothing here is a quote.

## Context
The channel contract and the fake adapters (ADR-0035) let every slice before a real provider run with no provider.
The owner decided on 2026-12-19 that the chat platform (Discord or Revolt) "has to be first class or mocked to build
and demo this thing". So chat is built beside SMS from the first slice, on two fakes, and a real chat adapter is a
first-class target, not a later add-on. The owner picks the SMS provider and the real chat platform; this ADR fixes
how, and does not pick either. The build container has no Docker daemon (ADR-0002; `dev/docker-compose.yml` is
documentation for machines that have one), so anything that needs a container or a network runs outside the sandbox.

## Decision
1. **Two adapters on the ADR-0035 contract from the start: a fake SMS adapter and a fake chat adapter.** Slices F1 and
   F2 are demoable over both fakes (spec section 7). A real SMS adapter and a real chat adapter follow, in the order
   set by the owner's picks (d8). The earlier "one SMS adapter first, chat second after the SMS pilot" is withdrawn.
2. **The owner selects** the SMS option and the chat platform from shortlists scored on the criteria below, before the
   matching real adapter is built. The choice, the score and the terms are recorded as an amendment to this ADR. The
   chat platform is **not picked here**. **Deferred, not blocking** (owner, 2026-12-19: "We'll configure sms and chat
   platforms later"): the build proceeds on the two fakes only, and the scored comparison below is kept as
   reference for when the owner configures a provider.
3. **Must-haves for SMS (a fail on any excludes an option):** signed callbacks the core verifier can check (ADR-0035
   d5); delivery receipts by callback; a sandbox or test mode with no real sends; sender registration and consent
   features for each pilot country; a data-processing agreement and a stated data region; API terms that allow use
   from a connector package under ADR-0006.
4. **Must-haves for chat (a fail on any excludes a platform):** a bot or application account that can send a direct
   message to a user it knows by user id and post in a bound room; every inbound event authenticated, by a signature
   or by a connection the adapter opens with a bot credential (ADR-0035 d4); a stable user id; a way to detect a
   block, a leave and a rate limit; a test setup that sends nothing to real people (a test server or a self-hosted
   instance); terms that allow a bot of this kind and a licence that passes ADR-0006.
5. **The sandbox test is the gate.** A staging test against the provider sandbox (§25.5) runs before any real send;
   for chat the sandbox is a test server or the self-hosted instance. The conformance suite of ADR-0035 d13 runs first.
6. **Region and consent.** Destination country allowlist `channel.countries` for SMS, **default `CA` and `US`**
   (owner, 2026-12-19: pilot country "Canada/us"); no send to an unbound number except proof codes (ADR-0036 d2); consent rules per country checked by
   a legal review before the pilot. For chat, a workspace allowlist `channel.chat.workspaces` (server or instance
   ids): the bot ignores and leaves any other, and sends only to bound user ids and bound rooms.
7. **Chat reach is weighed with the owner's own words.** If the pilot crews already use a platform, that counts in
   the owner's pick (the intent of FQ2); the scored table below shows what it costs to pick otherwise.
8. **Order of real adapters:** none is scheduled. When the owner configures a provider, the order follows that pick
   and the demo path (d9). The contract, both fakes and the conformance suite always come first.
9. **Demo path: A, fakes only** (the owner's deferral of 2026-12-19 selects it). B and C below stay as reference.

### Scored comparison: Discord and Revolt
All provider facts are (U). Scores are the orchestrator's draft, 0 (poor) to 5 (strong); weights 3 (core), 2 (high),
1 (medium). The owner may change any weight or score. Revolt is reported to have been renamed since the last public
information available to the drafter (U); the repository contains no vendor documentation.

| Criterion | Weight | Discord | Revolt | Basis (all U) |
|---|---|---|---|---|
| Buildable and demoable without outside services | 3 | 1 | 4 | Discord needs its cloud, an account and a network. Revolt can run as a local stack; it still needs a Docker daemon, which the sandbox lacks, so it runs on a dev machine and the fakes carry the sandbox |
| Open source | 2 | 0 | 5 | Discord is proprietary. Revolt's server and clients are published, believed under AGPL-3.0 for the server (ADR-0006 review needed; the adapter only talks to it over the network) |
| Self-hostable, data control | 3 | 0 | 5 | Discord: no. Revolt: yes, several services (database, cache, file store, app, gateway), real operating work |
| Bot API fit: direct messages, threads, buttons, reactions, edit | 3 | 5 | 3 | Discord has message components (buttons), threads, reactions, edit and slash commands. Revolt has bots, a REST API, a socket, reactions, edit and replies; native buttons and threads are not known to exist, so reactions and the typed code are the confirm (ADR-0037 d14) |
| Inbound authentication and signing | 2 | 3 | 2 | Discord signs interaction callbacks (a public-key signature scheme) but ordinary messages arrive over a socket the bot opens. Revolt delivers events over a socket and has no known callback signing; both use the listener of ADR-0035 d4 |
| Data region and terms | 3 | 2 | 4 | Discord: a vendor cloud, vendor terms and developer policy; a direct message to a user usually needs a shared server or the user opening it; reading message text at scale may need approval. Revolt self-hosted: data stays where the operator puts it; terms are the licence and the operator's own |
| Cost | 2 | 5 | 4 | Discord bot access is free to use. Revolt software is free; hosting is the cost, and Throughline does not meter it (ADR-0037 d16) |
| Crew reach and adoption | 2 | 4 | 1 | Discord is installed on many phones; Revolt on few. Neither is known to be what a construction crew already uses |
| Operational maturity and documented rate limits | 1 | 5 | 2 | Discord documents limits and error codes at length. Revolt is smaller and moves faster |
| Exit and lock-in | 1 | 1 | 4 | Revolt: your data, your host. Discord: tied to the vendor |
| **Total, weights above (maximum 110)** | | **54** | **78** | |
| **Total, product-fit weights** (API fit 3, reach 3, region 3, maturity 2, signing 2, cost 2, demo 1, open source 1, self-host 1, exit 1; maximum 95) | | **61** | **58** | Same scores, other weights |

How to read it: Discord leads on API fit, reach, documentation and cost. Revolt leads on demoing without outside
services, data control, open source and exit. The two totals swap order when the weights change, so the weights are
the owner's to set. The table is not a recommendation of a platform.

| Option category (SMS) | For | Against |
|---|---|---|
| Global messaging API provider | Many countries, sandbox, receipts | Price per segment; data region may be fixed |
| Regional aggregator | Local rates and registration | Fewer features; signing varies |
| Self-hosted gateway (a phone or modem) | Cheapest per message | No receipts at scale, a device on site, weak signing; not for production |

| Option category (chat) | For | Against |
|---|---|---|
| Hosted consumer chat with a bot API (Discord) | Mature API, buttons, threads, wide install base | Vendor cloud and terms; needs the outside network; cannot be demoed in the sandbox |
| Open, self-hostable chat (Revolt) | Own data, demo with no outside service on a dev machine, no vendor terms | Smaller API (U), operating burden, small crew install base |
| The work chat the crews use (workspace chat) | Already installed | Workspace admin consent; per-tenant set-up |
| A consumer app's business messaging API | Everyone has it | Template approval rules, per-conversation pricing |

### Demo path: three options
| | A: fakes only | B: fakes plus a real adapter against a self-hosted Revolt run from compose in the repo | C: fakes plus a real Discord adapter against a test server |
|---|---|---|---|
| What is built | Contract, both fakes, fixtures, conformance suite, F1 and F2 on both | A, plus one real chat adapter, a compose file in `dev/` with images pinned by digest, a seed script for the instance, a runbook | A, plus one real chat adapter, a test server and bot set up by runbook |
| Extra cost beyond A | None | About 8 points for the adapter (the per-adapter figure under Size) plus about 3 for the compose, seed and runbook | About 8 points for the adapter plus about 1 for the runbook; a bot credential the owner provides |
| Runs in this sandbox | Yes, entirely | The adapter and its fixture tests yes; the instance no (no Docker daemon); the live demo runs on a dev machine | The adapter and fixture tests yes; the live demo needs the network and a Discord account, so no |
| Outside services | None | None at demo time (local stack); images pulled once | Discord's cloud; an account; a secret held in `int_secret` |
| What it proves | The contract, the flows, stop wins, caps, confirm by press and quarantine, on two platform shapes | A, plus the real inbound path (listener, authentication), real rate limits, real buttons or reactions on an open platform, and a full demo the owner can run with no outside service | A, plus the same on the platform with the most mature API and widest reach, and that real crews could join a test server |
| Main risks | The fixtures disagree with the real platforms; nothing real is shown to anyone | Revolt API shape and version drift (U); several services to keep running; few people can try it | Vendor terms and bot limits change (U); the demo depends on the network; direct messages need a shared server (U); a secret to protect |
| Meets owner decision 2 | Yes: "mocked to build and demo" | Yes: "first class", buildable and demoable without outside services | Yes: "first class", but demoable only with outside services |

**Decision of 2026-12-19: path A.** The original recommendation was A now in every case, then B for the first real
chat adapter unless the owner named Discord or a crew platform (then C). The owner has deferred the provider and
platform choice ("We'll configure sms and chat platforms later"), so the build is **A: two fakes only**, which is
the work F1 and F2 need and satisfies "mocked to build and demo". B and C stay as reference for when a platform is
configured. The contract is the same for both (ADR-0035 d12, d13), so the choice can be made late with no rework in core.

### Build order this implies
1. The contract, the conformance suite, the fake SMS adapter and the fake chat adapter with both fixture sets
   (ADR-0035 d1, d9, d12, d13). The contract freezes after both fakes pass.
2. The inbound verifier piece and the notifier: fixed templates, classes, caps and quiet hours per channel kind,
   stop wins and the safety fan-out, and the message relay with its nine required tests (ADR-0035 d5; ADR-0038).
3. Bindings: signed-in people, code proof (number or chat user id), consent and opt-out in both kinds, shared-room
   rules (ADR-0036). Demo F1 over both fakes: scan, raise a punch, the fake SMS outbox and the fake chat outbox each
   hold one line with key and link; `STOP` or a block opts out with one confirmation and then silence; a `HALT` stop-work reaches the supervisor and permit
   authority and not the opted-out worker.
4. Confirm: grammar, typed code or button press, tier A, quarantine, volume cap (ADR-0037). Demo F2 over both fakes.
5. The act-as-person piece, the interpreter and the tier B link (ADR-0036 d9; ADR-0037 d3, d8), still on the fakes.
6. **Later, when the owner configures providers:** the real chat adapter (B or C) and the real SMS adapter in a
   sandbox, each passing the conformance suite and the staging test (d5); then the pilot. Not scheduled.

## Consequences
- Contracts changed: none beyond ADR-0035 (adapters sit on the frozen contract); settings `channel.countries`,
  `channel.chat.workspaces`, and the per-unit price, media weight and volume cap of ADR-0037 d13 and d16 get their
  pilot values from the chosen options.
- Gates affected: spend (contract and monthly cap, ADR-0037 d13, d16), licence and terms review (ADR-0006, including a
  possible AGPL server), sandbox test, legal review.

## Size and dependencies
- Size: 3 points for the criteria and selection support, plus about 8 per real adapter. The fake adapters and
  conformance suite are counted in ADR-0035. Path B adds about 3 points for the compose stack, seed and runbook.
- Depends on: ADR-0035 (contract, verifier, fakes), ADR-0036 (consent), ADR-0037 (spend). The real adapters can run
  beside replies, needing only the notices slice (plan check F12).

## Sec rows
| Threat | Control |
|---|---|
| Unsigned or weakly signed callbacks | Must-have signing or authenticated connection checked by the core verifier (d3, d4) |
| Data stored outside an agreed region | Must-have data region and agreement (d3); for self-hosting, the operator's own host |
| Messaging fraud to premium numbers | Country allowlist, no sends to unbound numbers (d6) |
| Bot added to an unknown server, or an unknown instance | Workspace allowlist; the bot leaves others (d6) |
| Credentials | Bot tokens and provider keys held in `int_secret`, never in the repository, the compose file or the adapter (ADR-0035 d3) |
| A self-hosted stack run with default credentials | Compose file carries only documented local dev defaults, like `dev/docker-compose.yml`; never exposed beyond the dev machine (path B) |
| Licence obligations of a self-hosted server | ADR-0006 review before the compose file is committed (path B) |

## Not decided here
- Which SMS provider and which chat platform (the owner picks both).
- Per-segment and per-unit price, photo weight and the volume cap value (from the chosen options).
- Whether a SIM-swap signal is used (only if the chosen SMS provider offers one).
- The stop-work verb is settled: `HALT`, and no stop-work grammar starts with an opt-out word (ADR-0037 d2).

## Legal review questions for the pilot countries (Canada and the United States)
Questions for a legal review before the pilot; this is not legal advice, and every fact here is (U).
| # | Question | Why it matters |
|---|---|---|
| L1 | What do Canadian anti-spam consent rules require for a work notice: express or implied consent, how consent is recorded, sender identification, and an unsubscribe route? | Sets what `Binding.OptedIn` must record (text version, time, who) and the content of the opt-out line (ADR-0036 d4, ADR-0038 d6) |
| L2 | What do US carrier registration and consent rules require for the number or sender we use (brand and campaign registration, toll-free verification, opt-in proof, opt-out keywords)? | Decides the sender type, the reserved opt-out and help words (ADR-0037 d2) and the pre-pilot lead time |
| L3 | Are bilingual notices required or advisable for Quebec? | Needs a French template set (ADR-0038 d12). **Open item**, no answer assumed |
| L4 | Do any province or state calling or texting hours apply beyond the project's quiet hours? | Quiet hours stay per project, in the project's local time zone (ADR-0038 d5); the review may add a floor |
| L5 | Do bindings, chat user ids and thread messages need residency in one country? | Interacts with the retention rule of ADR-0037 d17 and the data region criterion of d3 |
| L6 | **Pre-pilot item:** how long does SMS number or sender registration take in each country, and who applies? | A lead time of weeks (U) can set the pilot date; start the application before the pilot slice, when a provider is configured |
| L7 | Because the message relay of ADR-0038 (option B, accepted) is not a notice, does relay need its own consent and its own sender registration campaign in each country? | A relay is not a notice; consent and registration may differ |

## Questions that remain for the owner
| # | Question | Status |
|---|---|---|
| 1 | SMS provider and region (FQ1) | **Deferred, not blocking.** The owner configures it later; the build uses the fake SMS adapter |
| 2 | Real chat platform: Discord, Revolt, or the one the crews use | **Deferred, not blocking.** Configured later; the build uses the fake chat adapter |
| 3 | Demo path | **Answered:** A, fakes only |
| 4 | Pilot country | **Answered:** Canada and the United States (`channel.countries` default `CA`, `US`); legal review questions L1 to L7 above |
| 5 | Formal acceptance of ADR-0035 to ADR-0038 | **Answered:** accepted 2026-12-19; human gates stay at each build piece |
| 6 | Score weights | **Answered:** "whatever"; the default weights stay |
| 7 | Quebec: are bilingual notices needed? | Open, part of the legal review (L3) |
| 8 | Discussion log: is the record thread the log, and may a thread message ever be sent out as text beyond a fixed notice? | **Answered:** yes the thread is the log; a thread message goes out as text only under the ADR-0038 relay rules, otherwise fixed notices (ADR-0037 d17) |
| 9 | Message relay: option A (fixed notices only), B (person-chosen, off by default) or C (full body relay) | **Answered:** B, "Sure let's do B" (ADR-0038, "Message relay"); its consent and registration are legal review item L7 |

## Owner decisions 2026-12-19
- **Chat is first class** (owner words: "the chat platform (discord / revolt) has to be first class or mocked to build
  and demo this thing"). "Chat second, after SMS" is replaced by two fakes first and a real chat adapter as a
  first-class target (d1, d4, d8). FQ2 is superseded. This ADR stays `proposed`.
- **Providers deferred:** "We'll configure sms and chat platforms later." Not blocking; the build is demo path A, two
  fakes only. The scored comparison stays as reference.
- **Pilot country:** "Canada/us". `channel.countries` defaults to `CA` and `US`; consent regime and registration
  questions are in the legal review table above (not legal advice). Quebec bilingual notices are an open item.
- **Weights:** "whatever". The default weights stay.
- **Accepted:** ADR-0035 to ADR-0038 are accepted (2026-12-19), with human gates at each build piece. This ADR is not
  among them.
- **Stop-work keyword:** `HALT`; `STOP` is only an opt-out (ADR-0037 d2).
- **Discussion log:** the record thread is the log; SMS and chat are transports into it; goes out as text only under
  the ADR-0038 relay rules (option B, accepted: "Sure let's do B"), otherwise as a fixed notice (ADR-0037 d17).
- **Stop wins** (ADR-0038 d6): a worker who sent `STOP` gets no stop-work text by SMS or chat; the area supervisor and
  permit authority are reached by their own routes (ADR-0038 d9). Any provider shortlist must support a reliable
  block and leave signal (d4), because those are opt-outs.
- Nothing in this ADR picks a vendor.
