# P2-FIELD STATE  r=1b base=5bfa60ed5 C=C0 ck=0 gate=n/a wt=/home/user/wt/p2-field
r1 plan; r1b plan check F1 to F14 answered (README `## Plan check`, answers table). Specs written: S1 S2a S2b S3 S4 S6a. Nothing dispatched.
## BOARD
S1 p todo f - types, registry (fake dev flag), reserved; spec ready
S2a p todo f - module schema, settings, events, tables, rows; spec ready, stacks on S1
S2b p todo f - binding commands, self-service; spec ready
S3 p todo f - notifier, caps, quiet, fan-out, meters; spec ready
S4 p todo f - inbound, dedupe, session, thread post; spec ready, stacks on S6a
S5 p todo f - relay B, opt-in, entry; spec at r4
S6a p todo f - act_as_person gated; spec ready
S6b p todo f - HALT plan, Y or press; spec at r4
T1 t todo l - demo script, red stub (W1); T2 f conformance; T3 l fake SMS; T4 l fake chat, 12 fixtures
T5 f resolver; T6 l seed; T7 f web bind page, relay button; T8 l segments, cap_state, quiet; T9 f grammar parse
T10 f thread badge; T11 f tl channel reads; T12 T13 T14 l driver clauses; T15 l docs (tickets cut at their round)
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
Waived: event-schema baseline refresh (tranche release); S6a separate 450k review folded into W4 review; 8 pieces not 7 (S2 split)
## SEC   none yet; Sec-1 to Sec-16 in README; reviews: W4 (3 4 5 8 10 11 12 16), DONE (rest) over 5bfa60ed5..head
## OPEN
Q1 owner at G0: who may bind (D12), notified parties (D13), D2 deferral, D3 delta, S6 split, D6 values; needs owner; README
Q2 plan re-check of answers: orchestrator's call; raised README
Q3 S2a size over 1500 lines: split S2a1, S2a2; needs supervisor r2
Q4 notifier worker may need an outbox hook (D7); needs orch if Blocked; S3
## NEXT
1. Orchestrator: commit is on p2/fc-plan; add `integration p2/field` (owner), merge plan into p2/field, ask the G0 questions (README).
2. Dispatch W1: S1 (p2/field-s1-channel-contract) and T1 (ticket cut in r2 from the clause list); stack S2a on the S1 commit in W2.
3. r2: write T1 to T4 tickets (checklist run), verify S1 against git log; r3 S5 S6b specs by r4.
4. At DONE only: DEFERRED rows for D2, D8, D9, D10, D11, D13, deferred confidentiality runs, pre-live checklist.
## REFS
Plan `docs/tickets/P2-FIELD/README.md`; specs `S1-channel-contract-and-fakes.md`, `S2a-channel-schema-and-module.md`, `S2b-binding-commands.md`, `S3-notifier.md`, `S4-inbound-and-thread-log.md`, `S6a-act-as-person.md`; ADR notes at the end of 0035 to 0038; process-v3; patterns `tl_core/qr/`, `integration/rules/engine.py` RulesWorker, route module `tl_mod_route`; L-P2-RT1-1 to -8, L-P2-MOD3-1.
## TRAPS
Entry points come from installed metadata: `uv sync` after editing tl-testkit pyproject; the installed group fails to load until T3 and T4 merge (S1 tests inject entry points).
New test dirs nested in tl-core tests fall outside a gate part: top-level `test_channels_*.py` only. A new command moves the agent-command count and needs a proposable_exclusions row.
`feed_policy: none` events need a POLICY_EVENT_TYPES row; `channel:` prefix in services/reserved.py (S2a). `mkdir -p .gate` before tee. Whole suite at C2 finishes before W4 gates (2 heavy runs).
Two assign src files already import tl_testkit (listed in the AST test). Thread tests are `tests/threads`.
## METRICS
wall-to-demo-green n/a; owner-wait n/a; AUTO 0 OWNER 0; blocks per run n/a; gate attempts n/a; pins at piece gate vs whole suite n/a; hidden-SQL headroom 347 bytes
