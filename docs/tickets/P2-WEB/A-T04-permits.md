# A-T04: permits page

Status: ready | Tier: haiku | review: full | Labels: tui, tests | Depends on: A-T00, A-T02, A-T08, A-S4
Branch `p2/register-web-t04` (worktree `/home/user/wt/web-t04`)
**Stacked on unmerged `p2/register-web-t00`** (waits for A-G1): branch from it, then merge `p2/register` into your branch.

## Goal
`/web/p/{project}/permits` shows the live permits (Lapsed, Suspended, Active) from the board; `?view=all` the whole list. Panel
with gas tests and a hand-back link; "as of" on the summary line. Suspend and Resume appear by themselves (A-S4).

## Interfaces (verbatim)
Model: `pages/requisitions.py`. `present.permit_text`: `PERMIT_COLUMNS`, `PERMIT_DROP`, `permit_cells(row, labels)`,
`permit_summary(rows, total, shown)`, `permit_page(detail, gas_tests, labels=, technical=, panel=True)`.
Class settings: `HIDE_FORBIDDEN = True`; `row_key` returns `row.id` (actions need the record id); `row_record` `(row.key,
row.subject)`.
Write `listed(client, project, *, everything: bool) -> tuple[list, bool]` (rows, cut; A-S1 calls it): not `everything`:
`client.get_permit_board(project).areas`, each `.rows`, in order, `cut=False`; else `client.list_permits(project, limit=500)`,
`cut = page.total > len(page.rows)`, and then the summary ends ` · first 500 shown`.
Summary: `permit_summary(...)` + ` · as of YYYY-MM-DD HH:MM UTC` from `webroute.page_now()` (call it through the module).
Panel: `client.get_permit(project, row.key)` once (keep the detail) and `client.list_gas_tests(project, row.key)`.
`row_version` returns `detail.version`. The app's `no-store` stays.
Hand-back link: `panel_links(row)`; only for a live row: `client.get_form_for_record(project, row.key, "hand_back")`; when it
returns with `.available` true, `[(f"/web/forms/for/{quote(row.key, safe='')}?project={project}&stage=hand_back", "Hand back")]`.
A mapped error (`tl_api.errors.body_for(exc)` not None) means no link.

## Context (read these, nothing else)
- `pages/requisitions.py`, `log.py` (hooks), `tl_tui/permit_text.py`, `tests/test_web_requisition_log.py`,
  `tl_testkit/permits/permit_world.py`, `tests/test_registers.py` lines 60 to 125 (app)

## Allowed paths
- `pages/permits.py`, `tests/test_web_permits.py` (create), `docs/reports/P2-WEB/A-T04.md`

## Acceptance
```
just check
just gate packages/tl-web/tests
```
## Tests to add
Board and all rows; a lapsed permit reads Lapsed in row and panel; "as of" present; `Cache-Control: no-store`; panel action
URLs carry `?version=`; five kinds of reader (admin controller, document controller, plain user, the person named on the item,
agent): a hidden permit is in no row or count, its panel is the unknown key's 404; the agent cookie is 401; without
`permits.view` page and panel are the 404; hand-back link only where the form is offered.

## Demo
Clause 4 (reading).

## Escalation triggers
- `permit_text` needs a terminal-only import: stop.
