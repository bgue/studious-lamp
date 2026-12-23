# P2-SITEFORMS-S12: one site day and one site shift, in the project's time zone

kind: piece | tier: builder | review: full | depends: P2-KIT closed (the combined tree is the base) | status: staged

## Why
A project's shift and day are worked out in two ways. The text notice (`tl_mod_forms/due_notice.py`) and quiet hours use
the project's zone, today a constant (`DEFAULT_ZONE`, America/Toronto). "My forms" (`GET /forms/my`, `tl form my`, the
`FORMS` text) and the permit shift (`tl_mod_permits/shifts.py`, called with a UTC time) use UTC. In Toronto, in winter:
- a shift with `permits.shift_start` 06:00 starts at 01:00, so permit expiry and sign-on follow the wrong shift;
- a daily form sent at 19:30 counts for the next day, so the next morning's form is missing from the list, while the
  text notice still asks for it.
Found by the demo at 01:45 UTC on 2026-12-23 (clause 3). Nothing is live. Must be closed before a site uses permits or
daily forms.

## Decisions (defaults taken; the owner may change them)
1. New setting `project.time_zone`: an IANA name, default `America/Toronto`, scopes platform, company, project, lockable.
   An unknown name is refused when it is set. This closes the per-project half of DEFERRED "Thread text by CLI ...".
2. Stored times stay UTC. Only the working out of a day or a shift changes. Event history is not rewritten.
3. A shift follows the wall clock. On the two days a year when the clock moves, the shift that holds the change is an
   hour shorter or longer in real time; its start and end keep their wall clock time.
4. A permit already issued keeps the end written in its event. The new rule applies to permits issued after it.

## Build
1. `tl_core.settings` or a small `tl_core/sitetime.py`: `zone_of(conn, scope) -> ZoneInfo`, `site_now(conn, scope, now)`,
   `site_day(conn, scope, now) -> date`. The clock is a parameter; nothing here reads it.
2. Permits: `shifts.shift_bounds` turns `at` into site time first; `form_source.py:343` reads the site day. Results are
   returned as UTC where they are stored.
3. Forms: `my_forms` callers (`routes.py`, `cli.py`, `message_catalog.py`), `distribution_list` callers, the `today` of
   `handlers/common.py` where it dates a distribution, and `due_notice` all use the same helper.
4. Notices: `NoticeEnv.zone_of` and the reply and relay paths read the setting; the constant stays as its default only.
5. One rule test: for each of the callers above, the same moment gives the same day and the same shift.

## Not in this piece
The other places that take "today" from the server or UTC (overdue and due dates in registers, punch, scaffold,
requisitions, materials, documents, constraints, reports): about 60 lines in 40 files, a list for S13 once this helper
is merged. No change to an event schema. No scheduler.

## Tests (exact moments, injected clock)
- Toronto, winter: 00:30 UTC is the evening before; a form sent then settles that evening's day, and the next morning's
  form is listed. The same for summer time.
- Shift start 06:00: 10:59 UTC and 11:01 UTC in January fall in different shifts; the permit end is 23:00 UTC for a day
  shift of 12 hours.
- Both clock changes: the shift bounds keep their wall clock time and never overlap or leave a gap.
- A project with another zone (`America/Vancouver`) beside a Toronto one: each has its own day.
- An unknown zone is refused with a plain message; a hidden project answers as a missing one.
- The web list, the command line, the `FORMS` text and the notice agree at 40 moments across a week.
- Mutation: sentinel and at most 5, among them "use UTC in one caller".

## Gates
`just check`; `just gate` on forms, permits, channel, settings tests and `packages/tl-core/tests` files that name a zone;
`just gate-pg` on forms, permits, channel. Demo clauses 3 and 5 run with the clock at 01:45 UTC.
Human review: the new setting (settings are a reviewed list) and permit expiry are owner items; pending is logged.
