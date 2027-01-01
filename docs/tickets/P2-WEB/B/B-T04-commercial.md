# B-T04: Commercial register page

Status: ready | Tier: ticket (cheapest) | review: full | Labels: tui, tests | Depends on: B-T00, B-T01
Branch `p2/register-web-b-t04` off `p2/register-web-b-t00`, then merge `p2/register` into it (waits for B-G1)
Worktree `/home/user/wt/web-b-t04`

## Goal
`/web/p/{project}/commercial` is the terminal's Commercial register: values and time bars, `?open=true` and `?bars=true`.
No button: the item's acts stay on its record page (the Open link).

## Interfaces
Model: `pages/correspondence.py`. `LOG_NAME = "Commercial register"`, `HIDE_FORBIDDEN = True`,
`LABEL_TYPES = ("correspondence.Correspondence",)`, `register("commercial", ...)`.
Read: `register = client.list_commercial(project, only_open=..., time_bars_only=..., limit=5000)`; rows are
`register.lines`. `present.commercial_text`: `COMMERCIAL_COLUMNS`, `COMMERCIAL_DROP`,
`commercial_cells(line, labels, technical=self.technical)`, `commercial_summary(register, only_open=, time_bars_only=)`,
plus ` | as of <register.as_of>`, plus ` | of the newest 5000` at 5000 (the time bar
filter and the totals run after the cut).
`row_key` = `line.id`, `row_record` = `(line.number, line.subject)`, `actions_for` returns `[]`.
Panel: `panel_page(row)` returns `commercial_text.commercial_page(client.get_commercial(project, row.number), self.labels,
technical=self.technical, client=present.as_client(self.client))`.
`kept_query()` keeps `open` and `bars` only when their value is `true`.

## Context (read these, nothing else)
- `src/tl_web/pages/correspondence.py`, `src/tl_web/log.py` (class `WebLog`)
- `packages/tl-tui/src/tl_tui/commercial_text.py` lines 45 to 145
- `tests/conftest.py` lines 60 to 110 and 160 to 250 (the world holds a commercial item), `tests/test_web_correspondence_log.py`

## Allowed paths
- `packages/tl-web/src/tl_web/pages/commercial.py`, `packages/tl-web/tests/test_web_commercial.py` (create),
  `docs/reports/P2-WEB/B-T04.md`

## Acceptance
```
just check
uv run pytest packages/tl-web/tests/test_web_commercial.py packages/tl-web/tests/test_web_confidentiality_walk.py packages/tl-web/tests/test_web_plain_walk.py -q
```
## Tests to add
A controller's rows equal `commercial_cells`; a plain reader and the agent get no row, no value and no count, and the panel
of the item equals the unknown number's 404; the two filters; no `<button>` in `#log-panel` or `#log-actions`; the Open
link is the selected row's record.

## Escalation triggers
- `commercial_page` calls a client method `WebReadClient` lacks (`UnsupportedRead`): stop and name it.
