# P2-CI-fx4: bounded settle and poll-until for the flaky TUI readings

Deviations: none outside the piece. Touched `tl_testkit/tui/helpers.py` (shared settle + new `wait_until`),
`tl_testkit/tui/doc_support.py` (reuses it), `tl_testkit/materials/acc_t06g.py`, `tests/test_plain_walk.py`.

## Cause (hypothesis, not reproduced locally)
- `test_plain_walk.py` had its own `settle` = two `pilot.pause()` only; it never awaited the workers
  that load a screen's rows, so on a slow runner a reading was taken before the load finished and
  the toggle-off reading differed from the plain one by the loading/footer words.
- `acc_t06g.movements_at` / `stock_at` read the table and panel once after a fixed settle; on a slow
  runner the row cells (the For column's work package) were not painted yet.

## Change
- `tl_testkit.tui.helpers.settle`: pause, `workers.wait_for_complete()` bounded by
  `asyncio.wait_for(..., 5 s)` (TimeoutError ignored, so a long-lived worker cannot hang a test), pause, pause.
- `tl_testkit.tui.helpers.wait_until(pilot, ready, deadline=5, step=0.05)`: settle, then poll `ready()`
  until true or the deadline; returns the last value and the caller still asserts. Fast path = one settle.
- `doc_support.settle` now calls the bounded settle twice (it had unbounded waits).
- `test_plain_walk.py`: local settle removed, the shared one is used.
- `acc_t06g`: the movement log waits for "Showing 3 of 3", "+12" and (170 cols) the work package before
  the checks; the stock panel waits for the work package after the Down key. Assertions are unchanged.

## Proof
- `just check`: pass.
- Stress, materials work-package test (both sizes), 3 parallel copies, `-p no:cacheprovider`: 3/3 passed (5-7 s each).
- `just gate packages/tl-tui/tests/test_materials_screens.py packages/tl-tui/tests/test_plain_walk.py packages/tl-testkit`:
  PASS, part 1: exit 0, 20 passed in 626.88s.
- There is no `packages/tl-testkit/tests` dir; testkit is covered through its users (the gate above).

## Open
- The materials failure did not reproduce before the change, so no before/after comparison; the hosted
  CI shard-14 run is the real check. If the plain walk still differs, the next step is to poll the
  reading in `read()` until the screen text is stable across two settles.
