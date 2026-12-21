# Report — P2-CI-T4b

Branch: `p2/ci-t4b-split`   Commit: `P2-CI-T4b` (one)   Owner review PENDING

## Deviations
Orchestrator decisions applied: only three flat directories are chunked (documents, tl-mcp, models, 2 chunks each). tl-core and tl-web stay whole because their trees nest test directories that the chunk list does not recurse into. Parts go 79 to 82, not 84. The `dev/gate.sh` diff is three lines.
Weights test: `dev/tests/test_ci_weights.py::test_measured_file_is_used_without_scale` is NOT edited. It passes unchanged, because tl-core is a current whole part and its expected value already comes from `len(parts)`. The earlier failure (7560 vs 4120+60*84) came from the `tl-core` key being an extra non-part key once tl-core was split.

## Changed files
- `dev/gate.sh` — three `chunk_count` lines (documents, mcp, models)
- `docs/reports/P2-CI/ci-durations.txt` — T3a tool output from the earlier session (hosted run 50699009122 via `--logs`, plus local p2/field gate); not regenerated this session
- `dev/tests/test_ci_split.py` — new; SPLIT is the three directories' parts; 4 tests
- `dev/demos/p2_ci/t4b.sh` — new demo clause (counts computed, not typed)

## Commands and output
```
$ just check                                   exit 0 ("All checks passed!", "licences ok")
$ just gate dev/tests                          part 1: exit 0, 394 passed in 238.84s
gate: PASS
$ uv run pytest dev/tests/test_gate_coverage.py dev/tests/test_ci_split.py dev/tests/test_ci_weights.py -q
11 passed in 9.58s
$ uv run pytest (gate_coverage, ci_split, ci_shards, ci_weights) -q   38 passed in 18.75s
$ bash dev/demos/p2_ci/t4b.sh
ROW parts | 79 | 82
ROW longest hosted part (s) | - | 2384
ROW parts over 1500 s in the file | - | 5
ROW estimate rows (e) | - | 5
PASS T4b
```

## Tests added
- `dev/tests/test_ci_split.py` (4 tests) — `-1`/`-2` present for the three; whole names gone; durations header and row shape; at least 60 `h` rows

## Learnings (proposed)
- Chunking takes only top-level `test_*.py`; a nested test directory is silently dropped, which is why tl-core and tl-web cannot be chunked yet.

## Open questions / Blocked
1. `test_measured_file_is_used_without_scale` still hard-codes the heavy key `tl-core`; if tl-core is split later it fails again. Reviewer to decide whether to key it on a part that stays whole.
2. The expected value does not read the committed seed (numeric tests use tmp files by design); reviewer to confirm.
3. The seed keeps hosted rows for the three split names (shared-row rule in `ci-shards.sh`); not regenerated.
