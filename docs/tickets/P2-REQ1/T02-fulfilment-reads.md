# P2-REQ1 T02: fulfilment reads (view, API, TUI, web, CLI, MCP), demo clause 10   kind: piece   review: full   tier: builder

Base `p2/register`, branch `p2/register-req1-t02`, worktree `/home/user/wt/register-req1-t02`. Gate A-REQ1-3.
A builder piece, not a ticket: it adds to a public API body and every surface, and it filters hidden records.
Read: `tl_mod_requisitions/{views.py,handlers/fulfil.py,handlers/shortage.py}`; `tl_mod_materials/{api.py,picks.py}` (`item_facts`) and `views.py` (`locations_tree`); `tl_core/services/queries.py` `record_history`; `tl_tui/{requisition_text.py,receipt_text.py}`; skill `tui-layout`; `tests/services/test_req_fulfil_readers.py`.

## Build
1. `tl_mod_requisitions/views.py`, frozen dataclasses and three functions, `viewer` keyword-only, default `confidentiality.LOWEST`:
   ```python
   FulfilmentLine(line: int, item: str, uom: str, asked: str, issued: str, short: str)
   FulfilmentPick(line: int, lot: str, location: str, qty: str)
   Fulfilment(lines: list[FulfilmentLine], picks: list[FulfilmentPick], shortage: str | None)
   quantity_text(value: str | Decimal) -> str          # format(Decimal(value).normalize(), "f"): "4", "2.5", "10"
   shortage_key(conn, scope, requisition_id, *, viewer=LOWEST) -> str | None
   fulfilment(uow: UnitOfWork, detail: RequisitionDetail, *, viewer=LOWEST) -> Fulfilment | None
   ```
   `RequisitionDetail` gains `fulfilment: Fulfilment | None = None`. `requisition_detail` (it takes only `conn`) does not fill it; each caller does, with `dataclasses.replace`, in the same unit of work and with the same viewer.
2. `fulfilment`: `None` unless `detail.row.kind` is material. Call it only with a `detail` that `requisition_detail` returned for this viewer.
   - Lines from `detail.fields["lines_json"]`, numbered from 1: `asked` = `qty`, `issued` = `fulfilled_qty`, `short` = asked minus issued (`Decimal`), all through `quantity_text`; `uom` is the line's.
   - `item`: the code from `item_facts(conn, scope, ids)` under `confidentiality.use_viewer(viewer)`; no entry: `NOT_AVAILABLE` of `tl_core.intent` ("not available"). Line, quantities and UOM stay.
   - `picks`: **only** from `record_history(uow, detail.row.id)` under `use_viewer(viewer)` (that is `redact_for_viewer`), events of type `REQUISITION_FULFILLED` in history order, each payload line's `picks`. Never from a movement or stock row, never from `uow.ledger.read_stream`.
   - Lot key: `cur_core_record.key` for ids not in `confidentiality.hidden_among(conn, ids, viewer)`. Location code: `tl_mod_materials.views.locations_tree(conn, scope, viewer=viewer)`. A pick whose lot or location has no name is dropped.
   - No count of dropped picks, no "n hidden" note, no `movement_event_id`, no `mto_line_id`, no id of any kind. Line quantities may then exceed the sum of the picks (STATE D11).
   - **Ids of hidden records leave the detail too** (orchestrator, 2026-12-27; AGENTS.md allows no exception): `requisition_detail` puts null for every record id in `fields`
     that is in `hidden_among(conn, ids, viewer)`: in each entry of `lines_json` (item, cost code, MTO line, PO line, whichever the line holds) and the plain id columns (`from_location_id` and its like). Quantities, UOM and line numbers stay.
     The field keeps its type for a reader (text stays text). `fulfilment` then answers "not available" for that item. History is redacted elsewhere: if `Requisition.Raised` or `Edited` still names a hidden id from its lines, report it, `intent.py` is C1's.
3. `shortage_key`: `list_constraints(conn, scope, subject_id=requisition_id, viewer=viewer)`, the first with `check_name == SHORTAGE_CHECK` and state not Cleared or Withdrawn; else `None`.
4. API `routes/requisitions.py`: `RequisitionDetailBody.fulfilment: Fulfilment | None = None`, filled in `get_requisition` with `current_viewer()`. Same in `tl_tui/embedded.py` `get_requisition` and `tl_mcp/requisition_tools.py` `get_requisition_impl`. No new route, tool or word. Then `just gen` (openapi; additive; no baseline).
5. `tl_tui/requisition_text.py` `req_page` (panel, record screen and web panel use it): section "Fulfilment", table `Line, Item, Qty, Fulfilled, Short, UOM` (`TableRow`, as `receipt_text._lines_section`), a `Shortage` property only when there is a key; section "Picks", table `Line, Lot, Location, Qty`, left out when empty. `lines_json` no longer shows in the Detail section (it stays in the API `fields`).
6. CLI `tl_cli/req_read.py` `req_show`: no raw `lines_json`; for material, after the fields: `line <n>  <item>  qty <asked> <uom>  fulfilled <issued>  short <short>`, then `pick <n>  <lot>  <location>  <qty>`, then `shortage <key>` when there is one.
7. Demo clause 10: `dev/demos/p2_req1_demo.py` `def rebuild() -> str`, added to `CLAUSES["rebuild"]`: fulfil in part; record fulfilled quantities, stock and constraints; `rebuild_projections` (`tl_adapters.db`); the same again; API body, `tl req show` output and `plain_lines(req_page(body, panel=True), width=170)` show the same lines, picks and shortage key. Only append to the driver; `P2-REQ1.sh` header line "Built" moves.

## Tests (by name)
- `requisitions/tests/test_fulfilment_view.py` (new, parity fixtures as `test_fulfil.py`): `test_a_requested_requisition_shows_every_line_short`; `test_a_partial_fulfil_shows_issued_short_picks_and_the_shortage_key`; `test_two_fulfils_list_their_picks_in_order`; `test_a_labour_requisition_has_no_fulfilment`; `test_a_hidden_lot_drops_its_pick_and_no_count_says_so`; `test_a_hidden_location_drops_its_pick`; `test_a_hidden_item_reads_not_available_and_keeps_its_quantities`; `test_a_hidden_shortage_has_no_key`; `test_the_detail_holds_no_id_of_a_hidden_item_cost_code_or_location` (whole API-shaped body searched for each id).
  Hidden tests use `fulfil_world.restrict` (one call per database) and compare with `cf.LOWEST`; a cleared viewer sees all (positive control).
- `tl-api/tests/test_api_requisitions.py::test_the_detail_carries_fulfilment_for_material_only`
- `tl-cli/tests/test_req_read.py::test_req_show_material_prints_fulfilment_lines_and_no_json`
- `tl-tui/tests/test_requisition_text.py::test_the_panel_shows_fulfilment_lines_and_picks`, `::test_the_fulfilment_table_passes_lint_at_80_and_170` (`layout.lint`)
- `tl-web/tests/test_web_requisition_log.py::test_the_panel_shows_the_fulfilment_lines`
- `tl-mcp/tests/test_requisition_tools.py::test_get_requisition_carries_fulfilment`

## Allowed paths
`views.py`, `routes/requisitions.py`, `embedded.py`, `requisition_text.py`, `req_read.py`, `requisition_tools.py`, the demo two files, `docs/reference/openapi.json` (generated), the tests named, `packages/tl-testkit/src/tl_testkit/tui/fakes_requisitions.py`, `docs/reports/P2-REQ1/T02.md`. A test that pinned `lines_json` on a surface: update it, keep the API pin, list it.
**Not touched:** `packages/tl-modules/models/**`, `tl_core/viewer`, `docs/reference/viewer-contract`, viewer pages of `tl-web`; `test_web_imports.py`; `intent.py`, handlers, projectors. No baseline, pin manifest or permission snapshot refreshed; list what is needed.

## Gates
`just check`; `just gate packages/tl-modules/requisitions/tests packages/tl-api/tests packages/tl-cli/tests packages/tl-tui/tests packages/tl-web/tests packages/tl-mcp/tests tests/services`; `just gate-pg packages/tl-modules/requisitions/tests`; `just pins`; `CLAUSES="1 10" bash dev/demos/P2-REQ1.sh`; `just demo P2-I4` once.
## Stop and report
`record_history` does not redact a pick; a surface cannot fill the field without a new public function in materials; `just check` says the openapi change is not additive.
