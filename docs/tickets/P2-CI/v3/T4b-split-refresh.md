# P2-CI-T4b · split the five longest parts, refresh the durations from run 1
Status: ready (batch 3, with T4a; disjoint files) · Tier: haiku · review: full · Labels: dev-tooling, ci · Depends: none (T4a is merged first, but this ticket touches none of its files)
Branch `p2/ci-t4b-split` · worktree `/home/user/wt/ci-t4b` · base `p2/ci` · prefix `P2-CI-T4b:`
Plan: `docs/tickets/P2-CI/README.md` (`## Plan check`, follow-up r2). Merge is OWNER class (`dev/gate.sh`, `dev/tests`): `owner review PENDING` in the report. Splitting renames parts: local ok-keys of those parts go stale once (expected).

## Goal
Hosted run 1 (50699009122, 21 Dec) measured every part but two shards' worth. The longest parts are one part per shard: mod-documents 2384 s (39.9 of the 42-min step), tl-mcp 1719, mod-models 1606, tl-core 1568, tl-web 1412. This ticket cuts those five into two file chunks each and commits the refreshed `ci-durations.txt`, written by the T3a tool, never by hand.

## Facts (hosted s from run 1; local s from the 20 Dec `p2/field` gate; read, do not re-measure)
| part | tests | hosted s | local s | dir (`chunk_count` key) |
|---|---|---|---|---|
| mod-documents | 598 | 2384 | 537 | `packages/tl-modules/documents/tests` |
| tl-mcp | 762 | 1719 | 1065 | `packages/tl-mcp/tests` |
| mod-models | 613 | 1606 | 364 | `packages/tl-modules/models/tests` |
| tl-core | 3927 | 1568 | 392 | `packages/tl-core/tests` |
| tl-web | - | 1412 | - | `packages/tl-web/tests` |
- `dev/gate.sh` `chunk_count <dir>` is a `case` table (8, 8, 4, 4, 3 today); a chunk takes top-level `test_*.py` of the directory in name order, `k*total/n` files each. A test directory nested inside a chunked directory would be dropped: `test_gate_coverage.py` catches that.
- `dev/ci-durations.sh --seed` keeps only the parts `dev/gate.sh --list-parts` names, so the file must be written BEFORE the table edit (whole names). `ci-shards.sh` shares a whole-part row over its new chunks (T4a item 4).
- Two parts have no hosted row (their shard timed out): tests-confidentiality-3 (local 182 s, 208 tests) and tests-reports (local 243 s), and the failed shards 17 and 19 lack mod-channel, mod-quality, mod-scaffold, dev-tests. The tool gives these an `e` row from the local file; that is the intended output.

## Steps (in this order)
1. `T=$(mktemp -d)`; `dev/ci-durations.sh --run 50699009122 > $T/hosted.txt` (if the artifact download is refused by the network, use `--logs 50699009122` and say so in the report); `dev/ci-durations.sh --text /home/user/wt/p2-field/.gate/summary-live.txt > $T/local.txt`; `TL_CI_SOURCE="run 50699009122 (21 Dec) + local p2/field gate (20 Dec)" dev/ci-durations.sh --seed $T/hosted.txt $T/local.txt > docs/reports/P2-CI/ci-durations.txt`. No hand edit. Missing local file: stop (Blocked).
2. `dev/gate.sh`: add the five directories to `chunk_count`, each `echo 2`; nothing else in the file.
3. New `dev/tests/test_ci_split.py`: `dev/gate.sh --list-parts` has `mod-documents-1`, `-2`, `tl-mcp-1`, `-2`, `mod-models-1`, `-2`, `tl-core-1`, `-2`, `tl-web-1`, `-2` and none of the five whole names; the committed durations file has the header lines (source, ratio) and every row is `<part> <int> <h|e>`; its `h` rows number at least 60.
4. Run `uv run pytest dev/tests/test_gate_coverage.py dev/tests/test_ci_split.py dev/tests/test_ci_shards.py dev/tests/test_ci_weights.py -q`. `test_ci_shards.py` may have one case that reads the committed file (`test_tl_tui_chunks_fit_the_budget_under_measured_weights`); T4a rewrites it. If it fails here, list it in the report and do not edit it (T4a is merged first).

## Context (read, nothing else)
`dev/gate.sh` lines 78-125 (`chunk_count`, part list), `dev/ci-durations.sh` (header comment), `dev/tests/test_gate_coverage.py` (header), `docs/reports/P2-CI/ci-durations.txt` (header and first 10 rows), `dev/demos/p2_ci/t3b.sh` (clause style).

## Allowed paths
`dev/gate.sh` (the five `chunk_count` lines) · `docs/reports/P2-CI/ci-durations.txt` (tool output) · `dev/tests/test_ci_split.py` (create) · `dev/demos/p2_ci/t4b.sh` (create)

## Demo clause (`dev/demos/p2_ci/t4b.sh`)
`ROW parts | <count at ${BASE:-p2/ci}, via git show of gate.sh> | <count now>`; `ROW longest hosted part (s) | - | <max h row of the file>`; `ROW parts over 1500 s in the file | - | <n>`; `ROW estimate rows (e) | - | <n>`; `PASS T4b`. Counts come from `--list-parts`, rows from the committed file, never typed.

## Acceptance
```
just check
uv run pytest dev/tests/test_gate_coverage.py dev/tests/test_ci_split.py dev/tests/test_ci_weights.py -q
bash dev/demos/p2_ci/t4b.sh
```
Gate: `just gate dev/tests`.

## Escalation triggers
Stop with *Blocked* if `test_gate_coverage` reports a test file in no part (a nested test directory); the tool exits non-zero or writes fewer than 60 `h` rows; a test other than the one named fails; the diff needs a line in `gate.sh` beyond the five.
