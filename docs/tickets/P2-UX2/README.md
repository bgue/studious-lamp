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
- D7 Project admins find people by exact username or exact email; unknown answers one fixed refusal; no listing.
- D8 Author names follow `ui.people_source` (nothing extra under `admin`); everyone is named, agents, services and
  disabled accounts included. Punch Verify gets the same viewer-aware fix as permits (AH1).
- D6 Advice pass adopted (planner tier, 2026-12-03): per-part gate keys, gate-changed base fix, CI on main and a manual
  parts trigger, hand-back = pushed report, builders run named files only, fresh agent for fix rounds.
- D9 (owner, 2026-12-04) Find-a-person stays exact username only until accounts get an email field (future wave;
  DEFERRED). Security F1 accepted as is: a project admin may learn that an account is disabled.

## Units
| Step | Unit | What | Review | Sec |
|---|---|---|---|---|
| 0 | G1 | per-part gate keys; live part lines; dead scratch cleanup; gate-changed base and no perf | full | - |
| 0 | C1 | CI: SHA pins, one integration-branch list (+p2/ux2), shards on main, manual parts trigger | middle | wave |
| 0 | TW1 | twin-walk Postgres batching, same answers | full | yes |
| 1 | TH1 | shared test-helper package (alone: touches many test files) | full | - |
| 2 | PA1 | project-admin role: grant/revoke, people and project settings | full | yes |
| 2 | AH1 | ActionsHook receives the viewer; permits and inspections offer only allowed actions (plan check with PA1) | full | wave |
| 2 | U1c | authors of readable records by name off-project | full | yes |
| 2 | PA1s | screens for project admins over the PA1 capability read | middle | wave |
| 2 | WO1 | work-order not-found text, hidden = missing | middle | wave |
Step 2 merge order (plan check F19): AH1, PA1, U1c; later branches merge p2/ux2 before hand-back; reviews do not
overlap builds beyond 3 heavy agents.
Close: wave security review over `522f9dc5..p2/ux2`, release proof (rule 7a), report, export.

## Plan check (2026-12-03, PA1/AH1/U1c)
F1 lock out of PA1 rule: accepted. F2 role in module-roles yaml, no DDL: accepted. F3 resolver and agent scope ignore
project_admin: accepted. F4 escalation cells: accepted. F5 surface list: accepted. F6 authorize before lookup, list by
project: accepted. F7 finding people: owner D7. F8 last-admin guard: cut. F9 screens split to PA1s: accepted. F10
IssuePermit: added. F11 pure predicates: accepted. F12 opt-in viewer-aware hook type: accepted. F13 run-it proof on the
party-guarded commands: accepted. F14 punch: owner D8, in AH1. F15 author = first event's actor: accepted. F16
people_source rule: owner D8. F17 exposure cells: accepted (everyone named, D8). F18 no MCP, screens listed, WO1 split:
accepted. F19 merge order AH1, PA1, U1c: accepted.
