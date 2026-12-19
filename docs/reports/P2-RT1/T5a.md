# Report — P2-RT1-T5a

Branch: `p2/rt1-t5a-demo-seed`   Commit(s): `7fe609f9f` (code and tests, D37), then this report commit (`git log -2`)

## Deviations
(1) Resolved by the merge of p2/rt1 (69192cbb9): the ruff format failure on `packages/tl-web/tests/walk.py` was fixed there, and `just check` exits 0 on this branch.
(2) D37 applied: the section creates its two concrete scope items (commodity `concrete`, unit `m3`, qty 12, 8.0 h, by `lhartmann`, on TODAY - 14) when P200 has fewer than two. The no-item line is then unreachable in a real run; its test uses a stub world with the creator patched out.
(3) The ticket's "a run without awp concrete items" test became that stub test (follows from (2)).
(4) The ledger-hash test skips `core.%` and `engineering.%` streams: they carry wall-clock `recorded_at` from sections before this one and differ between identical runs (pre-existing). Route, assign, awp, quality and schemareg events match across runs.
(5) The trailer on 7fe609f9f and 1c7b983d6 differs from the ticket text; accepted.
(6) No count pin moved; all family files pass unchanged. Access words are not asserted in the seed test: handlers run through World.run (D37 ruling); the outcomes (Published, Accepted for user:pnair) show the handlers ran.

## Changed files
- `dev/seed/demo_project/route.py` — section; this step adds `_concrete_items`, `_create_items` (D37) and the top-up in `build`
- `tests/tools/test_demo_project_route.py` (new) — 9 tests
- `dev/seed/demo_project/registry.py`, `__init__.py` — one line each (from `226cff639`, unchanged here)
- `docs/reports/P2-RT1/T5a.md` — this report

## Commands and output
```
$ uv run python -m dev.seed.demo_project --db <scratch>/a.db --sections core,engineering,awp,constraints,requisitions,route
route                  8       32      0.8     (2 scope items, package, 2 travelers, 2 inspections, 1 assignment)
$ just gate tests/tools/test_demo_project_route.py tests/tools/test_demo_project.py tests/tools/test_demo_project_models.py tests/tools/test_demo_project_progress.py tests/tools/test_demo_project_inspections.py tests/tools/test_demo_project_scaffold.py
part 1: exit 0, 47 passed in 719.76s (0:11:59)
gate: PASS
$ just gate tests/tools/test_demo_project_{anchors,awp,constraints,forms,materials,permits,quality,release,requisitions,schedule,weekly}.py
part 1: exit 0, 84 passed in 938.10s (0:15:38)
gate: PASS
$ just check   (before the p2/rt1 merge)
ruff check .                  All checks passed!
ruff format --check .         1 file would be reformatted: packages/tl-web/tests/walk.py:395 (pre-existing, not touched)
pyright                       0 errors, 0 warnings, 0 informations
tl_schema.generate --check    generated files are up to date (1167 files)
gen_pin_manifest.py --check   exit 0
```
`just check` exited 1 only at the `walk.py` format step before the p2/rt1 merge (deviation 1); it exits 0 on this branch now. Earlier E501 in the route docstring was fixed before the final run.

## Tests added
- `tests/tools/test_demo_project_route.py` — package published; two travelers on the two lowest-key concrete items; six route steps and a hold inspection each; one Accepted assignment for `user:pnair` with lines `embeds`, `formwork`, `rebar`; second traveler has none; no `Step.*` event; same-run hash (deviation 4); `ORDER` position; no-item line through a stub world

## Learnings (proposed)
- Wall-clock `recorded_at` in `core` accounts and `engineering` codes means a demo whole-ledger hash must exclude those streams.
- `ruff format --check .` fails on `packages/tl-web/tests/walk.py` at the marker comments; any ticket adding rows under those markers meets it.

## Open questions / Blocked
none; accepted: the no-item line is reachable only through the stub test (D37).
