# P2-UX2 · project admins, viewer-aware actions, author names; faster gate and CI
Integration branch `p2/ux2` from main 522f9dc5. Process: `docs/build-spec/process-v3.md` (rules 4, 5, 7, 7a amended 2026-12-03).

## Decisions (owner, 2026-12-02/03)
- D1 Project admin role (PA1): a person can be admin of a project; platform admins and that project's admins may grant
  and revoke it. It covers the project's people (membership) and its project-layer settings. APPROVALS line at merge.
- D2 Speed budget (`tests/perf`) runs at release only; no CI job (DEFERRED F5 resolved).
- D3 Release proof: CI shards green on the exact release commit plus local `tests/confidentiality` on both databases,
  speed budget and demos; the full local suite runs in idle time (rule 7a).
- D4 Webhook dispatch Postgres batching deferred (DEFERRED row).
- D5 Reviews tiered by risk (rule 4).
- D6 Advice pass adopted (planner tier, 2026-12-03): per-part gate keys, gate-changed base fix, CI on main and a manual
  parts trigger, hand-back = pushed report, builders run named files only, fresh agent for fix rounds.

## Units
| Step | Unit | What | Review | Sec |
|---|---|---|---|---|
| 0 | G1 | per-part gate keys; live part lines; dead scratch cleanup; gate-changed base and no perf | full | - |
| 0 | C1 | CI: SHA pins, one integration-branch list (+p2/ux2), shards on main, manual parts trigger | middle | wave |
| 0 | TW1 | twin-walk Postgres batching, same answers | full | yes |
| 1 | TH1 | shared test-helper package (alone: touches many test files) | full | - |
| 2 | PA1 | project-admin role: grant/revoke, people and project settings | full | yes |
| 2 | AH1 | ActionsHook receives the viewer; permits and inspections offer only allowed actions (plan check with PA1) | full | wave |
| 2 | U1c | authors of readable records by name off-project; work-order not-found text (hidden = missing, walk-proven) | full | yes |
Close: wave security review over `522f9dc5..p2/ux2`, release proof (rule 7a), report, export.
