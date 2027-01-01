# A-T03: inspections page

Status: ready
Tier: haiku
Labels: tui, tests
Depends on: A-T02
Branch: `p2/register-web-t03` (worktree `/home/user/wt/web-t03`) | review: full

## Goal
`/web/p/{project}/inspections` is the web twin of the terminal inspection log: filters `?state=`, `?mine=true`, `?day=today`, panel,
Open, "Plan an inspection" button (row of `CREATE_UI`, page slug `inspections`, appears by itself), and "Record result" for a
Scheduled one.

## Interfaces (verbatim from repo at the branch point)
Model: `src/tl_web/pages/requisitions.py` (`class X(WebLog[Row])`, hooks, `register(slug, cls)`, route). `present.inspection_text`
(re-export it in `present.py`): `INSPECTION_COLUMNS`, `INSPECTION_DROP`, `inspection_cells(row, labels)`,
`inspection_summary(rows, total, shown, state=None, point=None)`, `inspection_page(detail, labels, technical=, panel=True)`.
Also write the function `listed(client, project, *, actor: str, mine: bool, today: str | None) -> list`: reads
`client.list_inspections(project, inspector=actor if mine else None, limit=<route maximum>)`, then keeps
`row.scheduled_for == today` when `today` is given. A-S1 calls it. The summary counts the rows shown.
Actor: `self.principal.actor`. `today`: `date.today().isoformat()`, as `pages/assignments.py` takes the server date.
"Record result": `log.py` gets a hook `panel_links(self, row) -> list[tuple[str,str]]` (default `[]`), `_selected_context` passes
`panel_links`, `panel_body.html` renders `<p class="tl-links"><a class="tl-btn" href="...">label</a></p>` (no `id`). Link
`/web/forms/for/{quote(key, safe='')}?project={project}` when `row.state == "Scheduled"` (no module import).

## Context (read these, nothing else)
- `pages/requisitions.py`, `log.py`, `templates/panel_body.html`, `present.py`, `tl_tui/inspection_text.py`,
  `tl_tui/widgets/inspection_log.py` lines 60 to 140, `tests/test_web_requisition_log.py`

## Allowed paths
- `pages/inspections.py`, `present.py`, `log.py`, `templates/panel_body.html`, `tests/test_web_inspections.py` (create),
  `docs/reports/P2-WEB/A-T03.md`

## Acceptance
```
just check
just gate packages/tl-web/tests
```
## Tests to add
Columns and cells equal the terminal's; filters; a restricted inspection is absent from rows and summary for a plain reader and its
panel URL is the same 404 as an unknown key; no `view` word gives the 404; the link shows only for Scheduled. World:
`packages/tl-modules/quality/tests/conftest.py` (`insp`), an app as `tests/test_registers.py` builds one.

## Demo
Clause 3.

## Escalation triggers
- The terminal passes something other than the actor as `inspector`: stop and say what.
