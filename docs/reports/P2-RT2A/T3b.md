# Report — P2-RT2A-T3b

Branch: `p2/register-rt2a-t3b`   Commit(s): the single T3b commit on this branch (`git log -1`)

## Deviations
none. Changed files are the five allowed paths plus this report.

## Changed files
- `packages/tl-web/src/tl_web/pages/assignment_acts.py` — `POST .../on-the-way`, `.../on-site`, `.../missed` (CSRF, `_act`, `BAD_FORM` for an empty reason)
- `packages/tl-web/src/tl_web/pages/assignments.py` — `_acts` puts on_the_way, on_site, done, missed into the shown list in card order; offer_again and confirm unchanged
- `packages/tl-web/src/tl_web/templates/assignment_acts.html` — `missed` block (`reason` required, maxlength 300, button `Mark missed`)
- `packages/tl-web/tests/walk.py` — three rows, one per new POST
- `packages/tl-web/tests/test_web_assignment_acts.py` — six tests (below)
- `docs/reports/P2-RT2A/T3b.md` — this report

## Commands and output
```
$ unset UV_NATIVE_TLS; flock /tmp/claude-0/tl-pyright.lock just check   (TL_GATE_PART_CAP=7000)
All checks passed!
0 errors, 0 warnings, 0 informations
4124 files already formatted
generated files are up to date (1317 files)
event schemas are additive over the baseline (baseline stale: `just compat-update`)
licences ok
exit 0

$ .venv/bin/python -m pytest packages/tl-web/tests/test_web_assignment_acts.py -q
30 passed in 77.59s (0:01:17)

$ TL_GATE_PYTEST_ARGS="-n 2 --dist loadfile" just gate packages/tl-web/tests/test_web_assignment*.py packages/tl-web/tests/test_web_imports.py packages/tl-web/tests/test_web_confidentiality_walk.py
part 1: exit 0, 108 passed in 154.80s (0:02:34)
gate: no memory cap (systemd-run unavailable)
gate: PASS

$ just gate-pg packages/tl-web/tests/test_web_assignment_acts.py
part 1: exit 0, 62 passed in 219.00s (0:03:38)
gate: no memory cap (systemd-run unavailable)
gate: PASS

$ just demo P2-RT2A
P2-RT2A demo: all clauses passed on sqlite postgres (1 2 3; 664 s)
exit 0
```

## Tests added (`packages/tl-web/tests/test_web_assignment_acts.py`)
- `test_the_assignee_marks_on_the_way_then_on_site_and_the_buttons_follow_the_state` — rob's buttons follow the state; on the way then on site writes one event each
- `test_an_open_start_constraint_refuses_on_the_way_and_writes_nothing` — the workflow's guard text with the constraint key; no event
- `test_mark_missed_is_shown_to_the_offerer_after_the_last_day_and_never_to_the_assignee` — offerer sees the form after the window; rob never does; a future window shows nothing
- `test_missed_with_a_reason_ends_it_and_without_one_nothing_is_written` — empty or absent reason is `BAD_FORM` with no event; with a reason the history shows it
- `test_posting_missed_early_answers_the_window_text_and_writes_nothing` — `the window has not ended yet`, no event
- `test_on_the_way_on_site_and_missed_are_refused_and_hidden_is_missing` — third user, agent (401), no CSRF (403), hidden equals missing on all three routes

## Learnings (proposed)
- `WalkWorld.offer` uses windows 2026-12-02 to 12-03, which are past on the real clock (UTC today is 2026-12-31). A test that needs "window not ended" must offer its own future window (this ticket uses 2099).
- The admin (`ada`) and the document controller (`dora`) hold the controller word, so either may mark missed. A third-user refusal for missed has to use the assignee (`rob`), which the command refuses with `only the person who offered the work or a controller may do that`.
- `just check` prints "baseline stale: `just compat-update`" and still exits 0. Not acted on (no compat-update run).

## Open questions / Blocked
none. The ticket's "third user" row for missed is read as the assignee, since controllers are allowed to mark missed.
