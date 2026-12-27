# P2-REQ1 S3: FulfilRequisition and the shortage   kind: piece   review: full   tier: builder

Base `p2/register` (with S2), branch `p2/register-req1-s3`, worktree `/home/user/wt/register-req1-s3`. Gate A-REQ1-3. About 400 production lines; over 600: stop after fulfil and report.
Read: ADR-0060 with amendments; design `req-1-stock-fulfilment.md` 2, 4; plan README "Demo" 1-6, 9 and "Re-plan r2" (wins). Models: `handlers/requisitions.py`, `handlers/work_orders.py`, `tl_mod_materials.api`, `tl_core/intent.py` `PAYLOAD_REFS`.

## Build
1. `commands.py`: `FulfilRequisition {requisition, expected_version, lines?: 1..200 of {line: 1..200, qty?: QTY_PATTERN}, at?: aware}`, strict. `module.py` row, access `requisitions.fulfil`; `actions.py` rule "Fulfil", material only, Approved, Scheduled, In progress. No `ACTION_UI` row (T03), no `PostedMovement.requisition_id`.
2. `handlers/fulfil.py`, in this order:
   a. `require_project`, `correlated`; **second word first**: actor holds `materials.move` (`holds_word`, module `materials`), else `ForbiddenError`. The platform checked the first. Nothing of the requisition is read before both.
   b. `load_requisition` (hidden = absent); material only; state; `require_version`; `at` not in the future.
   c. Selection: no `lines` = every line with something left. A named line with nothing left and no `qty` is skipped.
   d. All refusals before any write. Per selected line: item among `item_facts`; cost code = the line's, else the oldest active `references` link (`cur_links`) to a cost code the viewer may read; a consumable has one; any code is a live `cost.CostCode` of **this project** (a company one is refused).
   e. **Materials are read as the lowest viewer**: `with confidentiality.use_viewer(confidentiality.LOWEST):` around `item_facts`, `pick_fifo` (one `taken` for the call; `location_id` = `from_location_id`, `work_package_id` = `for_record_id`) and `po_cover`. So nothing stored or targeted is hidden from any reader; restricted stock is stock that is not there. `post_movements` and the cost code stay as the actor.
   f. More than `MAX_ISSUES = 200` picks: refuse (constant in `names.py`; a test asserts it equals `tl_mod_materials.limits.MAX_MOVEMENTS`). Picks, if any, post as one `issue` batch.
   g. Always append `Requisition.Fulfilled` (also with no picks), payload as `events.yaml`, 3 decimals, through `silent()`; `short_lines` counts all lines. Projector writes `fulfilled_qty` into `lines_json`.
3. `handlers/shortage.py`, after the append; short = all lines with `fulfilled < qty`; h = sha256 of JSON of sorted `[line, item_id]`. The open one: `cur_core_constraint` (`check_name` `requisition_shortage`, `source` check, not Cleared/Withdrawn; `suppress_hash` is its hash).
   No short line: clear it (`fulfilled`). Else in Approved or Scheduled only: same hash, nothing; other hash, clear (`short lines changed`) then raise; none, raise (`suppressed` is fine). In progress raises nothing.
   Raise on the requisition: phase `start`, `blocking`, category `materials`, source `check`, `by_module` `requisitions`, `due_at` = `need_by`, description `requisition is short on <n> lines`.
   Target for the first short line: first `po_cover(by_date=need_by)` row with `open_qty` >= short; else reference `purchase_order`, text `buy <code> <qty> <uom>` (qty without trailing zeros; cut the code to fit 60).
4. Cancel: any `fulfilled_qty` > 0 refuses before writing; else clear an open shortage (`requisition cancelled`). No clear at start or completion (D9).
5. `intent.py` `PAYLOAD_REFS`, `requisitions.MaterialRequisition` only (a new dict, not the shared one mutated): `"Requisition.Fulfilled": (("lines[].picks[].lot_id", "lines[].picks[].location_id", "lines[].picks[].mto_line_id"), ())`.
   This covers a source classed **after** the issue: the pick goes whole, quantities stay (they are the line's facts). The difference then shows; accepted, every shape that hides it rewrites quantities or blanks every pick, which tells too. `item_id` stays (`Raised` already shows it).
6. Docstrings `handlers/work_orders.py` header and `handle_start_work_order`: a start constraint on the work order **or the material requisition** refuses.
7. Demo driver `p2_req1_demo.py`, `P2-REQ1.sh`: clauses 1-6 and 9 (command part), both databases.
8. Lines: `tests/tools/delegation_marks.toml` excluded `FulfilRequisition = "reserved"`; `proposable_exclusions.toml` `"act: issuing stock is a person's act"`; `dev/accept/P2-I4A/S1.py` `check_module_spec` words (+`FulfilRequisition`);
   `dev/accept/P2-I4A/S2.py` near line 170: after the hand `UPDATE ... for_record_id`, `fill_subjects(uow.conn(), [mine])` (`tl_testkit.subjects`; it fails today); `tests/expected/route_order.txt` and the `+ 1` in `test_api_proposals.py`.

## Refusal texts (positions and counts only)
`fulfilling a requisition needs requisitions.fulfil and materials.move` | `only a material requisition takes fulfilment` | `a requisition that is <state> takes no fulfilment` | `nothing is left to fulfil` | `more than 200 issues are needed; name fewer lines or a smaller quantity` |
`a requisition with issued stock cannot be cancelled; complete it` | `line <n>:` + `there is no such line`, `the line is named twice`, `the quantity must be above zero, with at most 3 decimals`, `the quantity is more than is left on the line`, `the item is not one of this project's`, `a consumable is issued against a cost code`, `the cost code is not a cost code of this project`.
Hidden vs missing, equal texts and event counts: requisition (`no record ...`); item, cost code (company, hidden, unknown: one text); hidden cost-code link = none; hidden lot, location, MTO line = not there; hidden PO line = no target. `StartWorkOrder` by the lowest viewer on a restricted IWP = an unknown id (both CWP and IWP).

## Tests (`requisitions/tests/test_fulfil.py`, `test_shortage.py`; stock from `acc_s3.World` with `.project = SCOPE`; each fails without its guard)
- Words: fulfil without move (explicit `materials` grant `viewer`) refused, same for an unknown id; move without fulfil refused; no propose tool.
- FIFO, partial, two lines of one item, own reservation first, other IWP's never, every refusal (nothing written), 200/201 (patch the constant to 2), consumable, company cost code.
- Two threads on both databases: two requisitions on one lot (sum issued = stock, the loser short, no error); one requisition twice at one version (one `StaleVersionError`).
- Stale version; a no-stock call moves the version; API replay with `Idempotency-Key` issues once; no feed card; rebuild equal; no movement has `requisition_id`; no price, value or currency key.
- Shortage: keep, change, waive, clear, cancel, restricted IWP (absent for the lowest), none open after a start.
- Lowest-read rule: lot, location, then PO line restricted before a cleared actor fulfils: not picked, not targeted.
- `tl-core/tests/test_payload_refs_phase2.py`: cases for lot, location, mto_line (hidden pick gone, quantities kept).
- `tests/services/test_req_fulfil_readers.py`, lot reclassified after the issue, one test per path as the lowest reader: `record_history`, `GET /events`, the stream (`tl_api.feed` `visible`), webhook `Dispatcher.render_body`, lake sync. Lot, location, movement event ids and lot key absent. Class rows as `classes` in `materials/tests/test_picks.py` (every record of a type needs a row).

## Allowed paths
`packages/tl-modules/requisitions/{src,tests}/**`, `tl_core/intent.py` (that row), the two tl-core/services tests above, the step 8 files, `dev/demos/{P2-REQ1.sh,p2_req1_demo.py}`, generated files (`just gen` if `just check` asks), `docs/reports/P2-REQ1/S3.md`. A pin test that lists commands and moves: update, list it.
**Not touched:** `packages/tl-modules/models/**`, `tl_core/viewer`, `docs/reference/viewer-contract`, viewer pages of `tl-web` (owner's own work); `packages/tl-web/tests/test_web_imports.py` is never edited; materials and awp source; schema (additive only, and stop first).
No baseline, pin manifest or permission snapshot is refreshed and no `just pins-update`: list what is needed.

## Gates
`just check`; `just gate packages/tl-modules/requisitions/tests packages/tl-core/tests packages/tl-api/tests packages/tl-mcp/tests packages/tl-lake/tests packages/tl-web/tests tests/services tests/tools tests/kit`; `just gate-pg packages/tl-modules/requisitions/tests`; `just pins`; `uv run python dev/accept/P2-I4A/S1.py` and `S2.py`; `bash dev/demos/P2-REQ1.sh` (7, 8, 10 stay red).
## Mutants (sentinel plus 5)
Second word removed; `use_viewer(LOWEST)` removed; `taken` new per line; suppression hash of quantities; one `PAYLOAD_REFS` path dropped.
## Stop and report
`compat --check` fails; the hidden-SQL pin moves; a constraint call refuses (`purchase_order`, phase); a test needs `test_web_imports.py`.
