# P2-REQ1 S4: readiness check `requisitions_fulfilled`, awp rows, seed   kind: piece   review: full   tier: builder

Base `p2/register` (with S2), branch `p2/register-req1-s4`, worktree `/home/user/wt/register-req1-s4`. Gate A-REQ1-4. Runs beside S3: touch no requisitions handler, command, projector, `intent.py` or demo driver.
Read: ADR-0060 d6; design 5; `tl_core/readiness/types.py`; `tl_mod_materials/{readiness.py,picks.py}`; awp `readiness/{engine,hooks}.py`; `scaffold/tests/test_labour_requested.py`.

## Build
1. `tl_mod_materials/picks.py` `coverage(..., work_package_id: str | None = None)`: `available` also counts what is reserved for MTO lines of that work package (fulfil issues it first). One statement for all items; hidden and voided lines as in `_reserved_for`. Default behaviour unchanged.
2. `tl_mod_requisitions/readiness.py` (new), entry point `requisitions_fulfilled` under `throughline.readiness_checks` in the package `pyproject.toml` (then `uv sync`; `uv.lock` should not move). Version `"1"`,
   `watches = {requisitions.MaterialRequisition, materials.Receipt, materials.POLineRef, materials.StockLot}`. Own tables, and materials only through `tl_mod_materials.api.coverage` (context viewer; no `cur_materials_*`).
   - Requisitions: material, `for_record_id` = the IWP, record not voided, state not Rejected or Cancelled. None: `n_a`.
   - Met: every line `fulfilled_qty` >= `qty` (`Decimal`), or state Done or Closed. All met: `ok`.
   - An item of an unmet requisition is covered if `available` >= its short quantity (summed per requisition), or `open_receipt`, or a PO line with `by_date=planned_start` (no planned start: PO lines do not count).
   - `pending`: every unmet one is Requested, or all its short items are covered. Else `blocked`.
   - `resolve_via`: unmet requisition ids, then covering PO line ids (`materials.POLineRef`); at most 50; the id as key. `count_ok`/`count_total` = met/all. One query per kind of row. Never raises: `unknown`.
3. awp `engine.py` `CATEGORY["requisitions_fulfilled"] = "materials"`. `hooks.py`: `WORK_PACKAGE_TABLES = {type: (table, column)}`: `materials.MTOLine` -> (`cur_materials_mto_line`, `work_package_id`), `requisitions.MaterialRequisition` -> (`cur_requisitions_material_requisition`, `for_record_id`); drop `WORK_PACKAGE_COLUMN`. Names only, no import.
4. Seed `dev/seed/demo_project/requisitions.py`: a **material** requisition's `for_record_id` is a CWP, never an IWP (by position). Keep the existing `rng.choice(pool)` draw so no later draw moves. No named IWP set: the demo builds its own.
5. No demo clause (7 is T04's, after S3 and this merge).

## Fixed texts
`no material requisition serves this work package` | `{m}/{t} material requisitions met` | `...; {k} waiting on approval, stock, a receipt or a PO line` | `...; {k} short with nothing to cover it` | `the material requisitions of this work package could not be read`. Counts only; no key, item, lot or location.

## Tests
- `requisitions/tests/test_readiness_requisitions.py`: `check_readiness_contract`; n_a (none, only cancelled, for another IWP); ok by quantity (set `lines_json` by hand: S3 is not merged) and by Done; pending by each of the four ways; blocked; no planned start with a PO line; own-WP reservation covers, another's does not; a restricted PO line does not cover for the lowest viewer and is absent from `resolve_via`; unknown.
- The engine raises an IWP constraint (category `materials`, phase `ready`) on blocked and clears it on ok.
- `materials/tests/test_picks.py`: coverage with and without `work_package_id`; statement count unchanged by item count.
- `awp/tests/readiness/test_readiness_engine.py`: a requisition event queues its one IWP; for a CWP, none; the patched map takes a tuple.
- `tl-core/tests/test_readiness_registry.py`: the name. Seed test (`tests/tools/test_demo_project_requisitions.py`): no material requisition serves an IWP.

## Allowed paths
The files named above, `packages/tl-modules/requisitions/pyproject.toml`, `docs/reports/P2-REQ1/S4.md`. A test or demo that moves only because one more check (`n_a`) is listed or a material requisition left an IWP: update, list it (grep `materials_reserved`, check counts). Never weaken the check.
**Not touched:** `packages/tl-modules/models/**`, `tl_core/viewer`, `docs/reference/viewer-contract`, viewer pages of `tl-web` (owner's own work); `packages/tl-web/tests/test_web_imports.py` is never edited.
No baseline, pin manifest, durations file or permission snapshot is refreshed and no `just pins-update`: list what is needed.

## Gates
`just check`; `just gate packages/tl-modules/requisitions/tests packages/tl-modules/materials/tests packages/tl-modules/awp/tests packages/tl-modules/scaffold/tests packages/tl-core/tests packages/tl-api/tests packages/tl-cli/tests packages/tl-tui/tests tests/tools tests/services`;
`just gate-pg packages/tl-modules/requisitions/tests packages/tl-modules/materials/tests`; `just pins`; `just demo P2-I2`, `just demo P2-I4`, `just demo P2-I5` once.
## Mutants (sentinel plus 4)
Excluded-state filter removed; `planned_start` guard removed; `work_package_id` not passed; hooks row removed.
## Stop and report
A seeded IWP turns not ready; a job-count test moves for a reason other than the new queueing; the engine's 9-call bound makes a test fail; `uv.lock` moves.
