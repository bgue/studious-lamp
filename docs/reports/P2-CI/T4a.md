# Report — P2-CI-T4a

Branch: `p2/ci-t4a-plan-fit`   Commit(s): `P2-CI-T4a: plan fit, 20 slots, heaviest shard first, step from the estimate` (one commit)
Owner review PENDING (`.github/*`, `dev/*.sh`, `dev/tests`). Not merged, not pushed.

## Deviations
Orchestrator answer applied: `test_ci_shards.py` line 323 (other shards' timeout 50) now asserts `step + 8`, `step = min(92, max(42, ceil(seconds/40)))`. Changed assertions, before → after:
- `test_the_slow_file_is_a_part_of_its_own_with_a_job_timeout_that_fits`: `all(sh["timeout"] == 50 ...)` → per other shard `sh["timeout"] == step + 8`, step as above.
- `test_suite_jobs_have_postgres_and_require_postgres`: `max-parallel == 16` → `== 20` (ticket item 6).
- tl-tui measured test: fixture `tmp_path` file (tl-tui-1..4 = 310/310/309/309, other rows from the seed); `_measured_shards` takes the path. Intent kept.
- The 100/92 pins for the two long parts are unchanged. Nothing deleted or loosened.
Also: one header line in `dev/ci-shards.sh` (`<b>` row rule); the tl-tui test comment is wrapped for lint (E501).
`ci.yml` step rule is `min(92, max(42, ceil(s/40)))`, equal to the ticket's `max(base, ceil(1.5 s/60))` capped at 92.

## Changed files
- `.github/workflows/ci.yml` — `max-parallel: 20` + slots comment; plan `dev/ci-shards.sh 20`; gate step `STEP_TIMEOUT`, `deadline`, `TL_GATE_PART_CAP="$left"`
- `dev/ci-shards.sh` — heaviest-first output, ids `shard-1..n`; step rule; `<b>` row shared over `<b>-N`
- `dev/tests/test_ci_shards.py` — the edits above
- `dev/tests/test_ci_fit.py` (new) — 8 tests on `tmp_path` files
- `dev/demos/p2_ci/t4a.sh` (new) — ROW clauses, `PASS T4a`
- `docs/reports/P2-CI/T4a.md` — this report

## Commands and output
```
$ uv run pytest dev/tests/test_ci_fit.py dev/tests/test_ci_shards.py dev/tests/test_ci_workflow.py dev/tests/test_ci_weights.py -q
58 passed in 18.58s
$ bash dev/demos/p2_ci/t4a.sh
ROW max-parallel | 16 | 20
ROW shards | 41 | 20
ROW first shard estimate (s) | 5160 | 2187
ROW list-scheduled wall at the committed weights (min) | 56.0 | 36.5
PASS T4a
$ just check        (background; run 1 failed on E501 at test_ci_shards.py:323, fixed; run 2 below)
ruff ok · ruff format ok (3612 files) · pyright · generate --check up to date · check-pins · check_licences
licences ok
exit=0
$ just gate dev/tests
part 1: exit 0, 398 passed in 260.25s (0:04:20)
gate: PASS
exit=0
```

## Tests added
- `dev/tests/test_ci_fit.py::test_shards_print_heaviest_first_with_ids_renumbered` — order, ids `shard-1..n`
- `dev/tests/test_ci_fit.py::test_shard_count_argument_keeps_heaviest_first` — `ci-shards.sh 20`
- `dev/tests/test_ci_fit.py::test_a_shard_of_2000_seconds_gets_step_50_and_job_58`
- `dev/tests/test_ci_fit.py::test_a_shard_of_600_seconds_gets_the_floor_42_and_job_50`
- `dev/tests/test_ci_fit.py::test_the_step_is_capped_at_92_and_the_job_at_100` — 4000 s
- `dev/tests/test_ci_fit.py::test_an_estimated_row_gets_the_long_timeout` — `e` row → 92/100
- `dev/tests/test_ci_fit.py::test_a_directory_row_is_shared_over_its_chunks` — `<b>` row over `<b>-1..4`
- `dev/tests/test_ci_fit.py::test_the_plan_job_passes_20_slots_and_the_gate_step_gives_parts_their_time`

## Learnings (proposed)
- Mod-channel, mod-assign, mod-route, tests-golden and tests-ext_demo have no seed row, so they take the absent rule (92/100). T4b should add rows.
- The absent rule cannot be tested in isolation: any single-shard layout holds a long part, so the test would pass for the wrong reason.
- The base `p2/ci` script has no measured path, so the demo's base column is the baseline x3.4 plan (41 shards), not the 22 of hosted run 1.
- In a worktree `.git` is a file, so `> .git/x.log` fails with "Not a directory". Logs go to the scratchpad.

## Open questions / Blocked
none. The handback brief says "ending 30" without a defined meaning; not acted on.
