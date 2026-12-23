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
A live read that cannot reach the server (`ApiUnavailableError`) is read again after 0.5, 1, 2 and
4 s (`LIVE_RETRY_DELAYS_S`), and reported once per run of failures. A refused or broken read is not
retried and is reported as before; the marks wait. A new mark, a good read or the server coming back
(`refresh_live(restart=True)`, one call in `app.py`) restarts the count. A refresh queued behind a
failing read runs at once.

Limit: the outage test waits 5 s for the mark. That covers one timeout (2.0 s) plus one delay
(0.5 s), not two timeouts in a row.

## Tests (`packages/tl-tui/tests/test_live_app.py`)
Retry without another event; retries end and a new change gets new ones; a good read resets; a
refused read is read and reported once; a timed-out one is reported once across its retries; the
server coming back restarts spent retries; a queued refresh survives a failing read. The patched
reads now start after the feed is up and the grid is idle. `test_live_app.py`: 26 passed.

Mutants, all killed: sentinel (no retry), retry any failure, report every time, good read keeps the
"reported" flag, came-back without restart, restart ignored, queued pass dropped. Before review:
unbounded retries, no reset on new mark, no reset on good read, one retry short.

## Runs
All on 4 cores, `test_live_remote_app.py` single process, 30 consecutive runs, 4 passed each.
- At c2b5129aa: 30/30 (load 2.0 to 3.8). Gate on c2b5129aa: PASS, 2804 passed, 2 skipped. A first
  attempt was cut off by a container restart.
- At f407f2753: 30/30 (load 2.8 to 4.0). Gate on f407f2753: PASS, 2808 passed, 2 skipped.

Both gates: `just gate packages/tl-tui/tests` (`-n 2 --dist loadfile`). `packages/tl-client` does
not exist (the client is `tl_api/client`, unchanged), so no client path was gated. `ruff check`,
`ruff format --check` on `packages/tl-tui` and pyright on the changed files: clean. `just check`
was not run.

## Open
- Stale "unreachable" banner from two-thread ordering (DEFERRED).
- Product calls made on the UI thread froze it for 2 s in the same traces (`peek_labels` for the
  status line); this is the known P0-I8 follow-up named in `remote.py`.

## Blocked
none
