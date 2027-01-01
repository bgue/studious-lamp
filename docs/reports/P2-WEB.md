# P2-WEB report, increment A: site pages on the phone

Written 2027-01-01 from `docs/tickets/P2-WEB/STATE.md`. Merge to main waits for the tranche release.

## Objective
A person on site opens the web on a phone, sees what is theirs today, and does the work from there. A link in a notice leads to the page.

## What shipped
15 units (8 tickets, 7 pieces), none abandoned, all merged into `p2/register`.
| Part | Result |
|---|---|
| Today (A-S1) | The landing page: one link per list the reader may open, counts from the reads those pages make |
| Inspections (A-T03) | State, mine and due-today filters; "Record result" opens the form where the server offers it |
| Permits (A-T04, A-S4) | Live permits with the time they were read, the whole list on request, hand back, suspend, resume |
| Feed (A-S3) | Posts and cards, read only |
| Links (A-S2, A-S5) | Sign-in returns to the page that was opened, from a closed list; a record opens by its key |
| Lapsed permits (A-S5, A-S7) | The web and terminal record pages never show a lapsed permit as Active |
| Phone layout (A-T05) | Under 600 px a log reads as cards, the panel and its buttons stand above the list |
| Under it (A-T00, T02, T06, T08, S6, T07) | Stubs and gate lines, read mirrors, site day and time, log hooks, the demo, docs |

## Gates of the owner
- A-G1 (three protected test files) and A-G2 (the sign-in return list): **approved 2027-01-01**, merged exactly as shown.
- ADR-0100 is still `proposed`. Its out-of-date points are listed in the plan README; the owner decides it.
- Proposed root `AGENTS.md` row: `docs/reports/P2-WEB/A-T07.md`.

## Owner questions, the default is built
W1 increments in the order A, B, C. W2 no punch page. W3 an offline outbox only on the owner's word. W4 approve, issue and verify stay off the
phone; suspend and resume are on it. W6 strict cookie and one tap. W7 English only. W8 one person per sign-in.

## Security
Reviews: A-S2, A-S3, A-S4, A-S5 one by one, then one review of the whole range (`7a5ef3ef4..1d93e8d3b`).
| Finding | Result |
|---|---|
| HI, plan: a lapsed permit read Active on the record pages | fixed (A-S5, A-S7); the general API reads are deferred |
| HI, closing review: on a slow line the Suspend form of one permit could stand under the number of another | fixed: every action form names its record, and the old panel takes no input until the new one is there; browser test |
| MD, older: a refusal was lost when another row was tapped while the act was being sent | fixed: the list takes no input until the answer is there |
| MD: a blind Resume; Suspend refused by harmless changes; a late failed gas test missed; an old Pass read as today's | fixed in A-S4 |
| MD, older: a hidden event can remove or split a feed card; enrichment cards name no record | deferred, core, before first site use |
| LO: 500 cut before the day filter; plain-text walk on empty pages; one-use code in the access log; others | fixed |

## Checks
- `just check` ok. Hosted full runs: 53139755838 at e59ef5edc and 53147076920 at 66cc8eda4, green but the known pillow job; the run at the
  closing head is in `docs/reports/STATUS.md`.
- Demo `dev/demos/P2-WEB-A.sh`: clauses 1, 2, 3, 4, 6, 7 PASS on SQLite and Postgres (clause 5 is pinned by tests).
- Older demos that read web pages: result in `docs/reports/STATUS.md`.
- Clock 60 days ahead at e59ef5edc: nothing new fails.

## Deferred (`docs/build-spec/DEFERRED.md`)
Before first site use: the lapsed state in general record reads (API, MCP, terminal lists and menu); the feed cards above.
Later: a record key with `/` has no web page.

## Learnings
L-P2-WEB-1 (dates in shared test worlds), L-P2-WEB-2 (look at the page at 390 px), L-P2-WEB-3 (a review of the whole range, with delays).
