# B-T03: weekly plans page, read only

Status: ready | Tier: ticket (cheapest) | review: full | Labels: tui, tests | Depends on: B-T00, B-T01
Branch `p2/register-web-b-t03` off `p2/register-web-b-t00`, then merge `p2/register` into it (waits for B-G1)
Worktree `/home/user/wt/web-b-t03`

## Goal
`/web/p/{project}/weeks` lists the weekly plans, latest first; the panel shows one week with its commitments and PPC.
No button (B-S2 adds the acts). Keep the stubs `week_form` and `week_act` of the module as they are.

## Interfaces
Model: `pages/requisitions.py`. `LOG_NAME = "Weekly plans"`, `HIDE_FORBIDDEN = True`, `register("weeks", ...)`,
`LABEL_TYPES = ("awp.IWP",)` if the labels load; else leave the default.
Rows: `client.list_weekly_plans(project, limit=520)` (`WeekRow`: `id, key, week, state, ppc`). Columns
`present.weekly_text.WEEK_COLUMNS`, cells `week_cells(row)`, `row_key` = `row.id`, `row_record` =
`(row.week, f"Week {row.week}")`, so the panel address is `.../weeks/panel/2026-W45`.
Panel: `detail = client.get_weekly_plan(project, row.week)` once; lines of `weekly_text.commitment_summary(detail)`,
then `plan_panel(detail)`, then per commitment `commitment_panel(c, labels=self.labels)`. `actions_for` returns `[]`.
A commitment whose IWP the reader may not read is already left out by the read, with the note "some commitments not
shown": add no filter, show the note.

## Context (read these, nothing else)
- `src/tl_web/pages/requisitions.py`, `src/tl_web/log.py` (class `WebLog`)
- `packages/tl-tui/src/tl_tui/weekly_text.py` lines 150 to 340
- `tl_testkit/awp/progress_world.py` lines 420 to 545 (`WeekWorld`, `build_week_world`),
  `packages/tl-api/tests/test_api_awp_weeks.py` (top 60 lines)

## Allowed paths
- `packages/tl-web/src/tl_web/pages/weeks.py`, `packages/tl-web/tests/test_web_weeks.py` (create),
  `docs/reports/P2-WEB/B-T03.md`

## Acceptance
```
just check
uv run pytest packages/tl-web/tests/test_web_weeks.py packages/tl-web/tests/test_web_confidentiality_walk.py packages/tl-web/tests/test_web_plain_walk.py -q
```
## Tests to add
Rows latest first with the terminal's cells; the panel of a closed week reads its PPC, an open one `PPC —`; a restricted IWP
is absent from a plain reader's panel and count; unknown week and a reader without the view word give the same 404; no
`<button>` in `#log-panel` or `#log-actions`.

## Escalation triggers
- The world of `build_week_world` cannot be served by a web app in a test: stop and say what is missing.
- A summary or panel function needs a Textual import: stop.
