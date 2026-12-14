# P2-MOD3-T9b1 (plan id M9b, part 1) — `WebReadClient.referrers`, the fourth client of the reverse read

Status: ready (r3, 2026-12-14; checklist run: 3 files, about 200 lines; T9b was split because list route, mirror, template, walk row and pins were 8 files)
Tier: haiku
review: full
Labels: web, security
Depends on: S4 merged (the function, the route, `app.state.referrers_cursor_key`); in the tree
Branch: `p2/mod3-t9b1-web-read-referrers`

## Goal
`WebReadClient` (the read client of the web pages, `tl_web/reads.py`) gains `referrers(project, fragment, cursor=None)` with the signature, answers and exceptions of `ClientInterface.referrers`, so T9b2 can show the list without a second path to the data. The cursor key reaches it through a new constructor keyword `referrers_key: bytes | None = None` (as `EmbeddedClient` has).

## Brief references (pasted)
> S4 report: `read_referrers(uow, principal, project, fragment, cursor, key)` is the one place the order of checks lives (guard `locations.read` is the route's dependency, before it). It raises `ForbiddenError` (no `models.view`), `LocatorUnavailable` (no key), `BadCursor`, `FragmentMalformed` and `FragmentNotAvailable` (every other refusal: not a model fragment, navigation off, an agent, hidden, missing, wrong project; hidden and missing byte-equal). An agent reads navigation as off (D6).
> `tl_web/reads.py` module docstring: every method mirrors one JSON route (`MIRRORS`: method name -> `operation_id`); the route is `get_referrers`.

## Interfaces (verbatim from the tree)
```python
# tl_api/routes/locations.py
def read_referrers(uow, principal, project: str, fragment: str, cursor: str | None, key: bytes | None) -> ReferrersBody
class ReferrersBody: rows: list[ReferrerRowBody]; next_cursor: str | None; message: str | None
class FragmentNotAvailable(Exception); class FragmentMalformed(FragmentNotAvailable)
@router.get("/projects/{project}/locations/records", operation_id="get_referrers", ...)  # guard locations.read
# tl_web/reads.py (existing)
MIRRORS: dict[str, str]   # "locations": "get_record_locations", "list_models": "models_list", ...
class WebReadClient:  __init__(self, ctx, principal, *, path="/web")
    def _call(self, route, **params)   # guard_action(route) -> authorizer.authorize + ctx.authorize, then route(ctx=, actor=, **params) in self._request_context
# tl_tui/client.py: ClientInterface.referrers(self, project, fragment, cursor=None) -> ReferrersBody
```
The route function itself takes a `Request` and returns a `JSONResponse` for refusals, so `_call` does not fit; do the guard and the call in `referrers()` as `_call` does (read it): `action = guard_action(locations_routes.get_referrers)`, authorize both ways, then inside `self._request_context.copy().run(...)` open `self._ctx.backend(True)` and call `read_referrers(uow, self._principal, project, fragment, cursor, self._referrers_key)`; let its exceptions through unchanged.

## Context (read these, nothing else)
- `packages/tl-web/src/tl_web/reads.py` (the module docstring, `MIRRORS`, `__init__`, `_call`, and `locations()` at the end)
- `packages/tl-web/tests/test_web_reads_mirror.py` (lines 60-95 and 215-240: the count pin and the generic comparison)
- `packages/tl-api/tests/test_api_referrers.py` (how it turns navigation on and gives the key; copy the setup)
may explore: none

## Allowed paths
- `packages/tl-web/src/tl_web/reads.py`
- `packages/tl-web/tests/test_web_reads_mirror.py` (the count 62 -> 63; `referrers` in the set the generic comparison skips, with the reason in a comment: it needs the key and navigation and is walked below)
- `packages/tl-web/tests/test_web_reads_referrers.py` (create)
- `docs/reports/P2-MOD3/T9b1.md` (create)

## Steps
1. `reads.py`: import `read_referrers`, `get_referrers` module attributes from `tl_api.routes.locations`; add `"referrers": "get_referrers"` to `MIRRORS`; add the keyword and `self._referrers_key`; add `referrers()` with a docstring that says what it raises.
2. `test_web_reads_mirror.py`: count and skip as above (keep the `public_methods() == set(MIRRORS)` pin true).
3. The new test file as listed.

## Acceptance
```
just check
just gate packages/tl-web/tests/test_web_reads_referrers.py packages/tl-web/tests/test_web_reads_mirror.py packages/tl-web/tests/test_web_imports.py
```
Expected: all pass. Save the summary: `mkdir -p .gate` then `| tee .gate/summary.txt`.

## Tests to add (`test_web_reads_referrers.py`)
- Navigation on, key set: for `boss` (person) the client's body equals the JSON route's body for the same fragment (rows, `next_cursor`, `message`), for a model with one record at it and for a model with none (the one empty text).
- Navigation off (the default), the agent `bot`, a hidden model, a missing model and a model of another project: the client raises `FragmentNotAvailable` and the route answers 404; the texts and the raised exception are equal for hidden and missing. A garbage string raises `FragmentMalformed` (a `FragmentNotAvailable`) and the route answers 422.
- No key (`referrers_key=None`): `LocatorUnavailable`, nothing about the data read first (patch `referrers` to count calls: zero).
- A cursor from page one opens page two; a changed fragment with the old cursor raises `BadCursor`.
- A reader without `models.view`: `ForbiddenError`.

## Report requirements
Standard, 60 lines, plus the gate summary line.

## Escalation triggers
Stop and report *Blocked* if: the authorizer refuses a person who holds `locations.read` (name the action); `read_referrers` needs a `Request`; a test outside the named gate breaks; the diff passes 5 files.

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
