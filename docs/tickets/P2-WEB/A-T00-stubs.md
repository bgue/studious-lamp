# A-T00: stub pages and the owner-gated lines (was A-S0)

Status: ready | Tier: haiku | review: full | Labels: tui, tests | Depends on: A-T08
Branch `p2/register-web-t00` off `p2/register` | Worktree `/home/user/wt/web-t00`
**Owner gate A-G1**: built and reviewed on the branch, **merged only after the owner's yes**. Type the lines exactly.

## Goal
Four routes exist and answer the one 404 page, named in every list, so later units edit no owner-gated file.

## Do
1. New `src/tl_web/pages/{today,inspections,permits,feed}.py`, each (a one-line module docstring, then; `<slug>` is its name):
```python
from fastapi import Request, Response

from tl_web.webroute import not_found_page, web_router

router = web_router()


@router.get("/p/{project}/<slug>")
def <slug>_page(request: Request, project: str) -> Response:
    return not_found_page(request)  # stub: the page unit replaces it
```
2. `src/tl_web/routers.py` `PAGE_MODULES` **and** `tests/test_web_imports.py` `PAGE_MODULES`: directly after
   `"tl_web.pages.registers",` (the last entry) add
```python
    "tl_web.pages.today",
    "tl_web.pages.inspections",
    "tl_web.pages.permits",
    "tl_web.pages.feed",
```
3. `tests/walk.py`, inside `WALK`, directly after the `("GET", "/web/p/{project}/documents")` entry:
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
4. `tests/test_web_confidentiality_walk.py`: add `from datetime import UTC, datetime` to the imports, and after
   `IGNORED_HEADERS = {"date", "set-cookie"}` add
```python
@pytest.fixture(autouse=True)
def _still_clock() -> Iterator[None]:
    """The walk compares two answers byte for byte: "as of HH:MM" must not move between them."""
    moment = datetime(2027, 1, 1, 12, 0, tzinfo=UTC)
    with mock.patch("tl_web.webroute.page_now", return_value=moment):
        yield
```

## Context (read these, nothing else)
- `routers.py`, `tests/test_web_imports.py`, `tests/walk.py` (`WALK`), `tests/test_web_confidentiality_walk.py` (top 40 lines)

## Allowed paths
- the four new modules, `routers.py`, the three test files, `docs/reports/P2-WEB/A-T00.md`

## Acceptance
```
just check
just gate packages/tl-web/tests
```
## Tests to add
None: the walk and import tests cover the stubs.

## Escalation triggers
- Any existing test needs another edit in those three test files: stop and say which.
