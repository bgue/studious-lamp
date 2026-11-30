# P2-UX1-U2 · Busy and done feedback; commands off the UI thread
kind: piece · review: full · branch `p2/ux1-u2-busy` · worktree `/home/user/wt/ux/u2` · base `p2/ux1`
Process: `docs/build-spec/process-v3.md` section 2. Files: `widgets/log_screen.py` (593 lines; U2 owns it this wave), `log_actions.py`, `commands.py`. Demo clause 2.

## Goal
A command started from a log shows that it is working, then that it finished, and the screen stays responsive.

## Build
1. `widgets/busy.py`: `run_command(screen, label, call, on_done)` generic over any Screen with a status area (no `LogScreen` import). One status line, three states, word plus mark: `Working: Verify PL-0042...`, `Done: Verify PL-0042`, `! Could not verify: <reason>`. The list keeps focus. A second action answers `Still working: ...` and does nothing. Esc while busy leaves; the result is announced on the parent. Pure `BusyState` Textual-free.
2. Single flight per APP, not per screen (a record screen over a log and the live feed also write). Map the SQLite lock error (busy timeout 5 s, `engine.py:35`) to `Busy, try again`.
3. Move every command path in `LogScreen` and `log_actions.py` onto it.
4. Tests: a blocking fake releases its Event in `finally`; assert event ORDER (Working shown, a key scrolls, Done, refresh), never timing; command commits after the screen closed; a failing command re-enables the action; `Done` survives the reload.

## Notes
- Follow the read pattern (async worker + `asyncio.to_thread` + generation and `_alive()` checks, `log_screen.py:311-323`), NOT `run_worker(thread=True)`; no `call_from_thread`. Do NOT make command workers `exclusive` (cancel does not stop the thread; the write would commit unreported): guard with the busy state only.
- `LogAction.run` often opens a form on the UI thread and the form callback sends (`log_screen.py:561-566`; `punch_log.py:295-311`): only the client call goes off-thread. `attempt()` returns a bool and has 15 call sites: keep it as a UI-thread wrapper, add the async path beside it.
- `_fill` writes the summary into the status line (`log_screen.py:346`), so the reload wipes `Done`: split summary and status, or hold `Done` until the next key or 4 s.

## Rules
No change to commands or client signatures. Do not touch record screens (U3) or the filter (U5). Wording through `messages.py`.

## Gate
`just check`; `just gate-changed`. Report `docs/reports/P2-UX1/U2.md` at most 15 lines. Subject `P2-UX1-U2:`.
