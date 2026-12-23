# P2-KIT-LM2: the banner stays on "unreachable" while the server answers

Deviations: none in scope. The ticket is the launch message; there is no spec file. `just check`
was not asked for and was not run.

## Confirmed, two causes (both forced with events and joins, no sleeps)
1. `RemoteClient._report` released its lock before calling the listener, so a later state could be
   delivered first: the listener heard `live`, then `unreachable`.
2. Textual's `post_message` queues at once on the app's thread but goes through
   `call_soon_threadsafe` from any other. A worker's earlier `unreachable` therefore landed behind
   the UI thread's later `live` even with the listener calls in order, and the banner stayed up.

## Fix
- `tl_tui/remote.py`: states are queued under the lock in the order decided. One thread at a time
  delivers them, outside the lock; a thread that finds one delivering leaves its state and returns,
  so no caller waits for the app. A listener attached late is told the current non-live state.
- `tl_tui/app.py`: client states are always posted through the app's loop, so they keep call order
  with each other and with the feed's posts.
- The two sources (client and `RemoteFeed`) still share `on_connection_changed`: the last one
  posted is shown.
- The DEFERRED row is removed.

## Tests (`packages/tl-tui/tests/test_connection_order.py`, 4)
Delayed delivery; late attach told once; a raising listener does not stop later ones; the app order
(banner hidden, "Connection restored" once, one `list_records`). The first and last failed before
the fix.

Mutants against this file and `test_remote_client.py` (14 tests): sentinel (listener never called)
killed (6 failed); direct `post_message`, no single deliverer, late attach not told, delivering
flag left set on a raise: 4/4 killed (1 failed each).

## Runs
Single files, single process: `test_connection_order.py` 4, `test_remote_client.py` 10,
`test_live_app.py` 22, `test_live.py` 9, `test_live_handoff.py` 8, `test_live_remote_app.py` 4, all
passed. `ruff check`, `ruff format --check`, pyright on `packages/tl-tui`: clean at 28d68f404.
Gate at 28d68f404, `just gate packages/tl-tui/tests` (`-n 2 --dist loadfile`): PASS, 2808 passed,
2 skipped, 18 min 35 s (no memory cap: systemd-run unavailable).

## Blocked
none
