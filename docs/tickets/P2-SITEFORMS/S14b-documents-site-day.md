# P2-SITEFORMS-S14b: document control dates use the site day

kind: piece | tier: builder | review: full | depends: S12 | branch: p2/sf-s14b from p2/sf-r8-plan | status: staged | harm: MD

## Why
`documents/handlers/common.py:48` is the UTC date. From 19:00 (20:00 summer) to midnight Toronto:
- `resolve_date` (`revisions.py:273`, `transmittals.py:319,353`): the controller types today's date and is told it
  is before today and needs a reason; with no date the issue is stamped tomorrow.
- `revisions.py:230` (`revision_date`), `reviews.py:250,300,377` (`opened_on`, `responded_on`, `closed_on`): tomorrow.
- `reports.py:223,264` (`date.today()`, the server's date; CLI, API, MCP and TUI pass no `on`): a review due today
  is listed one day overdue.
No projector: every stored date is in its event.

## Build
- `common.py`: `site_today(conn, scope) -> str` from `sitetime.site_day(conn, scope, utcnow())`; `resolve_date`
  takes `today: str`. Handlers above pass it.
- `reports.py`: `on or sitetime.site_day(conn, scope, utcnow())` in both functions.
- Unchanged, because: `plausible_date` (`common.py:78`, pydantic validators, bounds of 366 days and 50 years);
  `documents.py:184` code list effective date (a code is usable a few hours early).
- No event, schema or model change. A report of a project with no records still answers empty.

## Tests (`tests/test_site_day.py`, new; both databases; default zone; patch `common.utcnow` and `reports.utcnow`)
- 2027-01-16T00:30Z: issue with no date -> `issued_on` 2027-01-15; `issued_on="2027-01-15"` needs no reason;
  `"2027-01-16"` refused future; `"2027-01-14"` needs a reason. Review opened and closed: 01-15.
- 2027-01-16T07:00Z (02:00): 01-16 (control).
- Review due 01-15: `overdue_reviews` at 01-16T04:59Z empty; at 05:00Z one line, `days_overdue` 1.
- Summer 2027-07-16T03:59Z -> 07-15, 04:00Z -> 07-16. Spring 2027-03-14T04:59Z -> 03-13, 05:00Z -> 03-14,
  03-15T04:00Z -> 03-15. Fall 2027-11-07T03:59Z -> 11-06, 04:00Z -> 11-07, 11-08T05:00Z -> 11-08.
- America/Vancouver at 2027-07-16T06:30Z -> 07-15.
Grep the module tests, `test_cli_doc*`, demos for a real-clock "today"; fix as S14a says and report.

## Mutants (sentinel plus 3)
(1) `site_today` back to UTC; (2) `reports.py` overdue back to `date.today()`; (3) `opened_on` only.

## Gates
`just check`; `just gate packages/tl-modules/documents/tests packages/tl-api/tests/test_api_documents_reads.py
packages/tl-cli/tests/test_cli_doc_report.py packages/tl-cli/tests/test_cli_doc_rev.py`;
`just gate-pg packages/tl-modules/documents/tests`; `just pins`. Report `docs/reports/P2-SITEFORMS/S14b.md`.

## Allowed paths
`packages/tl-modules/documents/{src,tests}/**`, `packages/tl-cli/tests/test_cli_doc*.py` (pins only), the report.
No overlap with `p2/register*`. Not `DEFERRED.md`.

## What a person on site sees
Before: At 20:00 a transmittal dated today is refused as back-dated.
After: Today on the site is today.
