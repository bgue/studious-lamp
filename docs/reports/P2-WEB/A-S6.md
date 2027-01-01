# A-S6: demo script and driver, red first

Code: `f8c43b687`. Files: `dev/demos/P2-WEB-A.sh`, `dev/demos/p2_web_a_demo.py`.

## Deviations
- Clause 2: "a person without `permits.view` has no permits entry" is **not driven**. `cbrooks` reads permits
  (200 from the API): every account holds `read` in every module (`packages/tl-api/tests/test_api_permits.py`
  says the same). The run prints a `KNOWN LIMIT` line and the PASS line does not claim it.
- A failing clause does not stop the others; the run exits 1 at the end (one run shows every red line).
- `Api` is imported from `p2_rt1_world.py` beside `Web`, `check`, `ok` from `p2_mod3_demo.py`.
- The full seed is used (no `--sections`). The driver makes four inspections (today, restricted, tomorrow,
  another inspector) and records the traveler's `formwork` step as `pnair` (the seed has no done step).

## Red, per clause (the same line on SQLite and Postgres)
| Clause | Failing line | Why |
|---|---|---|
| 1 | signed out, the notice link bounces to `/web/sign-in`, expected ... with next= | A-S2 not built |
| 2 | `/web/` answered 303 to `/web/p/P200/rfis`, expected `.../today` | A-S1 not built |
| 3 | `GET /web/p/P200/inspections?mine=true&day=today` answered 404 | A-T03 not built |
| 4 | the lapsed permit's record page says Active | A-S5 not built (F1) |
| 6 | `GET /web/p/P200/feed` answered 404 | A-S3 not built |
| 7 | `/web/p/P200/rfis`: cells labelled None | A-T05 not built |

No clause is already green.

## What ran before the failing lines, and what did not
Passing today (driver or a throw-away probe): the builders (inspections, restriction, permit request, approve,
issue, suspend, resume by API, the traveler step), the JSON feed's filtering, the "Record result" form submit
through to state Done, bad `next` values, hidden key equal to unknown key.
Not run against a real page, because the page does not exist: the today list, the inspection list and panel,
the permit page and its act forms, the web feed, the sign-in link. The units should expect the driver to assume:
- today: `<ul class="tl-today">`, one `<a>` per entry, exactly one number from that link to the next;
- logs: rows are `<tr data-number=KEY>` inside `id="log-table"`; panel link text `Record result`;
- acts: `<button data-command=... hx-get=...>`, the form's success line ends `: done`.

## Runs
- `TL_DEMO_BACKENDS=sqlite just demo P2-WEB-A`: exit 1, 112 s (seed 91 s).
- `TL_DEMO_BACKENDS=postgres`: all six clauses ran; the seed alone took 567 s; my 598 s timeout ended the run
  at teardown, and the database was still dropped.
- `CLAUSES=4` (SQLite): runs clause 4 alone, 107 s.
- `just check`: pass. `ruff` and `pyright` on the driver by hand: clean.
- `just gate dev/tests`: `482 passed in 203.72s`, `gate: PASS` (no memory cap on this box).
- Mutation check: none; the piece adds no tests and the spec marks no guard.

## Open
- README "Demo" clause 2 and A-S1 need a way to show the missing-word case, or to drop it from the demo.
- Both backends in one run take about 12 minutes on this box, almost all in the Postgres seed.
