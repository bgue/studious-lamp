# B-T06: tags list, read only

Status: ready | Tier: ticket (cheapest) | review: full | Labels: tui, tests | Depends on: B-T00, B-T01 (merged)
Branch `p2/register-web-b-t06` off `p2/register` | Worktree `/home/user/wt/web-b-t06` (`uv sync` first)

## Goal
`/web/p/{project}/tags` lists the project's tags (not the ended ones); the panel is the terminal's; Open goes to the
tag's record page. No button: tag acts are already there.

## Interfaces
Model: `pages/correspondence.py`. Class on `WebLog["TagOut"]`, `LOG_NAME = "Tags"`, `HIDE_FORBIDDEN = True`,
`register("tags", ...)`. Keep `router` and the route path of the stub.
- Rows: `client.list_tags(project, limit=5000)`. Columns `present.tag_text.COLUMNS`, drop `tag_text.DROP`, cells
  `tag_text.row_cells(row, self.labels)`. `TagOut` has the fields `TagView` has; `cast` for the type checker only.
- `row_key` = `row.id`, `row_record` = `(row.number, row.title)`, `actions_for` returns `[]`.
- `panel_page`: `tag_text.tag_page(client.get_tag(project, row.number), self.labels, technical=self.technical)`.
  Do not pass `client=` (it would read links the web client does not mirror).
- Summary: `N tags · tags carry no confidentiality class` (`1 tag`); at 5000 add ` · the first 5000 by number`.

## Context (read these, nothing else)
- `src/tl_web/pages/correspondence.py`, `src/tl_web/log.py` (class `WebLog`)
- `packages/tl-tui/src/tl_tui/tag_text.py` lines 40 to 95
- `packages/tl-api/tests/test_api_engineering_reads.py` lines 1 to 90 (how tags are made)
- `tests/test_web_today.py` lines 103 to 112 (`run`), `tests/conftest.py` fixtures `world`, `fresh_world`

## Allowed paths
- `packages/tl-web/src/tl_web/pages/tags.py`, `packages/tl-web/tests/test_web_tags.py` (create),
  `docs/reports/P2-WEB/B-T06.md`

## Acceptance
```
just check
uv run pytest packages/tl-web/tests/test_web_tags.py packages/tl-web/tests/test_web_confidentiality_walk.py packages/tl-web/tests/test_web_plain_walk.py -q
```
## Tests to add
Rows equal `row_cells`, by number, the ended ones absent; a number with `/` opens its panel; the Open link is
`/web/p/P123/records/<id>`; unknown number is the 404; a reader the route refuses gets the 404; markup in a title is
escaped; no `<button>` in `#log-panel` or `#log-actions`; plain mode shows no class code.

## Escalation triggers
- `tag_page` or `get_tag` needs a read `WebReadClient` lacks: stop.
- A tag cannot be made in the web test world: stop and say what is missing.
