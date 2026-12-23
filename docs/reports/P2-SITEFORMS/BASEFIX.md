# P2-SITEFORMS-BASEFIX: red tests on the p2/siteforms base

Deviations: none. Test files only; no production code, no baseline refresh, no dependency.

## Causes and fixes
- `packages/tl-cli/tests/test_cli_permit_write.py` (11 red, "that permit kind is not in force for this
  project"): permit kinds are package data (ADR-0081, S2). The `cli` fixture built the permits world but
  ran the CLI with no schema provider, so the shipped pack `co.throughline.permits@1.0.0` was not in
  force. Fix as in `packages/tl-mcp/tests/test_permit_tools.py`: the fixture yields inside
  `use_provider(world.provider)`. The assertions are unchanged.
- `tests/tools/test_demo_project_models.py` and `test_demo_project_route.py` (1 red each): a different
  cause, not the pack move. Both pinned the demo roster tail as `ORDER[-2:] == ("models", "channel")`;
  S6 added the `siteforms` section after `channel` (`tests/tools/test_demo_project_siteforms.py` already
  asserts `ORDER[-1] == "siteforms"`). Both now assert `ORDER[-3:] == ("models", "channel", "siteforms")`,
  which is as strict as before.

## Reproduced and gated
Reproduced on the base before the fix (permit write: first test, same message; models test: the
`ORDER` assertion shown above). After the fix: the three files pass (16 and 19 tests).
- `just gate packages/tl-cli/tests`: PASS, 1589 passed (55m46s).
- `just gate tests/tools`: PASS, 306 passed (32m47s).
- `just gate packages/tl-testkit packages/tl-modules/permits/tests`: PASS, 451 passed.
No other red on the base in these four areas.

## Notes
`just check`: red only at `tl_schema.compat --check`, as expected (see the result in the hand-off).
Candidate learning: when a section is appended to the demo roster, grep `ORDER[-` in `tests/tools`
(two tests pinned the tail and the S6 gate did not cover `tests/tools`).
