# P2-DEMOFIX: repair of the demos failing on trunk

Deviations: none from the allowed paths. No product code, test or schema was edited.
Row 203 of `docs/build-spec/DEFERRED.md` now says what is left (run time only).

## Causes and changes

| Demo | Cause | Change | sqlite | postgres |
|---|---|---|---|---|
| P0-I8-C | `tl record create` needs a sign-in; the demo account works only with `TL_ENV=dev` | `tl init --dev`, sign in to a session file in the temp dir; `TL_ENV=dev` for `tl` only | 65 s | not supported |
| P1-I1 | registers share one log screen (`#log-table`) | new table id, wait for the rows | 106 s | 127 s |
| P1-I2, P1-I2b | two refusal texts: module-gated commands name the access word, `require_controller` commands name the role | each expectation set to its command's text | 190 s, 132 s | 235 s, 172 s |
| P1-I4 | refusal text | module-gated lines name the access word | 220 s (earlier run, same script) | 261 s |
| P1-I5 | shared log screen; plain mode leaves the calendar out of the clock panel; refusal text | new ids and `current()`; technical details on before reading the calendar | 165 s | 200 s |
| P1-I6 | shared log screen; evidence key is `t`, not `e`; refusal text; year 2026 written in the script | new id and key, wait for the rows and assert they were read; current year in Toronto | 210 s | 285 s |
| P1-UX2 | the timeline is a table (date, who, event), no longer `who: event` | row pattern; order check unchanged | 126 s | 160 s |
| P2-W0 | passes, unchanged | none | 290 s (earlier run) | 357 s |
| P0-I8-D, P1-UX, P2-I5 | pass, unchanged; the last two are long | none | 159 s, 785 s, 1017 s | P0-I8-D not supported, 815 s, 1134 s |

No clause was removed and no check loosened. P1-I6 clause 8 is stricter: the empty notice list of a
plain user is now asserted on a read that has happened.

## Product faults

None found.

## Commands

- `TL_DEMO_BACKENDS=<backend> just demo <id>`, one at a time, each under `timeout 1500`: all pass. The sqlite runs of P1-I4 and P2-W0 are the ones made before this work started (logs in `/tmp/claude-0/dfx.N0tO`).
- `just check`: pass. `ruff` and `pyright` on the changed drivers: 0 errors.
- `TL_GATE_PART_CAP=7000 just gate dev/tests`: PASS, 482 passed in 205 s (no memory cap: systemd-run unavailable).
