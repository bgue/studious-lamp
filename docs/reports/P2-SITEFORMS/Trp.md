# P2-SITEFORMS-Trp report

## Deviations (first)
- Two files outside the ticket's Allowed paths got a small test-side fix (rule: provider fixture, see below):
  `tests/confidentiality/test_forms_sources_walk.py` and `tests/confidentiality/test_forms_submission_subject.py`
  (about 8 lines each; both `RequestPermit` fixtures now run under the shipped kinds pack).
- `just check` exits 1 at ONE line only: `tl_schema.compat --check`, Permit.Requested non-additive (permit_type
  removed; permit_kind, kind_package, kind_version added). This is the S2 break; the baseline refresh
  `just compat-update` is owner-held and was not run, and `packages/tl-schema/compat/*` is untouched.
- The gate cannot go green as one run: `packages/tl-api/tests` and `packages/tl-mcp/tests` both hold
  `test_confidentiality_walk.py`, so the tl-mcp directory ran as its own gate. The S2 maxLength test is fixed (below).

## Resolved: S2 product fix, one line (orchestrator-approved deviation)
- `packages/tl-mcp/tests/test_mcp_write_tools.py::test_every_string_the_tools_accept_has_a_length_limit` fails:
  `propose_permit.properties.permit_kind` has no `maxLength`. Cause: `packages/tl-modules/permits/src/tl_mod_permits/tools.py`
  line ~399, the `Field(pattern=KIND_CODE_PATTERN, ...)` of `propose_permit` lacks `max_length=` (add `max_length=MAX_PART`,
  as `list_permits` line 294 has). Applied: `max_length=MAX_PART` added (1 line). The test, test_permit_tools.py and `just pins` (exit 0, 243 passed) pass; generate --check unchanged.

## Cause of the reds found by the Haiku run
Not the rename. S2 made permit kinds package data: a handler or tool reads the kinds from the process provider
(`adopted_kinds`), and a test that requests a permit through a handler or `propose_permit` must have the shipped pack
in force. The permit world does this inside `World.call` only. Fixed test-side with `use_provider(...)`:
- `packages/tl-mcp/tests/test_permit_tools.py`: the `world` fixture yields under `use_provider(made.provider)`; the
  no-allow-row test wraps its `propose` the same way (5 tests were red, all now pass).
- `tests/confidentiality/test_forms_sources_walk.py`: the module `rig` fixture runs under `use_provider(shared_provider())`
  (39 errors, all now pass).
- `tests/confidentiality/test_forms_submission_subject.py`: the `world` fixture does the same (1 red, now passes).
The -n 4 contention was not the cause.

## Results
- `uv run pyright`: 0 errors, 0 warnings, 0 informations.
- `just check`: exit 1, at the compat line only. Before it: ruff check, ruff format, pyright, generate --check, pin manifest,
  `dev/check-pins.sh` all pass. After it (run alone): `tl_api.openapi --check` and `--compat` pass, licences ok.
- Gate A (all ticket paths except tl-mcp, incl. all test_forms_* and test_twin_walk): 1 failed, 350 passed, 4 xfailed in 901 s;
  the one failure (`test_other_link_columns_refuse_a_submission`) was then fixed and re-run alone: 4 passed.
- Gate B (`packages/tl-mcp/tests`): 1 failed, 761 passed, 1 skipped in 1084 s; the 1 was the S2 maxLength finding, now fixed and re-run alone (with test_permit_tools.py): 31 passed.
- `just pins`: exit 0, 19 entries, gate PASS (243 passed); twin walk passes at the expected api count (1293).
  Note: hidden-sql headroom 1579 < 2500 (WARN, pre-existing, not from this ticket).
- Step 8 `rg` for `permit_type|types_table|load_types|PERMIT_TYPES`: only S2's negative assertions remain (test_permit_commands.py, test_form_source.py, test_permits_schema.py).
- Expectations moved: `test_t_shows_the_next_type_only` 2 -> 1 (first kind is confined_space, code order); added
  `test_t_cycles_the_kinds_of_the_unfiltered_rows`, `test_the_list_filters_by_kind`, and a `permit_kind="hot_work"` list assertion in the MCP test.
- No snapshot changed. No baseline or allow-list touched.

## Candidate learning
A test that reaches a permit handler or MCP tool outside `World.call` needs `use_provider(world.provider)`; a fixture is the place.
