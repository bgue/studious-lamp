# A-T03: inspections page

Status: ready | Tier: haiku | review: full | Labels: tui, tests | Depends on: A-T00, A-T02, A-T06, A-T08
Branch `p2/register-web-t03` (worktree `/home/user/wt/web-t03`)
**Stacked on unmerged `p2/register-web-t00`** (waits for A-G1): branch from it, then merge `p2/register` into your branch.

## Goal
`/web/p/{project}/inspections`, the web twin of the terminal inspection log: `?state=`, `?mine=true`, `?day=today`, panel, Open,
and "Record result". No "Plan an inspection" button in A.

## Interfaces (verbatim)
Model: `pages/requisitions.py` (`class X(WebLog[Row])`, `register(slug, cls)`, route).
`present.inspection_text`: `INSPECTION_COLUMNS`, `INSPECTION_DROP`, `inspection_cells(row, labels)`,
`inspection_summary(rows, total, shown, state=None, point=None)`, `inspection_page(detail, labels=, technical=, panel=True)`.
Class settings: `HIDE_FORBIDDEN = True`; `row_key` returns `row.id` (actions need the record id); `row_record` `(row.key,
row.title)`; override `_create_views` to return `[]`.
Write `listed(client, project, *, actor: str, mine: bool, today: str | None) -> tuple[list, bool]` (rows, cut; A-S1 calls it):
`client.list_inspections(project, state=..., inspector=actor if mine else None, limit=500)`; with `today`, pass
`state="Scheduled"` and keep rows with `scheduled_for` and `scheduled_for <= today`; `cut` is `page.total > len(page.rows)`.
When cut, the summary ends ` · first 500 shown`. The page's `?state=` adds `state` unless `day=today`.
Actor: `self.principal.actor`. Today: `tl_api.routes.route.site_today(self.request.app.state.ctx, self.project).isoformat()`
(never `date.today()`).
Panel: `client.get_inspection(project, row.key)` once; keep the detail on the instance. `row_version` returns `detail.version`.
"Record result": `panel_links(row)` returns `[(f"/web/forms/for/{quote(row.key, safe='')}?project={project}", "Record result")]`
only when `"RecordInspectionResult" in {a.command for a in detail.actions or []}`.

## Context (read these, nothing else)
- `pages/requisitions.py`, `log.py`, `templates/panel_body.html`, `tests/test_web_requisition_log.py`,
  `packages/tl-modules/quality/tests/conftest.py` (`insp` world), `tests/test_registers.py` lines 60 to 125 (app)

## Allowed paths
- `pages/inspections.py`, `tests/test_web_inspections.py` (create), `docs/reports/P2-WEB/A-T03.md`

## Acceptance
```
just check
just gate packages/tl-web/tests
```
## Tests to add
Columns and cells equal the terminal's; each filter; yesterday's undone one stays under `day=today`, a future one does not; the
cut text; five kinds of reader (admin controller, document controller, plain user, the person named on the item, agent): a
restricted inspection is absent from rows, summary and panel (same 404 as an unknown key) for who may not read it; the agent
cookie is 401; no `quality.view` gives the 404 on page and panel; the link only with the offer; no `data-new` button.

## Demo
Clause 3.

## Escalation triggers
- The terminal passes something other than the actor as `inspector`: stop and say what.
