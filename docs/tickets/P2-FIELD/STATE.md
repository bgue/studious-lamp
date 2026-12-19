# P2-FIELD STATE  r=3 base=5bfa60ed5 head=cde75137b C=C0 ck=0 gate=n/a wt=/home/user/wt/p2-field
r1 plan; r1b plan check answered; r2 S1 verified, six tickets written; r3 board verified against git log (S1 T01 T02a T03 T04a T04b T02b merged), T05 T08 T09 written (checklist run), S2a review notes folded into S2b and S3. Docs only; no code of mine except the held T09 test.
## BOARD
S1 p mrg f 6ffa72b0f types, registry, reserved; reviewed, fixes in
T01 t mrg l fefbd95da demo script and red stub driver
T02a t mrg l cb26497e4 harness protocol, ScriptedBase
T03 t mrg l 397c6444f fake SMS
T04a t mrg l 92d380a3c fake chat, dialect hook
T04b t mrg l 75f223ec1 12 fixtures, Discord and Revolt parsers
T02b t mrg f 1c603693a conformance suite; both fakes pass (G1 condition met)
S2a p rvfix f - full review done; F1 test fix, F4 optional hash_key_id being added; branch p2/field-s2a-channel-schema (wt field-s2a, head 5c86b06b1); merges next
S2b p todo f - binding commands; spec r3 (F3 F5 F9 hash_key_id folded); orch dispatches after S2a merges
S3 p todo f - notifier, caps, quiet, fan-out, meters; spec r3 (F2 F3 folded); needs T05 T08
S4 p todo f - inbound, dedupe, session, thread post; stacks on S6a; needs T09
S5 p todo f - relay B, opt-in, entry; spec at r4
S6a p todo f - act_as_person gated; spec ready; stacks on S2b
S6b p todo f - HALT plan, Y or press; spec at r4
T05 t stg f - resolver, pure; p2/field-t05-resolver; test specified (D20)
T08 t stg l - segments, cap_state, quiet window, price parse; p2/field-t08-limits
T09 t stg f - grammar parse; p2/field-t09-grammar; provided test in provided/
T06 l seed (channel section); T07 f web bind page, relay button; T10 f thread badge; T11 f tl channel reads
T12 T13 T14 l driver clauses (a: 1-3, b: 4-6, c: 7-10); T15 l docs (cut at their round)
## GATES
G1 packet (S1 with T02b green on both fakes) can go to the owner now. G2a (S2a: schema merge, setting values, five words, package and lock lines, thread fields) is batched with G1 once S2a merges. Then G2b after S2b, G3 template set at S3, G4 at S4, G6a at S6a. Owner answers to the G0 questions (Q1) still pending: defaults hold.
## DEC
D1 fakes in tl-testkit, `fake-*` refused without dev flag, AST: no src imports tl_testkit (F6)
D2 no route, verifier, listener this slice; receive() sole boundary; ADR-0035 note, DEFERRED row at DONE (F4)
D3 `left` kind, optional ids, Blocked error; only if S1 merges to p2/field (F5)
D4 events carry notice id only; record id in ch_notice; no stream type; no SUBJECT_LINKS (F2)
D5 all registry rows in S2a; pins table per piece in README (F11)
D6 setting values set in plan (cap 6/day, window 60 min, 2000 units, 100 USD, 24 h)
D7 notice source: closed table, worker like RulesWorker; D8 only HALT Y or press confirms; ARRET reserved (F7)
D9 DM only; D10 author retraction only; D11 en only
D12 self-service bind only, admin may end not bind, agent and sim refused (F14); orch default, owner pending
D13 notified parties = permit issued_by + holders of permits.suspend; area exact match (F3); orch default, owner pending
D14 injected clock (F13); D15 channel.view admin or own (F12); D16 relay entry in S5 (F8); D17 one security review after W4 + DONE (F14)
D18 2026-12-19 T2 split T02a/T02b, T4 split T04a/T04b (checklist item 4); numbering kept
D19 2026-12-19 fakes: process-wide instance from provider(), tests build FakeX() and reset(); deterministic clock and ids; demo driver module split a/b/c with CLAUSES dict
D20 2026-12-19 r3 ticket ids are zero-padded (T05 T08 T09), README keeps T5 T8 T9; T05 keeps `t` (pure over an injected list, README F9) with review full; its test is specified in the ticket, not provided (supervisor line budget); T09 has the provided test
D21 2026-12-19 r3 files: resolver.py (T05), limits.py (T08: segments, cap_state, allows, alert_crossed, window_open, quiet window, parse_price), grammar.py (T09); no re-export in channels/__init__.py; S3 and S4 import by path
D22 2026-12-19 r3 S2a review notes: F2 json settings validated on read, fallback DEFAULT_QUIET and price 0 (S3); F3 no generic list, search or feed card shows channel.Binding, exclude by type, walk written not run (S2b, S3); F5 proof-send cap per address_hash, one active binding per hash, transition guards (S2b); F9 own binding ended with channel.bind, others with channel.end; hash_key_id optional, absent is 1, on events with address_hash (S2b)
Waived: event-schema baseline refresh (tranche release); S6a separate 450k review folded into W4 review; 8 pieces not 7 (S2 split)
## SEC
none yet; Sec-1 to Sec-16 in README; reviews: W4 (3 4 5 8 10 11 12 16), DONE (rest) over 5bfa60ed5..head
## OPEN
Q1 owner at G0: who may bind (D12), notified parties (D13), D2 deferral, D3 delta, S6 split, D6 values; needs owner; README
Q2 plan re-check of answers: orchestrator's call; raised README
Q3 S2a size over 1500 lines: split S2a1, S2a2; needs supervisor if S2a returns Blocked
Q4 notifier worker may need an outbox hook (D7); needs orch if Blocked; S3
Q5 fake outbox is in-process: notifier and driver clauses 2-10 run in one process (not `tl serve`); needs builder S3 to confirm; raised T01
Q6 setting shapes read from the S2a branch: quiet_hours {kind: {start, end}}, price_per_unit {adapter: number}; T08 parses exactly these; confirm at the S2a merge; needs orch; raised T08
Q7 T08 `segments` and the fake SMS count differ for accented letters (fake: ASCII vs not; core: GSM alphabet); S3 meters by core; matters only if a conformance case compares units; raised T08
## NEXT
1. Orchestrator: dispatch T05, T09, T08 as one workflow (disjoint new files, on the p2/field head, no S2a dependency); merge each when it passes.
2. Orchestrator: merge S2a when its review fixes land; then dispatch S2b (builder) and put G1 and G2a to the owner.
3. r4 after S2b: S6a with S3 (needs T05 T08 merged); S4 needs T09 and S6a; write S5 and S6b specs; tickets T06 T07 T10 T11 once S2b and S3 views exist.
4. At DONE only: DEFERRED rows for D2, D8, D9, D10, D11, D13, deferred confidentiality runs, pre-live checklist.
## REFS
Plan `docs/tickets/P2-FIELD/README.md`; tickets `T01-demo-script.md`, `T02a-channel-harness-base.md`, `T02b-conformance.md`, `T03-fake-sms.md`, `T04a-fake-chat.md`, `T04b-chat-fixtures.md`, `T05-resolver.md`, `T08-limits-helpers.md`, `T09-grammar-parse.md`; provided test `provided/test_channels_grammar.py.txt` (copy to `packages/tl-core/tests/test_channels_grammar.py`); S1 report `docs/reports/P2-FIELD/S1.md`; specs `S1`, `S2a`, `S2b`, `S3`, `S4`, `S6a` (`S<n>-*.md`); ADR notes at the end of 0035 to 0038; process-v3; patterns `tl_core/qr/`, `integration/rules/engine.py` RulesWorker, route module `tl_mod_route`.
## TRAPS
Entry points come from installed metadata: `uv sync` after editing tl-testkit pyproject (T02b runs it first).
New test dirs nested in tl-core tests fall outside a gate part: top-level `test_channels_*.py` only. A new command moves the agent-command count and needs a proposable_exclusions row.
`feed_policy: none` events need a POLICY_EVENT_TYPES row; `channel:` prefix in services/reserved.py (S2a). `mkdir -p .gate` before tee. Whole suite at C2 finishes before W4 gates (2 heavy runs).
Two assign src files already import tl_testkit (listed in the AST test). Thread tests are `tests/threads`.
Fake outbox is process-local: a clause that reads it cannot run the notifier in `tl serve`. T04b hints `_channel_type`, `_restricted` are fixture-only. The channel seed section is not in ORDER yet (T6): the T01 script is red at the generator on purpose.
`tl_core.auth` is heavy to import: T05 must not import it (AST test). `first_word` splits at a hyphen (`STOP-work` opts out; `PI-311` is read by the key token, not the first word).
## METRICS
wall-to-demo-green n/a; owner-wait n/a; AUTO 0 OWNER 0; blocks per run n/a; gate attempts n/a; pins at piece gate vs whole suite n/a; hidden-SQL headroom 347 bytes
