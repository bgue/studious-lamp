# P2-WEB report, increment B: the office pages

Written 2027-01-01 from `docs/tickets/P2-WEB/B/STATE.md`. Merge to main waits for the tranche release.

## Objective
A planner, controller or reviewer reads in a browser what needed the terminal or the command line, and runs the weekly plan there.

## What shipped
11 units (8 tickets, 3 pieces) and the fixes of the closing review, none abandoned, all merged into `p2/register`.
| Part | Result |
|---|---|
| Proposals (B-T02) | The open proposals with their summary; read only, a person decides on the command line |
| Weekly plans (B-T03, B-S2) | Weeks, commitments, PPC; open, commit, done, missed, close |
| Look-ahead (B-T08) | Activities of a published schedule with their IWPs, 1 to 26 weeks |
| Commercial register (B-T04) | Items with value and time bar, for readers the register lets in |
| Sent forms (B-T05) | The submissions and their answers |
| Tags (B-T06) | The tag register |
| Today (B-T09), rough spots (B-T10) | Links to the six pages; cards fit a phone, acts beside Open, no empty box, permits say how many are active |
| Under it (B-T00, B-T01, B-S1) | Stubs, read mirrors, the demo |

## Gates of the owner
B-G1 (two protected test files, the dependency lines): **approved 2027-01-01**, merged exactly as shown. No other gate. ADR-0100 is still `proposed`.

## Owner questions, the default is built
B1: no accept or reject of a proposal in the browser. B2: no decision on a sent form in the browser. B3: no tool crib page.
Smaller choices made while the owner was away: `docs/adr/0103-decisions-while-the-owner-was-away-2027-01.md`.

## Security
Every page reviewed on its own, then one review of the range `b78c5ab05..0c1c6f700`, and two second reads of the fixes. No leak found.
| Finding | Result |
|---|---|
| MD: on a slow line a late "Close week" form replaced the "Done" form being filled in, so a tap could close the week | fixed: the last button pressed wins; browser test |
| MD: the same with "Open this week" and a row | fixed, browser test |
| MD, older: a refusal was lost, and the list stayed locked, when another button was pressed while a form was being sent | fixed, browser test; also when another answer arrives first |
| LO: a tag number with `..` opened another page's form in its panel | fixed |
| LO: unclassed tags, schedules and activities not said everywhere | said on both pages and in the README |

## Checks
- Full hosted run with Postgres 53188737361 at 82a70d45f: green. The run at the closing head is in `docs/reports/STATUS.md`.
- `just check` ok per unit. Browser and page tests after the fixes: 322 passed.
- Demo `dev/demos/P2-WEB-B.sh`: eight clauses PASS on SQLite at ef4e73099; Postgres in `docs/reports/STATUS.md`.

## Deferred (`docs/build-spec/DEFERRED.md`)
Before agents get a first site: the proposals list cuts before the class filter. Later: an outcome can be written for a hidden IWP of
the week by its id (not from the page); an act on a project that does not exist; the rough spots of the screenshot tour.

## Learnings
L-P2-WEB-4 (two buttons of one row), L-P2-WEB-5 (run the import test on every page branch).
