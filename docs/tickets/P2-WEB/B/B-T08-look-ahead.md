# B-T08: look-ahead with a schedule picker, read only

Status: ready | Tier: ticket (cheapest) | review: full | Labels: tui, tests | Depends on: B-T00, B-T01 (merged)
Branch `p2/register-web-b-t08` off `p2/register` | Worktree `/home/user/wt/web-b-t08` (`uv sync` first)

## Goal
`/web/p/{project}/look-ahead?schedule=<code>&weeks=<n>` lists the activities of a schedule's current snapshot with
their IWPs: one row per activity and IWP. Links pick the schedule and the number of weeks. No button per row.

## Interfaces
Model: `pages/correspondence.py`. Class on `WebLog["LookAheadLine"]` (`present.weekly_text`), `LOG_NAME = "Look-ahead"`,
`LABEL_TYPES = ()`, `HIDE_FORBIDDEN = True`, `TEMPLATE = "look_ahead.html"`, `register("look-ahead", ...)`.
- `weeks`: `request.query_params["weeks"]` if ASCII digits in 1..26, else 4.
- Schedules: `[s for s in client.list_schedules(project) if s.current_snapshot_number is not None]` (the route
  answers 409 for one with no published snapshot, so it is never asked). `?schedule=` picks by `code`; none given: the
  first; a code not in that list: the one 404 (raise `tl_api.errors.ApiError(404, ...)`; pages may not import `tl_core.services`).
- Rows: `body = client.get_awp_look_ahead(project, code, weeks=weeks)`; `look_ahead_lines(body)` (`cast` to
  `LookAheadView`: same attribute names). No schedule: no rows, summary `weekly_text.NO_SCHEDULE`.
- Columns `LOOK_AHEAD_COLUMNS`, cells `look_ahead_cells`, `row_key` = `line_key(row)`, `row_record` =
  `(line_key(row), row.item.row.name)`, `row_open_key` = `row.iwp.id if row.iwp else None`,
  `panel_text` = `look_ahead_panel(row).split("\n")`, `actions_for` returns `[]`, `drop_order` `("Blocking", "Ready", "Phase")`.
- Summary: `look_ahead_summary(body)` + ` · schedule <code>`; when `len(client.list_iwps(project, limit=500)) == 500`
  add ` · IWPs past the first 500 by number are not joined`.
- `kept_query()` = `{"schedule": code, "weeks": str(weeks)}` (only when a schedule was picked).
- `page_context()`: `schedules` = `[(label, url, current)]` (`label` = `code · title`), `spans` the same for weeks 4, 8,
  13, 26. Every url is `page_url()?` + `urlencode(...)`.
Template `templates/look_ahead.html`: `{% extends "log.html" %}`, fill `{% block nav %}` with two `<p class="tl-links">`
of `<a class="tl-btn">` links, the current one with `aria-current="true"`. No script, no `<select>`.

## Context (read these, nothing else)
- `src/tl_web/pages/correspondence.py`, `src/tl_web/log.py` (class `WebLog`), `templates/log.html`
- `packages/tl-tui/src/tl_tui/weekly_text.py` lines 160 to 245
- `packages/tl-api/tests/test_api_awp_weeks.py` lines 60 to 110 (world: IWP linked to `A1230`)
- `tests/test_web_today.py` lines 297 to 347 (a `Harness` web client over a world)

## Allowed paths
- `packages/tl-web/src/tl_web/{pages/look_ahead.py,templates/look_ahead.html}`,
  `packages/tl-web/tests/test_web_look_ahead.py` (create), `docs/reports/P2-WEB/B-T08.md`

## Acceptance
```
just check
uv run pytest packages/tl-web/tests/test_web_look_ahead.py packages/tl-web/tests/test_web_confidentiality_walk.py packages/tl-web/tests/test_web_plain_walk.py -q
```
## Tests to add
Rows of the linked activity with its IWP number; an activity with no IWP is one row with no Open link; a restricted IWP
is absent for a plain reader, its activity stays; `?weeks=0`, `27`, `x` give 4; an unknown schedule is the 404; no
published schedule says so; the panel URL keeps `schedule` and `weeks` and answers; no `<button>` in `#log-panel` or `#log-actions`.

## Escalation triggers
- `log.py` or `log.html` would need a change: stop.
