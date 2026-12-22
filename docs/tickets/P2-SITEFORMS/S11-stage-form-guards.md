# P2-SITEFORMS-S11 — stage forms are not general forms, and hold no unchecked reference

kind: piece | tier: builder | review: full (security) | labels: permits, forms
Branch `p2/siteforms-s11`, worktree `/home/user/wt/sf-s11`, cut from `p2/siteforms`. Findings F5 and F6 (MD) of the wave's security review `a6338b26d..1fa3b8398`. S10 runs beside
this on the message side: do not touch its files. Budget 80 to 160 production lines.

## Rulings (built as written)
1. **F5.** A form code that a permit kind names for a stage (request, sign-on, hand-back, checks) is not a general form: `DistributeForm`, `SaveFormDraft` and `SubmitForm` refuse it with one fixed
   text that names no value ("this form belongs to a record's own step"). Today a distributed `ptw-hot-work-request` gives a loose submission and no permit.
   The forms module never imports the permits module. Use the seam that already tells the forms side which codes a record's step binds (the registry S3 built for my forms and `FILL`); if it cannot answer
   "is this code bound to a step, for this scope, by any version in force", add one small question to that registry and say so in the report. All versions of a claimed code are refused.
   An existing distribution or draft of a claimed code (none in the seeds: check) stays readable; it takes no new submission.
   If a demo, seed or shipped document distributes a stage form today, stop and write it under *Blocked*.
2. **F6.** Publishing a package refuses a request, sign-on or hand-back form with a `signature`, `photo` or `record` question, except the request's `for_record`, because the stage path checks neither the lookup nor the
   claim of a file. `stage_pin.check_answers` refuses an answer to such a question too (a package published before the rule). Checks forms are submitted as bound submissions: read whether they pass `check_lookups` and
   `claim_signatures`; if they do, leave them out and say so. The shipped permits package must still publish.

## Not here
Whether `RequestPermit` and `HandBackPermit` may go without the form a kind names (note N1) is the owner's: no change.

## Allowed paths
`packages/tl-modules/forms/src/tl_mod_forms/` except `message_catalog.py` and `due_notice.py`; `packages/tl-modules/permits/src/tl_mod_permits/`; `packages/tl-modules/schemareg/src/tl_mod_schemareg/analysis.py`;
the core registry file of record-bound forms; tests beside these; `docs/reports/P2-SITEFORMS/S11.md`. No schema, settings key, route or baseline.

## Tests
F5: each stage of the shipped package, each of the three commands; a general form still passes; a draft made before the claim cannot be submitted; the web and CLI show the text. F6: each question type in each of the three
forms refused at publish; `for_record` allowed; an already published package refused at `RequestPermit`, `SignOnPermit`, `HandBackPermit`; the shipped package publishes. Both databases where the directory has a Postgres variant.

## Mutation (sentinel + 4)
One stage left out of the claim; only the newest version claimed; publish rule without `record`; `check_answers` without the rule.

## Gates
`just check` (red only at `tl_schema.compat` and openapi if already red on the base), then with `TL_GATE_PYTEST_ARGS="-n 2 --dist loadfile"`: `just gate packages/tl-modules/forms/tests packages/tl-modules/permits/tests
packages/tl-modules/schemareg/tests`, plus every test file outside these that names a changed function (`grep`); `just gate-pg packages/tl-modules/permits/tests`; `just pins`.
Permit demo driver `p2_siteforms_demo.py permit` once on sqlite.

## Report
`docs/reports/P2-SITEFORMS/S11.md`, <= 60 lines, deviations first.

## Blocked
(builder writes here)
