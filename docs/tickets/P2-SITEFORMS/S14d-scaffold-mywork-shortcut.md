# P2-SITEFORMS-S14d: scaffold next inspection, "my work today" and the date shortcut use the right day

kind: piece | tier: builder | review: full | depends: S12 | branch: p2/sf-s14d from p2/sf-r8-plan | status: staged | harm: HI

## Why (all from 19:00, 20:00 summer, to midnight Toronto)
| Where | A person sees |
|---|---|
| `scaffold/hooks.py:95,106` | (HI) an inspection done at 21:00 is dated tomorrow and the next one falls due a day late |
| `tl_api/routes/assign.py:125` (web pages `travelers.py:121`, `assignments.py:106`), `assign/cli.py:185` | "my work today" shows tomorrow's assignments; tonight's drop off |
| `tl_tui/widgets/forms_log.py:372` | typing `t` in a date question stores tomorrow in the answer |
No projector: the scaffold days are values of the event, so a rebuild gives the same rows.

## Build
- Scaffold: erect uses `sitetime.site_day(ctx.conn, ctx.cmd.scope, ctx.now)`; inspect stores
  `inspected_on = site_day(..., moment)` and derives `next_due_on` from it. The "before registered" guard stays
  `at[:10] < created_on` (both UTC; comparing a site day with a UTC day would refuse a same-evening inspection).
- Assign: route and CLI default to `sitetime.site_day(conn, "project:<id>", utcnow()).isoformat()`; a given
  `today` / `--day` is unchanged. Order: after the access check; an unknown or hidden project answers as before.
  Do not change the route docstring or parameter text (OpenAPI).
- TUI: the terminal's own day, `current_clock().now().astimezone().date()` (no setting: the TUI holds no
  database; the clock stays injectable).
- Calendar day, not shift day: at 02:00 "my work" shows the new date (Q28).

## Tests (both databases for scaffold and assign; default Toronto)
- Scaffold (patch the handler clock; interval default 7): inspect `at=2027-01-16T02:00Z` -> `inspected_on`
  2027-01-15, `next_due_on` 01-22 (old: 16, 23). `at` 07:00Z (02:00) -> 16, 23. Erect at 2027-07-16T03:59Z ->
  due 07-22; 04:00Z -> 07-23. Spring: inspect 2027-03-14T04:59Z -> 03-13, due 03-20; 05:00Z -> 14, 21.
  Fall: 2027-11-07T03:59Z -> 11-06, due 11-13; 04:00Z -> 07, 14. Registered and inspected the same evening:
  accepted. `project.time_zone` America/Vancouver, 2027-07-16T06:30Z -> 07-15.
- Assign (`tests/test_site_day.py`, route and CLI): window 01-15..15, clock 2027-01-16T00:30Z -> listed;
  07:00Z -> not listed; `--day 2027-01-16` at 00:30Z -> not listed. Summer 2027-07-16T03:59Z / 04:00Z.
- TUI (`test_forms_screens.py` or new): clock 2027-01-16T00:30Z, `TZ=America/Toronto` + `time.tzset()`,
  `t` -> 2027-01-15.
Grep demos and tests for a real-clock day that now differs in the evening; fix and report.

## Mutants (sentinel plus 4)
(1) `inspected_on = at[:10]`; (2) erect back to `ctx.now.date()`; (3) route default back to `date.today()`;
(4) CLI default back.

## Gates
`just check`; `just gate packages/tl-modules/scaffold/tests packages/tl-modules/assign/tests
packages/tl-cli/tests/test_assign_cli.py packages/tl-tui/tests/test_forms_screens.py
packages/tl-tui/tests/test_form_runner_text.py packages/tl-web/tests/test_web_assignment.py
packages/tl-web/tests/test_web_traveler.py`; `just gate-pg packages/tl-modules/scaffold/tests packages/tl-modules/assign/tests`;
`just pins`. Report `docs/reports/P2-SITEFORMS/S14d.md`.

## Allowed paths
`scaffold/src/tl_mod_scaffold/hooks.py`, `scaffold/tests/**`, `assign/src/tl_mod_assign/cli.py`,
`assign/tests/**`, `tl-api/src/tl_api/routes/assign.py`, `tl-tui/src/tl_tui/widgets/forms_log.py`, new tests
beside those named, the report. `p2/register*` changes `tl-web/tests/test_registers.py` and
`tl-tui/tests/test_embedded_client.py`: do not edit either. Not `DEFERRED.md`.

## What a person on site sees
Before: An evening scaffold check is dated tomorrow; tonight's job is gone from "my work".
After: Both use the date on the site.

## Round 2 (from the full review of ce4539bd2; safety)

Finding F1 HI, proven: `next_due_on` is a site day, but `readiness.py` compares it with the job's UTC day. Australia/Perth, inspected at site
16th 06:00, due 23rd: at site 24th 07:00 the job's day is still the 23rd, so an overdue scaffold reads usable. This piece brought it in.

1. `tl_mod_scaffold/readiness.py`: a scaffold is in date only while `next_due_on` is on or after **the later of** the caller's `today` and the
   site day now (`sitetime.site_day(conn, iwp.scope, <the module's clock>)`). Never more permissive than before, whatever the caller passes.
   Correct the docstring of `evaluate` (it says no other clock is read). One clock seam, so tests fix it. Existing tests keep their
   assertions; where one passes a past `today`, fix the clock in its fixture.
2. The day that due and overdue are counted from is the site day, by one helper, in: API `routes/scaffold.py` (3) and `routes/registers.py`; CLI
   `kit_group.py`; MCP `kit_tools.py`; TUI `embedded.py` (the 3 scaffold reads) and `widgets/register_log.py`; web `pages/registers.py`.
   A screen that has no connection takes the day from the read it shows (as the RFI panel does with `as_of`), not from the machine. If that
   needs a new response field, add it as optional and last, and say so; do not refresh `openapi.json` or its baseline.
   For a list over several projects (scope `company` or none), say which day is used and why.
3. `inspections_due.py`: `today` stays a parameter of the run. Its docstring says the caller passes the site day. No production caller exists.
4. Report: correct "Mixed day comparisons" (east of the server too). Run `dev/demos/p2_rt1_demo.py` once.

Also allowed: the files above, their tests, `packages/tl-core/src/tl_core/kit/` or `sitetime.py` for the one helper, testkit fakes.
Not in this piece: punch, permits, materials, quality and labour checks; list any that compare a site day with a UTC day in the report, one line each.
Tests, fixed clocks: Perth at the instant above gives blocked; Toronto on a UTC server in the evening of the due day: the lists do not say
overdue, and readiness errs on the blocked side only; one test per surface in 2 that fails if the machine's day comes back; both adapters for 1.
Mutants: sentinel, `later of` -> `earlier of`, `later of` -> caller's day only, one surface back to `date.today()`.
Gate: `just check`; `just gate` on scaffold, kit, and the touched API, CLI, MCP, TUI and web test paths; `just gate-pg` on scaffold.
