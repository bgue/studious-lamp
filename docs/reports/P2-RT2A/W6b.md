# Report — P2-RT2A-W6b (web: set where a traveler is; links to reconfigure)

Branch `p2/register-rt2a-w6b`; one commit `P2-RT2A-W6b: ...` (not pushed, not merged).

## Deviations
- None outside Allowed paths. `test_web_imports.py` not edited.
- Complete state is tested by patching `WebReadClient.get_traveler` to report `state="Complete"`; the walk world has no helper that completes a traveler.
- The set-location form sits in a `<details>` element, like the void form.
- The refusal test patches `tl_api.commands.require_command_access` by dotted string for `SetTravelerLocation` only (importing the name from `tl_api.commands` fails pyright).

## Changed files
- `packages/tl-web/src/tl_web/pages/step_confirm.py`: POST `/p/{project}/travelers/{key}/location`, `PLACE_INVALID`.
- `packages/tl-web/src/tl_web/pages/travelers.py`: `place`, `location`, `reconfigure`, `due` flags.
- `packages/tl-web/src/tl_web/templates/traveler.html`: location line, form, both links.
- `packages/tl-web/tests/walk.py`: one row for the POST.
- `packages/tl-web/tests/test_web_location.py` (new): 11 tests (form and links, 40/41 characters, line break, escaping, Complete and Void, plain user, agent, CSRF, hidden equals missing).

## Commands and output
```
$ flock /tmp/claude-0/tl-pyright.lock just check
0 errors, 0 warnings, 0 informations
generated files are up to date (1321 files)
licences ok
$ TL_GATE_PART_CAP=7000 just gate packages/tl-web/tests/test_web_location.py
part 1: exit 0, 11 passed in 27.76s
gate: PASS
$ TL_GATE_PART_CAP=7000 just gate packages/tl-web/tests/test_web_traveler.py
part 1: exit 0, 6 passed in 15.65s
gate: PASS
$ TL_GATE_PART_CAP=7000 just gate packages/tl-web/tests/test_web_reconfigure.py
part 1: exit 0, 19 passed in 50.17s
gate: PASS
$ TL_GATE_PART_CAP=7000 just gate packages/tl-web/tests/test_web_reconfiguration_due.py
part 1: exit 0, 11 passed in 31.37s
gate: PASS
$ TL_GATE_PART_CAP=7000 just gate packages/tl-web/tests/test_web_reads_mirror.py
part 1: exit 0, 34 passed in 10.60s
gate: PASS
$ TL_GATE_PART_CAP=7000 just gate packages/tl-web/tests/test_web_imports.py
part 1: exit 0, 8 passed in 13.08s
gate: PASS
$ TL_GATE_PART_CAP=7000 just gate packages/tl-web/tests/test_web_confidentiality_walk.py
part 1: exit 0, 37 passed in 97.72s (0:01:37)
gate: PASS
$ TL_PG_URL=postgresql://postgres:postgres@localhost:5432/tl_test uv run pytest -q --adapters postgres ... test_web_location.py
11 passed in 48.51s
$ just pins
part 1: exit 0, 254 passed in 93.75s (0:01:33)
gate: PASS
pins: 19 entries, 100 s, exit 0
hidden-sql headroom: 13538 bytes (cap 20000, largest statement 6462)
```

## Learnings (proposed)
- `require_command_access` is re-exported from `tl_api.commands` as a private import; patch it by dotted name.

## Open questions / Blocked
- None blocking. The Complete rule uses a patched read; say if a real completed traveler is wanted.
