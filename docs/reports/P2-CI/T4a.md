# Report — P2-CI-T4a

Branch: `p2/ci-t4a-plan-fit`   Commit(s): `e4df265a5` (ticket) + review-fix commit `P2-CI-T4a: fix the no-file path, absent-row test, longp comment`
Owner review PENDING (`.github/*`, `dev/*.sh`, `dev/tests`). Not merged, not pushed.

## Deviations
none outside scope. Review-fix round: `dev/ci-shards.sh` hoists `declare -A dur estimated longp` above the durations `if` (F1); F3 comment on `longp[$p]=1`. Nothing else in the script changed. Round-1 deviations (`test_ci_shards.py` step+8 assertions, `max-parallel` 16→20, tl-tui fixture) stand as in the ticket commit.

## Changed files
- `dev/ci-shards.sh` — `declare -A dur estimated longp` hoisted (one line); F3 comment at `longp[$p]=1`
- `dev/tests/test_ci_fit.py` — two tests added (F1, F2); line lengths fixed (ruff E501 failed `just check` run 1)
- `docs/reports/P2-CI/T4a.md` — this report, refreshed

## Fixes
- F1: before `TL_CI_MEASURED=/nonexistent TL_CI_DURATIONS=/nonexistent bash dev/ci-shards.sh 3` → `line 162: tl: unbound variable`, exit 1. After: exit 0, 3 shards, every part once.
- F2: feasible. `ci-shards.sh` has no parts override (`TL_CI_PARTS_CMD` exists only in `dev/ci-durations.sh`), so the test copies the script into a tmp tree with a fake two-part `dev/gate.sh`. Measured file `tl-a 2000 h`, `tl-b` has no row, so it weighs 1 file x S = 2000 s. Overhead 0, budget 1: one shard each. `tl-a` gets step 50 / job 58; `tl-b` gets 92 / 100, so the absent rule is what fires (no `long_parts` entry is involved).
- F3: comment states the choice: a chunk that takes a shared whole-part row also gets 92/100, on purpose (conservative).
- Demo base column moved: `p2/ci` is now at `df1d3d52f` (T4b split of test directories, `50df02c03`). Base is 42 shards / 52.3 min (previous report: 41 / 56.0). The new-plan column is unchanged.

## Commands and output
```
$ uv run pytest dev/tests/test_ci_fit.py dev/tests/test_ci_shards.py dev/tests/test_ci_workflow.py dev/tests/test_ci_weights.py -q
60 passed in 17.66s
$ bash dev/demos/p2_ci/t4a.sh
ROW max-parallel | 16 | 20
ROW shards | 42 | 20
ROW first shard estimate (s) | 5160 | 2187
ROW list-scheduled wall at the committed weights (min) | 52.3 | 36.5
PASS T4a
exit=0
$ just check        (background; run 1 failed on E501 in the new tests, fixed; run 2:)
ruff check: All checks passed! · ruff format: 3612 files already formatted · pyright: 0 errors
generated files are up to date (1207 files) · check-pins · openapi --compat · licences ok
exit=0
$ just gate dev/tests
part 1: exit 0, 400 passed in 265.80s (0:04:25)
gate: no memory cap (systemd-run unavailable)
gate: PASS
exit=0
```

## Tests added
- `dev/tests/test_ci_fit.py::test_no_durations_file_plans_every_part_once` — F1, file-count path, 3 shards, each part once
- `dev/tests/test_ci_fit.py::test_a_part_with_no_row_gets_the_long_timeout_and_its_neighbours_do_not` — F2, tmp copy of the script, 50/58 vs 92/100
- Earlier (ticket commit): 8 tests in `test_ci_fit.py`, edits in `test_ci_shards.py`

## Learnings (proposed)
- An array declared inside an `if` and read on the other branch passes under `set -u` only when the branch runs. The no-file path had no test until now; every path of `ci-shards.sh` should have one.
- The demo's base column is computed from the live `p2/ci` head, so its numbers drift when the base moves. Quote the base SHA with the numbers.
- A background wrapper printed "completed, exit 0" for a `just check` that exited 1. Read the `exit=` line of the log, not the notification.
- `just check` prints "baseline stale: just compat-update" for the event schemas and still exits 0.

## Open questions / Blocked
none. The handback brief says "ending 30" without a defined meaning; the report keeps that line as the last line of the handback, as asked.
