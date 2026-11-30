# P2-UX1-U3a report: RecordPage base, punch and permit on it
Deviations: (1) report is `P2-UX1-U3a.md` (name per the commit prefix; the spec says `U3a.md`). (2) `keymap.py` not touched: its
`CONTEXTS` tuple is pinned by `test_keymap.py` ("provided; do not edit") and U4 owns the file; the key bar uses `log_text.key_label`.
(3) `p` is reserved but not shown on the key bar: nothing folds on a record page yet (U5 adds the panel fold in this base), so the
bar reads `F5 reload  Esc back`. (4) One test outside tl-tui removed: `tl-modules/permits/tests/test_permit_actions.py::
test_the_screen_state_table_is_inside_the_offers` read `permit_text.ACTIONS`, which is gone (the screen has no state table now).
(5) Wording lives in `record_page_text.py` (not `messages.py`, which holds Textual message classes only). `log_screen.py` untouched.
What: `widgets/record_page.py` `RecordPage` (NEW; Phase 1 `RecordScreen` untouched) + pure `record_page_text.py`. Page: breadcrumb,
identity line first, state line, sections, action bar, key bar, status. Subclass gives `read` (record and offers, ONE off-thread
read), `page`, `number_title`, `ask_for`, `build`, `KEYS`, `DOOR`. Punch: offers from `allowed_actions`; permit: `detail.actions` (H1).
Commands go through U2 `run_command` (`Working: Clear P123-PUN-0001...`, `Done: ...`, `! Could not approve ...: <the command's words>`).
Server offers never dropped: an offer without a form is named `CLI: Edit, Void` (punch Edit and Void). Permit has forms for all nine
(new: `i` IssuePermit with precaution ids from the type table, `n` CancelPermit with a reason); party refusals show as the command's text.
Not-found (hidden or missing) shows one text `This record could not be read.` (all five screens; the crumb drops the number, no status).
Keys: reserved `F5`, `Esc`, `p`; `check_keys` runs in `__init_subclass__`, so a clashing class fails at import (test defines one).
Lint rows owned by U3a fixed and removed from `lint_known.txt` (6): empty Where/Work sections collapse to one sentence (builder-local
`collapse_empty`), punch blank-category state line, gas times drop `UTC` from the line and the heading says `Gas tests (UTC)`.
Pins changed (rule 12): `permit_text.ACTIONS` and its docstring test; gas line text and heading in `test_permit_text.py`; `#punch-*` and
`#permit-*` ids to `#rp-*` and the not-found texts in the two screen tests; `fixtures/lint.py` OUTSIDE_EXCLUDED gets 3 hook rows.
Tests: `test_record_page.py` (36+: bar equals offers per state and per reader level, F5, Esc, Working then Done, off-UI-thread, one read
per load, clash), `test_record_walk.py` (5 readers x 2 screens: whole screen and both bars equal for hidden vs missing, no command key
answers, one not-found text; rows are `WalkRow` data, U3b adds a row only). The walk's hidden record is a fake that answers as the
server does; the server-side five-reader walks are the module/API tests (H1). No real-ledger TUI walk was built (see Open).
Behaviour change: after a refused command the page is not read again (U2's helper reloads on success only); F5 refreshes a stale version.
Gate: `just check` green (at c2259fd1). `just gate` (paths: the 7 U3a test files, tl-tui, tl-modules/permits) has waited >2 h on the heavy
lock queue and is still running in the worktree: result NOT yet in; read `.gate/summary.txt` (ends `EXIT n`). Targeted runs: 96 + 36 + 27 tests green.
Mutation: sentinel killed; 5/5 targeted killed (+1 test: clash keys named literally, the set-derived ones missed a mutant on the set).
Note: a stray mutation loop of mine briefly left `p` out of RESERVED_KEYS in c2259fd1; fixed in 37672e30 (pin test caught it).
Open: Q1 a real-ledger walk of a hidden punch/permit through `EmbeddedClient` (needs a restricted-record world like `permit_world`)?
Resume: branch p2/ux1-u3a-record pushed at 37672e30 + this report; remaining: the gate result, then review.
