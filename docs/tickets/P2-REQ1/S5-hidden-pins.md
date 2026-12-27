# P2-REQ1 S5: hidden equals missing for a fulfilled requisition; demo clause 8   kind: piece   review: full   tier: builder

Base `p2/register` with T02, T03 and C1 merged, branch `p2/register-req1-s5`, worktree `/home/user/wt/register-req1-s5`. Production code: step 0 only.
Read: `tests/confidentiality/test_rt1_walk.py` (walk shape), `tl_mod_assign/walk_world.py` (`Answer`, `answer_of_response`, `answer_of_error`, `assert_hidden_equals_missing`, `MISSING_KEY`), `tl_testkit/requisitions/fulfil_world.py`, `tests/services/test_req_fulfil_readers.py`.

## Already proven; do not repeat
- `requisitions/tests/test_fulfil.py`: both words, also for an unknown id; `test_a_requisition_of_a_restricted_work_package_is_as_unknown` (handlers); `test_stock_a_reader_could_not_see_is_not_there`; `test_no_feed_card_no_money_and_a_rebuild_agrees` (no `requisition_id` in payloads or movement rows).
- `test_shortage.py`: `test_a_hidden_po_line_is_no_target`, `test_a_restricted_iwps_shortage_is_absent_for_the_lowest_viewer` (view functions).
- `test_readiness_requisitions.py`: restricted PO line, lot, IWP holds; `test_what_is_stored_for_a_restricted_iwp_is_hidden_from_the_lowest_viewer`.
- `tests/services/test_req_fulfil_readers.py`: a lot classed after issue, on the requisition's history, `/events`, stream, webhook body, lake.
- `tl-core/tests/test_payload_refs_phase2.py`; C1's `tests/property/test_feed_subject_cards.py`.

## Step 0: the history names no hidden id (from the T02 review, probed as the lowest reader)
`tl_core/intent.py` `PAYLOAD_REFS`, the three material rows: `Requisition.Raised` `from_location_id`, `lines[].item_id`, `lines[].cost_code_id`; `Requisition.Revised` `changes.from_location_id[0|1]`, `changes.lines[0|1][].item_id`, `changes.lines[0|1][].cost_code_id`;
`Requisition.Fulfilled` `lines[].item_id`. The id reads null; the line itself and its quantities stay (T02 shows "not available" for the same line), so the "drop the whole item" rule of a path that ends in `[]` does not fit here: extend the path language by the smallest step (say how in the module comment),
with the old rows unchanged. Every other row of the dict keeps its result (its tests stay as they are). A case for each path in `tl-core/tests/test_payload_refs_phase2.py`; readers: history, `/events`, stream, webhook body, lake, MCP.
Then T02's read-out of the same requisition is unchanged for a cleared reader. Stop when a required key of a reader (projector, lake silver, history text) breaks on null. Mutants: one path dropped; the line dropped whole.

## Build
`tests/confidentiality/test_req_fulfil_walk.py` (new). Fixture: `World.people()`, `editions()`, `world.person("dora", ("user", "document_controller"))`; two IWPs made by the awp world (`AwpWorld(db).iwp(...)`, as `test_readiness_requisitions.py` does), one to be restricted; a `Yard`; one requisition per IWP, asked above stock, approved, scheduled, fulfilled by the cleared viewer; readiness evaluated for both; then `restrict(world, monkeypatch, ["awp.IWP"], iwp)`. HTTP readers `{"user": "rob", "controller": "dora", "admin": "ada", "agent": "bot"}` through `Harness.build(..., target=db)`; `system` on view functions. Hidden for user and agent; controller, admin, system read it (positive control in the same test).

Tests (by name):
1. `test_the_requisition_route_answers_hidden_as_missing` (status, text, after swapping key)
2. `test_the_requisition_list_counts_no_hidden_one`
3. `test_tl_req_show_and_fulfil_answer_hidden_as_missing` (CliRunner, `--actor user:rob`; event count unchanged)
4. `test_mcp_get_requisition_answers_hidden_as_missing` (`McpHarness.build(root, target=db)`)
5. `test_the_constraint_routes_list_and_count_no_hidden_shortage` (`/projects/P123/constraints`, `/groups`, `/{key}`)
6. `test_the_lot_history_names_no_requisition` (`GET /events?record_id=<lot>` as rob: no requisition id or key; the movement is there)
7. `test_the_webhook_body_of_a_movement_names_no_requisition` (every StockLot event of the fulfil, `Dispatcher.render_body` as in the readers test)
8. `test_the_movement_log_and_its_csv_name_no_requisition` (`GET /projects/P123/materials/movements`; `build_report(..., "movement_log")` then `to_csv`)
9. `test_readiness_of_a_restricted_iwp_answers_as_missing` (`GET /projects/P123/awp/iwps/{number}/readiness`, `tl awp readiness show`)
10. `test_the_open_iwps_readiness_names_nothing_of_the_restricted_one`
11. `test_the_feed_shows_nothing_of_the_hidden_requisition` (`GET /feed` as rob; fulfil, shortage)

Demo: `dev/demos/p2_req1_demo.py` `def hidden() -> str` in `CLAUSES["hidden"]`. No command classes a record: the driver installs a test-only class source (a table and `cf.confidential_sources`, restored in `finally`), as `restrict` does without pytest. It shows: fulfil of the restricted key and of an unknown key give one text; no constraint listed or counted; lot history, webhook body, movement CSV hold no requisition id; the IWP readiness answers missing. Append only.

## Mutants (sentinel plus 5; each must turn a test of this file red; restore after)
`requisition_detail` ignores `viewer`; the constraint list drops its subject filter; fulfil posts `requisition_id` on a `PostedMovement`; `redact_for_viewer` returns events unchanged; `tl req fulfil` looks the key up with the system viewer.

## Allowed paths
`tl_core/intent.py` and its test (step 0), the new test, the two demo files, `docs/reports/P2-REQ1/S5.md`.
**Not touched:** all other production code; `packages/tl-modules/models/**`, `tl_core/viewer`, `docs/reference/viewer-contract`, viewer pages of `tl-web`; `test_web_imports.py`. No baseline, pin manifest or permission snapshot refreshed.

## Gates
`just check`; `just gate tests/confidentiality tests/services packages/tl-modules/requisitions/tests`; `just gate-pg packages/tl-modules/requisitions/tests tests/confidentiality`; `CLAUSES="8" bash dev/demos/P2-REQ1.sh`.
## Stop and report
Any red walk test is a leak or a wrong spec: report `F<n>` with file:line, fix nothing, never widen a viewer. Known and not a finding: one fulfil's movements share a correlation id and a time; an MTO-reservation issue carries its line's `iwp_id` (redacted for a hidden IWP).
