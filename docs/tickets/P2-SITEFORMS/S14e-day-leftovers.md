# S14e the last places that take the wrong day   kind: piece   review: full   base: p2/kit

1. **Date question in the terminal form runner** (`tl_tui/widgets/forms_log.py`, `self.today`). S14d took the terminal's zone; the hosted run
   then failed `tl-tui/tests/test_form_runner_save.py::test_today_is_the_project_day_not_the_utc_day` (the zone of the clock is ignored).
   Wanted: `t`, `y`, `+N` and weekday names count from **the site's day**, sent by the server with a read the runner already makes for the
   project (an optional last field `as_of`, as `TechnicalView` and `KitPage` have). Without it (older server): the zone of the installed
   clock when one is set, else the terminal's day. The failing test and `test_t_in_a_date_question_is_the_day_of_the_terminal` both stay as
   they are and pass; add: terminal in UTC, site Toronto, 2027-01-16T00:30Z, `t` -> 2027-01-15. The same rule for a screen left open past midnight:
   the shift between the server's day and the terminal's is kept, not the day itself.
   A form distributed to the whole company takes the company's zone.
2. S14b review (DEFERRED row): `documents/handlers/documents.py:184` code list by site day; `handlers/common.py:80` bounds by site day; draft
   transmittal register day (`correspondence/sources.py:63`) by site day of its creation; a Perth case in `documents/tests/test_site_day.py`.
3. S14d row: punch `overdue` (API, CLI, MCP, TUI) by `tl_core.kit.common.due_day`; `tl_tui/kit_ui.py:285`: with no day, skip the day terms.
4. S14 row: `constraints/queries.py` due and overdue by site day. `engine.now_date` belongs to S16: do not touch awp readiness.
5. Remove the DEFERRED rows this closes.

Rules: a new response field is optional and last; no baseline refresh; stored days are not rewritten; no projector reads a clock or a setting;
the day is asked after the access check; error texts name nothing new. No viewer files. If constraints or punch need more than the day: stop.
Tests: fixed clocks, Toronto evening and Perth morning, one per surface, both adapters for 2 and 4. Mutants: sentinel plus one per item 1 to 4.
Gate: `just check`; `just gate` on **every** `tl-tui/tests/test_form*.py`, `test_punch*`, `test_kit*`, and the punch, documents, correspondence, forms
and constraint tests of core, API, CLI and MCP; `just gate-pg` on documents, forms and the core constraint tests.
