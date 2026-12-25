# U2a: the hop rules for a traveler whose subject names a subject   kind: piece   review: full

Base: `p2/qual` @`f20af28c5`. Branch `p2/qual-u2a-route-rules`, worktree `/home/user/wt/qual-u2a`. Tier: security code (01-tiers section 3).
Read: ADR-0051 d5 to d7; `docs/reports/P2-QUAL/U1a.md`; `packages/tl-modules/route/tests/test_traveler_subjects.py`; the files below. No `quality.Issue` here (it waits for the cap, owner).

## Scope (changed against the plan)
In: ADR-0051 d5, d6, d7, the other open paths of the U1a report, one depth rule. Generic: no `quality` name in the code.
Cut to U2b: **d4 (ready blockers)**: its only registrar is the issue close blocker, which needs issues and their links. **d3 (`sign`)**: no route in the tree declares it and the words it is for arrive with U1a; build it with the first route that signs. `UNBUILT_KEYS` and lint R004 stay as they are.

## Rule (the word "long" is used only here)
New `packages/tl-core/src/tl_core/subject_chain.py`:
- `link_rows()`: the `confidentiality.SUBJECT_LINKS` rows of installed modules, read at call time. It is the one test seam.
- `named_subject(conn, record_id) -> str | None`: the existing record the record's link column names (as `forms/subject_depth.py:52`), through `link_rows()`.
- `is_long_traveler(conn, record_id) -> bool`: the record is a `route.Traveler`, its subject S exists, and `named_subject(S)` is not None. Data decides: a subject whose column is empty is not long. Scope items and register items are never long.
`SUBJECT_LINKS`, `ALSO_SUBJECT_LINKS`, `_HOPS` and every hidden statement are unchanged (no new row: 806 bytes spare).

## Refusals (each after the readable check, so a hidden id still answers `no record with that id`; nothing written)
| Command and place | When | Error and exact text |
|---|---|---|
| `CreateTraveler`, `route/handlers/create.py:134` | S names R and R names a record | `RouteRuleError` "that record cannot have a traveler" |
| `OfferAssignment`, `assign/handlers/offer.py:96` | long | `AssignRuleError` "an assignment cannot be offered on that traveler" |
| `qr.issue` (and rotate), `qr/service.py` `_issue` (l.131), after the view-word check | long | `QrRuleError` "a scan code cannot be issued on that traveler" |
| `IssueIntakeCode`, `forms/handlers/intake.py:183` | `context_id` long | `FormRuleError` "an intake code cannot be issued on that traveler" |
| `RequestPermit`, `permits/handlers/permit.py:274` | `for_record_id` long | `PermitRuleError` "a permit cannot name that traveler" |
| `ApplyIsolation`, `permits/handlers/isolation.py:119` | `point_record_id` long | `IsolationRuleError` "an isolation cannot name that traveler" |
| `RecordStep`, `route/handlers/step.py` `_check_ids` (l.173) | traveler long and the submission's `subject_id` is not the traveler's `subject_id` (NULL included) | `RouteRuleError` `MSG_EVIDENCE` (existing text) |
Put each new text in that module's `errors.py` (qr: `errors.py` constant). All map to 422 already (`tl_api/errors.py`).

## d5: gate inspection subject (`create.py:189`)
When `named_subject(S)` is R, the nested `PlanInspection` gets `subject_id=R`; otherwise the traveler, as today. `for_iwp_id` unchanged. `gate_inspections` still keeps the ids.

## `tl_core/modules.py` keeps refusing
Unchanged: a traveler subject that does not resolve, names an undeclared type, is declared twice, is a traveler, or has a `SUBJECT_LINKS` or `ALSO_SUBJECT_LINKS` row. So no production traveler is long yet. U1a lifts the `SUBJECT_LINKS` refusal for `quality.Issue` only, in the merge that adds its row; put that line in your report.

## Tests (`tests/services/test_long_traveler_guards.py`; both adapters)
How a test gets a long subject without a `SUBJECT_LINKS` row: the demo module of `test_traveler_subjects.py` (copy its helpers), with a `demo_thing.about` column, and `monkeypatch.setattr(subject_chain, "link_rows", ...)` returning the real rows plus `("demo.Thing", "demo_thing", "id", "about")`. The module declaration check reads `SUBJECT_LINKS` itself, so it still passes. The hidden statement does not follow the demo row: these are write refusals, not a visibility walk (U1a owns the walk with the real row).
1. Each refusal row: long traveler refused with the exact text, events and records unchanged; the same command on a traveler whose thing has `about` NULL succeeds.
2. A reader who cannot read the traveler gets `MSG_UNKNOWN`, not the new text (assign, qr, permit).
3. Gate inspection of a long traveler has subject R; verify it and the gate step is confirmed. A traveler that is not long: subject is the traveler.
4. Chain thing -> thing -> record: `CreateTraveler` refused.
5. Evidence: submission about S accepted; about R, about another record, about nothing: refused.
6. The existing route, assign, qr, forms and permits tests pass unchanged (RT-1 behaviour).

## Mutants (sentinel plus 5, 3 report lines)
Sentinel: `is_long_traveler` returns False. 1 remove the offer guard. 2 evidence check drops the NULL case. 3 `create.py` passes the traveler to `PlanInspection` always. 4 depth rule removed. 5 `is_long_traveler` tests one hop only (every scope traveler refused).

## Gates
`just check`; `just gate tests/services/test_long_traveler_guards.py packages/tl-modules/{route,assign,qr,forms,permits}/tests`; `just gate-pg` of the new file.

## Allowed paths
`packages/tl-core/src/tl_core/subject_chain.py` (new); `route/{errors.py,handlers/create.py,handlers/step.py}`; `assign/{errors.py,handlers/offer.py}`; `qr/{errors.py,service.py}`; `forms/{errors.py,handlers/intake.py}`; `permits/{errors.py,handlers/permit.py,handlers/isolation.py}` (all under `packages/tl-modules/<m>/src/tl_mod_<m>/`); the new test file; `docs/reports/P2-QUAL/U2a.md`.
About 130 hand-written production lines: one piece.

## Stop (report Blocked)
A guard needs a new hidden-SQL row or statement change; a module needs a new package dependency; `tl_core/modules.py` must change for a test; a seventh open path appears (name it, do not guess its rule).
