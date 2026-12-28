# P2-QUAL G3: a checklist has a code, and a gate takes only that checklist   kind: piece   review: full   tier: builder

Base `p2/register` with G2 and P2-REQ1-A1 merged (A1 touches how `EditChecklist` receives fields). Branch `p2/register-g3`, worktree `/home/user/wt/register-g3`.
Beside: Q3a, Q3b (shared generated files: the later side reruns `just gen`). Closes G2 part 2 (STATE Q10, default taken: yes).
**Schema gate: owner review PENDING** (before merge, not before start).
**Not touched:** `packages/tl-modules/models/**`, `tl_core/viewer`, `docs/reference/viewer-contract`, viewer pages of tl-web, `test_web_imports.py`. No baseline, pin manifest or permission snapshot refreshed.
Read: `docs/reports/P2-QUAL/G2.md` (the list of who schedules), `handlers/checklist.py`, `handlers/inspection.py` (`handle_schedule_inspection`), `route/handlers/confirm.py` (`_GATE_SQL`, `pass_gate`).

## Schema
`Checklist.code` (optional, the pattern of `ROUTE_CODE_PATTERN` in `tl_schema/packages.py`: `^[a-z][a-z0-9_-]{0,39}$`) in `schema/modules/quality/checklist.yaml`;
optional `code` on `Checklist.Created` in `events.yaml`; `code` is one more key of `Checklist.Edited.changes`. Additive: old events read as no code, `just compat-update --check` must pass
without a break. The column is a projection: an existing ledger takes it by `tl projections rebuild` (show the exact command you ran). `openapi.json` regenerated; its baseline stays.

## Rules
1. `CreateChecklist` and `EditChecklist` take `code`; Draft only, null clears (`CHECKLIST_EDIT_FIELDS`). `ReviseChecklist` copies it, so a revision keeps it, and in Draft may set or change it.
2. Unique per project among live checklists: not Retired and not voided, outside its own `supersedes_id` chain. Checked at create, edit, publish and revise; fixed text naming the code.
   Known limit to report: two writers on Postgres may race in Draft; publish checks again.
3. `ScheduleInspection`: find the traveler that holds the inspection as a gate, by the first id of its `reinspection_of_id` chain. When there is one (not voided), the checklist's `code` must
   equal the step's `inspection.checklist`: `this inspection is a route step: schedule it on a published checklist with code <code>`. A reinspection is held to the same. No gate: no rule.
   The route cannot be read: refuse (the route error), never skip. The route read lives in `tl_mod_route` (a function beside `pass_gate`), so quality reads no route table.
4. Recording and verifying are not checked: an inspection already Scheduled before this change finishes. A traveler whose gate is Planned is not stuck: the site revises its published checklist
   (or creates one), sets the code, publishes, then schedules. Prove both on a ledger written without codes.
5. Surfaces: `code` in `tl checklist` create, edit, list and show (`tl_cli/checklist_read.py`, `checklist_write.py`), `ChecklistRow` of `insp_views.py`, its API and terminal views, the export.
   The export guards a leading formula character already; the pattern allows none.

## Callers to give the code (from G2; each must schedule the step's checklist)
Demos `dev/demos/p2_rt1_demo_b.py` (`hold`, `pre-pour-hold`) and `p2_register_demo.py` (`hold`, `weld-visual`): create with the code and find by code, not title.
Tests: `tl_mod_assign/testing.py` `verify_gate`; route `test_reinspection`, `test_credit_source`, `test_subject_reads`, `test_gate_last`; techreg `s4b_world`, `test_gate_last`;
quality `test_issue_reinspection` (code `issue-verify`); `tests/services/test_long_traveler_guards.py`; `tl_testkit/quality/insp_world.py` if its world gates. Sample files
`schema/fixtures/quality/checklists/*.yaml` gain `code` = their file name. Seed `dev/seed/demo_project/quality.py`: change only if it schedules a gate (it does not today). Grep for more and list them.
A test changes by its checklist only, never its assertion.

## Tests (both databases)
Code set, kept by revision, edited only in Draft; duplicate refused at each of the four writers; freed by retire. Gate: the named code accepted, its later revision accepted, another code
and no code refused, on first and reinspection, for a scope item and a register item; a non-gate inspection takes any published checklist; voided traveler: no rule.
Old events without `code` replay and rebuild; live equals rebuild.
## Mutants (sentinel plus 5)
Gate rule dropped; head of chain not used; uniqueness counts Retired; publish does not recheck; unreadable route skips the rule.
## Gates
`just check`; `just gate packages/tl-modules/quality/tests packages/tl-modules/route/tests packages/tl-modules/techreg/tests`; `just gate packages/tl-modules/assign/tests tests/services packages/tl-cli/tests packages/tl-tui/tests packages/tl-api/tests packages/tl-schema/tests`;
`just gate-pg packages/tl-modules/quality/tests packages/tl-modules/route/tests`; `just pins`; then `just demo P2-RT1`, `just demo P2-REGISTER`, `just demo P2-INSP`, each once.
## Stop
The event change is not additive; a shipped flow needs a gate scheduled on two codes; `ScheduleInspection` statements grow with the project.
Report `docs/reports/P2-QUAL/G3.md`, at most 60 lines.
