# Report: P2-SITEFORMS-T0c

Branch: `p2/siteforms-t0c`   Commit: see `git log -1` (commit `P2-SITEFORMS-T0c: ...`)

## Deviations
1. `dev/demos/P2-SITEFORMS.sh`: added `tl() { quiet uv run tl "$@"; }` (as P2-FORMS.sh does). Without it the `as` helper fails with `tl: command not found` under `just` (no `.venv/bin` on PATH); this was red before clause 1.
2. Header line of clause 1 only changed ("the administrator publishes it"); the clause 1 `step` line has no "a controller publishes it" text, so it is unchanged.
3. `just check` is RED on this branch head, not caused by this diff: `uv run pyright` reports 12 errors in `packages/tl-tui` and `packages/tl-testkit` (missing `tl_mod_permits.types_table`, `permit_type` vs `permit_kind`); `uv run python -m tl_schema.compat --check` reports non-additive `Permit.Requested v1` change (commit 5f62c54de). Both are outside Allowed paths; not fixed. Every other `just check` line passes (ruff, format, generate, pins, openapi, licences).
4. Step 7 (`TL_DEMO_BACKENDS=sqlite just demo P2-FORMS`) was run and is RED: see Blocked.

## Commands and output
- `just gate tests/tools/test_demo_p2_siteforms_script.py tests/tools/test_demo_p2_field_world.py dev/tests` -> `part 1: exit 0, 374 passed`; `gate: PASS`
- `CLAUSES="3 4 8" TL_DEMO_BACKENDS=sqlite just demo P2-SITEFORMS` -> last lines: `PASS clause 8: pnair and lchen, not asked for daily-prestart, read one answer with no sign of it` / `[sqlite] clauses of 3 4 8 run in 230 s` / `P2-SITEFORMS demo: all clauses passed on sqlite (3 4 8; 230 s)`
- `CLAUSES="1 2 9" TL_DEMO_BACKENDS=sqlite just demo P2-SITEFORMS` -> last lines: `PASS clause 9: a restricted template cannot list message; for the web only it publishes` / `[sqlite] clauses of 1 2 9 run in 273 s` / `P2-SITEFORMS demo: all clauses passed on sqlite (1 2 9; 273 s)`
- Not run: the Postgres backend (orchestrator's tranche run).

## Tests added
- `tests/tools/test_demo_p2_siteforms_script.py::test_the_script_exports_every_name_the_world_reads`
- `tests/tools/test_demo_p2_siteforms_script.py::test_no_driver_publishes_a_company_template_as_the_controller`
No existing expectation was pinned to a changed line.

## Learnings (proposed)
- `just` does not put `.venv/bin` on PATH: any demo that calls `tl` by name needs the `tl()` wrapper. P2-FIELD.sh has the same `as` helper without it.

## Open questions / Blocked
- Step 7, `P2-FORMS` clause 1 is red: `form publish schema/fixtures/forms/templates/toolbox-talk.yaml` -> `error: that form code belongs to another template` (`packages/tl-modules/forms/src/tl_mod_forms/handlers/template.py:119`). The seeded ledger already publishes `toolbox-talk` (`dev/seed/demo_project/forms.py:86`). Fix needs a fixture or seed change (outside Allowed paths) or a driver rename of the form code; not done. Owner/orchestrator decision needed.
- Escalate: `just check` red (deviation 3) needs an orchestrator fix on the branch head.
