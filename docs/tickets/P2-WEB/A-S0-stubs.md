# A-S0: stub pages and the owner-gated lines

kind: piece | tier: builder | review: full | Branch `p2/register-web-s0` off `p2/register` | Worktree `/home/user/wt/web-s0`
Owner gate A-G1: the `test_web_imports.py` and `walk.py` edits below, exactly these lines.

## Goal
Four routes exist and answer the one 404 page, named in every list, so later units edit no owner-gated file.

## Context
`packages/tl-web/src/tl_web/routers.py`, `webroute.py`, `pages/assignments.py` (router style); `tests/test_web_imports.py`,
`tests/walk.py` (the `_page` helper and `WALK`).

## Do
1. New `src/tl_web/pages/{today,inspections,permits,feed}.py`, each (module docstring, then; `<slug>` is its name):
```python
from fastapi import Request, Response
from tl_web.webroute import not_found_page, web_router
router = web_router()
@router.get("/p/{project}/<slug>")
def <slug>_page(request: Request, project: str) -> Response:
    return not_found_page(request)  # stub: the page unit replaces it
```
2. `routers.py` `PAGE_MODULES` **and** `tests/test_web_imports.py` `PAGE_MODULES`: append after `"tl_web.pages.registers",`
```python
    "tl_web.pages.today",
    "tl_web.pages.inspections",
    "tl_web.pages.permits",
    "tl_web.pages.feed",
```
3. `tests/walk.py`, inside `WALK`, directly after the `"/web/p/{project}/documents"` entry:
```python
    # --- P2-WEB A rows
    ("GET", "/web/p/{project}/today"): Row("counts of the reader's own lists", _page("today")),
    ("GET", "/web/p/{project}/inspections"): Row(
        "inspection keys, titles, states, inspectors", _page("inspections")
    ),
    ("GET", "/web/p/{project}/permits"): Row(
        "permit keys, subjects, states, holders", _page("permits")
    ),
    ("GET", "/web/p/{project}/feed"): Row("post text, card summaries, record labels", _page("feed")),
```
## Allowed paths
The four new modules, `routers.py`, `tests/test_web_imports.py`, `tests/walk.py`, `docs/reports/P2-WEB/A-S0.md`.

## Gate
`just check`; `just gate packages/tl-web/tests`.

## Demo
Enables all clauses; turns none green.
