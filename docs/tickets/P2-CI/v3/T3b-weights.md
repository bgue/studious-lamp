# P2-CI-T3b · shard weights from measured seconds
Status: draft (dispatch after T1 and T3a are merged) · Tier: haiku · review: lite · Labels: dev-tooling, tests · Depends on: T1, T3a merged
Branch `p2/ci-t3b-weights` · worktree `/home/user/wt/ci-t3b` · base `p2/ci` · prefix `P2-CI-T3b:`
Plan: `docs/tickets/P2-CI/README.md` (F11). Merge is OWNER class (`dev/*.sh`, `dev/tests`): `owner review PENDING` in the report.

## Goal
`dev/ci-shards.sh` packs shards from the committed measured seconds (hosted seconds, no scale factor); the old baseline x 3.4 path
stays only for a missing file.

## Facts (dev/ci-shards.sh at the base)
- Weights: `dur_file` default `docs/reports/P2-TOOLS/durations-baseline.txt`; estimate `ceil(scale_x10 * secs / 10) + overhead` (34, 60);
  if any part has no seconds, ALL parts fall back to file counts (`use_dur=0`). Chunked parts: a whole directory's seconds shared evenly.
- New file (T3a): `docs/reports/P2-CI/ci-durations.txt`, rows `<part> <seconds> <h|e>`, `#` comments; parts missing from it are normal (a part
  renamed or added since).

## Change
1. New env `TL_CI_MEASURED` (default `docs/reports/P2-CI/ci-durations.txt`). When `TL_CI_DURATIONS` is unset and that file exists, weights are MEASURED: estimate = `seconds + overhead` (overhead `TL_CI_OVERHEAD`, default 60), NO scale.
2. `TL_CI_DURATIONS` set, or the measured file absent: today's behaviour unchanged (baseline-kind file, scale 34, overhead 60; the all-or-nothing file-count fallback stays on that path).
3. Gaps, measured mode only (part has no row): sibling average first (the existing chunk logic: parts `<dir>-N` of a directory with rows), else
   `files(part) x S`, S = integer(sum of measured seconds of the parts that have rows and a file count / sum of their file counts). A measured file with no usable row falls back to file counts.
4. A one-line comment above the weights block says which path is which.

## Context (read, nothing else)
`dev/ci-shards.sh`, `dev/tests/test_ci_shards.py` (cases `test_baseline_names_every_part_and_estimates_are_scaled`, `test_durations_balance_when_present`,
`test_incomplete_durations_fall_back_to_file_counts`, `test_dev_tests_is_a_part_in_a_shard_and_the_baseline_names_it`), `docs/reports/P2-CI/ci-durations.txt` (header only).

## Allowed paths
`dev/ci-shards.sh` · `dev/tests/test_ci_shards.py` (edit only the cases the default path now breaks, expected: `test_baseline_names_every_part_and_estimates_are_scaled`, whose scale assertion moves onto the baseline path via `TL_CI_MEASURED` pointing at a missing file; keep intent; list them in the report) · `dev/tests/test_ci_weights.py` (create) ·
`dev/demos/p2_ci/t3b.sh` (create)

## Tests to add (`dev/tests/test_ci_weights.py`; every numeric assertion points `TL_CI_MEASURED` at a `tmp_path` file, never the committed one)
1. measured file, no scale: shard `seconds` sum == sum(secs) + 60 x parts; the slow part sits alone.
2. `TL_CI_MEASURED` pointing at a missing path: output equals the baseline path (equals the same run with `TL_CI_DURATIONS` set to the baseline file).
3. a part missing from a measured file gets the sibling average, then the per-file estimate (two cases).
4. structure only on the committed file: every current part is in exactly one shard, ids unique.

## Demo clause (`dev/demos/p2_ci/t3b.sh`)
`ROW largest shard estimate (s) | <from the baseline path> | <from the committed file>`, `ROW largest measured part (s) | - | <max in file>`,
`ROW shards | <n before> | <n after>`, `ROW missing file path | - | baseline used`, `PASS T3b`. The "before" values come from running the base script via `git show $BASE:dev/ci-shards.sh`.

## Acceptance
```
just check
uv run pytest dev/tests/test_ci_weights.py dev/tests/test_ci_shards.py -q
bash dev/demos/p2_ci/t3b.sh
```

## Escalation triggers
Stop with *Blocked* if the committed P2-CI file does not exist on the base; a test other than the named ones fails; the packing logic (first-fit, budget) would need a change.
