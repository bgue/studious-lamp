# P2-CI-S6 tests that expire

kind: piece | tier: builder | review: full | Status: ready | Branch `p2/register-expiry`
First expiry 2027-01-09. Tests only: no product line changes.

## Why
`test_intake_cli.py` began to fail on 2026-12-31: its item was received on a fixed day and passed the 30 days. The 353 test files with a date between
2026-11 and 2027-09 were run on 2026-12-31 with the machine clock 120 days ahead (`faketime`, SQLite); a second run at the real date took away what the
tool itself breaks. What is left really expires.

## Rule for every fix
1. Best: the whole test runs under one fixed clock, from the first record on. Patch the clock the code reads, as `test_readiness_day.py` does, before the
   world is made, so a record is never registered at the machine's time and dated on a fixed day.
2. Else: dates count from today (`datetime.now(UTC)` plus days), where the rule under test is about a distance and not a calendar day.
3. Never: a later year, a wider window, a skip, a weaker assertion. A day that matters (a DST change, a midnight) keeps its day, by rule 1.
4. The test keeps its meaning: say in one line each what it still proves.
A product fault found on the way is reported, not fixed.

## List
`docs/tickets/P2-CI/S6-list.txt`: the node ids and the first day each fails. Three permit files that ended on 2026-12-31 are already fixed on this branch by the
orchestrator (`WINDOW_FROM`, `WINDOW_UNTIL`): an example of way 2; they get the same review.
**Not seen by the search:** `faketime` breaks tests that start a child process or a lock with a timeout (schedule import, the P200 generator, the terminal over a
server). They fail under it at the real date too, so an expiry there would be hidden. Read the dates in these files (`packages/tl-modules/schedule/tests`,
`tl-cli/tests/*sched*`, `tests/tools/test_demo_project*.py`, `tests/extypes/test_cross_surface.py`, `tl-sim/tests`) and say per file why none expires, or fix it.

## Guard
`dev/tests/test_fixed_dates.py`: no. A grep cannot tell a fixed clock from a fixed date. Instead `dev/clock_ahead.sh DAYS [PATHS]` runs the dated files with the
clock ahead and prints only what fails there and not at the real date (needs `faketime`; exit 2 with one line when it is missing). At most 60 lines, `just
clock-ahead 60`. It is run by hand at phase exit; it is not in CI.

## Acceptance
Each listed test passes at the real date on SQLite and Postgres, and under `faketime -f +20d`, `+60d` and `+120d` (SQLite). `just check`; `just gate` of the
touched directories and `dev/tests`. Report `docs/reports/P2-CI/S6.md`, at most 60 lines.

## Allowed paths
The listed test files, the `testing.py` or `tl_testkit` world a listed test uses (only to take a clock), `dev/clock_ahead.sh`, `justfile` (one recipe), `dev/tests/`
(one test of the script's argument checks), the report. Not: `packages/tl-modules/models/**`, viewers, `packages/tl-web/tests/test_web_imports.py`, product code.
