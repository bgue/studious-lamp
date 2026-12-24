# P2-CI STATE  r=2 base=be8d99e88 C=C1 ck=0 gate=n/a wt=/home/user/wt/ci
## BOARD   <id> <t|p> <todo|stg|disp|pass|mrg|abn|2s|gr|blk> <l|f> <sha|-> <note>
T1   t mrg f - ci.yml push list, dispatch, nightly shards, gate-green; OWNER pending
T2   t abn l - dropped: p2/ci lock already pypdf 6.21.4 (R3, R3b)
T3a  t mrg f - durations tool, seed, ok-key exclusion; OWNER pending
T3b  t mrg l 8fc89a36f measured weights
T10  t mrg l c98184d19 demo skeleton + clause contract
fx1  t mrg l a71b760b2 t3b.sh baseline dir named by parts (fixed shard-19 dev-tests)
T4a  t stg f - plan fit: 20 slots/20 shards, heaviest first, timeouts, part cap; v3/T4a-plan-fit.md
T4b  t stg f - split 5 dirs in 2 chunks + durations by tool; v3/T4b-split-refresh.md
T9   o mrg - rule text written by orchestrator after green runs 50751469849, 50766506171; OWNER pending
S1   t todo f - xdist table; see Q6
S2   p abn f - world cache tests/tools/conftest.py; see Q6
T5   t todo l - tl-schema generate-once; see Q6
T6   t todo l - tl-mcp one copy per module; see Q6
T7   t abn l - demo_project files use S2 cache; needs S2
SP1  p mrg f 7eeab12d0 - pg tests: no TLS, ready schema; owner approved 2026-12-23
SP2  p mrg f fadf6737d - one projector registry per process; owner approved
SP4  p mrg f 9252191cf pypdf 7.3.1, docutils 0.23.1
SP5  p mrg f f42dd0b9d - tl-core chunks, weights of run 51376642991
AO1  p mrg f 3cf3e2718 API description does not depend on load order
SP3  p mrg f 33239eb87 demo project once (S2 + T7); after SP1 or SP2
T8   t todo f - walks --dist load; helps ticket gates, not CI; may start any time
## DEC
D1-D8 2026-12-20 owner defaults accepted (README Human gates; plan section 8)
D9  2026-12-20 T2 dropped: p2/ci uv.lock pypdf 6.21.4, tl-extract floor >=6.21.4; README F7
D10 2026-12-20 T3 split T3a (tool, seed, key exclusion) + T3b (weights): Haiku checklist item 4
D12 2026-12-20 gates-and-rules class also covers dev/*.sh, dev/lib, dev/tools, dev/tests; README Human gates
D13 2026-12-20 clause script contract: dev/demos/p2_ci/<unit>.sh prints ROW lines, ends PASS <unit>
D14 2026-12-20 T3b keeps TL_CI_DURATIONS as baseline-kind (scaled), adds TL_CI_MEASURED
D15 2026-12-20 specs are v3/<unit>-<slug>.md (README convention)
D16 2026-12-21 run 1 (50699009122): wall 55.5 min, 619 shard-min; cap was OUR max-parallel 16, not a runner limit; replay 16 id-order 55.2, 16 heaviest-first 46.4, 20 slots 42.8; 25-min claim withdrawn; README R1
D17 2026-12-21 T4 split into T4a (ci.yml, ci-shards.sh, tests: 20 slots, N=20, heaviest first, step = max(42, 1.5 x est), part cap = time left) and T4b (gate.sh chunk table, durations by tool): Haiku checklist item 4 (>5 files)
D18 2026-12-21 shard-11: no estimate typed in; tests-confidentiality-3 and tests-reports get `e` rows from the tool (local 182/243 s x median ratio), shard gets long timeout, part cap makes a repeat dump stacks; README R3
D19 2026-12-21 split 5 parts into 2 chunks: mod-documents 2384 s, tl-mcp 1719, mod-models 1606, tl-core 1568, tl-web 1412 (over 20 min: README rule); twin (1966 s, one file, 4 cases) stays: a node-id split is a gate.sh engine change, not in T4
D20 2026-12-21 durations refresh runs BEFORE the chunk table edit (--seed keeps only parts gate.sh lists); T4a shares a whole-part row over its chunks until run 2 writes chunk names
D21 2026-12-21 `ci-durations.sh --run` downloads from a blob host the supervisor box cannot reach; `--logs` (REST jobs logs) works; T4b tries --run, falls back to --logs
## SEC     (none yet; Sec rows live in README Units and Security review)
## OPEN
Q2 default branch (nightly runs there) has uv.lock pypdf 6.21.0 and the stale workflow: nightly stays red until p2/field/p2/ci reach it needs owner raised F7
Q3 most units are gates-and-rules class (dev/*.sh, dev/tests): confirm the standing merge delegation covers T4a, T4b needs orch raised F2
Q5 shard-11 hung or slow? read `gh run download 50699009122 -n gate-shard-11` (.gate/tests-confidentiality-3.log tail: progress dots, last test) before run 2; a real hang is a P2-FIELD/RT1 test defect, not CI needs orch raised R3
Q6 wave 1 (S1, S2, T5-T8): hosted wall is not runner-bound, it is compute/slots (619 shard-min, 20 slots, floor 31 min). Proposal: defer S2, T5, T6, T7 (local fallback only: local 247 to about 190 min, CI about -17 shard-min for tests-tools, -6 for tl-schema, i.e. 1-2 min of wall); run S1 only if hosted run 2 wall is over 35 min (mod-* parts are about 150 shard-min serial, xdist 2 workers could save 40-60 = 2-3 min of wall); T8 is worth doing for ticket gates (-10 min per always-set) whatever run 2 says. Cost: S2 = one builder piece (full review + security pass) + T7, T5, T6 Haiku, about 2 batches; S1 + T8 one batch each needs orch raised plan §4
Q7 push p2/ci for run 2 only after T4a and T4b merge and the p2/field fx12 merge (shard-17 test_cli_reads[postgres] defect) is in; one push, read check-runs needs orch raised F12
Q8 gate.sh chunk edit stales local ok-keys of the five parts once; merge T4b when no whole-suite local gate runs needs orch raised plan F10
## NEXT
1. Orchestrator: dispatch T4a and T4b (disjoint files; no local whole-suite gate meanwhile, Q8); merge T4a then T4b (OWNER class: log `owner review PENDING`).
2. Orchestrator: settle Q5 from artifact gate-shard-11; merge fx12 (p2/field) into p2/ci; push p2/ci once (Q7): hosted run 2; read check-runs; first green gate-green.
3. Orchestrator writes T9 (rule 3, 04-gates.md sections 1 and 3: DONE gate = CI check-runs, local gate = fallback) after run 2 is green.
4. r3 supervisor: README table of measured numbers (run 1 vs run 2: wall, shard-min, longest shard, slots); `dev/ci-durations.sh --run <run 2>` refresh as a ticket if weights drifted over 20 percent; owner decides Q6.
5. If run 2 wall is over 35 min: next lever = twin node-id split (builder piece, gate.sh `alone:` accepting a node id) or S1.
6. DONE: security review scoped by README (range be8d99e88..head); report <= 80 lines.
## REFS
Plan docs/build-spec/ci-sharding-plan.md; specs docs/tickets/P2-CI/v3/{T1-ci-yml,T3a-durations,T3b-weights,T10-demo,T4a-plan-fit,T4b-split-refresh}.md; README `## Plan check follow-up, round 2` (R1-R5). Run 1: id 50699009122, commit dc742a7f2, jobs API `gh api repos/bgue/studious-lamp/actions/runs/50699009122/jobs`, artifacts summary-live-shard-1..22, gate-shard-11/17/19. Hosted per-part rows (70) via `dev/ci-durations.sh --logs 50699009122`; local 20 Dec seconds /home/user/wt/p2-field/.gate/summary-live.txt (85 parts). Baseline run 48298690606 (9 Dec, 47 min, 40 shards).
## TRAPS
Box busy: at most 2 heavy items per batch. gh GraphQL refused: gh api REST only; artifact zip downloads (`gh run download`, `--run`) blocked by the supervisor box proxy (blob host), job logs and check-runs work. Step 0 and T4b stale local ok-keys. Haiku tickets never edit allow-lists or baselines: T3a must not touch test_gate_keys excluded(). A chunked directory takes top-level test_*.py only: a nested test dir drops out (test_gate_coverage catches it). Hosted/local ratio per part is 0.9 to 14: never scale local seconds by one factor. Shard job names in the API are truncated (parts lists end in "..."): read parts from the plan, not the name.
