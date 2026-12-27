# P2-REQ1 T04: docs, runbook, tour shot, demo clause 7, all ten clauses   kind: piece   review: full   tier: builder

Base `p2/register` with T02, T03, S5 and C1 merged, branch `p2/register-req1-t04`, worktree `/home/user/wt/register-req1-t04`. No production code. Load `throughline-docs`.
Read: README "Demo"; reports `docs/reports/P2-REQ1/`; `--help` of `tl req fulfil`, `tl req show`; `test_readiness_requisitions.py` (`test_the_engine_raises_the_constraint_on_blocked_and_clears_it_on_ok`).

## Docs (verify every statement in the tree; no model names)
- `packages/tl-modules/requisitions/README.md`: eleven commands; `requisitions.fulfil` has a command; `handlers/{fulfil,shortage}.py`, `readiness.py`; `views.fulfilment`; `Requisition.Fulfilled` is emitted; `tl-mod-materials` under Depends; "Not built yet" without fulfilment.
- `docs/modules/requisitions/README.md`: same facts (access words, events row, read paths, not built).
- `packages/tl-modules/materials/README.md` "Public interface": `tl_mod_materials.api` also has `pick_fifo`, `coverage`, `item_facts`, `po_cover`.
- `docs/runbooks/requisitions.md`: a "Fulfil from stock" step (both words, `--line`, output lines, the shortage constraint and its waive or clear, no cancel after an issue); start refusal also for a blocking constraint on the requisition; delete the doubled "`no IWP` / `no item`" table row; "Not built yet" without fulfilment and stock.
- `docs/runbooks/iwp-readiness.md` step 3: eleven checks. Real: `documents_current`, `rfis_answered`, `materials_reserved`, `constraints_cleared`, `permits_planned`, `inspections_planned`, `labour_requested`, `scaffold_tagged`, `requisitions_fulfilled`; `n_a`: `predecessors_handed_over`, `model_slice_available`. A real check may also answer `n_a`.
- `docs/reference/awp.md` "Readiness reads": the same eleven. `packages/tl-modules/awp/README.md` lines 5 and 190 say "nine": fix.
- `docs/build-spec/DEFERRED.md`: in the I4-A rows mark fulfil, lots, shortage, `tl req fulfil` built; add rows: web and TUI fulfil action (`ACTION_UI` needs a version on the web and an offers reader on the requisition screens); shortage raised only by a fulfil; reserve at approval (Q4); auto-constraint for general and CWP requisitions (Q5); movements naming their requisition under per-viewer redaction (Q12).
- `AGENTS.md` "Where things go" requisitions row: `handlers/fulfil.py`, demo `dev/demos/P2-REQ1.sh`.
## Tour
`dev/tour/phase2.py`: one shot beside `08-requisitions` of the requisition panel with a Fulfilment section. The seed issues no stock and no seed change is wanted: the shot shows lines all short. Run `just tour` for Phase 2 once.
## Demo clause 7
`def readiness() -> str` in `CLAUSES["readiness"]`: an IWP with a planned start (`tl_testkit.awp.awp_world.World.iwp`), a material requisition for it above stock; evaluate (`tl_mod_awp.readiness.evaluate_now` with `ConstraintsCleared()` and `tl_mod_requisitions.readiness.requisitions_fulfilled()`): `blocked`, an IWP constraint of phase `ready`; a PO line promised before the planned start: `pending`; receive, fulfil in full, evaluate: `ok`, that constraint Cleared. Append only; `P2-REQ1.sh` header loses "not built".

## Tests
No new test file. `bash dev/demos/P2-REQ1.sh` (all ten, SQLite and Postgres) is the acceptance.
## Allowed paths
The files named above, `dev/demos/{p2_req1_demo.py,P2-REQ1.sh}`, `docs/reports/P2-REQ1/T04.md`. A test that pins a doc or tour list: update and list it.
**Not touched:** production code, `packages/tl-modules/models/**`, `tl_core/viewer`, `docs/reference/viewer-contract`, viewer pages of `tl-web`; `test_web_imports.py`. No baseline, pin manifest or permission snapshot refreshed.
## Gates
`just check`; `just gate tests/tools`; `bash dev/demos/P2-REQ1.sh`; `just demo P2-I4` once.
## Stop and report
A clause fails: report it with the decisive lines; fix no production code.
