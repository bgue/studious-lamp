# P2-REQ1 C2: a constraint changes through its own commands only   kind: piece   review: full (security)   tier: builder

Base `p2/register`, branch `p2/register-req1-c2`, worktree `/home/user/wt/register-req1-c2`. Found by the orchestrator while merging C1. Gate A-REQ1-6 (owner class: ADR-0024 and ADR-0010 amendments).
Beside C1 (same rule for `WithdrawConstraint`; merging), T02, P2-QUAL Q1 and Q2: not their files.

## Fault (proved)
`tl_core/modules.py` `require_generic_command` refuses a generic command only on a MODULE's record type: "a core or extension record type is not a module's and passes". `core.Constraint` is a core type and its workflow has no guards. So a holder of the plain word `user`
runs `TransitionWorkflow` with `withdraw` or `clear` on a constraint that a check raised and starts the work: no `core.constraint.edit`, no `core.constraint.waive`, no `Constraint.Withdrawn` or `Cleared` event, no suppress hash. `VoidRecord` does the same where a caller offers it.
`open_blocking` (`tl_core/constraints/guard.py:21`) then no longer counts it. Agents are closed. Proof: the session's `scratchpad/c1probe/test_bypass.py` (path in the dispatch).

## Build
1. `tl_core/modules.py`: one table of core record types that change through their own commands, `CORE_OWN_COMMANDS: record type -> (generic commands still allowed, name for the text)`. `core.Constraint` allows only the generic commands that a legitimate caller uses today (links and files: find the callers and tests, list them in the report); never `TransitionWorkflow`, `VoidRecord`, `UpdateRecord`, `SetPsetValues`.
   Refusal: `UnsupportedRecordTypeError`, "`<command>` cannot change a core.Constraint record: it changes through the constraint commands". A hidden constraint still answers as a missing one first (`require_generic` order).
2. The constraint handlers move the workflow themselves (`_move`): they must pass as they do for a module (`by_module=True`); no client can set it.
3. Walk EVERY core record type that has commands of its own (grep `tl_core` and the core workflows in `schema/fixtures/workflows/core-*.yaml`): for each say in the report whether a generic command goes round its rules, with a test or by reading. Fix one only when it is the same one-line row; otherwise report it.
4. Read side: no surface offers a transition that is refused: `workflow_status` and the offers of web, terminal, CLI (`tl wf`) and MCP for a constraint. A constraint's state still shows.
5. A test that walks the core record types with their own commands against the table, so that a new one fails until someone classes it.
6. ADR-0010 and ADR-0024: "Amendments (2026-12-27)", one line each. Nothing else in them.

## Tests (both databases where a handler runs)
Each of the four generic commands on a check-raised, a rule-raised and a manual constraint: refused for `user`, `waiver` and an admin account, same text, no event, status unchanged, and the start of the work is still blocked. A hidden constraint: same answer as an unknown id. The constraint commands still work (assign, clear, withdraw), with their events.
Links and files on a constraint still work. API and CLI: 422 and one line. Proposals and replay of old events unchanged; a ledger that already holds a generic `Workflow.Transitioned` of a constraint still rebuilds.
Mutants: sentinel plus 4 (row removed; `TransitionWorkflow` allowed; hidden check after the refusal; the offer kept).
## Allowed paths
`packages/tl-core/src/tl_core/{modules.py,constraints/handlers.py,services/workflow.py}`, the offers of step 4, tests beside them, the two ADRs, `docs/reports/P2-REQ1/C2.md`.
**Not touched:** `packages/tl-modules/models/**`, `tl_core/viewer`, `docs/reference/viewer-contract`, viewer pages of `tl-web` (owner's own work); `packages/tl-web/tests/test_web_imports.py`; no schema, workflow file, baseline, pin manifest or permission snapshot (list what is needed).
## Gates
`just check`; `just gate packages/tl-core/tests packages/tl-modules/awp/tests/readiness packages/tl-modules/requisitions/tests tests/services`; `just gate-pg` on the constraint tests and the new tests; `just pins`. The rest runs hosted after the hand-back.
## Stop and report
A shipped surface or a demo uses a generic command on a constraint; a module relies on a generic command on a core type of step 3; a pinned statement or hash moves.
