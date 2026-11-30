# P2-UX1-H1 · Action hooks for permits.Permit and quality.Inspection
kind: piece · review: full + security · branch `p2/ux1-h1-hooks` · worktree `/home/user/wt/ux/h1` · base `p2/ux1` · APPROVALS line first (access-worded module code)
Process: `docs/build-spec/process-v3.md` section 2.

## Goal
The record page (U3a, U3b) offers exactly what the server allows. Only punch, awp and requisitions register an actions hook; `tl_core/actions.py:65` returns `[]` for a type without one. Decision: hooks, not a per-screen `offers()` (D5: an `offers()` would keep the state tables that ignore the viewer, `permit_text.py:36 ACTIONS`, `inspection_log.py:265 states_for`, which is the defect).

## Build
1. `permits.Permit` hook in `permits/module.py` and `quality.Inspection` hook beside `PUNCH_ITEM` (`quality/.../module.py:172`), same shape as the punch hook: for a viewer and a record state, the action names whose command the viewer's role and the state allow, computed by the existing guards (no new rule).
2. Parity test per type: for every state and each of the five reader kinds, hook output equals the set of commands whose guard accepts; the screens' current state tables are a superset (so no capability is lost).
3. Read path: the record read that gives the detail returns offers in the same read (one off-thread read, so the bar never flashes a wider set). No client signature changes beyond that field; hidden record = missing record (no offers answer for either).

## Notes
Read the punch hook first as the pattern. Do not change `allowed_actions` itself, only register. No TUI edit: U3a and U3b consume.

## Gate
`just check`; `just gate packages/tl-modules packages/tl-core/tests tests/confidentiality`. Security review in the unit: offers never wider than the guards, hidden equals missing. Report `docs/reports/P2-UX1/H1.md` at most 15 lines. Subject `P2-UX1-H1:`.
