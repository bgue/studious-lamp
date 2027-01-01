# A-S1: the today page

kind: piece | tier: builder | review: full | Branch `p2/register-web-s1` | Worktree `/home/user/wt/web-s1` | After A-T03, A-T04

## Goal
`/web/p/{project}/today` lists what the reader may open, with counts; `/web/` lands there; logs and record pages link to it.

## Context
Stub `src/tl_web/pages/today.py`; `app.py` `home()` redirects to `/web/p/{project}/rfis`; `templates/log.html`, `record/frame.html`.
`tl_web.app.render(request, name, **values)`, `PROJECT_ID`; `webroute.not_found_page`. `ForbiddenError` is `tl_core.auth.errors`.
`WebReadClient(request.app.state.ctx, request.scope[PRINCIPAL_KEY], path=request.url.path)`.
Row functions: `pages.inspections.listed(client, project, *, actor, mine: bool, today: str | None)` and
`pages.permits.listed(client, project, *, everything: bool)`, both return a list (A-T03, A-T04).
Reads: `my_work_today(project)`, `list_registers(project)` (rows with `.slug`, `.label`; only registers whose word is held),
`list_register(project, slug, list_name=..., limit=500)` (`.total`, `.rows`), `list_rfis`, `list_correspondence`, `list_documents`,
`list_requisitions`.

## Entries, in order (label, link, count)
| Label | Link under `/web/p/{project}/` | Count |
|---|---|---|
| Inspections today | `inspections?mine=true&day=today` | `len(inspections.listed(... mine=True, today=date.today().isoformat()))` |
| Live permits | `permits` | `len(permits.listed(... everything=False))` |
| Scaffold inspections due | `registers/scaffolds?list=due` | `min(total, 500)` of that list |
| Open issues | `registers/issues?list=open` | same rule |
| My work | `my-work` | `len(my_work_today(project))` |
| RFIs, Correspondence, Documents, Requisitions | their slugs | none (the read only decides whether the entry shows) |
| Feed, Travelers, Registers | `feed`, `travelers`, `registers` | none; Registers only if `list_registers` is non-empty |
| My forms, Text and chat | `/web/forms/my?project=`, `/web/me/channels` | none |

An entry whose read raises `ForbiddenError` is left out, and so is a register entry whose slug `list_registers` does not give.
Any other error propagates. Read each list once; never a second count query. Check each read needs no extra argument.

## Do
`templates/today.html` (extends `base.html`; a `<ul class="tl-today">` of `<a>`, no `id`, no form). `home()` redirects to `today`.
In `log.html` and `record/frame.html`, first line inside the outer div:
`<p class="tl-home"><a href="/web/p/{{ project }}/today">Today</a></p>` (no `id`: two demos compare the ids of a log page).
Do not edit `base.html` or any viewer file.

## Allowed paths
`pages/today.py`, `templates/today.html`, `templates/log.html`, `templates/record/frame.html`, `app.py` (`home` only),
`tests/test_web_today.py` (new), `tests/test_web_auth.py` (the redirect pin), other pins that break only by the new link or
redirect (list them), `docs/reports/P2-WEB/A-S1.md`.

## Tests
Counts equal the linked pages' rows for two readers; a reader without a word has no entry and no count; a restricted inspection
changes no plain reader's count; `/web/` goes to `today`; `GET /web/p/{p}/models` and a file viewer page hold no `tl-home`.

## Gate
`just check`; `just gate packages/tl-web/tests`; `just demo P2-WEB1`; `just demo P2-VP1`.

## Demo
Clause 2.
