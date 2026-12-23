# Report — P2-CI-SP5

Branch: `p2/sp5-core-split` (from `p2/register`). Owner review PENDING.

## Deviations
1. Longest shard estimate is 2,567 s (42.8 min), not under 35 min. The 20 shards sum to 50,745 s, so
   20 shards cannot go below 2,537 s. 35 min needs at least 25 shards. Shards stayed 20, as the spec says.
2. `tl-core` chunking needed nested test directories: `part_targets` uses `find` instead of `ls`
   (spec allows the chunk table and what it needs). `test_gate_coverage.py` docstring updated to match.
3. One row added to `docs/reports/P2-TOOLS/durations-baseline.txt` (`tl-core-stopwins 400`), or the
   baseline plan falls back to file counts.
4. `test_ci_fit.py` also hard-coded `tl-core` (same as review F2); both tests now use `dev-tests`.
5. `dev/tests` has one failure that was there before this piece (below). `dev/gate.sh` header comment edited.

## Chunks (estimated seconds, both adapters)
| stopwins | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| 1352 | 355 | 249 | 1470 | 1328 | 79 | 87 | 130 | 116 |

Eight chunks are the fewest under 1,500 s by file count (seven gives 1,573). `tl-core-3` has 30 s of margin.

## How estimates were made
- `ci-durations.txt` comes from `dev/ci-durations.sh --seed` (no hand edit). `h` rows: part lines of run
  51376642991, including parts that ended exit 1 or 5 (their line rewritten to exit 0 before parsing).
- `e` `tl-core-*`: per-file start times of the cut run. The cut file and every file after it: local
  time on both adapters x 0.65 (hosted / local over 8 files run in both places, range 0.52 to 0.76).
- `e` `tests-confidentiality-2`: 1,140 s cut past 80%, so 1140 / 0.8 = 1425.
- `e` `tests-tools-4`, `tests-property`, `tl-extract` did not run: rows from run 50699009122.

## Plan, 20 shards
| | longest | shortest | spread |
|---|---|---|---|
| before (base table and rows; rows stale) | 2,081 s | 1,976 s | 105 s |
| after | 2,567 s | 2,497 s | 70 s |

The base run was 53 min wall with two parts cut, so the 2,081 s was never real.

## Commands
- `just check`: exit 0.
- `just gate dev/tests`: 409 passed, 1 failed:
  `test_no_cross_dir_sys_path` on `tests/kit/test_s5_moves.py` (untouched; also red in the run).
- `bash dev/gate.sh --part tl-core-*`, SQLite: stopwins 214; 1: 469 (4 skipped); 2: 488; 3: 657
  (6 skipped); 4: 684; 5: 573; 7: 570; 8: 682, all PASS. 6: 392 passed, 1 failed, the known red
  `test_the_alias_saving_keeps_headroom[user:treyes]`.
- Unrun tl-core files, both adapters (for estimates): 4,410 passed, 10 skipped, 1 failed (same known red).
- `test_channels_formplan_confirm.py`, both adapters: 86 passed.

## Mutation check
Sentinel (tl-core unsplit) killed. 5/5 killed: `ls` instead of `find`; stopwins not left out of the
chunks; stopwins part removed; seven chunks; a row of 1,501 s. Added first: the check that the
`tl-core*` rows match the parts (without it the seven-chunk mutant survived).

## Tests
`test_ci_split.py`: every tl-core file in exactly one part; stopwins alone; rows match parts and are
at most 1,500 s. `DEFERRED.md`: the T4b F2 row is dropped.

## Blocked / open
1. Shard count: raise to 25, or accept about 43 min? Owner or orchestrator.

## After the second hosted run (orchestrator, 2026-12-23)
Run 51423936237 (with SP1): 57 min wall, tl-core whole 2,396 s, all parts 38,131 s (before: 50,745 s estimated). Rows refreshed from it; the
tl-core chunks are SP5's shares scaled by 0.464. Plan with 20 shards: longest 2,219 s (37 min), shortest 2,162 s. Shards stay 20.
