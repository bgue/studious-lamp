# P2-WEB B-S2: the weekly plan run from the web

## Built
- `pages/weeks.py`: `week_form` and `week_act` replace the stubs (open, commit, done, missed, close),
  run through `run_command` with `source="web"` and `expected_version`.
- Action bar of an open week: Commit, Close week (only with the word of `CloseWeek`) and, when the
  week shows a commitment, one Done and one Missed; the form asks the IWP. A closed week: none.
- `templates/weeks.html`: "Open this week", only when no listed week is open and this one is not listed.

## Review fixes (F1 to F4, all done)
- F1: one Done and one Missed button (spec amended). Chromium at 390 px, 12 commitments: bar 108 px,
  a real refusal (Close with unjudged commitments) and the other row on screen and tappable. With
  per-commitment buttons that test fails (the tap times out).
- F2: no Open button when this week is listed; `This week is closed already.` (409).
- F3: the weeks are read before the week comparison. F4: the Foreman label says the form and default.
- Added: Open on a site day of 2027-01-01 opens 2026-W53; Close with an unjudged commitment.

## Checks
- First build: tests first, 8 of 10 red against the stubs.
- `just check`: passed.
- The five files of the spec: 83 passed (SQLite) before the phone test fixture was completed; after it
  the two weeks files again: 23 passed. Browser tests among them.
- The new file builds on `fresh_world` (SQLite only, `conftest.py` says why), so no Postgres run.
- No `just gate` (box rule: the full suite runs on GitHub).

## Mutation (rerun after the fixes; new file, browser tests left out)
| Mutant | Result |
|---|---|
| sentinel: the POST always answers 404 | killed (8 failed) |
| outcome key resolved among all IWPs, not the week's commitments | killed |
| version not compared | killed |
| Close button shown to all | killed |
| Open takes any week | killed |
4/4 targeted killed.

## Choices and limits
- `ctl` is granted the role `superuser` in the test: there is no role named `controller`.
- A commit with an IWP already in the week is the 404 (the picker leaves it out).
- An IWP or miss-reason list that is empty gives an empty picker, not the terminal's sentence.
- "Open this week" is in the page's own block, which `tl.js` does not make inert while a row's panel
  loads, and a late Open form still lands in the panel. That form belongs to no listed row and names
  its own week, so no row's week gets another's form. Making it inert needs `tl.js` (not allowed).
- The slow-line test covers Done; Commit, Missed and Close share the same path in `tl.js`.
- `packages/tl-web/README.md` is outside the allowed paths and does not yet mention the week acts.

## Blocked
Nothing.
