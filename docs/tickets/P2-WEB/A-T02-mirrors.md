# A-T02: read mirrors for inspections, permits and the feed

Status: ready
Tier: haiku
Labels: tui, api, tests
Depends on: A-S0
Branch: `p2/register-web-t02` (worktree `/home/user/wt/web-t02`) | review: full

## Goal
`WebReadClient` has `list_inspections`, `get_inspection`, `list_permits`, `get_permit_board`, `get_permit`, `list_gas_tests`,
`feed_page`, each calling the JSON route function as the viewer, with the method names and arguments of the terminal client.

## Interfaces (verbatim from repo at the branch point)
`src/tl_web/reads.py` (abridged): `MIRRORS: dict[str,str]` (method to `operation_id`); `_call(route, **p)` for a route whose `actor` is
`Depends(guard(...))` (feed); `_call_view(route, reader, word, **p)` runs a module's own `view_reader` (inspections and permits: their
`Reader` is a nested dependency `_view_reader(project, ctx, actor, principal)`, so follow `_call_requisitions`).
Routes: `tl_api.routes.insp.list_inspections(ctx, actor, project, state=, point=, area=, inspector=, subject=, for_=, limit=)`,
`get_inspection(ctx, actor, principal, project, key)`; `tl_mod_permits.routes.get_permit_board(ctx, actor, project, area=)`,
`list_permits(..., state=, permit_kind=, area=, holder=, limit=, offset=)`, `get_permit(ctx, actor, principal, project, key)`,
`list_gas_tests(ctx, actor, project, key, fmt=None)`; `tl_api.routes.feed.get_feed(ctx, actor, scope, record_id=, include_linked=,
tag=, item_type=, limit=, before_seq=)`. Pass every parameter explicitly (the `Query` defaults are not values).
Argument names of the terminal: `tl_api/client/{quality,permits,feed}.py`.

## Context (read these, nothing else)
- `src/tl_web/reads.py`, `tests/test_web_reads_mirror.py` (add rows; `ABSENT` gains `get_inspection`, `get_permit`, `list_gas_tests`)
- the three route files and three client files; `packages/tl-web/pyproject.toml`

## Allowed paths
- `reads.py`, `tests/test_web_reads_mirror.py`, `pyproject.toml` (add `"tl-mod-permits"`, the only dependency), `uv.lock`,
  `docs/reports/P2-WEB/A-T02.md`

## Acceptance
```
just check
just gate packages/tl-web/tests
```
## Tests to add
The mirror comparison for each new method, as the file does for the others.

## Escalation triggers
- A route needs a parameter the request cannot give, or `uv lock` changes anything but `tl-web`: stop.
