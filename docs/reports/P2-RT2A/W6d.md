# Report — P2-RT2A-W6d (`tl traveler preview | reconfigure | due | location`)

Branch: `p2/register-rt2a-w6d`   Commit: one commit, `P2-RT2A-W6d: ...` (not pushed, not merged)

## Deviations
- Outside Allowed paths: `packages/tl-cli/tests/test_traveler_cli.py` changed only its verb list (now nine verbs). The check failed as the ticket anticipated; named here.
- `dev/gate.sh` takes no `-n` option, so the gate ran without `-n 2`.
- `due` logic is not in the CLI: it is `tl_mod_route.reconfigure_reads.due`, which the API route also calls. The CLI calls it directly.
- Reads run as `viewer_for_actor(--actor)` inside `use_viewer`, as the acts do, not the session viewer that `show` uses.
- `location` refusal test patches `require_command_access` for `SetTravelerLocation` only: `step.record` is held by every user.

## Changed files
- `packages/tl-modules/route/src/tl_mod_route/cli.py` — four verbs and helpers `_preview`, `_shown`, `_no_traveler`; docstring.
- `packages/tl-cli/tests/test_cli_reconfigure.py` (new) — 22 tests.
- `packages/tl-cli/tests/test_traveler_cli.py` — verb list only.
- `docs/reports/P2-RT2A/W6d.md` (this report).

## Commands and output
```
$ flock /tmp/claude-0/tl-pyright.lock just check        (exit 0; tail)
0 errors, 0 warnings, 0 informations
generated files are up to date (1321 files)
event schemas are additive over the baseline (baseline stale: `just compat-update`)
licences ok
$ uv run python dev/tools/gen_pin_manifest.py           (exit 0, no file changed)
$ TL_GATE_PART_CAP=7000 just gate packages/tl-cli/tests/test_cli_reconfigure.py packages/tl-cli/tests/test_traveler_cli.py
bash dev/gate.sh packages/tl-cli/tests/test_cli_reconfigure.py packages/tl-cli/tests/test_traveler_cli.py
part 1: exit 0, 34 passed in 46.95s
gate: no memory cap (systemd-run unavailable)
gate: PASS
$ just pins                                              (exit 0)
part 1: exit 0, 254 passed in 90.37s (0:01:30)
gate: PASS
pins: 19 entries, 97 s, exit 0
hidden-sql headroom: 13538 bytes (cap 20000, largest statement 6462)
```
Preview (dora, no `--to`, route v2 published): `traveler P123-TRV-0001` / `target  co.acme.routes@1.1.0 v2` / `added  none` ... / `completes the traveler  no`.

## Tests (`packages/tl-cli/tests/test_cli_reconfigure.py`)
- `preview` — target and plan lines; default is the highest; writes nothing; hidden and missing answer alike; NUL key is missing; unknown `--to` errors; no view word refused.
- `reconfigure` — `--yes` moves it; `n` writes nothing; `y` moves it; a substituted hash is refused; no word refused, nothing written; hidden is missing.
- `due` — empty before a newer version; behind traveler by key; hidden left out; `--after`/`next` paging; `--limit` outside 1 to 100 is a usage error.
- `location` — the place `show` prints; hidden is missing; no word refused, nothing written.

## Learnings (proposed)
- `dev/gate.sh` rejects `-n`; a ticket that names it should not.
- A star import of a test module into a probe test runs every test in it; use explicit imports.

## Open questions / Blocked
- Output wording for `preview`, `location` and `due` (labels, the `located` line, no output for an empty `due`) was not fixed by the ticket; chosen as above. Confirm or adjust.
- The ticket's Stop note says due logic "lives only inside the API route"; it lives in `reconfigure_reads.py`. Confirm the supervisor's plan still applies.
