# Report — P2-CI-T3b

Branch: `p2/ci-t3b-weights`   Commits: `0a8bc81a2` (blocked report) and `397b9aa9f` (the work), both `P2-CI-T3b:`
Review: `owner review PENDING` (`dev/*.sh`, `dev/tests/*`), reviewer class `full`. Not merged, not pushed.

## Deviations
- Orchestrator option (a): first-fit, budget 1500, packing unchanged. Both failing tests kept, not dropped.
- `test_ci_shards.py` assertion changes (reviewer diff):
  - `test_tl_tui_chunks_spread_over_shards`: monkeypatch of `TL_CI_MEASURED` to a missing path added; `>= 3` unchanged (baseline path).
  - `test_the_slow_file_is_a_part_of_its_own_with_a_job_timeout_that_fits`: same; assertions unchanged (baseline path).
  - `test_baseline_names_every_part_and_estimates_are_scaled`: monkeypatch only (blocked run).
  - Added two measured-property tests (committed seed); no test removed.
- "tl-tui shards equals what the budget requires": measured total 1238 s fits one budget, first-fit spreads it over two. Asserted `>= 2` as specified.
- Seed, `schema/`, `generated/` untouched; `ruff format` reflowed test lines only.

## Changed files
`dev/ci-shards.sh` (header and measured-weights block), `dev/tests/test_ci_shards.py`, `dev/tests/test_ci_weights.py` (new), `dev/demos/p2_ci/t3b.sh` (new), this report.

## Commands and output
```
$ just check   (background; the first run failed on ruff E501, fixed)
All checks passed!
0 errors, 0 warnings, 0 informations
EXIT=0
$ uv run pytest dev/tests/test_ci_weights.py dev/tests/test_ci_shards.py -q
32 passed in 15.18s
$ bash dev/demos/p2_ci/t3b.sh
ROW largest shard estimate (s) | 5160 | 2187
ROW largest measured part (s) | - | 2127
ROW shards | 41 | 22
ROW missing file path | - | baseline used
PASS T3b
EXIT=0
```

## Tests added
- `test_ci_weights.py`: measured no-scale sum and slow part alone; missing file = baseline plan; sibling-average gap; files x S gap (`dev-tests`); committed-file structure.
- `test_ci_shards.py`: `test_tl_tui_chunks_fit_the_budget_under_measured_weights`; `test_the_slow_file_shard_fits_its_job_timeout_under_measured_weights`.

## Learnings (proposed)
- A measured total that fits one budget still spreads over two shards under first-fit.

## Open questions / Blocked
1. Confirm option (a): `tests-confidentiality-paths` (862 s) shares shard 8 with `tl-schema` (1495 s estimate), under the 100-minute timeout. Long-part-alone is not enforced by the packing rule.
2. Should `mod-models` (kind `e`) count as measured? Currently used as given.
