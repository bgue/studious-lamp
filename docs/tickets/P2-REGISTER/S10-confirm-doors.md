# S10 a person can confirm, refuse and void from the web and the command line   kind: piece   review: full (security)
Branch `p2/register-s10` off `p2/register-t13`, worktree `/home/user/wt/register-s10`. No new command, event, schema, word or route rule: three
commands that exist get their doors. Stop above 330 production lines.

## Why
A recorded step is confirmed on the web only through a done assignment. Without an assignment `ConfirmStep`, `RefuseStep` and
`VoidTraveler` are API commands only, so a QC lead cannot get a weld earned, or end "CHANGED - check before work", without a developer.

## Web (`tl_web/pages/`, its own page module `step_confirm.py`; pattern `assignment_confirm.py`)
1. `GET /web/p/{project}/travelers/{key}/steps/{step_key}/confirm`: what the confirmer sees of the step in state Recorded: name, attempt,
   quantity and unit, done at, how many recorded it, `the facts disagree`, the evidence links the traveler page shows. Never an account id as text.
   A step in another state: "This step is not waiting for confirmation." A hidden, unknown or cross-project traveler: the 404 page.
2. `POST` the same path: `ConfirmStep` with the attempt and the seen fact ids of the form (hidden inputs, as in `assignment_confirm.py`); the
   traveler id comes from the server's own read, never from the form. Success goes back to the traveler page.
3. `POST .../refuse` with a reason: `RefuseStep`. `POST /web/p/{project}/travelers/{key}/void` with a reason: `VoidTraveler`.
4. The traveler page: a "Check" link on each Recorded step (to page 1), and a "Void traveler" form in a closed `<details>` with the sentence
   "The steps confirmed on it stop counting." for a traveler that is Open or In progress.
CSRF on every POST; `run_command` and nothing else; every refusal is the command's own text; no check of the page's own on who may act.

## Command line (`tl_mod_route/cli.py`, group `tl traveler`, beside `ls` and `show`)
5. `confirm KEY STEP --project P`: prints what page 1 shows, asks "confirm this step?", then sends the attempt and fact ids it printed.
   `--yes` answers the question. `refuse KEY STEP --reason TEXT`. `void KEY --reason TEXT` asks first, `--yes` answers.
   Reads and writes through the same clients as the other verbs of the group and of `tl insp verify`. Printed text is escaped as elsewhere.

## Must hold (tests, both databases where the ledger is written)
- The doer is refused with the command's text on web and command line; nothing is written. Same for the author of the step's check sheet.
- A fact recorded between the look and the send refuses (stale view), on web and command line. The command line sends the ids it printed, not
  a second read.
- A step under a route that says `sign`, or whose form changed after recording: whatever the command answers today, unchanged.
- A restricted traveler answers a person who may not read it as an unknown key does: same bytes, on all five doors.
- A viewer without the word: refused by the command; an agent token cannot use the pages (as for the other write pages).
- After a confirm through the web a register weld's scope item shows the new percent. After `void` + `create-travelers` "CHANGED" is gone.
Mutants (sentinel plus 5): ids read again at POST; attempt taken from a fresh read; CSRF left out on refuse; 404 page replaced by a text that
names the traveler; void without asking.

## Documents
`docs/runbooks/technical-register.md`: "Travelers and holds" and "CHANGED" tell the screens and commands. Also correct its claim that confirming
has no screen: work given out as an assignment is confirmed on the assignment's page, which confirms its steps. Reference page: the doors.
README of tl-web and the route package: one line each. Report: `docs/reports/P2-REGISTER/S10.md`, at most 40 lines.

## Allowed paths
`packages/tl-web/src/tl_web/pages/{step_confirm,travelers}.py`, `templates/{step_confirm,traveler}*.html`, the page registry of tl-web;
`packages/tl-modules/route/src/tl_mod_route/cli.py`; tests of tl-web, route, tl-cli, `tests/confidentiality/`; the documents above; pins that `just pins`
names. Not: route handlers (another piece changes them next), schema, `test_web_imports.py`, viewer pages, `packages/tl-modules/models/**`,
root `AGENTS.md`, `DEFERRED.md`.
## Gates (one at a time)
`just check`; `just gate` on route tests, on `packages/tl-cli/tests`, on the tl-web test files you touch plus `test_web_travel*.py` and
`test_web_assignment*.py`, on `tests/confidentiality/test_rt1_walk.py`; `just gate-pg` on your own test files; `just pins`; `just gate dev/tests`.
