# P2-RT1 report: Route, Step, Traveler, Assignment

Status: done on `p2/rt1` (head `e97d07705`; merge to main waits for the tranche release). Written 2026-12-19 from `docs/tickets/P2-RT1/STATE.md`.
Contract: ADR-0040, `docs/build-spec/specs/route-assignment.md`. Plan and ticket table: `docs/tickets/P2-RT1/README.md`.

## Objective
A project publishes the route `concrete-pour` v1 in a schema package, creates a traveler for a concrete scope item (the client hold is
planned and linked as an inspection in the same unit), offers a ready step to a person, who accepts and records it as a fact (web form or
QR card), and a controller who did not do it confirms it. The confirm moves the IWP's earned percent. Online only, a person assignee only.

## What shipped
- 9 pieces (builder, all full review): S1 route format and `concrete-pour` v1; S2 schema of modules `route` and `assign`; S3 handlers,
  readiness, doer set; S4 read layer and confidentiality; S5 credit source in `awp`; S6 interim security fixes; S7 `forms.Template.form_code`
  (route evidence matches a form by code); S8 and S9 pin fixes from the whole-suite gate.
- 13 tickets (T0a, T0b, T1a, T1b, T2a, T2b, T2c, T3, T4, T5a, T5b, T5c1, T5c2); all merged, none abandoned. T0 split in two, T1 in two, T2 in
  three, T5 in five (D31, D33, D35, D40, D44).
- 11 commands. route (6): `CreateTraveler`, `RecordStep`, `ConfirmStep`, `RefuseStep`, `LiftHold`, `HoldStep`. assign (5):
  `OfferAssignment`, `AcceptAssignment`, `MarkAssignmentDone`, `ConfirmAssignment`, `CancelAssignment`. All carry `delegation: excluded:reserved`.
- Modules: `route` (`route.Traveler`, `TRV`, step projection, readiness, credit source for `awp.IwpProgress`) and `assign`
  (`assign.Assignment`, `ASG`, line projection); ten access words; two `SUBJECT_LINKS` rows (hidden with the scope item).
- Surfaces: five GET read routes (closed to agents); `WebReadClient` mirror (5 methods); web pages for traveler list and detail, record-step
  POST, my work today, assignment, offer, accept, done and confirm (CSRF on every POST); `tl traveler` and `tl assign` read groups; the QR
  scan card of a traveler.
- Demo `dev/demos/P2-RT1.sh` (drivers `dev/demos/p2_rt1_demo.py`, `_world`, `_b`, `_c`), seed section `route` in the demo project.

## Checks
- Whole-suite gate on the pre-fix head: nine pin-list failures (agent command count, CI shard rows, module roles snapshot, webhook scenario,
  hidden SQL size), fixed by S8 and S9. Re-run of those parts: 3282 passed, 4 skipped.
- Demo, all 8 clauses PASS: sqlite 225 s, Postgres 1692 s.
- `gate-pg` route and assign: 445 passed. `gate-pg` forms and awp progress: 500 passed.
- `gate-pg tests/confidentiality`: not run (owner deferred confidentiality test runs to the pre-live checklist, 2026-12-19; the sqlite run of the same suite is inside the whole-suite gate: all five `tests/confidentiality` parts passed there on the pre-fix head (116, 122, 208, 85 and 10 passed, 4 xfailed), that gate failed only on the nine pin-list tests, and S8 re-ran `tests/confidentiality` on sqlite after its hidden-SQL alias change: 3832 passed). The two Postgres attempts at the suite hit the 3600 s part cap and gave no result (`.gate/summary-pg.txt`, `summary-pg-b.txt`).
- Mutation (S3, S5 to S9 reported): sentinel plus targeted mutants, no survivor (S3 5/5, S5 5/5, S6 5/5, S7 sentinel and 4, S8 4/4, S9 3/3).

## Security
- Interim review: F1 MD feed cards of inspections, F2 LO unclean text in refs, F4 MD one live traveler per item: fixed in S6.
  F3 (ConfirmStep on a step under an open assignment leaves the assignment Done): ruled intended, DEFERRED row.
- Second review (rows Sec-2, 3, 4, 6 and confidentiality on every surface, `bc022cf37..<head>`): no findings.

## Owner decisions in force
ADR-0040 defaults RQ1 to RQ6 (traveler subject is an AWP scope item; confirm needs both words and neither doer nor assignee; Missed by a
person only, not built; event hash excludes `actor`). ADR-0033 (late window, uploads) and ADR-0034 (no migration or shim code before first
deployment; S7 is additive). Owner defaults Q4 (gate weight enters the figure at the next confirm), Q5 (route package from the registry
only), Q6 (no completion on verify alone) stand until answered. Q8 answered by S7; Q9 answered (a): the hidden clause runs an in-process app.

## Deviations
- D26 `route` and `assign` are not in `IN_TREE_SURFACES`: API code lives in `tl_api` behind a shim, CLI code in the module packages.
- D28 no scan card for an assignment (three hops, `_HOPS` is 2). D32 the web records by quantity only; the pour needs the CLI, QR card or driver.
- S7 changed `schema/modules/forms/` (one nullable slot, additive) outside the first plan; field is `form_code`, not `code` (schema test bars it).
- D44 photo for the pour is uploaded on an IWP and cited by id (a draft form and a traveler take no file).
- Drivers split in four files (D43, D44). S8 touched `tl_core/confidentiality.py` (alias names only, no filter) and the shard timing baseline.

## DEFERRED rows added (`docs/build-spec/DEFERRED.md`, "P2-RT1 follow-ups")
Agent propose tools (RT-2a); 72 h window for `RecordStep`; package adoption by scope; privileged evidence ids; assignment scan card; reads
closed to agents; web evidence capture; ConfirmStep under an open assignment (F3); scope-item created card tag; offer page duplicates (D39);
punch midnight test; `form_code` change on a revision; photo upload on forms and travelers; hidden SQL cap headroom; `Inspection.Planned`
without `record_id`. Added at DONE: `pins_update.py` silent skip; `event-schemas.json` baseline lacks `form_code`.

## Learnings
L-P2-RT1-1 to L-P2-RT1-8 in `docs/memory/LEARNINGS.md`: detached long gates; pin-list paths; `POLICY_EVENT_TYPES`; `ruff format` of
`walk.py` markers; the 00:00-01:00 UTC punch flake; explicit test paths; stable form code; part cap on the whole-suite gate.
