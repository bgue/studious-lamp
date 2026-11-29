# P2-TOOLS STATE  r=2 base=9e5473c3 C=C0 ck=- gate=n/a wt=/home/user/wt/tools-plan
Plan: README.md (plan check answered). Specs: v3/T1..T7. Integration branch p2/tools (cut from p2/v3-forms @9e5473c3 at wave 1).
## BOARD  unit wave state review commit note
T1 1 todo f  - gate parts, whole-tree ok-keys, shared heavy slots, demo skeleton
T7 1 todo f  - process text + merge-train.sh; merge needs owner APPROVALS (Q4)
T6 1 todo f  - layout.lint + sweep; report assigns every lint_known entry
T3 2 todo f+sec - merges alone; needs Q1 APPROVALS; baseline from orchestrator
T4 2 todo f+sec - needs T1 only; walk set by glob
T5 2 todo f  - committed manifest; guard on added lines
T2 3 todo f  - after T1, T3; postgres per shard
## DEC
D1 2026-11-29 owner "Proceed": tooling wave first, screen fixes (P2-UX1) after; recorded here
D2 2026-11-29 plan check F1-F17 answered in README; T4 to W2, T2 to W3; UX1 W1 in TOOLS W3 free slots
D3 2026-11-29 orchestrator runs `just gate --fresh` after T1 merge: durations baseline + T1 proof
## SEC
(none yet; T3 and T4 rows in README; one wave review at DONE, range 9e5473c3..p2/tools head)
## OPEN
Q1 May we add two test-only tools, pytest-xdist and pytest-timeout, to speed up and bound the suite? Default: yes. needs owner raised r1
Q2 May CI run the sharded suite when p2/v3-forms, p2/tools and p2/ux1 are pushed (not every p2 branch; main unchanged)? Default: yes. needs owner raised r1
Q3 Build our own small import-graph picker for "which tests does this diff touch" rather than adding a tool? Default: yes, no new dependency. needs owner raised r1
Q4 May the restart rules (agents push after each green step, reviewers write verdicts as they go) go into the process text? Default: yes. needs owner raised r2
Q5 Memory cap: systemd cgroup 6G per part when available, else none. needs builder (T1)
Q6 Merge train run by the orchestrator, merges only, stops on first conflict. needs orch
## NEXT
1. dispatch T1, T7, T6 (wave 1); owner batch Q1-Q4 meanwhile (Q1 before T3 merge, Q4 before T7 merge)
2. merge T1, T7, T6; orchestrator `just gate --fresh`, commit durations-baseline.txt
3. wave 2: T3, T4, T5 build; T3 merges alone, then T4, T5
4. wave 3: T2 + P2-UX1 wave 1 in the free slots; wave security review; DONE with whole suite, report from STATE
## REFS
Prototype /home/user/wt/tools/chunk-gate.sh. Existing: dev/gate.sh, dev/gate-changed.sh (heavy slots tl-heavy.lock, tl-heavy.2.lock), dev/commit-check.sh, tests/perf.
## TRAPS
whole-suite run in progress on this box (16 GB): planning rounds ran no tests; builders queue behind the heavy slots
