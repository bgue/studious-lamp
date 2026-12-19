# Field channel: text and chat as the edge to the field and to second parties

This memo designs how SMS and one chat platform become the way site people and second parties (trade
foremen, client inspectors, owner's reps, suppliers) talk to Throughline, and lists the ADRs needed before build.
Status: design memo (2026-12-11); the ADRs it feeds, 0035 to 0038, are accepted (2026-12-19) and 0039 is proposed. Nothing here is built. Roadmap row 4 (`roadmap-2026-12-10.md`), owner
answers F1 and F2. The brief is not edited; proposed amendment text is in section 6.
Amended 2026-12-19 for two owner decisions (roadmap "Owner answers, 2026-12-19"): **stop wins** (an opted-out person
gets nothing by text or chat, safety included; the safety class reaches the area supervisor, the permit authority and
other opted-in recipients by their own routes), and **chat is first class** (the contract is proven by a fake SMS
adapter and a fake chat adapter from the start; a real chat adapter for Discord or Revolt is a first-class target;
F1 and F2 are demoable over both fakes). Where this memo says "chat second", read "chat first class". ADR-0035 to
ADR-0039 carry the detail. Also decided 2026-12-19: a bare `STOP` (and the other opt-out words) is only an opt-out and
gets one confirmation; the stop-work keyword is `HALT`; the SMS provider and chat platform are configured later and the
build proceeds on the two fakes; the pilot country is Canada and the United States; and **the record thread is the
discussion log**, SMS and chat being transports into it, and a thread message going out as text only under the
message relay rules of ADR-0038 (option B, accepted: a person's explicit "send as text", off by default), otherwise as
a fixed notice (ADR-0037 d17).

## 1. Thesis
1. Every person on a site carries a phone that takes texts; few will install an app or sign in with gloves on.
2. Text is a thin, slow, insecure pipe, so the message is a pointer and a yes, never the record itself.
3. The agent layer turns a short text into a planned, typed command with intent and evidence, and echoes it back in one line.
4. Nothing changes state until the person confirms that echo; the command then runs as that person, through the same door as the web.
5. Sign-offs need a stronger factor or a grant; money, access and schema never cross the channel.

| Exchange | Person sends (→) and Throughline answers (←), each message under 160 characters |
|---|---|
| Scaffold tag (inspector, bound, holds the tag word) | → `SC-142 inspected all good tag it` ← `Green tag SC-142 (L3 east bay) as you? Tap to sign: https://tl.example/s/K7QX (10 min)` ← `Signed: SC-142 green 09:14 by you. Next inspection due 18 Dec.` |
| Punch item (foreman, photo) | → [photo] `loose handrail grid C4 level 2` ← `New punch C4 L2 "Loose handrail", 1 photo, to steel sub, due Fri? Reply YES 2208 or EDIT` → `YES 2208` ← `PI-311 raised. Steel sub foreman told.` |
| RFI question | → `pier 7 embed plate S-201 shows 2 sizes which one` ← `Draft RFI "Pier 7 embed plate size, S-201 conflict" for the RFI lead to issue? YES 9051` ← `Draft with the RFI lead. The answer comes here.` |
| Hold-point release (client inspector) | ← `HP-07 rebar pour 3 grid B ready for you. Reply RELEASE HP-07, or HOLD HP-07 and a reason.` → `RELEASE HP-07` ← `Release HP-07 as client inspector? Tap to sign: https://tl.example/s/M2VD (10 min)` |
| Delivery received (storeman) | → [ticket photo] `PO 4471 here 12 bundles rebar 1 bent` ← `Receipt for PO-4471: 12 bundles, 1 damaged, ticket photo. Create? YES 6630 or EDIT` ← `RC-088 created, damage noted, buyer told.` |
| Stop-work | → `HALT crane zone B wind` ← `Suspend PTW-21 and PTW-24 (zone B lifts)? Reply Y. Area super and permit authority already told.` → `Y` ← `Both suspended 14:02 by you. Resume needs the permit authority.` |
| Stop-work in chat | → `HALT crane zone B wind` ← the same one line with a "Suspend" button; one press confirms. `STOP`, `STOPALL`, `UNSUBSCRIBE`, `CANCEL`, `END` and `QUIT` are only opt-outs and get one confirmation; no stop-work grammar starts with an opt-out word (ADR-0037 d2) |

Stop wins: a person who has opted out of text or chat gets none of these messages, a stop-work notice included, and
cannot start one by text or chat. The web feed carries it, and the area supervisor and permit authority are told by
their own routes (ADR-0038 d6, d9).

## 2. What exists and what it gives for free
"Built" means code is on this branch at the path; "designed" means an ADR or spec with no code found.

| Piece | Where | State | What the channel reuses |
|---|---|---|---|
| Inbound endpoints, service actors, replay refusal, dry-run, kill switch | ADR-0017; `packages/tl-core/src/tl_core/integration/` (`inbound/`, `killswitch.py`), `tl_api/inbound.py` | Built | Provider callbacks land on a verified endpoint; `integration.kill_switch` pattern; fixed 404 for misses |
| Actions with an egress-checked transport and job retries | ADR-0017 §7, `integration/actions/`, `action_jobs.py` | Built | Outbound send is an action job with retries; `external` stays outside agent delegation (ADR-0029 d7) |
| Record threads: parse, plan with caller's access, preview, confirm token that runs once | ADR-0018; `packages/tl-core/src/tl_core/threads/` (`planner.py`, `dispatch.py`) | Built | The confirm-before-write model and token (d5, d15); a text conversation posts into `thread:<record id>` |
| Intent on commands | ADR-0025 (status proposed); `packages/tl-core/src/tl_core/intent.py` exists | Partly built (unsure how far; check before planning) | `why` holds the plain echo; evidence points at the inbound message |
| Proposals, agent stop, queue cap, filing check | `services/proposals.py`, `agent_stop.py`, `agent_scope.py` (P2-X2) | Built | Agent-drafted plans a person did not confirm become proposals; stop switch covers the interpreter |
| Agent-first layer, delegation by policy (shadow first) | ADR-0027 (proposed), ADR-0029 (accepted) | Designed; no `DelegationPolicy` code found | Later auto-accept of low-risk text plans; the closed exclusion list (d7) |
| Proposable exclusions | `tests/tools/proposable_exclusions.toml` (`TagScaffoldGreen`, `RecordInspectionResult`, `VerifyInspection`, `SuspendPermit`: person acts directly) | Built | Defines which text acts must be the person's own, never an agent's |
| QR scan codes and status cards | ADR-0030; `packages/tl-modules/qr/`, `tl_core/qr/` | Built | A scan can start a conversation; the code alphabet and hash-only storage |
| Forms engine, `get_form`, `propose_form_submission` | ADR-0031; `tl_core/forms/`, `packages/tl-modules/forms/` | Built; store-and-forward outbox (`/forms/deliveries`) designed for Phase 3 | Short closed templates can be asked over text; late facts versus acts rule (d10) |
| Public intake: staged items, body in a purgeable table, claims are not identity | ADR-0032; `tl_mod_forms/intake*.py` | Built | The exact model for an unknown number and for a second party with no account |
| Idempotency keys | P2-X1; `services/idempotency.py` | Built | Provider message id as the key; duplicate deliveries write once |
| Confidentiality, five-reader walks | ADR-0016; `tl_core/confidentiality.py` | Built | Hidden equals missing for every key typed in a text |
| Accounts, agent tokens, rate limits | ADR-0009; `tl_core/auth/`, `tl_api` rate limiter | Built | Binding attaches to an account; per-address limits |
| Parties, external accounts, guest links | `schema/modules/correspondence/party.yaml` built; `module-designs/external-parties.md` (Phase 3 I8) designed; `phase3-risks.md` T-8 (no OTP delivery) | Party built; rest designed | A second-party contact hangs off a Party; channel grants take the guest-link shape |

## 3. Architecture
**Channel adapter.** One frozen contract, `tl_core/channels/types.py`, and an entry-point group
`throughline.channels`, as `ScanCardProvider` (ADR-0030) and the viewer contract (ADR-0033) did. An adapter is a
connector package, not core. It does four things: `send(OutboundMessage) -> SendReceipt`, `parse_inbound(request) ->
InboundMessage | None` (provider signature checked inside, through the ADR-0017 endpoint), `parse_status(request) ->
DeliveryStatus`, and `capabilities` (length, segments, media, buttons, read receipts, threading). A fake adapter ships
first and backs every test (no network in tests). There are two fakes from the start, a fake SMS adapter and a fake
chat adapter (with a Discord-shaped and a Revolt-shaped fixture set), so the contract is proven on a phone number and
a chat user id before any real provider is chosen; a real chat adapter is as first-class a target as the real SMS
adapter (ADR-0035 d12, d13; ADR-0039). Core never sees a provider field.

**Identity binding.** A `channel.Binding` record ties an address to a person's account or to a second-party contact
on a Party. Events carry the binding id and a keyed hash of the address; the address itself sits in an operational
table (`ch_address`, the `forms_intake_body` pattern) so it can be purged.
- Proof of possession: a code sent to the number and typed into the signed-in web page (or read back to an issuer
  who is signed in). A binding is `active` only after that.
- Second parties without accounts: a contact binding on their Party plus per-record, per-purpose, expiring channel
  grants (the guest-link shape). Until Phase 3 external accounts exist, what they send is a staged item (ADR-0032 d5 to
  d7) that a signed-in controller accepts.
- Consent and opt-out: opt-in recorded as an event before any non-verification send; `STOP`, `HELP`, `START` handled
  in core whatever the adapter does; opt-out blocks everything except a single confirmation of the opt-out, the
  safety class included (stop wins). In chat, a leave command, a "Stop notices" button, a block of the bot and
  leaving the room are the same opt-out (ADR-0036 d14).
- Shared phones: one address binds to at most one person for writes. A crew phone may be bound as `notices_only`.
- Number changes and recycling: rebinding needs fresh proof; a binding idle for `channel.binding_idle_days` drops to
  `notices_only` until re-confirmed. Every binding change is told to the old address and the person's web feed.
- SIM-swap: after any rebind, sign-off acts (tier B, below) wait `channel.rebind_cooloff_hours`; a carrier
  swap signal is used where the provider offers one (option, not assumed).

**The discussion log** (owner, 2026-12-19). The record thread is the log. A message from a bound, opted-in person
that is addressed to a record is appended to the thread with `via: sms|chat` and the binding, after the identity and
hidden-equals-missing checks, and shows in the web discussion. Outbound stays fixed templates plus a link: a thread
message is announced, and its body goes out as text only under the message relay of ADR-0038 (a person's explicit
"send as text", current readers who opted in to relay, `internal` class or lower, one or two segments plus a link; off
by default). A posted message stays with the thread, not the 30-day purge; phone numbers
and chat ids are never copied into it; a retraction is a redaction event (ADR-0037 d17).

**Conversation state.** The record conversation is the existing record thread (`thread:<record id>`, ADR-0018):
messages carry `via: sms|chat` and the binding id, so the web and the TUI show the same thread. Per person there is
one short-lived session row (`ch_session`: binding, the record in focus, the pending plan token, expiry 10 minutes),
operational and not ledgered. SMS has no threading, so a notice that expects a reply carries the record key; with one
open question the bare reply binds to it. Ledgered: `Channel.MessageReceived`, `Channel.MessageSent`,
`Channel.DeliveryUpdated` with ids, direction, binding, body MAC and status, never the body.

**Agent interpreter.** An agent identity (`agent:field-interpreter`) reads under the bound person's viewer capped at
`internal`, and its output is a plan, never a write.
1. Deterministic grammar first: keys, `YES <code>`, `NO`, `EDIT`, `HALT <permit key or area>`, `CLEAR PI-311`. Free text goes to the agent. The opt-out words (`STOP`, `STOPALL`, `UNSUBSCRIBE`, `CANCEL`, `END`, `QUIT`, plus each adapter's own) are reserved: no grammar verb equals or begins with one, and a test enforces it (ADR-0037 d2).
2. The agent names a command from the binding's closed list and fills it; intent `why` is the one-line echo, evidence is
   the inbound message id and any photo.
3. The plan goes through the ADR-0018 planner as the person: their access, server-set fields refused, dry run.
4. The echo carries a 4-digit code derived from the plan token. `YES <code>` re-plans and compares the token (stale
   answers "that changed" with the new echo); the command runs as `user:<name>`, source `channel:<binding id>`,
   correlation `channel:<message id>`.
5. Assurance tiers: **A** facts, raises, tightening acts (punch, receipt, RFI draft, stop-work): code reply. **B**
   sign-offs on the exclusion list (green tag, hold-point release, close): a one-time link to a signed-in confirm page,
   or a PIN where the owner allows. **C** never over text (section 4).
6. It never certifies. A sign-off over text needs the person's own word for it, or a selective grant (row 9, ADR-H8).

**Outbound.** Rules (ADR-0017 §6) and module events raise notices; one notifier ranks and sends. Classes: `safety`
(stop-work, permit suspension; always sent, no quiet hours), `blocking` (you hold the next step), `fyi` (digest
only). Per person daily cap, one notice per record per window (later ones coalesce), quiet hours per person and
project, and an escalation ladder when a `blocking` notice has no answer. Text holds a key, a few plain words and a
link; no money, no names of other parties, nothing above `internal`.

**Media.** MMS photos and chat files land in quarantine, are re-encoded with metadata stripped, size and type
capped, and are attached to the record's upload slot (§20) only when the plan is confirmed. Unconfirmed media is purged.

**Failure modes.** Delivery receipts update `Channel.DeliveryUpdated`; failed sends retry on the action job with
backoff, then fail over to the web feed. Duplicate inbound deliveries are dropped by the provider message id (P2-X1).
Out-of-order and late replies are re-planned against current state: a fact is accepted late with the receipt time, an
act on a target that moved is refused (ADR-0031 d10). An expired code gets a fresh echo, never a silent run. Phones
that were offline deliver late; past `channel.reply_max_hours` a reply is refused with one line.

## 4. Security and trust
| Threat or rule | Control |
|---|---|
| Spoofed sender | Inbound only via the signed provider callback. A sender id alone runs nothing: tier A needs the code that was sent to the bound number; tier B needs a signed-in link or PIN |
| Prompt injection through a text, or through record text the agent reads | Text is data. The agent picks only from the binding's closed command list; the planner re-checks as the person; no agent tool sends messages; fixed templates for every outbound line; staged and second-party text is closed to agents (ADR-0032 d12) |
| Replay | Provider message id is the idempotency key; callback timestamp window; a plan token runs once (ADR-0018 d15) |
| Rate and cost | Inbound per address per hour; outbound per binding per day and per project per day; monthly spend cap per project that falls back to web and feed; destination country allowlist; no send to an unbound number except verification, capped; `channel.kill_switch` read per batch |
| PII and retention | Addresses and bodies in operational tables with `channel.retention_days`; events hold MACs; record text that a confirmed command writes is ordinary ledger text; backups bounded by the same setting (ADR-0032 d11) |
| Unknown number | One fixed reply, no lookup, no status. A poster keyword can open an intake template (ADR-0032), staged for a controller |
| Hidden equals missing | A key the person cannot read gets the same line as an unknown key; restricted and privileged records never cross the channel, even for a cleared person |
| Never over text | Money (ADR-0029 d7 `money`), access (accounts, roles, bindings of others, grants, clearances), schema, settings and workflow definitions, confidentiality class, issue of outgoing correspondence (§18.12), delegation policies; certification and sign-off unless granted and tier B |
| Audit | Every message in and out is an event; every command carries `channel:` source and the agent named in intent; the integration audit report (§18.13) lists channel activity per binding |

## 5. ADR slate
Points: one point is about one ticket. "Owner" means an owner decision is needed before acceptance.

| # | Title | Decision to make | Options (recommendation in bold) | Depends | Human gate (§25.5) | Pts | Owner |
|---|---|---|---|---|---|---|---|
| ADR-H1 | Channel contract and adapter registry | Where a channel lives and its frozen interface | Integration actions and endpoints only; **frozen `tl_core/channels` contract, entry-point group, adapters as connectors reusing ADR-0017 verification and transport**; one module per provider | ADR-0017, 0033 pattern | Core interface; schema merge | 8 | No |
| ADR-H2 | Identity binding, consent and second parties | Proof, consent, shared and changed numbers, contacts without accounts | Issuer vouches; **code proof in signed-in web, contact bindings on Party with channel grants, staged until Phase 3 accounts**; anonymous intake for all second parties | H1, ADR-0032, external-parties design | Security; permission model | 13 | Yes |
| ADR-H3 | Conversation and interpretation, confirm-before-write | How text becomes a command, tiers A/B/C, session state | Grammar only; agent writes directly; **agent plans, ADR-0018 planner and token, person confirms with a code; tier B by signed-in link** | H1, H2, ADR-0018, 0025, 0027 | Security | 13 | Yes (tier B factor) |
| ADR-H4 | Outbound routing, digests and anti-overload | Who is told what, when, and how often | Notify on every event; subscriptions only; **priority classes, caps, coalescing, digests, quiet hours with safety override, escalation ladder** | H1 | Settings only | 8 | Yes (quiet hours) |
| ADR-H5 | SMS provider and chat platform | Which adapters first, under what criteria | Global messaging API provider; regional aggregator; self-hosted gateway. Chat: Discord; Revolt; the work chat the pilot crews use; a business messaging API of a consumer app. **Criteria table, two fake adapters now (SMS and chat), owner picks one SMS option before slice F5 and the real chat platform (amended 2026-12-19)** | H1 | Spend; licence; integration builder sandbox test | 3 + 8 per adapter | Yes |
| ADR-H6 | Media, retention, privacy and cost caps | Quarantine and re-encode, retention days, caps and fallback | Drop media; direct attach; **quarantine, re-encode, attach on confirm; bodies and addresses purgeable; hard caps fall back to web** | H1, H3, §20 | Security; spend | 8 | Yes (days, cap) |
| ADR-H7 | Forms, QR and workflows over text | How ADR-0030/0031/0032 extend to text | Link to the web form only; **closed short-form profile (at most 3 questions) answered by text, longer ones by link; scan and form results raise notices; intake by poster keyword**; full forms by text | H3, ADR-0030/0031/0032, row 4 workflow engine | Core interface (form source) | 8 | No |
| ADR-H8 | Selective grants for text-originated acts | Who may exercise a fine word (sign-off, certify) over text, people or agents | Never over text; role based; **grant record: holder, word, scope, channels, tier, expiry, granted and confirmed by two admins (ADR-0029 d5)** | H3, ADR-0029, roadmap row 9 | Permission model | 8 | Yes |

## 6. Proposed brief amendments (for the owner to place)
**§1, new principle 14.** "Text-first at the edge. Anyone on site can act with a short text from any phone. The
platform's agents work out the details, echo one plain line, and change nothing until the person confirms; sign-offs
need a stronger factor or a grant; money, access and schema never travel by text."

**§18.11, new row.** "Channel contacts | People with a phone and no account, bound to a Party and verified by a
code. They receive notices and answer by text inside expiring per-record channel grants; until they hold an
external-party account, what they send is staged for a signed-in controller. All activity is ledgered as
`channel:{binding}`."

**§22, new note (22.10).** "A phone on SMS or chat is a thin client, not a replica: the carrier and the handset are
its store-and-forward outbox. A late message is handled like a queued form command (ADR-0031): a fact is accepted
with its receipt time, an act whose target moved is refused and re-asked, nothing is merged."

## 7. Build sequence (roadmap row 4)
| Slice | What | Demo |
|---|---|---|
| F0 | ADR-H1, H2, H3, H5 drafted; planner-tier plan check; owner answers section 8 | None (documents) |
| F1 notices | Contract, **both fake adapters (SMS and chat)**, bindings for signed-in people, consent and `STOP`, notifier with caps and the message relay (ADR-0038, nine required tests); first loop: a punch raised by QR form texts the responsible person | `dev/demos/P2-FIELD1.sh`, **run over the fake SMS adapter and the fake chat adapter**: scan, raise punch, each fake outbox shows a 1-line message with key and link; `STOP` (or a block in chat) opts out with one confirmation and then silence, and a stop-work still reaches the supervisor and permit authority |
| F2 replies | Inbound endpoint, deterministic grammar, confirm code or button press, tier A, photos to upload slots | **Over both fakes:** foreman texts or messages `CLEARED PI-311` with a photo, confirms (code, or a button press in chat), punch cleared, photo in the slot, thread shows both |
| F3 agent | Free-text interpreter, RFI draft, delivery receipt, scaffold tag by tier B link | The three free-text exchanges of section 1 on both fake adapters; a forged sender is refused |
| F4 overload | Digests, quiet hours, coalescing, escalation | 30 events to one person become one digest; a stop-work goes through at 02:00 |
| F5 provider pilot | One real SMS adapter in a sandbox, then one project, one area, at most 20 bound people, 4 weeks | Sandbox test (§25.5 integration gate); pilot report: reply rate, wrong-echo rate, cost per active person |
| F5b real chat adapter | One real chat adapter (Discord or Revolt, the owner picks), against a test server or a self-hosted instance; runs the same conformance suite and the F1 and F2 demos (ADR-0039 demo path B or C) | Sandbox test; F1 and F2 demos repeated on the real adapter. Order against F5 follows the owner's picks |
| F6 second parties | Contact bindings and channel grants (after Phase 3 I8), hold-point release, on both channel kinds | Client inspector releases HP-07 by text or chat and signed link |

## 8. Owner questions
| # | Question | Default |
|---|---|---|
| FQ1 | SMS provider and region (refines F1) | Deferred 2026-12-19 ("We'll configure sms and chat platforms later"): fakes now, provider configured later; pilot country Canada and the United States |
| FQ2 | Which chat platform, and when (amended 2026-12-19: chat is first class, not second; Discord or Revolt) | The owner picks; two fakes first, then the first real chat adapter (ADR-0039 demo paths A, B, C) |
| FQ3 | Factor for sign-offs by text (green tag, hold-point release) | One-time link to a signed-in confirm page; PIN only where a project allows it |
| FQ4 | May a second party with no account act by text? | No in v1: staged for a controller; a channel grant once Phase 3 external accounts exist |
| FQ5 | Quiet hours and the safety override | 19:00 to 06:00 local; `fyi` held for the digest; `safety` always sent |
| FQ6 | Retention of numbers and raw text | Bodies not turned into records 30 days; numbers while bound plus 30 days |
| FQ7 | Monthly spend cap per project | A cap the owner names, alert at 80 percent, hard stop to web and feed |
| FQ8 | Stop-work by text: confirm or act at once? | One-key `Y` confirm; the area supervisor and permit authority are told on receipt, before confirm |

## 9. Top risks
| # | Risk | Mitigation |
|---|---|---|
| 1 | A stolen or swapped number signs off a safety act | Tier B link or PIN, rebind cool-off, change notices to the old address and the web feed |
| 2 | The interpreter writes a wrong fact the person confirms without reading | One plain echo, short codes per plan, wrong-echo rate measured in the pilot, corrections as new events |
| 3 | Alert fatigue makes people ignore or opt out | Priority classes, caps, coalescing, digests; ack and opt-out rates tracked per person |
| 4 | Cost runaway or messaging fraud | Per-binding and per-project caps, no sends to unbound numbers, country allowlist, kill switch |
| 5 | Consent and sender-registration rules differ by country and change | Consent events, core `STOP` handling, provider compliance features as an ADR-H5 criterion, legal review before F5 |
| 6 | Record text or PII leaks through an insecure, logged channel | `internal` only, keys and links not content, bodies in purgeable tables, no money or other parties' names |

## Plan check

Planner-tier check, 2026-12-11. Findings in TL92 with the orchestrator's answer. The memo above is not yet revised; the ADR drafts carry the answers.

| Id | Sev | Finding (short) | Answer |
|---|---|---|---|
| F1 | HI | Roadmap row 4 names a workflow-binding slice; the memo has none and H7 depends on it | Accepted: H7 becomes "SMS channel and workflow binding" and is drafted after the pilot ADRs; no waiver |
| F2 | HI | The 4-digit code derives from the unkeyed plan token, so anyone can compute it | Accepted: HMAC with a server secret and a nonce, plus an attempt cap, in H3 |
| F3 | HI | Provider signatures need a new verifier; today only Standard Webhooks HMAC and JWT | Accepted: a Sec builder piece with a human gate |
| F4 | HI | Running a command as a person from a binding with no session is a new auth path | Accepted: a Sec builder piece with a human gate, never a ticket |
| F5 | MD | Thread planner needs a host record, an enabled type and a dispatch role; new punch or receipt by text has none | Accepted: raises go through `propose_command` rows (H3) |
| F6 | MD | Reuse ADR-0018 d9 for the YES; decide the filing-check grants and queue-cap counting | Accepted: both decided in H3 |
| F7 | MD | P2-X1 keys are per actor and command; provider message ids dedupe with the inbound replay row | Accepted: H1 |
| F8 | MD | Example texts carry titles, places and a second party's name, against "id and link only" | Accepted: fixed templates carry id, kind and link only; the examples are rewritten at H4 |
| F9 | MD | Punch `assignee` is free text, not an account: how does the responsible person resolve to a binding? | Open: H2 decides the resolver (assignee text to Party to binding); scaffold likewise |
| F10 | MD | 8 ADRs and 69 points is too big for a pilot | Accepted: pilot on H1 and H5 criteria, H2 (signed-in people only), H3 and H6; H7 after; H8 left to row 9 |
| F11 | MD | F1 builds notifier caps but F0 drafts no H4 | Accepted: a minimal H4 (caps, safety class, STOP) in F0; digests stay in F4 |
| F12 | MD | F4 and the sandbox adapter need only F1; run beside F2, with F3 last | Accepted: the owner sees a real text at F2 |
| F13 | MD | No tier, review level, Sec rows, approver or commit range per slice | Accepted: added at the increment plan, before F1 tickets; fake adapter, demo, CLI reads and docs are tickets, contract, binding, verifier and notifier are pieces |
| F14 | MD | No hold-point module exists, so the hold-point demo has nothing to act on | Accepted: marked missing; the hold-point exchange moves to the quality increment |
| F15 | LO | A bare `Y` for stop-work skips the tier-A code | Accepted: the ADR allows it explicitly as a tightening act, in H3 |
| F16 | LO | F1 and F2 are roadmap defaults, not owner answers | Accepted: reworded in the owner questions |
| F17 | LO | Intent is built, not "partly" | Accepted |
| F18 | MD | About 5 increments, 25 pieces, 60 tickets; cut H2, H3 and H5 | Accepted: H2 about 5 (signed-in only), H3 about 6 (grammar first, reuse `propose_*`), H5 with one SMS adapter about 8 |

Checked in code and sound: thread token used once with a 600 s life (ADR-0018 d8, d15), inbound replay row, kill switch, agent stop and queue cap, exclusions list, intake staging (ADR-0032); no delegation-policy code exists. Hidden reads as missing, tiers A, B and C, the never-over-text list, fake adapter first, purgeable bodies and signed-in proof binding hold. F1 slice (notices first) meets the owner's F1; the punch-by-QR loop meets the owner's F2 apart from F9.
