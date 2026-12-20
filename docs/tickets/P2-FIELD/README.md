# P2-FIELD: field channel, first slice (notices, STOP and HALT, the thread as log, relay), on two fakes

Status: planning (round 1, revised 2026-12-19 after the plan check: go after fixes, 14 findings answered under `## Plan check`). Live board: `STATE.md`.
Amended at r4 (2026-12-19): piece S7 added (thread `via` read model, kind `system`), T7 split into T07a and T07b, `tl channel status` stands for `tl report channel`, demo drivers run in one process (D23 to D31 in `STATE.md`).
Amended at r5 (2026-12-20): ticket T12a added (testkit door `tl_testkit.channels.inbox`, the demo world may not import `tl_core.channels.inbound`), T15 split into T15a (package docs) and T15b (module doc, runbooks); T07b routes live in `pages/channels.py` as `/me/relay/on|off` and the thread relay POST; demo clauses 4 to 9 re-written against the merged code (D35 in `STATE.md`).
Integration branch `p2/field`, cut from the head of `p2/rt1` (`5bfa60ed5`) plus the plan commits; worktree `/home/user/wt/p2-field`.
Planning branch `p2/fc-plan`. Process: `docs/build-spec/process-v3.md` (demo first, units, stack do not wait).
Contract: ADR-0035 to ADR-0038 (accepted 2026-12-19; each carries a dated plan note where this plan amends it), ADR-0039 (proposed: providers deferred, fakes only),
memo `docs/build-spec/specs/field-channel.md` (slice F1 and the F2 subset below), roadmap "Owner answers 2026-12-19".
Owner decisions in force: STOP is opt-out only, one confirmation, then nothing; stop-work is `HALT`; chat and SMS are both first class and
the whole build runs on TWO FAKES (fake SMS, fake chat with Discord- and Revolt-shaped fixtures); the record thread is the log; relay option B; pilot
countries Canada and the US; real providers are configured later; confidentiality TEST RUNS wait for a pre-live checklist.
Items marked **orchestrator default, owner review pending** below are orchestrator rulings on the plan check, shown to the owner at G0.

## Objective
A signed-in person binds their own phone number or chat user id by a code, and from then on: a raised punch item reaches the resolved assignee as
one fixed-template notice by their preferred kind (SMS or chat direct); `STOP` or a chat leave word ends everything with one confirmation; `HALT
<permit key or area>` stops work after one `Y` or one button press; an addressed text from a bound person lands in the record's thread; a person may
relay a thread message as text under the option-B rules; quiet hours, per-person caps, the spend and volume caps and the kill switch hold; and whatever
a cap, quiet hours, an opt-out or a failed send stops still shows in the web feed. No real provider, no network, no inbound route.

## Demo (`dev/demos/P2-FIELD.sh`; both backends; each clause runs on the fake SMS and the fake chat unless it says otherwise)
Written first (T1, stub run red from W1); every unit turns clauses green. The fakes are loaded with the dev flag on (D1). Time comes from an injected clock (D14).
Fixture people: worker `rgarcia` (SMS), worker `pnair` (chat), supervisor `lchen` (holds `permits.suspend`; both kinds), permit issuer `mokafor`
(`issued_by` of the demo permits; chat), admin `hsato`; project zone America/Toronto; two permits with `area` "crane zone B".
1. **Bind.** Each person proves an address on their own signed-in page: code to the fake, typed back; three wrong codes void it; an `agent:` or `sim` account is refused at bind; an admin cannot bind for another person; the events hold the binding id, its account and a keyed hash, never the number, chat id or code (Binding.Created names its account: Q8, owner decision pending); `Binding.OptedIn` records the consent text version.
2. **Notice.** A punch item raised with assignee `user:rgarcia` puts one line in the fake SMS outbox and one for `pnair` in the fake chat outbox: key, kind word, link, nothing else; a person bound on both kinds gets it on the preferred kind only; the same notice is in the web feed.
3. **STOP.** `STOP` by SMS, and `LEAVE`, `ARRET` or the "Stop notices" press in chat: exactly one confirmation naming `START`, then silence; `STOP crane zone B` is an opt-out and plans no command; a later punch notice reaches the feed only; `START` reverses it.
4. **HALT.** `rgarcia` sends `HALT crane zone B` (area matched exactly after normalising, else the echo says no permits): `lchen` and `mokafor` (D13) get the safety notice first, then `rgarcia` gets the echo listing the permit keys; `Y` (SMS) or one "Suspend" press (chat) suspends them as `rgarcia`, source `channel:<binding>`; a second `Y`, a `Y` after the session expired or after an opt-out, and a `Y` from another binding change nothing; an opted-out sender's `HALT` runs nothing and gets the single opt-out line; if `mokafor` is opted out the notice to them is feed-only and the admin gets the alert line.
5. **Thread as log.** `PI-311 handrail fixed` from a bound, opted-in person posts into the record thread with `via` and the binding id and no address; `YES`, `HALT`, `Y` and `STOP` are not posted (their echo shows as a system line); an unbound or opted-out sender posts nothing; the web thread shows it.
6. **Relay (option B).** Off by default. The project enables it; `lchen` opts in to relay; `rgarcia` chooses "send as text" on a thread message (command, `tl channel relay`, web button): each current reader who opted in gets at most two segments plus a link; a reader without the opt-in, an opted-out reader, a non-reader, a retracted message, an agent-written or channel-posted message get nothing; the event holds ids and a `relay` flag, never the body.
7. **Hidden equals missing.** A key the sender cannot read, a key that does not exist and an unknown number get the same fixed line; no thread post, no echo, no relay, no event reaches it; the count of replies equals the count for a missing key.
8. **Quiet hours.** A blocking notice raised at 22:00 Toronto time is held and sent at 06:00 within the cap (also across a DST change); a safety notice at 02:00 goes through; a second notice for one record inside the window and the seventh of a day go to the feed.
9. **Caps and kill switch.** With the volume cap lowered, the 80 percent alert reaches the project admins, at the cap non-safety sends stop and fall back to the feed while safety goes on and relay stops; `channel.kill_switch` stops every send; inbound is not acted on, except that an opt-out word is still applied (STOP wins; no confirmation is sent) and everything else is returned `killed`, nothing stored.
10. **Feed fallback.** A scripted send failure after its retry budget, a scripted rate limit (waits on the injected clock, then sends; not a failure) and a scripted block (an opt-out, not a retry) each leave the right feed entry; the fake outbox shows no duplicate.

## Units (8): builder pieces versus tickets (`01-tiers.md` section 3 table and section 6 checklist; tickets are cut and checked at their round)
| Unit | Pieces (builder, review full) | Tickets |
|---|---|---|
| U1 Contract and fakes | **S1** types, registry (dev flag for `fake-*`), reserved-word set | T02a harness and scripted base; T02b conformance functions and suite; T03 fake SMS; T04a fake chat; T04b the 12 fixtures and dialects (r2: T2 and T4 split by the checklist; stacked on S1, merged with it at G1) |
| U2 Module and binding | **S2a** module `channel`: schema, settings, events, access words, tables, registry rows, `Thread.MessagePosted` fields, `channel:` prefix, package and lock lines; **S2b** binding commands: proof, consent, opt-out, self-service only | T5 resolver (pure function over an injected account list); T7 web profile binding page and relay toggle |
| U3 Notifier | **S3** templates (en), classes, per-kind caps, quiet hours, safety fan-out and admin alert, feed fallback, kill switch, meter writes, punch-raise source, injected clock | T8 pure helpers `segments`, `cap_state`, quiet window |
| U4 Inbound and log | **S4** in-process `receive()`, dedupe, bot drop, STOP/HELP/START in core, session row, thread post (stacks on S6a) | T9 grammar parse (pure, provided test); T10 web thread `via` badge and feed card text |
| U5 Relay | **S5** relay: "send as text" command, relay opt-in command, `tl channel relay`, the nine tests, meter and cap counting | none |
| U6 Act and stop-work | **S6a** `act_as_person` (the one gated path); **S6b** `HALT` plan, notified parties, `Y` or press confirm | none |
| U7 Demo | none | T1 script and red stub; T6 seed section; T12, T13, T14 driver clauses (three files) |
| U8 Surfaces and docs | none | T11 `tl channel` reads and `tl report channel`; T15 runbooks, pre-live checklist, module README |
Pieces: 8 (S1, S2a, S2b, S3, S4, S5, S6a, S6b), 15 tickets (T1 to T15). The ruling said about 7 pieces: the extra one is the S2 split the plan check asked for (F14). No piece is built by the supervisor.
Points: S1 1.5, S2a 3, S2b 2.5, S3 3, S4 3, S5 2, S6a 2, S6b 2 = 19; tickets about 10; total about 29 planned.

## Decisions made in this plan (D<n>; answers to ADR items "set at the increment plan"; change only by the owner or a plan re-check)
- D1 Fakes live in `tl-testkit` (`tl_testkit.channels`), dev-only, registered under `throughline.channels` from its pyproject. `load_channels` refuses any adapter named `fake-*` (error `ChannelLoadError`) unless the dev flag is on (`allow_fakes=True`, else env `TL_CHANNEL_FAKES=1`; default off; seed, demo and tests set it); an AST test: no package `src` imports `tl_testkit`, except the two existing assign helper files `tl_mod_assign/testing.py` and `walk_world.py` (listed by name). No new workspace member, no `uv.lock` line for D1.
- D2 The HTTP callback route, provider signature verifiers (ADR-0035 d5) and the chat listener move to the provider increment: ADR-0035 gets an amendment line. `receive(adapter, request)` is the sole trust boundary of this slice: nothing authenticates a sender beyond the adapter's parse, so no route reaches it. Test (Sec-1): no route, tool, CLI group or module in `tl_api`, `tl_web`, `tl_mcp`, `tl_cli` or `packages/tl-modules` calls it or the adapters; gate G8: no real inbound before route, verifier and listener are merged and reviewed. DEFERRED row at DONE. Replay rows use an endpoint id of the adapter instance (a Ulid kept in `ch_instance`) and the channel service prunes them by `channel.inbound_dedupe_hours`; `gate.py` is not edited.
- D3 Contract delta, taken only if S1 merges to `p2/field` (reopenable until DONE): `InboundInteraction.kind` gains `left` (a user left a room or server); `action_id` and `message_ref` are optional for `left` (validator, test); a `left` never opts out a direct binding (only the words, the press and `Blocked` do, ADR-0036 d14); a closed `Blocked` send error. ADR-0035 d12 gets an amendment line.
- D4 Confidentiality of the channel's own events: `Channel.*` and `Binding.*` payloads carry the notice id, binding id, adapter, template, class and status only; the record id and key stay in the operational table `ch_notice`; no `channel.*` stream type is added to `SCANNED_STREAM_TYPES`; a test scans every channel payload for a ULID that is a record id. No `SUBJECT_LINKS` row, no hidden-SQL change (headroom 347 bytes; S2a runs `test_hidden_sql_size.py` and reports it).
- D5 All registry rows of the increment are declared in S2a (module, record type, events, settings, words, feed policy rows, module roles, `channel:` source prefix, durations rows, package). Later pieces move only the agent-command count and `proposable_exclusions.toml` (every channel command gets a row: not proposable). Pins per piece: the table "Pins each piece moves".
- D6 Values (settings defaults, ledgered; the owner may change them at G2): `channel.countries` CA, US; `channel.retention_days` 30; `channel.reply_max_hours` 24; `channel.inbound_dedupe_hours` 72; `channel.binding_idle_days` 90; `channel.rebind_cooloff_hours` 24; `channel.notices.per_person_per_day` 6; `channel.notices.safety_per_person_per_day` 20; `channel.notices.record_window_minutes` 60; `channel.quiet_hours` 19:00 to 06:00 per project and kind; `channel.spend.monthly_cap_usd` 100 (FQ7), `alert_percent` 80, `price_per_unit` 0 on both fakes; `channel.volume.monthly_cap_units` 2000 per project; `channel.relay.enabled` false; `channel.relay.max_segments` 2; proof code 6 digits, 10 minutes, 3 attempts, 3 sends per hour per address.
- D7 The notice source is a closed table in core (event type to template id, class, recipient resolver) read by a changefeed consumer beside the kill switch, not a rule action; first row `quality.PunchItem` raised, class `blocking`, recipient by the resolver of ADR-0036 d8. Rule-raised notices wait for F4.
- D8 The stop-work `Y` or "Suspend" press is the only tier-A confirm. The keyed `YES <code>`, the interpreter, `propose_command`, media quarantine, tier B links and reactions are not built. `Y`, `YES` and `NO` are not reserved words (tested); `ARRET` (French opt-out word used by Canadian carriers) joins the reserved set.
- D9 Only direct messages and the `sms` and `chat_direct` kinds are built; rooms wait. D10 Author retraction exists (`Thread.MessageRetracted`); admin retraction is a DEFERRED row. D11 Templates are `en` only, keyed by language.
- D12 **Who may bind (orchestrator default, owner review pending):** self-service only. A signed-in person binds their own account; an admin may NOT bind for another person; an admin may end a binding; a crew phone is bound `notices_only` by its own account holder (ADR-0036 d1, d5); an account of kind `agent` or `sim` is refused at bind.
- D13 **Notified parties of a stop-work (orchestrator default, owner review pending), from existing data only:** for the named permits, the `issued_by` of each (stands in for "permit authority") and every project holder of the existing word `permits.suspend` (stands in for "area supervisor"), less the sender. `HALT <area>` matches the permit `area` text exactly after normalising (NFKC, casefold, collapse spaces); no match: the echo says no permits and nothing else happens. A better data source (a supervisor and authority per area) is a DEFERRED row. The admin alert fires when an `issued_by` party, or every `permits.suspend` holder, is feed-only.
- D14 Notifier, quiet hours, caps and the rate-limit wait take an injected clock (`now()` argument), as `my_work_today` takes `today`; nothing reads the wall clock.
- D15 `channel.view` is the read word, `controller` in the word table, and the read views answer only an admin or the binding's own account; the generic record list, search and feed leave out `channel.Binding` records (`tl_core/unlisted.py`; a walk row, written, not run). The address is never in an event or a read; `Binding.Created` carries the account and the keyed `address_hash`, and `record_history`, `/events`, SSE and webhooks still serve it to any company reader (G2b question: accept, or add a `ConfidentialSource`); `get_record`, `get_record_by_id` and `link_trace` still return the record (UI only; DEFERRED).
- D16 "Send as text" has its entry in S5: command `RelayThreadMessage`, CLI `tl channel relay`, a web button (T7); the relay opt-in has its own command (S5) and event (declared in S2a); the "pasted or channel-posted" marker is: the message carries `via`, or its kind is not `message`; tested.
- D17 Reviews: one security review (rows Sec-3, 4, 5, 8, 10, 11, 12, 16) after W4 and one at DONE (the rest); each piece keeps its full code review and its owner gate; S6a is the one gated piece with a named reviewer (G6a), its proofs re-run in the W4 security review.

## Owner questions at G0 (all have defaults; shown as orchestrator default, owner review pending)
1. Who may bind (D12): self-service only; admin may end, never bind; crew phone `notices_only` by its own holder. 2. Notified parties and HALT area (D13). 3. Moving the HTTP route, verifiers and listener out of this slice (D2). 4. The contract delta `left` and `Blocked` (D3). 5. The S6a and S6b split and one security review after W4 (D17). 6. The setting values (D6). 7. The branch line `integration p2/field`.

## Confidentiality design (tests written with each piece, RUN only in the pre-live checklist, owner 2026-12-19; a piece whose diff touches `confidentiality.py`, a `SUBJECT_LINKS` row, the hidden-SQL statement or `POLICY_EVENT_TYPES` runs its walk once in its own gate: S2a only)
Hidden-equals-missing wording (fixed template `unknown_key`, one text for hidden, missing and unknown number, final words by the template-set review G3): `Throughline: no record {typed_key} found for you.` with `typed_key` the sender's own text, normalised and cut at 24 characters.
| Surface | Reads | Check | Hops | Hidden answer | Walk file (written, not run) |
|---|---|---|---|---|---|
| Inbound key lookup (S4) | record by typed key | viewer of the bound account, lowest class if none | 0 | `unknown_key` | `tests/confidentiality/test_field_walk.py::inbound` |
| Thread post (S4, as the person via S6a) | host record, thread | readable by the bound account, before the post | 0 | `unknown_key`, no post | same, `::thread` |
| `HALT` permit lookup (S6b) | permits by key or area | `permits.view` and readable; each named key | 0 | omitted like a missing key; a hidden permit adds no recipient | same, `::halt` |
| Notice recipient (S3) | punch assignee text to account | resolver exact match; the recipient must read the record | 0 | none: feed only | same, `::notice` |
| Relay recipients (S5) | thread, record class | recipient viewer at send time, class at most `internal` | 0 | recipient skipped, no trace in the sender's count | same, `::relay` |
| Feed fallback card (S3) | the notice's record | card policy row, key and kind only | 0 | no card | same, `::feed` |
| Channel events (S2a, S3) | none | payload holds no record id (D4) | 0 | n/a | same, `::events` |
| Binding reads, `tl report channel` (S2b, T11) | bindings, counts | `channel.view`, admin or own account; counts never name a record | 0 | n/a | same, `::report` |
Five readers per row: anonymous, internal without the module word, internal with it, cleared for restricted, privileged-not-named; the walk compares the reply, its length and the count with a missing key.

## Sec rows (one security review after W4 and one at DONE over `5bfa60ed5..<head>` first-parent, rows only)
| Row | Threat | Control and where | Test (piece) | Review |
|---|---|---|---|---|
| Sec-1 | Inbound reaches core unverified | `receive()` is the only boundary (D2); no route or caller outside core | no-route and no-caller scan over tl_api, tl_web, tl_mcp, tl_cli, modules (S4) | DONE |
| Sec-2 | A provider field or secret enters core | bounded closed types; secrets only in `int_secret`; fakes hold none | frozen field-list test (S1) | DONE |
| Sec-3 | Redelivery acts twice | `int_replay` row `<adapter>:<provider message id>` per instance id | duplicate writes nothing (S4) | W4 |
| Sec-4 | A bot or webhook acts as a person | `sender_is_bot` dropped before routing; `agent:` and `sim` refused at bind | conformance, S2b, S4 | W4 |
| Sec-5 | STOP ignored, safety included | core handles opt-out before routing; one confirmation; stop wins | S2b, S3, S4, demo 3 and 4 | W4 |
| Sec-6 | A stop-work nobody hears | per-recipient routes (D13); admin alert when a party is feed-only | S3 and S6b tests, demo 4 | DONE |
| Sec-7 | Record content in a text | closed template set, key, kind and link only | template test, G3 review | DONE |
| Sec-8 | Session-less act as a person | one gated function `act_as_person`, closed refusals (ended, `notices_only`, opted out, disabled, `agent:`, `sim`) | S6a tests, G6a | W4 |
| Sec-9 | Wrong person resolved or bound | exact unique match or none; proof caps; constant-time compare; self-service only | T5 provided test, S2b | DONE |
| Sec-10 | Cost or volume runaway | meters, caps, hard stop, kill switch per batch, injected clock | S3, S5, demo 9 | W4 |
| Sec-11 | Relay leaks or cannot be recalled | the nine tests of ADR-0038 B, the entry and marker of D16 | S5 | W4 |
| Sec-12 | Address in the ledger or the thread | keyed hash in events; address in `ch_address`; thread holds binding id and `via` | S2a, S2b, S4 | W4 |
| Sec-13 | A grammar verb collides with an opt-out word | reserved set in core incl. `ARRET`; `Y`, `YES`, `NO` outside it; build fails on a collision | S1, T9, S4 | DONE |
| Sec-14 | Hidden record named by a channel event | payloads carry notice id only; record id in `ch_notice` | ULID scan test (S2a, S3) | DONE |
| Sec-15 | A fake adapter in production | `fake-*` refused without the dev flag; no package src imports `tl_testkit` | S1 AST and loader tests | DONE |
| Sec-16 | Bare `Y` confirms the wrong thing | no nonce: the session holds one HALT plan, one use, 10 minutes, same binding; opt-out, expiry, redelivery and a second binding refuse; no other plan kind can be confirmed by `Y` | S6b tests | W4 |

## Pins each piece moves (L-P2-RT1-2, L-P2-MOD3-1; every path `ls`-checked by its spec before dispatch; `just pins` runs wherever a registry row moves)
| Piece | Moves (named in its gate) |
|---|---|
| S1 | none derived; `test_no_sqlite_imports`, `test_gate_coverage`, `tests/pins/test_manifest.py`, `dev/tests/test_check_pins.py` |
| S2a | all of `dev/pins.list`: agent-command count unchanged (no command); durations baseline row `mod-channel` (`test_ci_shards`); module roles log (`test_module_roles_log`); access-words and permissions snapshot (`just pins-update` by a person); webhook scenario rows `MODULE_STREAMS` (contract and parity); manifest `settings_keys` and `workspace_members` (+1); `test_hidden_sql_size.py` headroom; `test_reserved_prefixes.py`; feed walk; root `pyproject.toml` sources and `uv.lock` (`tl-mod-channel`, no other dependency); the event-schema compat check passes additive fields (a demanded baseline refresh is Blocked: tranche release, as RT-1 S7) |
| S2b | agent-command count (+n), `proposable_exclusions.toml` rows, `test_commands.py -k` its commands, `test_module_hooks*` |
| S3, S4 | durations rows for any new test directory; `POLICY_EVENT_TYPES` row if a card kind is added (S3, walk run once) |
| S5 | agent-command count (+2), exclusions rows, `test_commands.py -k` |
| S6a, S6b | `test_reserved_prefixes.py` (S6a), exclusions unchanged (`SuspendPermit` is listed); none else |

## Order of work (3 heavy slots with the supervisor; at most 2 heavy test runs; stack do not wait, at most two deep)
| Wave | Slot A | Slot B | Starts when |
|---|---|---|---|
| W1 | S1 types, registry, reserved | T1 demo script and red stub (no S1 dependency) | now |
| W2 | S2a module schema (stacks on the S1 commit) | T2, T3, T4 fakes and conformance (workflow, stacked on S1; merged with S1 at G1) | S1 branch exists |
| W2b | S2b binding commands | T5, T8, T9 pure helpers (workflow) | S2a branch exists |
| W3 | S3 notifier | S6a act_as_person (stacks on S2b) | S2b branch exists |
| W3b | S4 inbound and log (stacks on S6a), beside S3 | | S6a branch exists |
| C2 | the orchestrator runs the whole suite on the integration head (one heavy run); one ticket workflow (T6, T7, T10) may run beside it, nothing else | | S3 and S4 merged. W4 starts its gates after C2 finishes |
| W4 | S5 relay | S6b HALT plan and confirm | C2 green; S3, S4, S6a merged |
| W4s | one security review (D17) over W4 | T11, T12, T13 | W4 merged |
| W5 | T14 driver clauses 7 to 10 | T15 docs | all merged |
| W6 | DONE: gates, demo on both backends, the DONE security review | | everything merged |
Critical path: S1, S2a, S2b, then S3 in parallel with S6a and S4, then S6b, T13 (HALT driver clauses), the W4 security review, DONE. S3 is on the path because S6b needs its safety fan-out.
Checkpoints: C1 S1 (with T2 to T4) and S2a merged, T1 stub red; C2 S2b, S3, S4, S6a merged (commands and registrations done; whole suite; process-v3 3f); C3 every piece and ticket merged; C4 DONE (`just check`, `gate-changed`, `just pins`, `just gate-pg` on touched directories, the demo on both backends, the DONE security review).

## Human gates (each names `owner`; one batched question per checkpoint; the APPROVALS line id is the key)
| Gate | Item | What the owner approves | APPROVALS id |
|---|---|---|---|
| G0 | plan and branch | the questions above; `integration p2/field` in `dev/integration-branches.txt` (gates-and-rules) | P2-FIELD-BRANCH |
| G1 | S1 with T2 to T4 | frozen core interface, new entry-point group, the D3 delta, dev flag for fakes, `tl-testkit/pyproject.toml` entry points | P2-FIELD-S1 |
| G2a | S2a | schema merge (module `channel`, additive `Thread.MessagePosted` fields), settings and values (D6), access words incl. `channel.view`, `channel:` prefix, new package and lock lines | P2-FIELD-S2A |
| G2b | S2b | binding commands and who may bind (D12): permission model | P2-FIELD-S2B |
| G3 | S3 | template set against the content rule (ADR-0038 d1), feed policy rows, caps and meter values, spend | P2-FIELD-S3 |
| G4 | S4 | inbound path and thread post, the fixed `unknown_key` wording | P2-FIELD-S4 |
| G5 | S5 | relay path and its spend (ADR-0038 B) | P2-FIELD-S5 |
| G6a | S6a | the new authentication path, named human reviewer | P2-FIELD-S6A |
| G6b | S6b | notified parties and HALT area (D13), the confirm session | P2-FIELD-S6B |
| G7 | W4 and DONE | the two security reviews over the Sec rows; the DEFERRED rows | P2-FIELD-SEC |
| G8 | pre-live (not this increment) | `docs/runbooks/field-channel-prelive.md`: all walks run on both databases, legal questions L1 to L7, the provider pick, no real inbound before route, verifier and listener are merged and reviewed; the route must not acknowledge the provider for a message `receive` returned `killed` for; the reply path's two DEFERRED rows (per-address reply limit, send after commit) are closed or accepted | P2-FIELD-PRELIVE |
Waits: G1 and G2a after W2, G2b and G6a after W2b and W3, G3 and G4 after W3b, G5 and G6b after W4, G7 twice; about 5 batched questions.

## Cost estimate (re-costed after the plan check)
About 29 points planned; the P2-MOD and RT-1 overrun (1.4 to 1.5 times) gives 38 to 42 (the plan check said 38). Rounds: about 8 (r1 plan, r2 W1 and W2, r3 W2b, r4 W3, r5 W3b and C2, r6 W4, r7 W5, r8 DONE).
Agents: 8 builders (one sitting each; S2a and S3 the dearest), 15 ticket runs in about 6 workflows, 23 reviews (14 full: 8 pieces and T2, T5, T7, T9, T10, T11; 9 lite), 8 supervisor rounds, 1 plan check and one short re-check, 2 security reviews (4 were planned before D17).
Tests: piece gate `just check`, `gate-changed`, `just pins` where a row moves; one whole-suite run at C2; no wave runs it beside two other gates; parity on the new module and `tl-core` channel tests only. Owner wait is the dominant wall clock (RT-1: 72 percent).

## NOT in this increment
- Real adapters: no SMS provider, no Discord or Revolt adapter, no inbound HTTP route, no provider signature verifier, no chat listener (D2). FQ1 and FQ2 stay with the owner; ADR-0039 stays proposed. Legal questions L1 to L7 and SMS number registration lead time are pre-live items.
- French templates (D11, open L3) beyond the `ARRET` opt-out word; digests, coalescing, escalation ladder (F4); rule-raised notices (D7).
- The free-text interpreter, `propose_command`, the keyed `YES <code>` and `EDIT`, raises and receipts by text, media quarantine, reactions, tier B links, scaffold tag by text (F2 rest, F3).
- Rooms (D9). Second parties, contact bindings, channel grants (Phase 3). Hold-point release. Admin retraction (D10). A supervisor and authority per area (D13). Admins binding for others (D12).
- The confidentiality test runs (pre-live checklist, G8); the whole-parity suite (phase exit).

## Risks and escalation triggers
- The entry-point group is read from installed metadata: a stale `uv sync` makes the installed-group test red (a gate environment failure, not code).
- S2a is the widest piece; split trigger over 1,500 lines or two failed gates: S2a1 schema and settings, S2a2 tables and registry rows.
- The notifier trigger (D7) may need a hook the changefeed consumer lacks: Blocked, orchestrator decides.
- Any piece that wants a `SUBJECT_LINKS` row or a `channel.*` scanned stream type is Blocked (D4, ADR-0041).
- `act_as_person` is a new authentication path: anything beyond its closed refusals is Blocked (AGENTS.md rule 8).

## Plan check
4 PLANCHK docs/tickets/P2-FIELD/README.md | verdict: go after fixes (F1 F2 F3 F8 F9 first)
F1 HI seams: S4 (W3) posts as the person through the act-as path S6 builds (W4). Fix: split S6a, the one gated `act_as_person` with its closed refusals and own review, into W3 beside S3; S4 stacks on it; S6b is the HALT plan and Y or press.
F2 HI confidentiality: `Channel.*` events carry a record id or key, and no `channel.*` stream is in SCANNED_STREAM_TYPES (confidentiality.py), so D4 "no confidentiality change" is wrong. Fix: events carry the notice id only and the record id stays in an operational table; or add the stream types and run the S3 walk once.
F3 HI safety recipients: "area supervisor" and "permit authority" have no data source (permit has `area` text, `issued_by`, no supervisor); demo 4 and Sec-6 cannot pass. Fix: owner defines both at G0 (for example holders of permits.issue; a role scoped by permit.area); HALT area is an exact normalised match to `area`, else the echo says no permits.
F4 MD D2 (route, verifiers, listener out of this slice): acceptable, since schemes depend on the unpicked provider and the owner deferred adapters. Owner must confirm: ADR-0035 d4 d5 amendment line, a DEFERRED row, and that `receive()` is then the only trust boundary (nothing authenticates a sender), so the Sec-1 test covers tl_api, tl_web, tl_mcp, tl_cli and modules, and G8 gets "no real inbound before route, verifier and listener are merged and reviewed". Also `int_replay` needs an endpoint_id Ulid and a fixed REPLAY_KEEP_S: S4 names a per-adapter-instance id and its own prune by `channel.inbound_dedupe_hours`; no gate.py edit.
F5 MD D3 delta is fine before the freeze if S1 merges to p2/field only (reopenable until DONE). `left` must not opt out the direct binding (ADR-0036 d14: only words, the press and Blocked do); make action_id and message_ref optional for `left` with a validator and a test; add an ADR-0035 d12 amendment line.
F6 MD D1: fakes sit in the root dev group, so a `--no-dev` install has none, but `load_channels()` loads whatever is installed. Fix: refuse `fake-*` unless a dev flag (default off; seed and demo set it); AST test that no package `src` imports tl_testkit.
F7 MD run-as-person: Sec-8 is enough only with these tests: bare `Y` has no nonce, so opt-out between echo and Y, consumed or expired session, redelivered Y, Y from a second binding, and a session that holds only HALT plans (anything else refused; no tier B path). Refuse `agent:` at bind in S2, not only in S6. Add proposable_exclusions.toml rows for every channel command. Reserved set: add `ARRET` (CA carriers) and test that Y, YES, NO sit outside it.
F8 MD relay: the nine tests cover a hidden record, access lost before send, an opted-out recipient and an agent author. Gaps: nothing gives "send as text" an entry (command, access word, `tl channel relay` or web button) or the relay opt-in a command, and demo 6 needs both; "pasted from outside" has no marker. Fix: S5 owns the command and CLI; S2 declares the opt-in event; T4 the toggle; marker = `via` set or kind not `message`, tested.
F9 MD tiers: S1 fakes, 12 fixtures and conformance functions (about 60 percent of its lines) pass the section 6 checklist once the types are in the tree, and ADR-0035 consequences name them tickets. Fix: S1 = types, registry, reserved; a fakes workflow stacked on it, merged together at G1. Pure functions `segments` (S5), quiet window (S3), grammar parse (S4) become `t` with provided tests. T2 fails item 5 (Sec-9 resolver): fold into S3, or keep `t` only as a pure function over an injected account list. No supervisor-built piece.
F10 MD waves: W2 to W5 stay at 3 slots with the supervisor; C2 whole suite plus the S5 and S6 gates is 3 heavy runs (cap 2): finish C2 before W4 gates. Shorter path: T1 in W1 slot B (no S1 dependency); write S2 to S4 specs in r1 so S2 stacks on the S1 contract commit; the named path omits S3 (S6 needs it).
F11 MD pins and dependencies: D5 names only the agent-command count. S2 also moves durations-baseline (new test dirs), the module roles log, access-words and permissions snapshot, webhook MODULE_STREAMS rows, the event-schemas baseline (`just compat-update`, Thread.MessagePosted fields) and proposable_exclusions.toml. A new module package adds `tl-mod-channel` to root pyproject sources and `uv.lock`: "no uv.lock line" holds for D1 only. No other dependency.
F12 LO hidden SQL: D4 holds with no SUBJECT_LINKS row; S2 gate runs test_hidden_sql_size.py and reports the headroom after option A merges. `channel.Binding` is a record: generic /records, search and feed expose it unless `channel.view` is admin-only; add a walk row (written, not run).
F13 LO demo realism: all ten clauses hold on the fakes if the notifier, quiet hours and the rate-limit wait take an injected clock (clauses 8 and 10; 22:00 Toronto, DST); clause 4 waits on F3, clause 6 on F8.
F14 MD gates and cost: Q4 (who may bind whom) stops S2 inside a builder: ask now (default own signed-in account only; admin may end, never bind). S4, S5 and S6 each carry a security review plus DONE (4 x 450 k): one review after W4 on Sec-3 4 5 8 10 11 12, DONE on the rest; add Sec-14 hidden events, Sec-15 fake in production, Sec-16 bare Y. Cost: about 8 rounds, 7 pieces, 14 tickets, 38 points. Dearest: S2 (split S2a schema, settings, events; S2b binding commands), S5 (meters as `t`, relay alone as piece), the 4 security reviews (one per wave).
73 sound: qr-pattern contract and entry points, 13 Sec rows with commit range, owner named at every gate, tier B and C unbuilt, hidden-equals-missing table, reserved-word test planned, fakes dev-only, no SUBJECT_LINKS row.

### Answers (supervisor, round 1b, 2026-12-19; each finding fixed or waived with the reason)
| Id | Answer | Where |
|---|---|---|
| F1 | Fixed. S6 split: S6a `act_as_person` (gated, own full review, named reviewer) in W3 beside S3; S4 stacks on S6a; S6b is the HALT plan and `Y` or press in W4. Orchestrator default, owner review pending | Units, W3, W3b, G6a, G6b, S6a spec |
| F2 | Fixed (D4). Events carry the notice id only; record id and key live in `ch_notice`; no stream type added; ULID-scan test; Sec-14 | D4, Sec-14, S2a spec |
| F3 | Fixed for this slice (D13) with existing data: `issued_by` of the named permits plus project holders of `permits.suspend`; HALT area is an exact normalised match, else "no permits"; a better source is a DEFERRED row; demo 4 and Sec-6 now pass on the fixture. Owner review pending | D13, demo 4, ADR-0038 note |
| F4 | Fixed (D2). ADR-0035 d4 d5 amendment line and a DEFERRED row at DONE; `receive()` is the sole trust boundary; Sec-1 scan widened to tl_api, tl_web, tl_mcp, tl_cli and modules; G8 gate "no real inbound before route, verifier and listener merged"; per-adapter-instance endpoint id and own prune, no `gate.py` edit | D2, Sec-1, G8, ADR-0035 note |
| F5 | Fixed (D3). Taken only if S1 merges to `p2/field`; `left` never opts out a direct binding; `action_id` and `message_ref` optional for `left` with a validator and a test; ADR-0035 d12 amendment line | D3, S1 spec, ADR-0035 note |
| F6 | Fixed (D1). `fake-*` refused without the dev flag (default off; seed, demo, tests set it); AST test that no package src imports `tl_testkit` (two existing assign helper files listed by name, since they already do); Sec-15 | D1, S1 spec |
| F7 | Fixed. Tests added to S6b (opt-out between echo and `Y`, consumed or expired session, redelivered `Y`, `Y` from a second binding, a session holding only a HALT plan; Sec-16); `agent:` and `sim` refused at bind in S2b; `proposable_exclusions.toml` rows for every channel command (S2b, S5); `ARRET` added to the reserved set; test that `Y`, `YES`, `NO` are outside it | D8, Sec-16, S1, S2b specs, ADR-0037 note |
| F8 | Fixed (D16). S5 owns `RelayThreadMessage`, `tl channel relay` and the relay opt-in command; S2a declares the opt-in event; T7 is the web button and toggle; the marker is `via` set or kind not `message`, tested | D16, Units |
| F9 | Fixed. S1 is types, registry, reserved; fakes, fixtures and conformance functions are T2 to T4, stacked and merged with S1 at G1; `segments`, `cap_state`, quiet window (T8) and grammar parse (T9) are pure-function tickets with provided tests; the resolver is T5, a pure function over an injected account list (the wiring is S3). No supervisor-built piece | Units, S1 spec |
| F10 | Fixed. T1 in W1 slot B; specs S2a, S2b, S3, S4 and S6a written in this round so S2a stacks on the S1 commit; S3 on the critical path; C2 whole suite finishes before W4 gates, with one ticket workflow beside it at most | Order of work |
| F11 | Fixed. Table "Pins each piece moves" lists every pin-list file per piece, the root `pyproject.toml` and `uv.lock` lines for the new package (S2a), and says "no uv.lock line" holds for D1 only. Partly waived: the event-schema baseline is not refreshed in S2a (additive fields; the refresh waits for the tranche release as in RT-1 S7; Blocked if the compat check demands it) | Pins table, S2a spec |
| F12 | Fixed (D15). `channel.view` is admin or own account only; walk row `::report`; the S2a gate runs `test_hidden_sql_size.py` and reports the headroom | D15, S2a spec |
| F13 | Fixed (D14). Injected clock in the notifier, quiet hours and the rate-limit wait; demo clauses 8 and 10 say so; a DST case in clause 8 | D14, demo 8 and 10 |
| F14 | Fixed. Who may bind is asked now with a default (D12, owner question 1); one security review after W4 and one at DONE (D17); Sec-14 to Sec-16 added; S2 split into S2a and S2b; cost redone (8 rounds, 8 pieces, 15 tickets, about 29 points planned, 38 to 42 expected). Waived: the ruling says about 7 pieces, the plan has 8 because S2 is split as F14 asks; S6a keeps its own full piece review and gate, and its security proofs are re-run in the W4 review rather than a separate 450 k review |  D12, D17, Cost |
Plan check state: answered by the supervisor in round 1b; a short planner-tier re-check of these answers is the orchestrator's call.
30
