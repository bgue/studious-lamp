# Report — P2-CI-fx2
Branch `p2/ci-fx2-hermetic-tui-test`, commit `P2-CI-fx2: tl-tui measured-plan test asserts all four chunks placed once`.
Deviations: none. Only `dev/tests/test_ci_shards.py` (one test) and this report.
Assertion in `test_tl_tui_chunks_fit_the_budget_under_measured_weights`:
- Before: `assert len(homes) >= 2` (packing-dependent; fails at 1478 s in shard-23).
- After: `assert len(placed) == 4 and set(placed) == {tl-tui-1..tl-tui-4}`.
- Kept: `all(s["seconds"] <= BUDGET for s in homes)`. Docstring no longer claims a spread.
- Other rows still read the committed seed; packing may move on a refresh.
Commands:
```
$ uv run pytest -q <ci_shards, fit, weights, split, workflow, gate_coverage> -p no:cacheprovider
66 passed in 28.94s
$ just gate dev/tests
part 1: exit 0, 404 passed in 394.10s ; gate: PASS
$ just check (background)
licences ok ; CHECK_EXIT=0
```
Tests added: none (changed in place). Learnings: none. Open questions: none.
