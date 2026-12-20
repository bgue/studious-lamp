# Report — P2-CI-T3b

Branch: `p2/ci-t3b-weights`   Commit: report only, `P2-CI-T3b: blocked report, measured-weight code left uncommitted`
Review class: `owner review PENDING` (`dev/*.sh`, `dev/tests/*`). Status: BLOCKED, no merge, no push.

## Deviations
- BLOCKED at the escalation trigger "a test other than the named ones fails". Code edits are UNCOMMITTED in the worktree: `dev/ci-shards.sh` (measured path, `TL_CI_MEASURED`, gap rule) and `dev/tests/test_ci_shards.py`.
- `test_ci_shards.py`: added `import pytest` and `monkeypatch` to `test_baseline_names_every_part_and_estimates_are_scaled` (`TL_CI_MEASURED` to a missing path), as the ticket asks.
- Not created: `dev/tests/test_ci_weights.py`, `dev/demos/p2_ci/t3b.sh`.
- Seed `docs/reports/P2-CI/ci-durations.txt` untouched.

## Changed files
- `dev/ci-shards.sh` (uncommitted) — measured path: seconds + overhead, no scale; gaps = sibling average, else files x S; baseline path unchanged.
- `dev/tests/test_ci_shards.py` (uncommitted) — one test, as above.
- `docs/reports/P2-CI/T3b.md` — this report.

## Commands and output
```
$ just check   (background)
licences ok
EXIT=0
$ uv run pytest dev/tests/test_ci_shards.py -q
FAILED test_tl_tui_chunks_spread_over_shards   assert 2 >= 3
FAILED test_the_slow_file_is_a_part_of_its_own_with_a_job_timeout_that_fits
       shard-8 "tests-confidentiality-paths tl-schema" (1495 s), expected alone
2 failed, 23 passed
```
Shard plan, before (baseline x 3.4) vs after (measured): 41 shards, largest 5160 s; 22 shards, largest 2187 s (`mod-documents` alone).

## Tests added
None (`test_ci_weights.py` not written).

## Learnings (proposed)
- The `dev/ci-shards.sh` header (lines 5 to 7) still describes only `TL_CI_DURATIONS`; update it with the packing decision.
- The two failing tests pin the baseline packing. Measured tl-tui totals 1238 s (fits two shards); tests-confidentiality-paths (862) plus tl-schema (633) fit one 1500 s budget.

## Open questions / Blocked
1. Packing or tests? First-fit with the budget unchanged puts the long part with tl-schema (100 min timeout still holds) and spreads tl-tui over 2 shards. Choose: (a) move both assertions to the measured property, (b) a packing rule change for "long part alone" (ticket says escalate), or (c) another budget. Tests not changed.
2. After the decision: write `test_ci_weights.py`, the demo, run acceptance, commit.

30
