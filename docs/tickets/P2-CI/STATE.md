# P2-CI STATE  r=1 base=be8d99e88 C=C0 ck=0 gate=n/a wt=/home/user/wt/ci
## BOARD   <id> <t|p> <todo|stg|disp|pass|mrg|abn|2s|gr|blk> <l|f> <sha|-> <note>
T1   t stg f - ci.yml push list, dispatch, nightly shards, gate-green; OWNER pending
T2   t abn l - dropped: p2/ci lock already pypdf 6.21.4 (R3, R3b)
T3a  t stg f - durations tool, seed file, ok-key exclusion; OWNER pending
T3b  t stg l - ci-shards reads measured file; after T1+T3a merged
T10  t stg l - demo skeleton + clause contract; batch 2
T9   o todo - rule text; orchestrator writes after first green gate-green
T4   t todo l - split long parts; after hosted run 1
S1   t todo f - xdist table; decision after hosted run 2
S2   p todo f - world cache tests/tools/conftest.py; decision after run 2
T5   t todo l - tl-schema generate-once; after run 2
T6   t todo l - tl-mcp one copy per module; after run 2
T7   t todo l - demo_project files use S2 cache; needs S2
T8   t todo f - walks --dist load; may start any time
## DEC
D1-D8 2026-12-20 owner defaults accepted (README Human gates; plan section 8)
D9  2026-12-20 T2 dropped: git show shows p2/ci uv.lock pypdf 6.21.4 and tl-extract floor >=6.21.4; README F7
D10 2026-12-20 T3 split T3a (tool, seed, key exclusion) + T3b (weights): Haiku checklist item 4 (files)
D11 2026-12-20 batch 1 = T1 + T3a (disjoint files); batch 2 = T3b + T10; merge order T1, T3a, T3b, T10
D12 2026-12-20 gates-and-rules class also covers dev/*.sh, dev/lib, dev/tools, dev/tests; S2 conftest is permission-pin; README Human gates
D13 2026-12-20 clause script contract: dev/demos/p2_ci/<unit>.sh prints ROW lines, ends PASS <unit>; README Demo
D14 2026-12-20 T3b keeps TL_CI_DURATIONS as baseline-kind (scaled) and adds TL_CI_MEASURED; existing tests keep meaning
D15 2026-12-20 specs are v3/<unit>-<slug>.md (README convention), not S<n>; T2 had no spec
## SEC     (none yet; Sec rows live in README Units and Security review)
## OPEN
Q1 orchestrator must commit `integration p2/ci` to dev/integration-branches.txt on p2/ci BEFORE cutting T1 (its test reads the file) needs orch raised T1
Q2 default branch (nightly runs there) has uv.lock pypdf 6.21.0 and the stale workflow: nightly stays red until p2/field/p2/ci reach it needs owner raised F7
Q3 most units are gates-and-rules class (dev/*.sh, dev/tests): confirm the standing merge delegation covers them needs orch raised F2
Q4 hosted run 1: orchestrator pushes p2/ci once after T1,T3a,T3b,T10 merge and no whole-suite local gate runs (ok-keys go stale) needs orch raised F12
## NEXT
1. Orchestrator: commit `integration p2/ci` line (Q1); then cut p2/ci-t1-ci-yml and p2/ci-t3a-durations from p2/ci; run batch 1 (T1 f, T3a f).
2. Merge T1, then T3a (OWNER class: log `owner review PENDING`); no whole-suite local gate may run meanwhile.
3. r2 supervisor: stage T3b and T10 (specs ready), dispatch batch 2; check T3a seed rows before T3b.
4. After T3b+T10 merge: push p2/ci once; read check-runs (gate-green, security row, per-shard minutes); first green -> orchestrator writes T9.
5. r3: write T4 from the hosted durations (tl-web file-chunk split if tl-web over 20 min); hosted run 2.
6. After run 2: README table of measured numbers -> owner/orchestrator decide wave 1 (S1, S2, T5-T8).
7. DONE: security review scoped by README (range be8d99e88..head); report <= 80 lines.
## REFS
Plan docs/build-spec/ci-sharding-plan.md; specs docs/tickets/P2-CI/v3/{T1-ci-yml,T3a-durations,T3b-weights,T10-demo}.md; hosted baseline run 48298690606 (9 Dec, 47 min, 40 shards); 15 Dec local seconds /home/user/wt/done-gate/.gate/summary-live.txt lines 42-118.
## TRAPS
Box busy (other agents): at most 2 heavy items per batch. gh GraphQL refused: use gh api / gh run download (REST). Step 0 stales every local ok-key (.github in key). T1 test reads dev/integration-branches.txt: Q1 first. Haiku tickets never edit allow-lists or baselines: T3a must not touch test_gate_keys excluded() or its allow lists.
