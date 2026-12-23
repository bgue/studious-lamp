# P2-CI-fx3: tl-tui-3 `test_admin_ctrl_d_walk_shows_technical_text_then_hides_it`

Status: NOT reproduced locally; no product or fixture fix made (no guess-fix). Diagnostic only.

## Deviation
Only change: `packages/tl-tui/tests/test_plain_walk.py` gets `reading_diff` (the failure message now
carries the words that differ per mismatched reading) and one unit test of it. No assertion
loosened, nothing skipped, no allow-list, baseline or `dev/gate.sh` edit.

## Evidence from CI (runs 50713671312, 50720535891, shard-14, part tl-tui-3, `--postgres`, xdist 2)
- The mismatch sets differ per run: run 1 `R, t, t, t, alt+left`; run 2 `f2, f3, R`. All on class
  `Screen`; the walk has 258 readings; 3 to 5 of them differ. So it is a per-reading
  race or leak, not a fixed product difference after Ctrl+D off.
- CI runs 896 tests in the chunk (`--postgres`: +17); a sqlite-only local run has 879 (not CI's set).
- gw0 had a leaked `(follow)` feed thread when the walk began; the passing local runs have it too.

## What I tried (all green, none reproduced)
1. `dev/gate.sh --part tl-tui-3` sqlite, xdist 2: 879 passed (walk 304 s).
2. `dev/gate.sh --postgres --part tl-tui-3`, xdist 2 (CI's mode): 895 passed, 1 failed in
   `test_materials_screens.py::test_work_package_on_lot_panel_and_movement_log[170x40]`
   (another timing-sensitive TUI test, not the walk; green on the first run). The walk passed.
3. Serial replay of gw0's CI file order before the walk (18 files, then the walk test): passed.
4. Walk compare (plain vs Ctrl+D twice, x3) on the five suspect keys (f2 f3 R t alt+left): no mismatch
   at normal speed; with every FakeClient method delayed 0.05 s and 0.3 s; with random 0-20 ms jitter
   per client call; with three copies pinned to one core; with settle lengthened by 0.8 s per step
   (animation check); with CI env (`CI`, `GITHUB_ACTIONS`, no `TERM`, no `LANG`).
5. Read of the state that could leak: labels cache is per client (WeakKeyDictionary, 20 s TTL), tray and
   history are per app, the footer status has no timer; none differs between two apps in one process.

## Best hypothesis (unproven)
A reading taken while an async part of the screen (a thread worker or a message posted back from one)
is still settling: the test's own `settle` is two `pilot.pause()`, while the testkit `settle` also
`await app.workers.wait_for_complete()`. The hosted run fails differently each time, which fits a race
that this box's timing never hits. Do not fix by changing `settle` before the diff below says which words
differ: that change is a guess.

## Next step
Rerun the part in CI: the failure now prints, per mismatched reading, a `-`/`+` word diff
(a loading note, a footer status, a technical cell or a scroll glyph each point to a different cause).

