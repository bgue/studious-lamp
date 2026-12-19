# P2-FIELD STATE  r=2 base=5bfa60ed5 head=f9e3216ea C=C0 ck=0 gate=n/a wt=/home/user/wt/p2-field
r1 plan; r1b plan check answered; r2 S1 verified merged (git log), six W1/W2 tickets written (checklist run, T2 and T4 split). Specs: S1 S2a S2b S3 S4 S6a; tickets T01 T02a T02b T03 T04a T04b.
## BOARD
S1 p mrg f 6ffa72b0f types, registry, reserved; reviewed, fixes in; G1 waits on T02b
S2a p disp f - module schema, settings, events; branch p2/field-s2a-channel-schema (wt field-s2a)
S2b p todo f - binding commands, self-service; spec ready, stacks on S2a
S3 p todo f - notifier, caps, quiet, fan-out, meters; spec ready
S4 p todo f - inbound, dedupe, session, thread post; spec ready, stacks on S6a
S5 p todo f - relay B, opt-in, entry; spec at r4
S6a p todo f - act_as_person gated; spec ready
S6b p todo f - HALT plan, Y or press; spec at r4
T01 t disp l - demo script, red stub driver (W1); spec ready, no deps
T02a t disp l - harness protocol, ScriptedBase (stacks on S1 head); spec ready
T03 t disp l - fake SMS; stacked on T02a
T04a t disp l - fake chat, dialect hook; stacked on T02a
T04b t stg l - 12 fixtures, 2 dialect parsers; spec ready, after T04a
T02b t stg f - conformance functions, suite on both fakes; spec ready, after T03 T04a
T5 f resolver; T6 l seed (channel section); T7 f web bind page, relay button; T8 l segments, cap_state, quiet; T9 f grammar parse
T10 f thread badge; T11 f tl channel reads; T12 T13 T14 l driver clauses (a: 1-3, b: 4-6, c: 7-10); T15 l docs (cut at their round)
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
D18 2026-12-19 T2 split T02a harness+base / T02b conformance; T4 split T04a fake chat / T04b fixtures+dialects (checklist item 4: 650 and 750 lines); numbering kept, T04b fixtures are data from a table (r2, tickets)
D19 2026-12-19 fakes: process-wide instance from provider() (registry and demo share one outbox), tests build FakeX() and reset(); deterministic clock and ids; demo driver module split a/b/c with CLAUSES dict (T01)
Waived: event-schema baseline refresh (tranche release); S6a separate 450k review folded into W4 review; 8 pieces not 7 (S2 split)
## SEC   none yet; Sec-1 to Sec-16 in README; reviews: W4 (3 4 5 8 10 11 12 16), DONE (rest) over 5bfa60ed5..head
## OPEN
Q1 owner at G0: who may bind (D12), notified parties (D13), D2 deferral, D3 delta, S6 split, D6 values; needs owner; README
Q2 plan re-check of answers: orchestrator's call; raised README
Q3 S2a size over 1500 lines: split S2a1, S2a2; needs supervisor r3 if S2a returns Blocked
Q4 notifier worker may need an outbox hook (D7); needs orch if Blocked; S3
Q5 fake outbox is in-process: notifier and driver clauses 2-10 must run in one process (not `tl serve`); S3 spec and T12 to T14 say so; needs builder S3 to confirm; raised T01
## NEXT
1. Orchestrator: dispatch T01 (workflow A) and T02a then T03 and T04a stacked (workflow B); merge T02a first; S2a is running (3 slots).
2. r3 after S2a returns: dispatch T04b and T02b (after T03 T04a merge); S2b spec check against the S2a merge; T5 T8 T9 tickets (checklist) for W2b.
3. G1 packet (S1 with T02b green on both fakes) after T02b merges; G2a after S2a.
4. At DONE only: DEFERRED rows for D2, D8, D9, D10, D11, D13, deferred confidentiality runs, pre-live checklist.
## REFS
1. Orchestrator: commit is on p2/fc-plan; add `integration p2/field` (owner), merge plan into p2/field, ask the G0 questions (README).
2. Dispatch W1: S1 (p2/field-s1-channel-contract) and T1 (ticket cut in r2 from the clause list); stack S2a on the S1 commit in W2.
3. r2: write T1 to T4 tickets (checklist run), verify S1 against git log; r3 S5 S6b specs by r4.
4. At DONE only: DEFERRED rows for D2, D8, D9, D10, D11, D13, deferred confidentiality runs, pre-live checklist.
## REFS
Plan `docs/tickets/P2-FIELD/README.md`; tickets `T01-demo-script.md`, `T02a-channel-harness-base.md`, `T02b-conformance.md`, `T03-fake-sms.md`, `T04a-fake-chat.md`, `T04b-chat-fixtures.md`; S1 report `docs/reports/P2-FIELD/S1.md` (contract as built); specs `S1-channel-contract-and-fakes.md`, `S2a-channel-schema-and-module.md`, `S2b-binding-commands.md`, `S3-notifier.md`, `S4-inbound-and-thread-log.md`, `S6a-act-as-person.md`; ADR notes at the end of 0035 to 0038; process-v3; patterns `tl_core/qr/`, `integration/rules/engine.py` RulesWorker, route module `tl_mod_route`; L-P2-RT1-1 to -8, L-P2-MOD3-1.
## TRAPS
Entry points come from installed metadata: `uv sync` after editing tl-testkit pyproject; the installed group fails to load until T3 and T4 merge (S1 tests inject entry points).
New test dirs nested in tl-core tests fall outside a gate part: top-level `test_channels_*.py` only. A new command moves the agent-command count and needs a proposable_exclusions row.
`feed_policy: none` events need a POLICY_EVENT_TYPES row; `channel:` prefix in services/reserved.py (S2a). `mkdir -p .gate` before tee. Whole suite at C2 finishes before W4 gates (2 heavy runs).
Two assign src files already import tl_testkit (listed in the AST test). Thread tests are `tests/threads`.
Fake outbox is process-local: a clause that reads it cannot run the notifier in `tl serve`. T04b hints `_channel_type`, `_restricted` are fixture-only. T02b runs `uv sync` first (entry points are read from installed metadata). The channel seed section is not in ORDER yet (T6): the T01 script is red at the generator on purpose.
## METRICS
wall-to-demo-green n/a; owner-wait n/a; AUTO 0 OWNER 0; blocks per run n/a; gate attempts n/a; pins at piece gate vs whole suite n/a; hidden-SQL headroom 347 bytes
