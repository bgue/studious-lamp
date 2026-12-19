# P2-FIELD: field channel, first slice (notices, STOP and HALT, the thread as log, relay), on two fakes

Status: planning (round 1, 2026-12-19); plan check pending (rule 8: 6 pieces and 10 tickets). Live board: `STATE.md`.
Integration branch `p2/field`, cut from the head of `p2/rt1` (`5bfa60ed5`) plus this plan commit; worktree `/home/user/wt/p2-field`.
Planning branch `p2/fc-plan` (this commit). Process: `docs/build-spec/process-v3.md` (demo first, units, stack do not wait).
Contract: ADR-0035 to ADR-0038 (accepted 2026-12-19, with their amendments), ADR-0039 (proposed: providers deferred, fakes only),
memo `docs/build-spec/specs/field-channel.md` (slices F1 and the F2 subset below), roadmap "Owner answers 2026-12-19".
Owner decisions in force: STOP is opt-out only, one confirmation, then nothing; stop-work is `HALT`; chat and SMS are both first class and
the whole build runs on TWO FAKES (fake SMS, fake chat with Discord- and Revolt-shaped fixtures); the record thread is the log; relay
option B; pilot countries Canada and the US; real providers are configured later; confidentiality TEST RUNS wait for a pre-live checklist.

## Objective
A signed-in person binds a phone number or a chat user id by a code, and from then on: a raised punch item reaches the resolved assignee as
one fixed-template notice by their preferred kind (SMS or chat direct); `STOP` or a chat leave ends everything with one confirmation; `HALT
<permit key or area>` stops work after one `Y` or one button press; an addressed text from a bound person lands in the record's thread;
a person may relay a thread message as text under the option-B rules; quiet hours, per-person caps, the spend and volume caps and the kill
switch hold; and whatever a cap, quiet hours, an opt-out or a failed send stops still shows in the web feed. No real provider, no network.

## Demo (`dev/demos/P2-FIELD.sh`; both backends; each clause runs on the fake SMS and the fake chat unless it says otherwise)
Written first (T1, stub run red at C1); every unit turns clauses green. Fixture people: worker `rgarcia` (SMS), worker `pnair` (chat), area
supervisor `lchen` (both kinds), permit authority `mokafor` (chat), admin `hsato`; project zone America/Toronto.
1. **Bind.** Each person proves an address on the signed-in page: code to the fake, typed back; a wrong code three times voids it; the event holds
   the binding id and a keyed hash, never the number or user id; `Binding.OptedIn` records the consent text version.
2. **Notice.** A punch item raised with assignee `user:rgarcia` puts one line in the fake SMS outbox, one for `pnair` in the fake chat outbox:
   record key, kind word and link, nothing else; a person bound on both kinds gets it on the preferred kind only; the same notice is in the web feed.
3. **STOP.** `STOP` by SMS, and `LEAVE` or the "Stop notices" press in chat: exactly one confirmation naming `START`, then silence; `STOP crane zone B`
   is an opt-out and plans no command; a later punch notice reaches the feed only; `START` reverses it.
4. **HALT.** `rgarcia` sends `HALT crane zone B`: `lchen` and `mokafor` get the safety notice first, then `rgarcia` gets the echo listing the permit keys;
   `Y` (SMS) or one "Suspend" press (chat) suspends them as `rgarcia`, source `channel:<binding>`; an opted-out sender's `HALT` runs nothing and
   gets the single opt-out line; if `mokafor` is opted out the notice is feed-only and the admin gets the alert line.
5. **Thread as log.** `PI-311 handrail fixed` from a bound, opted-in person posts into the record thread with `via` and the binding id and no address;
   `YES`, `HALT` and `STOP` are not posted (their echo shows as a system line); an unbound or opted-out sender posts nothing; the web thread shows it.
6. **Relay (option B).** Off by default. Enabled for the project, a person chooses "send as text" on a thread message: each current reader who opted in
   to relay gets at most two segments plus a link; a reader without the opt-in, an opted-out reader, a non-reader, a retracted message, an agent-written
   message get nothing; the event holds ids and a `relay` flag, never the body.
7. **Hidden equals missing.** A key the sender cannot read, a key that does not exist and an unknown number all get the same fixed line; no thread post,
   no echo, no relay reach it; the count of replies equals the count for a missing key.
8. **Quiet hours.** A blocking notice raised at 22:00 project time is held and sent at 06:00 within the cap; a safety notice at 02:00 goes through; a
   second notice for one record inside the window and the seventh of a day go to the feed.
9. **Caps and kill switch.** With the volume cap lowered, the 80 percent alert reaches the project admins, at the cap non-safety sends stop and fall back
   to the feed while safety goes on and relay stops; `channel.kill_switch` stops every send and stores inbound without acting.
10. **Feed fallback.** A scripted send failure after its retry budget, a scripted rate limit (waits, then sends; not a failure) and a scripted block
    (an opt-out, not a retry) each leave the right feed entry; the fake outbox shows no duplicate.

## Units (8): builder pieces versus tickets (`01-tiers.md` section 3 table and section 6 checklist; tickets are cut at their round)
| Unit | Pieces (builder, review full) | Tickets (checklist run when the interface is in the tree) |
|---|---|---|
| U1 Contract and fakes | **S1** frozen `tl_core/channels` contract, registry, reserved-word set; both fakes with the two fixture dialects; conformance suite | none |
| U2 Module and binding | **S2** module `channel`: schema, settings, events, access words, `ch_address`, binding lifecycle (proof code, consent, opt-out events), `Thread.MessagePosted` gains optional `via` and `binding_id`, `channel:` reserved source prefix | T2 resolver (ADR-0036 d8), provided test; T4 web profile binding page |
| U3 Notifier | **S3** templates (en), classes, per-kind caps, quiet hours, safety fan-out and admin alert, feed fallback, kill switch, the punch-raise source | none |
| U4 Inbound and log | **S4** in-process inbound service (dedupe by replay row, bot drop, reserved words, STOP/HELP/START in core), session row, grammar, thread post, hidden equals missing | T6 web thread `via` badge and feed card text |
| U5 Caps and relay | **S5** meters (units, segments), spend and volume caps with alert and hard stop, relay B with its nine tests | none |
| U6 Stop-work | **S6** run-as-person path, `HALT` plan and `Y` or button confirm, the opted-out refusal | none |
| U7 Demo | none | T1 script and red stub; T3 seed section; T7, T8, T9 driver clauses (three files) |
| U8 Surfaces and docs | none | T5 `tl channel` reads and `tl report channel`; T10 runbook, pre-live checklist, module README |
Points: S1 2.5, S2 3, S3 3, S4 3, S5 3, S6 2.5 = 17; T1 to T10 about 6.5; total about 23.5. Six pieces is one over the target of five: S5 and S6 each
carry their own gate (spend and relay; a new authentication path) and cannot share a review.

## Decisions made in this plan (D<n>; answers to ADR items "set at the increment plan"; change only by the plan check or the owner)
- D1 Fakes live in `tl-testkit` (`tl_testkit.channels`), dev-only, so a fake can never be in a production registry; they register under
  `throughline.channels` from `tl-testkit/pyproject.toml` (no new workspace member, no `uv.lock` line). ADR-0035 d3 "adapters are connector packages" holds for real adapters.
- D2 The HTTP callback route, the provider signature verifiers (ADR-0035 d5) and the chat listener scheme move to the provider increment. This slice
  receives inbound only in process (`receive(adapter, request)`, after the adapter parsed it), so no verification code is built and no network route exists; a test pins that no `/channels` route exists. DEFERRED row at DONE; the Sec rows for them stay in ADR-0035.
- D3 One contract delta, for the owner at the S1 gate: `InboundInteraction.kind` gains `left` (user left a room or server; the fixture list of ADR-0035 d13 has "user leaves") and a closed `Blocked` send error (ADR-0036 d14). Nothing else differs from ADR-0035 d12.
- D4 No `SUBJECT_LINKS` row and no hidden-SQL change: a binding is read only by its own account and admins through the module's own view, a posted thread message is a `core.Thread` event already hidden by its record, headroom stays 347 bytes (ADR-0041 is not needed).
- D5 All registry rows (module, record type, events, settings, access words, feed policy rows, module roles, `channel:` prefix) are declared in S2, so later pieces move pins only by commands (agent-command count) and the whole-suite gate at C2 finds the rest.
- D6 Values (settings defaults, all ledgered settings; the owner may change at the S2 gate): `channel.countries` CA, US; `channel.retention_days` 30; `channel.reply_max_hours` 24; `channel.inbound_dedupe_hours` 72;
  `channel.binding_idle_days` 90; `channel.rebind_cooloff_hours` 24; `channel.notices.per_person_per_day` 6; `channel.notices.safety_per_person_per_day` 20; `channel.notices.record_window_minutes` 60;
  `channel.quiet_hours` 19:00 to 06:00 per project and kind; `channel.spend.monthly_cap_usd` 100 (FQ7), `alert_percent` 80, `price_per_unit` 0 on both fakes; `channel.volume.monthly_cap_units` 2000 per project;
  `channel.relay.enabled` false; `channel.relay.max_segments` 2; proof code 6 digits, 10 minutes, 3 attempts, 3 sends per hour per address.
- D7 The notice source is a small closed table in core (event type to template id, class, recipient resolver) read by a changefeed consumer beside the kill switch, not a rule action; first row `quality.PunchItem` raised, class `blocking`, recipient by the resolver of ADR-0036 d8. Rule-raised notices wait for F4.
- D8 In this slice the stop-work `Y` or "Suspend" press is the only tier-A confirm. The keyed 4-digit `YES <code>` (ADR-0037 d5), the interpreter, `propose_command`, media quarantine, tier B links and reactions are not built.
- D9 Only direct messages and `sms` and `chat_direct` kinds are built. The contract and the fake chat carry rooms; room binding and `chat_room` notices wait.
- D10 Author retraction of a posted message exists (`Thread.MessageRetracted`); admin retraction (ADR-0037 d17.3) is a DEFERRED row unless the plan check asks for it.
- D11 Language: template set is `en` only, keyed by language so `fr` is a data addition (ADR-0038 d12, open item L3).

## Confidentiality design (tests written with each piece, RUN only in the pre-live checklist, owner 2026-12-19; a piece whose diff touches `confidentiality.py`, a `SUBJECT_LINKS` row, the hidden-SQL statement or `POLICY_EVENT_TYPES` runs its walk once in its own gate: expected S2 only)
Hidden-equals-missing wording (fixed template `unknown_key`, one text for hidden, missing and unknown number, final words by the template-set review G3): `Throughline: no record {typed_key} found for you.` with `typed_key` the sender's own text, normalised and cut at 24 characters.
| Surface | Reads | Check | Hops | Hidden answer | Walk file (written, not run) |
|---|---|---|---|---|---|
| Inbound key lookup (S4) | record by typed key | viewer of the bound account, lowest class if none | 0 | `unknown_key` | `tests/confidentiality/test_field_walk.py::inbound` |
| Thread post (S4) | host record, thread | readable by the bound account, checked before the post | 0 | `unknown_key`, no post | same, `::thread` |
| `HALT` permit lookup (S6) | permits by key or area | `permits.view` and readable; each named key | 0 | omitted from the echo as a missing key | same, `::halt` |
| Notice recipient (S3) | punch assignee text to account | resolver exact match; the recipient must read the record | 0 | none: feed only | same, `::notice` |
| Relay recipients (S5) | thread, record class | recipient viewer at send time, class at most `internal` | 0 | recipient skipped, no trace in the sender's count | same, `::relay` |
| Feed fallback card (S3) | the notice's record | card policy row, key and kind only | 0 | no card | same, `::feed` |
| Report `tl report channel` (T5) | counts per binding | admin only; counts never name a record | 0 | n/a | same, `::report` |
Five readers per row: anonymous, internal without the module word, internal with it, cleared for restricted, privileged-not-named; the walk compares the reply, its length and the count with a missing key.

## Sec rows (one fresh security review at DONE over `5bfa60ed5..<head>` first-parent, rows only; S6 and S5 also carry their own full review)
| Row | Threat | Control and where | Test (piece) |
|---|---|---|---|
| Sec-1 | Inbound reaches core unverified | in-process only (D2); no route; the receive function is unreachable from `tl_api` | no-route pin, AST import test (S1, S4) |
| Sec-2 | A provider field or secret enters core | bounded, closed types, no provider field; secrets only in `int_secret`; fakes hold none | frozen field-list test (S1) |
| Sec-3 | Redelivery acts twice | `int_replay` row `<adapter>:<provider message id>` in the unit of the delivery | duplicate writes nothing (S4) |
| Sec-4 | A bot or webhook acts as a person | `sender_is_bot` dropped before routing; no `agent:` binding | conformance and S4 test |
| Sec-5 | STOP ignored, safety included | core handles opt-out before routing; one confirmation; stop wins | S2, S3, S4 tests, demo 3 and 4 |
| Sec-6 | A stop-work nobody hears | per-recipient routes; admin alert when supervisor or authority is feed-only | S3 test, demo 4 |
| Sec-7 | Record content in a text | closed template set, key, kind and link only | template test, G3 review |
| Sec-8 | Session-less act as a person | one gated function, closed refusals (ended, `notices_only`, opted out, disabled, `agent:`) | S6 tests, own review |
| Sec-9 | Wrong person resolved or bound | exact unique match or none; proof code caps and constant-time compare | T2 provided test, S2 |
| Sec-10 | Cost or volume runaway | meters, caps, hard stop, kill switch read per batch | S5 tests, demo 9 |
| Sec-11 | Relay leaks or cannot be recalled | the nine tests of ADR-0038 B | S5 |
| Sec-12 | Address in the ledger or the thread | keyed hash in events; address in `ch_address`; thread holds binding id and `via` | S2, S4 tests |
| Sec-13 | A grammar verb collides with an opt-out word | reserved set in core; build fails on a collision | S1 conformance, S4 |

## Order of work (3 heavy slots; a supervisor round is one; stack do not wait, at most two deep)
| Wave | Slot A | Slot B | Starts when |
|---|---|---|---|
| W1 | S1 contract, fakes, conformance | | now (spec written, r1) |
| W2 | S2 module and binding | T1 demo script and stub; then T2 and T3 (one workflow) | S1 merged or stacked |
| W3 | S3 notifier | S4 inbound and log | S2 merged or stacked (disjoint paths: `channels/notify/` and `channels/inbound/`) |
| W4 | S5 caps and relay (needs S3) | S6 stop-work (needs S3 and S4) | S3 and S4 merged or stacked |
| W5 | T4 profile page, T5 reads, T6 badge (one workflow) | T7, T8, T9 driver clauses (a workflow, three files) | S2, S4 merged; S5, S6 for T8 and T9 |
| W6 | T10 docs; security review at DONE | demo green on both backends | all merged |
Critical path: S1, S2, S4, S6, T8, DONE (the HALT clause needs the notifier safety fan-out from S3 and the grammar from S4). S3 and S4 run in parallel.
Checkpoints: C1 S1 and S2 merged, T1 stub red; C2 S3 and S4 merged (commands and registrations done; the orchestrator starts the whole suite in one heavy slot, process-v3 3f); C3 every piece and ticket merged; C4 DONE (`just check`, `gate-changed`, `just pins`, whole suite already green at C2 head, `just gate-pg` on touched directories, the demo, the security review).

## Human gates (each names `owner`; one batched question per checkpoint; the APPROVALS line id is the key)
| Gate | Item | What the owner approves | APPROVALS id |
|---|---|---|---|
| G0 | integration branch | `integration p2/field` in `dev/integration-branches.txt` (gates-and-rules) | P2-FIELD-BRANCH |
| G1 | S1 | frozen core interface, new entry-point group, the D3 delta, `tl-testkit/pyproject.toml` entry points | P2-FIELD-S1 |
| G2 | S2 | schema merge (module `channel`, additive `Thread.MessagePosted` fields), settings and their values (D6), access words, `channel:` prefix | P2-FIELD-S2 |
| G3 | S3 | template set against the content rule (ADR-0038 d1), feed policy rows, caps | P2-FIELD-S3 |
| G4 | S4 | inbound path and thread post (security review), the fixed `unknown_key` wording | P2-FIELD-S4 |
| G5 | S5 | spend (meters and caps) and the relay path (security review) | P2-FIELD-S5 |
| G6 | S6 | new authentication path, named human reviewer, security review | P2-FIELD-S6 |
| G7 | DONE | the wave security review over the Sec rows; the DEFERRED rows | P2-FIELD-SEC |
| G8 | pre-live (not this increment) | the checklist of `docs/runbooks/field-channel-prelive.md`: all walks run on both databases, legal questions L1 to L7, the provider pick | P2-FIELD-PRELIVE |
Waits: S1 to S4 have disjoint sets, so G1 and G2 go in one question after W2; G3 and G4 after W3; G5 and G6 after W4; G7 at DONE.

## Cost estimate
About 23.5 points planned; the P2-MOD and RT-1 overrun (1.4 to 1.5 times) gives 33 to 35. Agents: 6 builders (one sitting each), 10 ticket runs in 4 workflows,
16 reviews (10 full: 6 pieces and tickets T2, T4, T5, T6; 6 lite: T1, T3, T7 to T10), 7 supervisor rounds (r1 plan, r2 W2, r3 W3, r4 W4, r5 W5, r6 W6, r7 DONE report), 1 plan check, 1 wave security review.
Test cost: piece gate is `just check`, `gate-changed`, `just pins` where a command is added; one whole-suite run at C2; parity on `tl-core` channel tests and the new module only. Owner wait is the dominant wall clock (RT-1: 72 percent); the plan asks 4 batched questions.

## NOT in this increment
- Real adapters: no SMS provider, no Discord or Revolt adapter, no inbound HTTP route, no provider signature verifier, no chat listener (D2). FQ2 (which chat platform) and FQ1 (SMS provider) stay with the owner; ADR-0039 stays proposed. The legal review questions L1 to L7 and SMS number registration lead time are pre-live items.
- French templates (D11, open L3); digests, coalescing, escalation ladder (F4); rule-raised notices (D7).
- The free-text interpreter, `propose_command`, the keyed `YES <code>` and `EDIT`, raises and receipts by text, media and photo quarantine, reactions, tier B links, scaffold tag by text (F2 rest, F3).
- Rooms: room binding, `chat_room` notices, room confirm (D9). Second parties, contact bindings, channel grants (Phase 3). Hold-point release.
- Admin retraction (D10); the confidentiality test runs (pre-live checklist, G8); the whole-parity suite (phase exit).

## Risks and escalation triggers
- The entry-point group is read from installed metadata: a stale `uv sync` makes the installed-group test red (a gate environment failure, not code). S1 names the check.
- S2 is the widest piece (module, settings, events, binding commands); split trigger: over 1,500 lines or two failed gates, then S2a schema and settings, S2b binding commands.
- The notifier trigger (D7) may need a hook the changefeed consumer lacks: Blocked, orchestrator decides.
- `channel.Binding` command access (who may bind whom) is permission-model work: stop and ask (AGENTS.md rule 8).
- Hidden-SQL headroom is 347 bytes: any piece that wants a `SUBJECT_LINKS` row is Blocked (ADR-0041).

## Plan check
pending
