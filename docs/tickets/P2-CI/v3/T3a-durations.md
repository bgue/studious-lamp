# P2-CI-T3a · measured part seconds: the durations tool, the seed file, the ok-key exclusion
Status: ready · Tier: haiku · review: full (it edits the ok-key of every part) · Labels: dev-tooling, tests · Depends on: none (disjoint from T1)
Branch `p2/ci-t3a-durations` · worktree `/home/user/wt/ci-t3a` · base `p2/ci` · prefix `P2-CI-T3a:`
Plan: `docs/tickets/P2-CI/README.md` (F8, F10, F11). Merge is OWNER class (`dev/*.sh`, `dev/tests`): `owner review PENDING` in the report.

## Goal
One script turns gate part lines into `docs/reports/P2-CI/ci-durations.txt`; the file is seeded from the last green hosted run and
the 15 Dec local gate; editing that one file changes no local ok-key.

## Facts
- A part line, in a gate summary or a CI job log (a timestamp may prefix it), is
  `part tl-mcp: exit 0, 806 passed in 1559.70s (0:25:59)`. Others: `part X: skip (ok)`, `part X: exit 1, ...`, `part 1: ...` (a PATHS run; label is a number).
- Hosted run 48298690606 (9 Dec, repository `bgue/studious-lamp`, env `TL_CI_REPO` overrides): `gh api repos/$R/actions/runs/48298690606/jobs --paginate`
  lists jobs named `suite (...)`; `gh api repos/$R/actions/jobs/<id>/logs` prints one job's log (checked: it holds the part lines).
- The 15 Dec local gate (sqlite): `/home/user/wt/done-gate/.gate/summary-live.txt` lines 42 to 118. `may explore: that one file`.
- The ok-key excludes paths in `dev/gate.sh` function `tree_hash` (second `git rm` pathspec group, `docs/reports/*/*.md`, `docs/memory/**`) and says so in the header comment (b).
- `gh` cannot use GraphQL here: use `gh api` (REST) and `gh run download` (REST).

## Build
1. `dev/ci-durations.sh` (bash, `set -euo pipefail`, exit 0 ok / 1 finding / 2 usage, every line <= 160 chars):
   - `--text FILE...`: parse part lines of those files (`-` is stdin); only `exit 0` parts with a name that is not all digits; print `<part> <whole seconds>` sorted by name; a part twice keeps the larger.
   - `--logs RUN_ID`: fetch the `suite (...)` job logs by `gh api` (see Facts) and parse them as `--text`.
   - `--run RUN_ID`: `gh run download RUN_ID -p 'summary-live-*' -D <tmp>`, then `--text` over every `summary-live.txt` found.
   - `--seed HOSTED LOCAL`: `HOSTED` and `LOCAL` are files of `<part> <sec>` rows (outputs of the modes above). Keep only parts named by `bash dev/gate.sh --list-parts`
     (`TL_CI_PARTS_CMD` may replace that command in tests). Output rows `<part> <sec> h` for a hosted part; `<part> <sec> e` for a current part only in LOCAL, with `sec` = LOCAL seconds x R, R = median of hosted/local over the parts in both (two decimals, then round); parts in neither are left out. First lines: `# ci-durations: <part> <hosted seconds> <h measured | e estimate>`, `# source: <what the caller passes via TL_CI_SOURCE>`, and `# ratio: <R>`.
2. Seed file: run `dev/ci-durations.sh --logs 48298690606 > $TMPDIR/hosted.txt`, `--text` over the 15 Dec lines (copy them into `$TMPDIR` first) for LOCAL, then `TL_CI_SOURCE='run 48298690606 (9 Dec) + local 15 Dec' --seed` into `docs/reports/P2-CI/ci-durations.txt`. If `gh` is unreachable, stop: *Blocked* with the error (the orchestrator stages the hosted rows).
3. `dev/gate.sh`: add `':(glob)docs/reports/*/ci-durations.txt'` to the second `git rm` pathspec group of `tree_hash`; extend header comment (b) by this file (one phrase). No other line.
4. `dev/tests/test_gate_keys.py`: add `test_ci_durations_edits_change_no_key`, modelled on `test_reports_tickets_and_memory_edits_change_no_key` (write `docs/reports/P/ci-durations.txt`, rerun, keys equal; and `docs/reports/P/ci-durations.csv` DOES change every key). Do NOT edit `test_no_code_or_test_reads_an_excluded_doc`, its `excluded()` or its allow lists.

## Context (read, nothing else)
`dev/gate.sh` lines 182-210, `dev/tests/test_gate_keys.py` lines 1-30 and 136-150, `docs/reports/P2-TOOLS/durations-baseline.txt` (format only), `docs/tickets/P2-CI/README.md`.

## Allowed paths
`dev/ci-durations.sh` (create) · `dev/tests/test_ci_durations.py` (create) · `docs/reports/P2-CI/ci-durations.txt` (create) · `dev/gate.sh` (the two edits in step 3) · `dev/tests/test_gate_keys.py` (step 4) · `dev/demos/p2_ci/t3a.sh` (create)

## Tests to add (`dev/tests/test_ci_durations.py`; a fake `gh` script in `tmp_path` first on `PATH` prints canned JSON and log text; no network)
`--text`: red, skip, numeric-label and timestamp-prefixed lines; duplicate keeps larger. `--logs` through the fake `gh`. `--run` through the fake `gh run download` writing two shard dirs. `--seed`: hosted wins, estimate uses the median ratio, dropped part not in `TL_CI_PARTS_CMD`. Usage error exits 2. Pin the exact output.

## Demo clause (`dev/demos/p2_ci/t3a.sh`)
`ROW seed rows | 0 | <n lines of ci-durations.txt not starting with #>`, `ROW measured / estimated | - | <h count> / <e count>`, `ROW parts without a row | - | <current parts minus rows>`, `ROW ok-key on a durations edit | changes | unchanged` (run the one new test and print its result), `PASS T3a`.

## Acceptance
```
just check
uv run pytest dev/tests/test_ci_durations.py dev/tests/test_gate_keys.py -q
bash dev/demos/p2_ci/t3a.sh
```

## Escalation triggers
Stop with *Blocked* if `gh` fails (paste the error); the part-line format differs from Facts; the seed would need a part name that is not in `--list-parts`; any ok-key test other than the new one fails.
