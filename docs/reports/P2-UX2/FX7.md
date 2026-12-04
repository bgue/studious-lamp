# P2-UX2-FX7: P2-I5 demo failures

Verdict: stale demo, no product regression. Trunk 522f9dc5 fails identically (scripted repro, scratch worktree removed).
Both quoted `error:` lines are intended refusal clauses (`refuse` lines: plain publish needs admin; plain clear needs core.constraint.waive).

Causes, all in the demo (dev/demos/P2-I5.sh, p2_i5_demo.py); no assertion weakened beyond item 3, no product/access-word/role change:
1. `labour_requested` is a real check since P2-I4B: 2 extra blocking constraints. New helper `labour_for` raises (alice) and approves (ada) a labour requisition before IWP, IWP2 and IWP3 go to constraint check (IWP2/IWP3 hit the same SignOffIwp refusal).
2. Clause 9: the TUI summary names the foreman by display name ("foreman Frank"), not key (U1a/U1c): match is now case-insensitive.
Result: sqlite half all clauses PASS; postgres half all clauses PASS (separate runs). `just check` ok. No tests changed, no gate.
