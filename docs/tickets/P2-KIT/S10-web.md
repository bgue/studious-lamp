# P2-KIT-S10 — registers on the web

kind: piece | labels: web, access | review: full | wave 3 (needs S5, S7, S8) | branch `p2/kit-s10-web`

## Goal
`/web/p/{project}/registers/{slug}` is the register log; the generic record page shows the declared fields and children; the
action and create routes run kit commands. Works at phone width. A new kit module adds no page.

## Context
`tl_web/log.py`, `tl_web/pages/requisitions.py`, `tl_web/{actions,create,record,reads,routers,present}.py`,
`tl_tui/kit_ui.py`, `packages/tl-web/README.md`, `packages/tl-web/tests/test_web_imports.py` (add one line, the new page module, to its `PAGE_MODULES`; nothing else there).

## Allowed paths
`packages/tl-web/src/tl_web/pages/registers.py` (create), `tl_web/{actions,create,record,reads,routers,log}.py`, templates those
use, the navigation list, `packages/tl-web/tests/test_registers*.py`, `docs/reports/P2-KIT/S10.md`.

## Rules
1. The gates stay as they are and in their order: a command must have a row (`find_action`, `find_create`) **and** be offered by
   the server for that record now; CSRF; `run_command`. Only the table lookup widens. State in the report the before and after
   of `_gate` in both files.
2. Unknown slug, missing word and hidden record follow the other logs' answers (404 page, one text).
3. Pickers read through `register_options`; the form posts the option's id, which must be among the
   options read again as the acting person, as `create.py` does for its own reads.
   A required choice starts empty, as in the terminal.
4. Navigation shows a register only to a person who holds its view word.
5. The web package's imports stay inside what `test_web_imports.py` allows: go through `present` and the API client.

## Tests
The log with each filter and list; panel; record page; every scaffold action offered and run; a command that is not offered; a
command with no row; a forged record id of a hidden request in a create; a person without the word; a second register from a test
module; no horizontal scroll at 390 px (browser test, trace off). Mutants: the offer check; the CSRF dependency; the word.

## Gate
`just check`; `just gate packages/tl-web/tests`; `just test-js`; `just gate tests/confidentiality/test_paths_equal_old.py`.
