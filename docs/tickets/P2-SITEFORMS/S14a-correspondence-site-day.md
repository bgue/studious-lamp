# P2-SITEFORMS-S14a: correspondence dates and response clocks use the site day

kind: piece | tier: builder | review: full | depends: S12 | branch: p2/sf-s14a from p2/sf-r8-plan | status: staged | harm: HI

## Why
`handlers/common.py:59,63` take the UTC date. In Toronto from 19:00 (20:00 summer) to midnight a person sees:
| Where | Wrong |
|---|---|
| `handlers/mail.py:110`, `items.py:138`, `commercial.py:325`, `triage.py:190` | received one day late, so every response due date is a day late |
| `commercial.py:283-287` | `aware_on` defaults a day late: a contract time bar shows one day more than there is |
| `technical.py:212,381` | `required_by` = today is refused "before today" |
| `resolve_date` callers: `responses.py:251`, `issue.py:97`, `technical_flow.py:224,336`, `commercial_flow.py:168,299`, `clocks.py:251` | today's date is called back-dated and needs a reason |
| `clocks.py:533` (ExpireClocks) | a clock due today is stored Expired while the site day runs |
| `views.py:233,464`, `reports_technical.py:89`, `reports_commercial.py:96`, `export.py:131`, `tl_cli/corr_report.py:140` | days left one short, items overdue early |
| `evidence.py:271` | `as_of` a day cuts off at 19:00; folded days (`evidence.py:156,251`) are UTC days |
None of these sits in a projector: every stored date comes from the handler, so a rebuild gives the same rows.

## Build
- `handlers/common.py`: `site_today(conn, scope) -> date` = `sitetime.site_day(conn, scope, now())` (keep
  `now()` as the one clock, so `frozen_today` still works). `resolve_date` takes `today: str`.
- Every row of the table passes the site day of the record's scope. `threads.py:155,191`, `responses.py:272,290`,
  `technical_flow.py:415,487`, `commercial_flow.py:355,380`, `confidentiality.py:132`, `triage.py:201`,
  `domain.py:326` too.
- `plausible_date` keeps the UTC date: it only bounds 366 days and 50 years.
- `reports_technical.py:106` and any other `created_at[:10]` subtracted from the new today: take the site day of
  `created_at`, or "days open" reads -1 for an item raised in the evening.
- `evidence.py`: the cut-off is the site midnight (`sitetime.day_end`), folded days are site days (Q30).
- Stored events are not rewritten; no event, schema, table or command model change. A read of a scope with no
  records answers as it does today (test it: `zone_of` on an unknown project must not turn `[]` into an error).

## Tests (`tests/test_site_day.py`, new; both databases; zone = default Toronto; clock by patching `common.now`)
| clock (UTC) | site day | checks |
|---|---|---|
| 2027-01-16T00:30Z | 01-15 | mail ingest `received_on`; `aware_on` default; `required_by="2027-01-15"` accepted; `aware_on="2027-01-16"` refused; `responded_on="2027-01-15"` needs no reason |
| 2027-01-16T07:00Z (02:00) | 01-16 | same dates as UTC (control) |
| 2027-01-16T04:59Z / 05:00Z | 01-15 / 01-16 | a clock due 01-15: ExpireClocks leaves it / expires it; days left 0 / -1 |
| 2027-07-16T03:59Z / 04:00Z | 07-15 / 07-16 | summer boundary, `received_on` |
| 2027-03-14T04:59Z / 05:00Z, 03-15T03:59Z / 04:00Z | 03-13 / 14, 14 / 15 | spring change |
| 2027-11-07T03:59Z / 04:00Z, 11-08T04:59Z / 05:00Z | 11-06 / 07, 07 / 08 | fall change |
Plus: `project.time_zone` America/Vancouver at 2027-07-16T06:30Z gives 07-15; evidence `as_of=2027-01-15`
includes an event recorded at 2027-01-16T00:30Z; an item raised at 00:30Z has 0 days open.
Then grep the module's tests, `dev/demos/` and testkit worlds for "today" taken from the real clock; a test
that would fail between 19:00 and midnight sets its world to UTC (as S12 did) or takes the site day. Report it.

## Mutants (sentinel plus 4)
(1) `site_today` back to `now().date()`; (2) `_aware_on` only; (3) ExpireClocks only; (4) evidence cut-off.

## Gates and docs
`just check`; `just gate packages/tl-modules/correspondence/tests packages/tl-cli/tests/test_cli_corr.py
packages/tl-core/tests/test_sitetime.py`; `just gate-pg packages/tl-modules/correspondence/tests`; `just pins`.
Docs: one line in `docs/runbooks/correspondence.md` (dates are the site's); with it, add `dev/tests` to the gate.
Report `docs/reports/P2-SITEFORMS/S14a.md`.

## Allowed paths
`packages/tl-modules/correspondence/{src,tests,testing}/**` (`src/.../testing.py` included),
`packages/tl-cli/src/tl_cli/corr_report.py`, the runbook, the report. Not `tl_api/routes/**` (a docstring edit
moves `openapi.json`, S14c's neighbour) and not `DEFERRED.md`. No overlap with `p2/register*`.

## What a person on site sees
Before: A letter logged at 20:00 is dated tomorrow and its answer looks due a day later than it is.
After: It carries the date on the site's calendar, and a clock expires at site midnight.
