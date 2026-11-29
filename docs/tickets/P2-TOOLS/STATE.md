# P2-TOOLS STATE  r=1 base=9e5473c3 C=C0 ck=- gate=n/a wt=/home/user/wt/tools-plan
Plan: README.md. Specs: v3/T1..T7. Integration branch p2/tools (to cut from p2/v3-forms @9e5473c3 at wave 1).
## BOARD  unit wave state review commit note
T1 1 todo f  - gate.sh parts + ok-keys; prototype /home/user/wt/tools/chunk-gate.sh
T7 1 todo f  - process text + merge-train.sh
T6 1 todo f  - layout.lint + sweep
T3 2 todo f  - merges alone; APPROVALS line for xdist + timeout (Q1)
T2 2 todo f  - after T1 (--list-parts)
T5 2 todo f  - independent
T4 3 todo f+sec - after T1 and T3
## DEC
D1 2026-11-29 owner "Proceed": tooling wave first, screen fixes (P2-UX1) in the next wave; recorded here
## SEC
(none yet; T4 and T3 rows in README)
## OPEN
Q1 dependencies pytest-xdist and pytest-timeout (T3): default approve both, -n 2, loadfile; needs owner APPROVALS line before T3 merges | needs owner
Q2 CI trigger and minutes (T2): default shards on push of p2/v3-forms, p2/tools, p2/ux1 only (not every p2/**), main unchanged | needs owner
Q3 T4 method: default own import-graph script, no new dependency (testmon rejected: adds dependency and a cache file) | needs owner
Q4 T1 memory cap: default systemd-run scope MemoryMax=6G when available, else ulimit -v; per-part, one part at a time | needs builder
Q5 T7 merge-train run by the orchestrator, merges only, stops on first conflict | needs orch
## NEXT
1. plan check on both READMEs (PLANCHK), answer under ## Plan check
2. cut p2/tools; dispatch T1, T7, T6
3. merge T1, T7, T6; then T3 alone
4. T2, T5; then T4 after T1 and T3
5. DONE: whole suite with the new gate; report from STATE; hand over to P2-UX1
## REFS
Prototype /home/user/wt/tools/chunk-gate.sh. Existing: dev/gate.sh, dev/gate-changed.sh (two heavy slots), dev/commit-check.sh, tests/perf.
## TRAPS
whole-suite run in progress on this box (16 GB): planning round ran no tests; builders queue behind the heavy slots
