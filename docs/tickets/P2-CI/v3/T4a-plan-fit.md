# P2-CI-T4a · plan fit: 20 slots, heaviest shard first, timeouts from the estimate, a part cap that reports
Status: ready (batch 3, with T4b; disjoint files) · Tier: haiku · review: full · Labels: dev-tooling, ci · Depends: T1, T3a, T3b, fx1 merged (they are)
Branch `p2/ci-t4a-plan-fit` · worktree `/home/user/wt/ci-t4a` · base `p2/ci` · prefix `P2-CI-T4a:`
Plan: `docs/tickets/P2-CI/README.md` (`## Plan check`, follow-up r2). Merge is OWNER class (`.github/*`, `dev/*.sh`, `dev/tests`): `owner review PENDING` in the report.

## Goal
Hosted run 1 (50699009122) took 55.5 min because the matrix itself holds `max-parallel: 16` (not a runner limit): 22 shards, six waited
19-30 min. Replaying the measured job minutes: 16 slots in id order 55.2 min, 16 slots heaviest first 46.4, 20 slots 42.8 (= the longest
shard). This ticket sets 20 slots, 20 shards, heaviest first, and makes a stuck part report instead of dying silent.

## Facts (read, do not re-measure)
- `.github/workflows/ci.yml` line 117 `max-parallel: 16`; plan step `bash dev/ci-shards.sh` (auto, budget 1500 s). `test_ci_shards.py` line 143 pins 16.
- shard-11 (tl-api-5 tests-confidentiality-3 tests-reports) hit the 42-min step timeout: part 2 ran 27 min with no line, because
  `TL_GATE_PART_CAP` defaults to 3600 s, longer than the step, so the step was killed before `gate.sh` could dump or `dev/gate-red-tail.sh` print.
- `ci-shards.sh` today: `N` argument = greedy heaviest-part-to-lightest-shard (exists, tested by `test_shard_count_argument`); estimate per part =
  seconds + overhead (measured file) ; timeouts `tmo=50` or 100 when a part is in `long_parts`; `step_timeout = tmo - 8`; ids `shard-1..n` in packing order.
- Measured rows are `<part> <seconds> <h|e>`; a part with no row gets the sibling average, else files x S (T3b).

## Change
1. `ci.yml`: `max-parallel: 20`; plan step `bash dev/ci-shards.sh 20`; one comment line: slots = shards = the 20 concurrent jobs of the hosted Free plan (documented, not measured here).
2. `dev/ci-shards.sh` output order: shards sorted by estimate, heaviest first, ids renumbered `shard-1..` in that order (ties keep packing order). Same in the file-count path.
3. Timeouts scale with the estimate: `step = max(base, ceil(1.5 x shard seconds / 60))` where base is 42 (92 for the existing `long_parts` and for any shard that holds a part whose measured row is `e` or absent); `timeout = step + 8`. The existing 100/92 assertions for the two long parts stay true.
4. Measured mode, whole-part rows: a part `<b>-<k>` with no row, no sibling rows, and a row named `<b>` gets `row(<b>) / (number of parts named <b>-N)`. (A directory chunked after the file was written keeps its seconds.) One line in the weights comment.
5. `ci.yml` gate step: export `STEP_TIMEOUT: ${{ matrix.shard.step_timeout }}` in the step env and replace the loop head by
   `deadline=$(( SECONDS + STEP_TIMEOUT * 60 - 150 ))` and, for each part, `left=$(( deadline - SECONDS ))`; if `left` < 120 print `gate: no time left for $part`, set `rc=1`, continue; else run `TL_GATE_PART_CAP="$left" bash dev/gate.sh --postgres --part "$part"` (rest of the loop unchanged). `TL_GATE_PART_CAP` is outside the ok-key (`dev/gate.sh` line 209).
6. Tests: `test_ci_shards.py` (edit only: the `max-parallel` pin to 20, and `test_tl_tui_chunks_fit_the_budget_under_measured_weights` so its numbers come from a `tmp_path` measured file with tl-tui-1..4 summing 1238 s and every other part from the committed file; keep its intent). New `dev/tests/test_ci_fit.py` (all numeric cases on `tmp_path` files): (a) order is non-increasing in `seconds`, ids are `shard-1..n`; (b) a shard with an `e` row gets step 92 / job 100, a shard of 2000 s gets step 50 / job 58, a 600 s shard 42 / 50; (c) `<b>` row shared over `<b>-1..k` (fixture list via `TL_CI_PARTS_CMD` if the script has one, else a gate fixture as `test_ci_weights.py` does); (d) the workflow text: `max-parallel` 20, plan step passes `20`, the gate step names `TL_GATE_PART_CAP` and `deadline`.

## Context (read, nothing else)
`.github/workflows/ci.yml` (lines 100-200), `dev/ci-shards.sh`, `dev/tests/test_ci_shards.py`, `dev/tests/test_ci_weights.py` (fixture style), `dev/tests/test_ci_workflow.py` (header only), `dev/demos/p2_ci/t3b.sh` (clause style).

## Allowed paths
`.github/workflows/ci.yml` · `dev/ci-shards.sh` · `dev/tests/test_ci_shards.py` (the two edits above) · `dev/tests/test_ci_fit.py` (create) · `dev/tests/test_ci_workflow.py` (only a pin your change breaks; list it) · `dev/demos/p2_ci/t4a.sh` (create)

## Demo clause (`dev/demos/p2_ci/t4a.sh`)
`ROW max-parallel | 16 | 20`; `ROW shards | <base plan> | <new plan>`; `ROW first shard estimate (s) | <id order> | <heaviest first>`; `ROW list-scheduled wall at the committed weights (min) | <base plan, 16 slots> | <new plan, 20 slots>` (python3 -I: `heapq` of k slots over the plan's `seconds` in output order; base plan from `git show ${BASE:-p2/ci}:dev/ci-shards.sh` run as T3b's clause does); `PASS T4a`.

## Acceptance
```
just check
uv run pytest dev/tests/test_ci_fit.py dev/tests/test_ci_shards.py dev/tests/test_ci_workflow.py dev/tests/test_ci_weights.py -q
bash dev/demos/p2_ci/t4a.sh
```
Gate: `just gate dev/tests`.

## Escalation triggers
Stop with *Blocked* if a test other than those named fails; the pinned `100/92` assertions cannot stay true; `ci.yml` needs a permission, secret or action change; the packing logic (first-fit, greedy) would need a change beyond the output order.
