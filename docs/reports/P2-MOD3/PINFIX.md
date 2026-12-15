# P2-MOD3 PINFIX: stale pins left by the pieces (whole-suite gate)

Deviations: one production line set changed, not only pins: `packages/tl-api/src/tl_api/errors.py` got a row
for `tl_mod_models.snapshot_attach.UploadMissingError` (see 4). No behaviour change for callers other than
the error code of that refusal (see Open).

## Fixes (all from the whole-suite run on `3a6c16952`)

1. `packages/tl-core/tests/test_file_read_callers.py` (`test_only_pinned_callers_open_held_uploads`):
   `PENDING_PINNED` gains `tl_mod_models/snapshot_attach.py: open` as `person`, with the reason in a
   comment (opens the held upload as the person who filed the command; same account and project, kind
   snapshot; `by_module` register and release; S2).
2. `packages/tl-core/tests/test_offline_capture.py` (two tests): `SECTION_4_DRAFTS` gains
   `"models.Viewpoint": {"CreateFromFragment"}` (matches `offline_drafts` in the models `module.py`). The
   oracle then reads `CreateFromFragment` as `draft` at a site and a device; `AttachView` stays
   `not_drafting` (the drafting set does not list it). Both tests pass (42 passed with the callers file).
3. `packages/tl-api/tests/test_api_proposals.py` (tl-api-3) and `test_commands.py` (tl-api-6): the models
   module's command count 5 -> 7 (`CreateFromFragment`, `AttachView`); the proposals test confirmed the 2
   extra (308 against 306) are refused to agents as `agent_must_propose` like the other five.
4. `packages/tl-api/tests/test_error_table.py` (`test_every_service_error_has_its_own_row`): the only
   unmapped class was `UploadMissingError` (a `ModelsRuleError`; one fixed text, no argument). Production
   row added: `s(SnapshotUploadMissingError, "upload_missing", 422)` (a photo's `upload_missing` is 422,
   `UploadMissingError` is a `ModelsRuleError` which already answered 422), plus its no-argument rebuild in
   `exception_for` and in the test's `build()`. `FragmentMalformed` and `FragmentNotAvailable` are not
   `ServiceError`s, so no row.

## Collection mismatch (tl-api-8, xdist "Different tests were collected")

Cause found and reproduced from the log: `test_snapshot_reencode.py::noisy_png` built its bytes with
`os.urandom`, and the "a truncated png" case put those bytes in the parametrised id, so every worker
collected a different id. Fixed with seeded bytes (`random.Random(side).randbytes`); two interpreter runs now
give the same digest. No other test module in `test_api_referrers.py` or `test_snapshot_*.py` builds ids from
a set, dict order or the environment (checked: only this one `parametrize` carries bytes).

## Commands

- `just check`: exit 0 (ruff, types, drift, openapi compat, licences).
- `just gate` on the seven test files above (the four tl-api files, the two tl-core files, and
  `tl-modules/models/tests/test_snapshot_attach.py`): `part 1: exit 0, 797 passed in 490.58s`, gate PASS
  (the 797 include the neighbouring tests of the same directories; it queued behind two other heavy runs).

## Open

- The error code of a refused snapshot attach changes from `models_rule` to `upload_missing` (status stays
  422), as a photo's refusal reads. If the orchestrator wants the old code, drop the row and give the class
  a row-free exemption in the table test instead.
- More failures may arrive from the remaining whole-suite parts (tl-mcp, tl-web, ...), not covered here.
