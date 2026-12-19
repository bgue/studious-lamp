# P2-FIELD STATE  r=1 base=5bfa60ed5 C=C0 ck=0 gate=n/a wt=/home/user/wt/p2-field
r1 plan only (round 1 done): README, S1 spec, this file. Plan check pending (rule 8; 6 pieces, 10 tickets). Nothing dispatched.
## BOARD
S1 p todo f - contract, registry, fakes, conformance; spec written
S2 p todo f - module channel, binding, settings, events; spec at r2
S3 p todo f - notifier, caps, quiet hours, safety fan-out; r3
S4 p todo f - inbound, grammar, thread post; r3
S5 p todo f - meters, caps, relay B (nine tests); r4
S6 p todo f - run-as-person, HALT, Y or press; r4
T1 t todo l - demo script and red stub (ten clauses); r2
T2 t todo f - resolver, provided test; after S2
T3 t todo l - seed section channel; after S2
T4 t todo f - web profile binding page; after S2
T5 t todo f - tl channel reads, tl report channel; after S4
T6 t todo f - web thread via badge, feed card text; after S4
T7 t todo l - driver clauses 1 to 3; after S4
T8 t todo l - driver clauses 4 to 6; after S5 S6
T9 t todo l - driver clauses 7 to 10; after S5
T10 t todo l - runbooks, pre-live checklist, README; last
## DEC
D1 2026-12-19 fakes in tl-testkit (dev-only), entry points in its pyproject; README, S1
D2 2026-12-19 no HTTP route, provider verifier or listener in this slice; inbound in process; DEFERRED row at DONE; README
D3 2026-12-19 contract delta for owner at G1: interaction kind `left`, closed `Blocked` error; README, S1
D4 2026-12-19 no SUBJECT_LINKS row, no hidden-SQL change (347 bytes spare); README
D5 2026-12-19 all registry rows declared in S2; later pieces move only the agent-command count; README
D6 2026-12-19 setting values set in the plan (cap 6 per day, window 60 min, 2000 units, 100 USD, 24 h cool-off); owner may change at G2; README
D7 2026-12-19 notice source is a closed table read by a changefeed consumer; rule-raised notices wait for F4; README
D8 2026-12-19 only HALT Y or button is a tier-A confirm; no YES code, interpreter, media, tier B; README
D9 2026-12-19 direct messages only; rooms wait; D10 author retraction only, admin retraction DEFERRED; D11 en templates only
## SEC   (none yet; 13 rows planned in README Sec-1 to Sec-13; one wave review at DONE over 5bfa60ed5..head)
## OPEN
Q1 plan check: fakes in tl-testkit instead of a connector package (D1) needs plan-check ack; raised README
Q2 plan check: moving the HTTP route and verifiers out of this slice (D2) against accepted ADR-0035 d4 d5; needs owner via plan check; README
Q3 owner at G1: the interaction kind `left` and the `Blocked` error (D3); needs owner; S1
Q4 who may bind whom (access words of channel.Binding): permission model, stop and ask; needs owner at G2; S2 (r2)
Q5 S2 size: split S2a schema and settings, S2b binding commands if over about 1500 lines; needs supervisor r2
Q6 notifier trigger: changefeed consumer may lack a hook (D7); needs orch if Blocked; S3 (r3)
## NEXT
1. Orchestrator: relay 4 PLANCHK on `docs/tickets/P2-FIELD/README.md`; findings go under `## Plan check`; answer each or waive in the file.
2. After the plan check: merge the plan commit into `p2/field`; owner G0 line for `integration p2/field` in `dev/integration-branches.txt`; dispatch S1 (branch p2/field-s1-channel-contract, worktree /home/user/wt/field-s1).
3. r2: verify S1 against git log; write S2 (all registry rows, D5), T1 stub ticket; run the section 6 check on T1 to T3.
4. At DONE (not before): DEFERRED rows for D2, D8, D9, D10, D11, the deferred confidentiality test runs and the pre-live checklist.
## REFS
Plan `docs/tickets/P2-FIELD/README.md`; S1 `docs/tickets/P2-FIELD/S1-channel-contract-and-fakes.md`; ADRs 0035 to 0038 (accepted), 0039 (proposed); memo `docs/build-spec/specs/field-channel.md`; process `docs/build-spec/process-v3.md`; precedent `tl_core/qr/{types,registry}.py`, `tests/test_qr_contract.py`; pin list `dev/pins.list`; learnings L-P2-RT1-1 to -8, L-P2-MOD3-1.
## TRAPS
Entry points come from installed metadata: `uv sync` after editing tl-testkit pyproject or the installed-group test is red (gate environment, not code).
New test dirs nested in `packages/tl-core/tests` fall outside a gate part: use top-level `test_channels_*.py` (dev/tests/test_gate_coverage.py).
A new command moves the agent-command count in `test_api_proposals.py` (L-P2-RT1-2); `feed_policy: none` events need a `POLICY_EVENT_TYPES` row (L-P2-RT1-3); `channel:` source prefix goes in `services/reserved.py` (S2).
A docs-only or new-file gate must `ls` every named path; `mkdir -p .gate` before `tee` (L-P2-RT1-6); long gates run detached (L-P2-RT1-1).
## METRICS
wall-to-demo-green n/a; owner-wait n/a; AUTO 0 OWNER 0; blocks per run n/a; gate attempts n/a; pins at piece gate vs whole suite n/a; hidden-SQL headroom 347 bytes
