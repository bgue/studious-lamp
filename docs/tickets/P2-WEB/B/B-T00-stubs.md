# B-T00: stub pages and the owner-gated lines

Status: ready | Tier: ticket (cheapest) | review: full | Labels: tui, tests | Depends on: nothing
Branch `p2/register-web-b-t00` off `p2/register` | Worktree `/home/user/wt/web-b-t00`
**Owner gate B-G1**: built and reviewed on the branch, **merged only after the owner's yes**. Type the lines exactly.

## Goal
Eight routes exist (six pages, the week form and the week act), answer the one 404 page and are in every list, so later units edit no owner-gated file.

## Do
1. New `src/tl_web/pages/<m>.py` for `m` in `proposals, weeks, look_ahead, commercial, submissions, tags`;
   the path is `/p/{project}/<slug>`, slug = `m` except `look-ahead`. Each:
```python
"""<one line: what the page will show>. Stub until its ticket."""

from fastapi import Request, Response

from tl_web.webroute import not_found_page, web_router

router = web_router()


@router.get("/p/{project}/<slug>")
def <m>_page(request: Request, project: str) -> Response:
    return not_found_page(request)  # stub: the page unit replaces it
```
2. `weeks.py` also has the form stub, and the POST stub with the CSRF dependency:
```python
@router.get("/p/{project}/weeks/{week}/do/{command}/form")
def week_form(request: Request, project: str, week: str, command: str) -> Response:
    return not_found_page(request)  # stub: B-S2 replaces it


@router.post("/p/{project}/weeks/{week}/do/{command}", dependencies=[Depends(csrf.verify)])
def week_act(request: Request, project: str, week: str, command: str) -> Response:
    return not_found_page(request)  # stub: B-S2 replaces it
```
   (`from fastapi import Depends`, `from tl_web import csrf`.)
3. `src/tl_web/routers.py` `PAGE_MODULES`: the same six lines as the gate block gives for the test file, after
   `"tl_web.pages.feed",`.
4. The three edits of `tests/test_web_imports.py` and `tests/walk.py`: copy them verbatim from `README.md`, section
   "Gate B-G1", parts 1, 2a, 2b (part 3 is B-T01's). Nothing else in those files.

## Context (read these, nothing else)
- `docs/tickets/P2-WEB/B/README.md` section "Gate B-G1"; `src/tl_web/routers.py`; `tests/test_web_imports.py`
- `tests/walk.py` lines 160 to 170 and the end of `WALK`; `src/tl_web/actions.py` line 300

## Allowed paths
- the six new modules, `src/tl_web/routers.py`, `tests/test_web_imports.py`, `tests/walk.py`,
  `docs/reports/P2-WEB/B-T00.md` (all under `packages/tl-web/` except the report)

## Acceptance
```
just check
uv run pytest packages/tl-web/tests/test_web_imports.py packages/tl-web/tests/test_web_confidentiality_walk.py packages/tl-web/tests/test_web_csrf.py packages/tl-web/tests/test_web_headers.py -q
```
## Tests to add
None: the walk, import and CSRF tests cover the stubs.

## Escalation triggers
- A test needs any other edit in `walk.py`, `test_web_imports.py` or `conftest.py`: stop and say which line.
