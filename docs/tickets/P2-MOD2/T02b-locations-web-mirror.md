# P2-MOD2-T02b — `WebReadClient.locations`, the web mirror of the locations route

Status: ready (r5; S7 merged d6231f1a6; disjoint from T02a)
Tier: haiku
kind: ticket
review: full
Labels: web, tests
Depends on: S7 (merged)
Branch: `p2/mod2-t02b-web-mirror`
Approver: none (a read method over an existing route; no word, setting or allow line)

## Goal
A web page can read where a record sits through the same function as the JSON route: `WebReadClient.locations(record_id, ...)` calls `tl_api.routes.locations.get_record_locations` in the request's context, so a page shows nothing the route would not. T06 (the Locations tab) reads it next.

## Brief references (pasted, abridged)
- `reads.py` rule: every method calls the JSON route function with the caller's actor and principal; `_call(route, **params)` asks the route's `guard(...)` action first (here `locations.read`) and then calls `route(ctx=..., actor=..., **params)`. A route's domain errors pass through. `MIRRORS` maps the method name to the route's `operation_id`; a test pins its size.
- S7: the route function is `get_record_locations(ctx, actor, principal, record_id, kinds=None, limit=20, cursor=None) -> LocationsBody`, operation id `get_record_locations`; it opens its own read unit of work and calls the one `read_locations` (record under the viewer, then the word `models.view`, then `locations_for`). Errors: `RecordNotFoundError` (hidden or missing, one text), `ForbiddenError`, `BadCursor`, `LocatorUnavailable`.

## Interfaces (verbatim from repo)
```python
# tl_web/reads.py, class WebReadClient
    def _call(self, route: Callable[..., Any], **params: Any) -> Any: ...
    # self._principal is the caller's Principal
MIRRORS: dict[str, str] = {..., "list_models": "models_list", "get_model": "models_get"}   # 61 rows
# tl_api.routes.locations: get_record_locations, LocationsBody
```

## Build
1. `reads.py`: import `from tl_api.routes import locations as locations_routes` (with the other route imports, alphabetical) and `LocationsBody` under `TYPE_CHECKING`; add the row `"locations": "get_record_locations"` at the end of `MIRRORS`; add, after `get_model`:
```python
    # --- locations (P2-MOD2) ---

    def locations(
        self,
        record_id: str,
        *,
        kinds: Sequence[Literal["model", "drawing"]] | None = None,
        limit: int = 20,
        cursor: str | None = None,
    ) -> LocationsBody:
        """Where a record sits for this viewer: one page (no total). The route function runs, so a
        hidden record, a missing word and a bad cursor raise what the route answers."""
        found: LocationsBody = self._call(
            locations_routes.get_record_locations,
            principal=self._principal,
            record_id=record_id,
            kinds=list(kinds) if kinds else None,
            limit=limit,
            cursor=cursor,
        )
        return found
```
2. `tests/test_web_reads_mirror.py`: the pin 61 to 62 (message unchanged); a `cases` row `"locations": ((w.ids["open"],), {}, {"record_id": w.ids["open"]})` (the existing equality test then compares the JSON route and the mirror for `boss` and `bob`); and three tests: (a) an unknown id and a hidden record (`w.ids["restricted"]`, reader `bob`) raise the same error text (replace the id) and the JSON route answers 404 for both; (b) `world.reads("bot")` the agent: the mirror and `GET /records/<open>/locations` answer alike (same status, or the same error mapped by `body_for`); (c) `kinds=["model"]` and `limit=1` reach the route (call the mirror with them for `boss` and compare with the route called with `?kinds=model&limit=1`).

## Context (read these, nothing else)
- `packages/tl-web/src/tl_web/reads.py` (lines 1 to 140, 150 to 195 and 690 to 743), `packages/tl-web/tests/test_web_reads_mirror.py` (lines 60 to 100, 195 to 240), `packages/tl-api/src/tl_api/routes/locations.py` (lines 100 to 175)
may explore: none

## Allowed paths
- `packages/tl-web/src/tl_web/reads.py`, `packages/tl-web/tests/test_web_reads_mirror.py`
- `docs/reports/P2-MOD2/T02b.md` (create)
Not allowed: `tl_api/routes/*`, `tl_tui/*`, `test_web_imports.py` (no entry is needed: `reads.py` already imports `tl_api.routes`; if the import test fails, stop), any pin other than the one count.

## Acceptance
```
just check
just gate packages/tl-web/tests/test_web_reads_mirror.py packages/tl-web/tests/test_web_imports.py
```
Expected: clean; `gate: PASS`. Run each once and paste the last lines.

## Report requirements
Deviations first; diff stat; one mutation line: drop `principal=self._principal` or change the `MIRRORS` operation id and a test fails.

## Escalation triggers
Stop and report *Blocked* if: `_call` cannot run the route (the `guard_action` of `actor` is not found: say what it read); the equality test needs data the `world` fixture lacks; an import entry is needed.

## Blocked
(implementer writes here)

## Decision
r5 supervisor: the mirror calls the route function, not `read_locations` directly, so the guard (`locations.read`) and the viewer context are the route's own. D24 holds either way: one `read_locations` holds the order.
