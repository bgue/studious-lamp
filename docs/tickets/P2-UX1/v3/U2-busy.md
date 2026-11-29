# P2-UX1-U2 · Busy and done feedback; commands off the UI thread
kind: piece · review: full · branch `p2/ux1-u2-busy` · worktree `/home/user/wt/ux/u2` · base `p2/ux1`
Process: `docs/build-spec/process-v3.md` section 2. Files: `packages/tl-tui/src/tl_tui/widgets/log_screen.py` (593 lines), `log_actions.py`, `commands.py`.

## Goal
A command started from a log looks like it is working, then like it finished, and the screen stays responsive. Today a slow command freezes the screen with no sign. Demo clause 2.

## Build
1. `widgets/busy.py`: `run_command(screen, label, call, on_done)` runs `call` in a Textual worker thread (`run_worker(thread=True)`), shows `Working: <label>...` in the status line within 100 ms
   (the label in plain words from the action), disables a second run of the same action while busy, and on return shows `Done: <label>` (or the error text the CLI would print via `tl_tui.errors`) for 4 s, then refreshes the log.
   Results touch widgets only through `call_from_thread`. Pure state logic (`BusyState`) is Textual-free with unit tests.
2. Move every command path in `LogScreen` and `log_actions.py` onto it. The record-page base (U3) will reuse the same helper: keep the function signature `run_command(screen, ...)` generic over any Screen with a status area; no `LogScreen` import in `busy.py`.
3. Tests: Textual pilot test with a fake slow client (sleep 0.5 s): status shows Working within 100 ms, a key press scrolls the list during the wait, Done appears, refresh happened; a failing command shows the error and re-enables the action.

## Rules
No change to commands or client method signatures. Do not touch the record screens (U3) or the filter bar (U5). Wording through `messages.py`.

## Gate
`just check`; `just gate-changed`. Report `docs/reports/P2-UX1/U2.md` at most 15 lines. Subject `P2-UX1-U2:`.
