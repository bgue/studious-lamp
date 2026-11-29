# P2-TOOLS STATE  r=2 base=9e5473c3 C=C0 ck=- gate=n/a wt=/home/user/wt/tools-plan
Plan: README.md (plan check answered). Specs: v3/T1..T7. Integration branch p2/tools (cut from p2/v3-forms @9e5473c3 at wave 1).
## BOARD  unit wave state review commit note
T1 1 mrg f 2829bf39 pass after F1-F4 fx d2a31be4; mem cap untested (no systemd bus)
T7 1 mrg f 7688ad14 pass; F1 LO inc name from into-branch accepted
T6 1 mrg f 2de23940 pass after F1-F2 fx 10da6d3a; tl-tui 2356 P + lint 28 P; 48 unowned -> U7
T3 2 todo f+sec - merges alone; needs Q1 APPROVALS; baseline from orchestrator
T4 2 mrg f+s 32ba26b6 pass after F1 HI fx 2806f196; always-set 96 paths by glob+content
T5 2 todo f  - manifest; guard added lines; +base-red wheels 27 vs 21
T2 3 todo f  - after T1, T3; postgres per shard
## DEC
D1 2026-11-29 owner "Proceed": tooling wave first, screen fixes (P2-UX1) after; recorded here
D2 2026-11-29 plan check F1-F17 answered in README; T4 to W2, T2 to W3; UX1 W1 in TOOLS W3 free slots
D3 2026-11-29 orchestrator runs `just gate --fresh` after T1 merge: durations baseline + T1 proof
D4 2026-11-29 owner "All good": Q1 yes (pytest-xdist + pytest-timeout, test-only; APPROVALS line), Q2 yes (CI shards on pushes of p2/v3-forms, p2/tools, p2/ux1), Q3 yes (own import-graph picker, no dependency), Q4 yes (restart rules into process text; APPROVALS line)
## SEC
(none yet; T3 and T4 rows in README; one wave review at DONE, range 9e5473c3..p2/tools head)
## OPEN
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
bcfb83ed is the orchestrator pyright fix for test_layout_lint.py (Mapping); its subject repeats the T6 board line by mistake
whole-suite run in progress on this box (16 GB): planning rounds ran no tests; builders queue behind the heavy slots
