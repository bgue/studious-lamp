# P2-KIT-LM1: the live mark is lost when the read that carries it times out

Deviations: one DEFERRED row added (the stale banner, found on the way, not fixed). The ticket is
the launch message; there is no spec file.

## Cause (product fault, `tl_tui/widgets/grid.py`)
Test `test_remote_the_banner_shows_during_an_outage_and_the_feed_resumes`, three failing traces
(temporary instrumentation, 2 in 20 runs and 1 in 20 runs):
1. The stream resumes and replays `Record.Created`; it is classed foreign and `refresh_live` queues
   the mark behind the read already running.
2. The first read finds DURING-1 (the row assertion passes). The second, which carries the mark,
   gets `ReadTimeout` after the test client's 2.0 s. A main-thread call started at the same time
   times out too.
3. `_apply_live(page=None)` returns. The id stays in `_live_marks`, and nothing asks for another
   read: no event follows (in one trace a queued pass existed and was dropped too). No mark appears.

The stall: in the one run with server stacks, the restarted server's event loop was in FastAPI
`effective_candidates` -> `_build_effective_context` (lazy route building on first use, pydantic
`TypeAdapter`) while both requests waited. A server that answers once too late is ordinary, so the
client must recover; the test's wait was right and is unchanged.

Leads: (a) banner cleared early, no; (b) mark dropped or expired, never applied; (c) not replayed or
classed own/pending, no; (d) stream drops again, no.

## Fix
A failed live read is read again after 0.5, 1, 2 and 4 s (`LIVE_RETRY_DELAYS_S`). A new mark or a
good read restarts the count. After the last try the marks wait for the next refresh, as before.

## Tests (`packages/tl-tui/tests/test_live_app.py`, +3)
- `test_a_failed_read_is_tried_again_without_another_event`
- `test_the_retries_end_and_a_later_change_gets_new_ones`
- `test_a_read_that_succeeds_resets_the_retries`

The three fail without the fix. Mutants: sentinel (no retry) killed; unbounded, no reset on new
mark, no reset on success, one retry short: 4/4 killed. `test_live_app.py`: 22 passed.

## Runs
`test_live_remote_app.py`, 30 consecutive single-process runs: 30/30, 4 passed each, load 2.0 to
3.8 on 4 cores. `ruff check` and `ruff format --check` on `packages/tl-tui`, pyright on the two
changed files: clean. `just check` was not run (the box held two other heavy runs).
Gate at c2b5129aa, `just gate packages/tl-tui/tests` (`-n 2 --dist loadfile`): PASS, 2804 passed,
2 skipped, 16 min. A first run was cut off by a container restart. `packages/tl-client` does not
exist (the client is `tl_api/client`, unchanged here), so no client path was gated.

## Open
- Stale "unreachable" banner from two-thread ordering (DEFERRED).
- Product calls made on the UI thread froze it for 2 s in the same traces (`peek_labels` for the
  status line); this is the known P0-I8 follow-up named in `remote.py`.

## Blocked
none
