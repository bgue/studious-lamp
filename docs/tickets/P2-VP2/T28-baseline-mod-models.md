# P2-VP2-T28 — the CI duration baseline names the new part mod-models (done-gate r9, group A)

Status: ready (r9, supervisor)
Tier: haiku
review: lite
Labels: tests
Depends on: S4 merged
Branch: `p2/vp2-t28-baseline-mod-models`
Approver: none (a data line)

## Goal
`dev/ci-shards.sh` uses the recorded seconds only "when the file names every part", else it falls back to file counts and prints no `seconds`. `dev/gate.sh --list-parts` now lists `mod-models` (S4's tests), the baseline `docs/reports/P2-TOOLS/durations-baseline.txt` does not, so three tests in `dev/tests/test_ci_shards.py` fail: `test_default_plan_has_unique_ids_and_estimates_within_budget` (KeyError `seconds`), `test_baseline_names_every_part_and_estimates_are_scaled` (`AssertionError: mod-models`), `test_the_slow_file_is_a_part_of_its_own_with_a_job_timeout_that_fits` (a shard packed `tl-core tests-confidentiality-3 tests-jobs tests-confidentiality-paths`). One line fixes the cause.

## Context (read these, nothing else)
- `docs/reports/P2-TOOLS/durations-baseline.txt`
- `dev/ci-shards.sh` (lines 1-60, read only)

## Allowed paths
- `docs/reports/P2-TOOLS/durations-baseline.txt`
- `docs/reports/P2-VP2/T28.md` (create)

## Steps
1. Insert `mod-models 96.54` between `mod-legacy` and `mod-materials` (the part's time in the r9 whole-suite gate: 185 passed in 96.54 s, sqlite, `/home/user/wt/done-gate/.gate/mod-models.log`). Update the header comment's date only if it names a closing date for the table; otherwise leave it.
2. Run the three tests; if any still fails, paste the failing line and stop (do not edit the test).

## Acceptance
```
just gate dev/tests/test_ci_shards.py
```
Expected: `gate: PASS`.

## Tests to add
None.

## Report requirements
Standard report, at most 20 lines; first line deviations or none.

## Escalation triggers
- Stop if a part other than `mod-models` is missing from the baseline (list it; do not guess its seconds).

## Blocked
## Decision
