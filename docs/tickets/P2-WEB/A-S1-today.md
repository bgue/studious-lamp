# A-S1: the today page

kind: piece | tier: builder | review: full | Branch `p2/register-web-s1` | Worktree `/home/user/wt/web-s1`
**Stacked on unmerged branches** (waits for A-G1): branch from `p2/register-web-t00` with `p2/register-web-t03` and `-t04`
merged in, then merge `p2/register` (A-T06, A-T05 in it). Do not wait for or merge `-s2`.

## Goal
`/web/p/{project}/today` lists what the reader may open, with counts; `/web/` lands there; other pages link to it.

## Context
Stub `src/tl_web/pages/today.py`; `app.py` `home()` redirects to `/web/p/{project}/rfis`. `tl_web.app.render(request, name,
**values)`, `PROJECT_ID`; `webroute.not_found_page`. `ForbiddenError` is `tl_core.auth.errors`.
`WebReadClient(request.app.state.ctx, request.scope[PRINCIPAL_KEY], path=request.url.path)`; actor `principal.actor`.
`tl_api.routes.route.site_today(ctx, project) -> date` (A-T06). `pages.inspections.listed(client, project, *, actor: str,
mine: bool, today: str | None) -> tuple[list, bool]` (A-T03). `pages.permits.listed(client, project, *, everything: bool)
-> tuple[list, bool]` (A-T04). Reads: `my_work_today(project)`, `list_registers(project)` (rows `.slug`, `.label`, only those
whose word is held), `list_register(project, slug, list_name=..., limit=500)` (`.total`), `list_travelers(project, limit=1)`,
`feed_page(f"project:{project}", limit=1)`.

## Entries, in order (link under `/web/p/{project}/` unless absolute)
| Label | Link | Count |
|---|---|---|
| Inspections today | `inspections?mine=true&day=today` | rows of `inspections.listed(mine=True, today=site_today(...).isoformat())` |
| Live permits | `permits` | rows of `permits.listed(everything=False)` |
| Scaffold inspections due | `registers/scaffolds?list=due` | `min(total, 500)` of that list |
| Open issues | `registers/issues?list=open` | same rule |
| My work | `my-work` | `len(my_work_today(project))` |
| Feed, Travelers | `feed`, `travelers` | none; the `limit=1` read decides whether the entry shows |
| Registers | `registers` | none; only if `list_registers` is non-empty |
| My forms, Text and chat | `/web/forms/my?project=`, `/web/me/channels` | none |

No RFIs, Correspondence, Documents or Requisitions (desk logs). An entry whose read raises `ForbiddenError` is left out, and so
is a register entry whose slug `list_registers` does not give. Other errors propagate. Read each list once.

## Do
`templates/today.html` (extends `base.html`; `<ul class="tl-today">` of `<a>`, no `id`, no form). `home()` redirects to `today`.
New `templates/today_link.html`: `<p class="tl-home"><a href="/web/p/{{ project }}/today">Today</a></p>` (no `id`: two demos
compare the ids of a log page). `{% include "today_link.html" %}`, first line of the content, in `log.html`, `record/frame.html`,
`my_work.html`, `assignment.html`, `traveler.html`, `travelers.html`, `registers.html`, `forms/my.html`. Pass `project=project`
in the render calls that lack it (`pages/travelers.py` list and detail, `pages/assignments.py` both). Never edit `base.html` or
a viewer template.

## Allowed paths
`pages/today.py`, `pages/travelers.py`, `pages/assignments.py` (render arguments only), `templates/{today,today_link}.html`, the
eight templates above, `app.py` (`home` only), `tests/test_web_today.py` (new), `tests/test_web_auth.py` (redirect pin), other
pins that break only by the link or redirect (list them), `docs/reports/P2-WEB/A-S1.md`.

## Tests
Counts equal the linked pages' rows for two readers; without a word no entry and no count (travelers and feed too); a restricted
inspection changes no plain reader's count; `/web/` goes to `today`; each of the eight templates' pages holds the link;
`GET /web/p/{p}/models` and a file viewer page hold no `tl-home`.

## Gate
`just check`; `just gate packages/tl-web/tests`; `just demo P2-WEB1`; `just demo P2-VP1`.

## Demo
Clause 2.
