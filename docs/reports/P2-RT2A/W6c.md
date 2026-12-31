# Report — P2-RT2A-W6c

Branch: `p2/register-rt2a-w6c`   Commit: `P2-RT2A-W6c: list the travelers due for a reconfigure on the web` (base: W6a branch, `d0f3537d9`)

## Deviations
- Consequential pin, as W6a did: `MIRRORS` gets `list_reconfiguration_due` (count 76 to 77), a `cases()` entry in `test_web_reads_mirror.py`.
- Reader in the new tests is `dora` (route superuser who reads the restricted item), not `con`: `con` does not see the restricted traveler.
- Wording the ticket did not name (mine): `after` longer than 200 characters answers 422 `the page key is longer than 200 characters; start the list again`.
- Not edited: `test_web_imports.py`, `travelers.html`, model and drawing viewers, `schema/`, generated code.

## Changed files
- `packages/tl-web/src/tl_web/reads.py`: `list_reconfiguration_due` via `_call_view`; `MIRRORS` row; `DuePage` under `TYPE_CHECKING`.
- `packages/tl-web/src/tl_web/pages/step_confirm.py`: `GET /p/{project}/reconfiguration-due`, `DUE_LIMIT`, `DUE_WHY`, `AFTER_LONG`, `More` link via `urlencode`, row links via `quote(..., safe='')`.
- `packages/tl-web/src/tl_web/templates/reconfiguration_due.html` (new): table, `No traveler is due.`, `More`.
- `packages/tl-web/tests/walk.py`: one `NO_RECORD_TEXT` entry.
- `packages/tl-web/tests/test_web_reads_mirror.py`: count 77, one case.
- `packages/tl-web/tests/test_web_reconfiguration_due.py` (new): 11 tests, green on sqlite and postgres.
- `docs/reports/P2-RT2A/W6c.md` (this report).

## Commands and output
```
$ TL_GATE_PART_CAP=7000 just gate packages/tl-web/tests/test_web_reconfiguration_due.py
part 1: exit 0, 11 passed in 29.45s
gate: PASS
$ TL_GATE_PART_CAP=7000 just gate packages/tl-web/tests/test_web_reconfigure.py
part 1: exit 0, 19 passed in 46.07s
gate: PASS
$ TL_GATE_PART_CAP=7000 just gate packages/tl-web/tests/test_web_reads_mirror.py
part 1: exit 0, 34 passed in 8.75s
gate: PASS
$ TL_GATE_PART_CAP=7000 just gate packages/tl-web/tests/test_web_imports.py
part 1: exit 0, 8 passed in 8.37s
gate: PASS
$ TL_GATE_PART_CAP=7000 just gate packages/tl-web/tests/test_web_confidentiality_walk.py
part 1: exit 0, 37 passed in 86.32s (0:01:26)
gate: PASS
$ TL_PG_URL=… uv run pytest -q --adapters postgres --basetemp=… tests/test_web_reconfiguration_due.py
11 passed in 44.99s
$ uv run python dev/tools/gen_pin_manifest.py   (no change)
$ just pins
pins: 19 entries, 101 s, exit 0
hidden-sql headroom: 13538 bytes (cap 20000, largest statement 6462)
$ flock /tmp/claude-0/tl-pyright.lock just check
All checks passed!
0 errors, 0 warnings, 0 informations
generated files are up to date (1321 files)
licences ok   (exit 0)
```

## Tests added
- `test_web_reconfiguration_due.py` (11): rows and links, hidden absent for `rob`, `More` walk at limit 1, empty page with `next`, the three words, `after` 422 and NUL, no due travelers, agent 401, escaping.

## Learnings (proposed)
- A new scope item is hidden from everyone until classed: call `world.set_class(item, "internal")` before `world.traveler(...)` by a plain user.
- In the web world the restricted traveler is read by `dora` (superuser), not `con` (route superuser only).
- `uma` holds `route.view` by default, so a plain user gets the due list (200), not a refusal.

## Open questions / Blocked
- The 422 text for an over-long `after` is my wording; the ticket gives no text. Confirm or replace.
- The reader never returns an empty page with `next` set (`reconfigure_reads.due` gives `None` when no row is read); the template's empty-page-with-`More` case is covered by a stubbed client only.
