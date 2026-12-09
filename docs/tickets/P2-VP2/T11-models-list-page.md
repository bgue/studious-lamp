# P2-VP2-T11 — the Models list page in the web

Status: ready (r7). T10b merged at e551981a.
Tier: haiku
review: full
Labels: web, tests
Depends on: T10b merged (done), S2 merged (done)
Branch: `p2/vp2-t11-models-list-page`
Approver: none

## Goal
`GET /web/p/{project}/models` shows the models the reader may see: title, storage, state, revisions, scopes, registered on. An external model shows the one notice in its row. It is a plain page (not a `WebLog`: a model has no record page and no panel), reached by its address; no "New" button and no menu entry exist yet (registering is `tl model`). It reads only `WebReadClient.list_models`, so it shows nothing the JSON route would not.

## Brief references (pasted, abridged)
- `WebReadClient.list_models(project, *, status=None, storage=None, limit=50, after=None) -> list[ModelBody]` (T10b). `ModelBody`: `id, title, storage ("stored"|"external"), lifecycle ("active"|"retired"), registered_by, registered_at, revisions, scopes, locator, notice (str | None)`. `notice` is `"external, access not enforced by the platform"` for an external model, else null. Hidden models are not in the list; an unknown or unseen project is NOT a 404: the read answers an empty list (orchestrator decision r7, as the JSON route does), so the page draws "No models." and an unknown project cannot be told from a project the reader may not see or one with no models.
- Page pattern: `tl_web/pages/viewer.py` (a router from `web_router()`, `PROJECT_ID.fullmatch(project)` else `not_found_page(request)`, `WebReadClient(request.app.state.ctx, request.scope[PRINCIPAL_KEY], path=request.url.path)`, `render(request, "<template>.html", **vars)`). Template pattern: `templates/viewer.html` (`{% extends "base.html" %}`, `{% block content %}`).
- Page content: `<h1>Models</h1>`; a table with the columns Title, Storage, State, Revisions, Scopes, Registered (date part of `registered_at`); words, never raw codes: "Stored" / "External", "Active" / "Retired". The notice text goes in the Storage cell under the word, as `<span class="tl-note">`. `?status=` (active, retired) and `?storage=` (stored, external) narrow the list; any other value means absent. No rows: `<p class="tl-note">No models.</p>`. Read with `limit=200`; when 200 come back add `<p class="tl-note">Showing the first 200 models.</p>`. No id, locator or `registered_by` is drawn.

## Context (read these, nothing else)
- `packages/tl-web/src/tl_web/pages/viewer.py`; `packages/tl-web/src/tl_web/templates/viewer.html`; `packages/tl-web/tests/test_web_reads_models.py` (the `seed`, `Seeded` and `models` fixtures: copy what you need); `packages/tl-web/tests/test_web_imports.py` (the twin list of page modules); `packages/tl-web/tests/htmlkit.py`; `docs/reports/P2-VP2/T10b.md`
may explore: none

## Allowed paths
- `packages/tl-web/src/tl_web/pages/models.py` (create); `packages/tl-web/src/tl_web/templates/models.html` (create)
- `packages/tl-web/src/tl_web/routers.py` (one line: `"tl_web.pages.models"`, after `"tl_web.pages.work_orders"`)
- `packages/tl-web/tests/test_web_imports.py` (the same line in the twin list); `packages/tl-web/tests/test_web_models_page.py` (create)
- `docs/reports/P2-VP2/T11.md` (create)
Consequential pins (rule 12): a test outside these paths that fails only because a new page route exists (a list of every web route, a walk table) gets one line, listed in the report. Anything else outside stops.

## Acceptance
```
just check
just gate packages/tl-web/tests/test_web_models_page.py packages/tl-web/tests/test_web_imports.py packages/tl-web/tests/test_web_reads_models.py
```
Expected: clean, `gate: PASS`. Run each once; paste the last lines.

## Tests to add (`test_web_models_page.py`, about 120 lines)
Over the Models world as `test_web_reads_models.py` builds it (the Harness app serves `/web`; sign in with `POST /web/sign-in`, header `Origin` as `conftest.OWN`). Pin: the page is mounted once in `page_routers()`; `uma` (low) sees the open and the external model, not the restricted one nor its title anywhere in the bytes; `ada` sees all; the external row carries the notice and a stored row does not; the filters narrow and a bad value means absent; no rows gives "No models."; a restricted model's absence leaves the page byte-equal to one where it never existed (compare uma's page with a world that lacks it, or check the text carries no trace); an unknown project (well-formed id) draws the same page, byte for byte, as another unknown project and as a known project with no models visible to that reader (no oracle); a malformed project id is the generic 404 page; the agent token behind the cookie is the existing 401; no id, locator or person name appears in the body. A reader signed out is the existing sign-in redirect.

## Report requirements
Standard report plus the page bytes of one row (the `<tr>` only) and the list of pins touched.

## Escalation triggers
Stop and write *Blocked* if: the Harness app does not serve `/web` (then say what the `World` of `conftest.py` would need); the page would need a core import outside the list pinned by `test_web_imports.py`; `WebReadClient.list_models` differs from the text above.

## Blocked
(implementer writes here)

## Decision
r7 supervisor: plain page, not a log (no record page, no panel, no `State` column rule). Test world is the Models Harness of T10b because the tl-web `World` holds no models. D31: the ticket owns its `PAGE_MODULES` line and the twin line.
