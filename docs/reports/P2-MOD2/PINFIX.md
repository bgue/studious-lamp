# Report: P2-MOD2-PINFIX

## Deviations
None outside scope. Three test files edited, no source, no schema, no pin that was not failing. The slice is orchestrator-written (no spec file); the whole-suite gate on `p2/mod2` found three pins S4 should have moved. Branch `p2/mod2-pinfix` (from `p2/mod2` at 146144999).

## Pins moved, each to the true new state

1. `packages/tl-api/tests/test_module_hooks_api.py::test_the_route_set_is_the_old_set_plus_the_requisitions_command_routes`.
   S4 mounts `tl_api.routes.viewer_bytes.router` (ADR-0033 decision 4): `OPTIONS` and `GET,HEAD` on `/viewer-bytes/{token:path}`, outside `/web`, so `route_lines` lists them. New set `VIEWER_BYTES_ROUTES` (2 lines), added to the expected difference and to the count. S7's `GET /records/{record_id}/locations` was not missing: the test compares against `expected/route_order.txt` (the old set), which already holds it (line 31), so the difference never contains it. The relative-order test passes unchanged. The route is `include_in_schema=False`, so the OpenAPI baseline does not move (S4 report).
2. `packages/tl-core/tests/test_file_read_callers.py::test_only_pinned_callers_read_stored_file_bytes`.
   The new reader is `tl_api/routes/viewer_bytes.py` (`_plan`: `service.open_file(uow, scope, file_id, actor=viewer.actor)`). Classified `person`. Reason from the code: it reads inside `use_viewer(viewer_for(principal))`, the viewer of the account that was issued the token (S4: the issuing account, not system), after `may_view_models` and the class filter are run again at redemption. A `job` is a system read of the company's own file, which this is not. The token is a bearer URL, but the access it carries is the issuing person's, so it is a person path. The `PINNED` docstring gained the clause "or the redemption of a signed URL that person was issued, read again under that person's own access". The test's check and message are unchanged.
   Decision 7 (the metadata-free copy): it applies to paths that send a file outside the company (guest link, transmittal, webhook, export, email) and to the `photo` slot (EXIF). The viewer origin is the company's own origin (`viewer.origin`, set by the company, ADR-0033 decision 5), the bytes are model files of document revisions (the `stored` mode), and the reader is the signed-in person's own browser frame. So it does not apply here. The sibling test `test_outbound_paths_do_not_import_the_file_layer` still holds and is unchanged. Not blocked: the classification was clear from code and ADR.
3. `packages/tl-core/tests/test_viewer_origin.py::test_the_five_viewer_rows_and_no_other`.
   S4 added `viewer.bytes_ttl_seconds` and `viewer.bytes_max_size` to `schema/settings/platform.yaml` (S4 report, ADR-0033 settings row). The expected `viewer.*` set now has seven keys, with a comment naming S4; the old line `assert not [k for k in rows if k.startswith("viewer.bytes_")]` is removed because it asserted the opposite of the new truth (the set equality still forbids any eighth). Renamed `test_the_seven_viewer_rows_and_no_other` (only reference was its own def; older reports name the old title and are history). Row types, bounds and scopes of the two rows are pinned by `tests/settings/test_phase2_keys.py` (S4 moved it), not duplicated here.

## Consistency checks (not changed)
- `settings_keys`: `tests/pins/manifest.json` is 68 (S4 moved 66 to 68); all `pin("settings_keys")` users read it; `test_manifest.py` ties it to `len(definitions())`; `test_settings_definitions.py` and `test_phase2_keys.py` already list the two rows.
- `git grep "viewer-bytes\|viewer.bytes"` over tests: only S4's own tests, the S4-moved pins above, `test_packet.py` and `fakeviewer.mjs` (a literal example URL, no route claim), and `test_pane_off.py` (a test name). No other stale pin found.

## Commands
```
just check                      -> exit 0 (ruff, pyright, pins, openapi compat, licences ok)
just gate <the three files + test_phase2_keys + test_manifest>   -> part 1: exit 0, 190 passed in 17.61s, gate: PASS
```
Mutation: not required for this slice.
