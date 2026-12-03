# P2-UX2-FX4: P2-I2 demo failures

Verdict: no product regression. The demo was stale before the wave (trunk 522f9dc5 gives the identical
refusal with the same setup, scripted repro). Access word table and roles untouched; no product code changed.

Causes, all in the demo (dev/demos/P2-I2.sh, p2_i2_demo.py):
1. `tl awp worker` needs company-scope `awp.worker.run` (controller; P2-I5-S4b). Project roles never give it;
   alice is a plain user. The worker runs as ada (admin) now.
2. `labour_requested` is a real check since P2-I4B (blocks with no approved labour requisition): 10 checks, not 9.
   The demo raises (alice) and approves (ada) a labour requisition for the IWP; expects 8/10 then 10/10.
3. Backlog tile names the foreman `someone` in plain mode (U1a/U1c; frank has no project role): assert "1 foreman".
4. Postgres: TUI key `r` pressed before the IWP screen was ready; it now retries.
Merged origin/p2/ux2 (agent_grant dispose fix).

Result: P2-I2 sqlite half all 10 clauses PASS on the full run; postgres half PASS (separate run: the full
script exceeds timeout 2400 on this box, sqlite half alone takes ~20 min). `just check` ok. No test files
changed, so no `just gate`.
Other demos: P2-I4 `forbidden: ApproveRequisition ...` is uma's expected refusal (`refuse` line), not this cause.
P2-I5 (`Constraint check does not take SignOffIwp`) is the same labour_requested staleness (3 blocking
constraints it raises), not controller derivation; not fixed here. `this command needs the admin role` there is unrelated.
