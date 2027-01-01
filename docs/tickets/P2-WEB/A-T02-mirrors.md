# A-T02: read mirrors for inspections, permits and the feed

Status: ready | Tier: haiku | review: full | Labels: tui, api, tests | Depends on: nothing
Branch `p2/register-web-t02` (worktree `/home/user/wt/web-t02`) | no owner gate

## Goal
`WebReadClient` has `list_inspections`, `get_inspection`, `list_permits`, `get_permit_board`, `get_permit`, `list_gas_tests`,
`feed_page`, calling the JSON route function as the viewer, with the terminal client's names and arguments. `present.py`
re-exports `inspection_text` and `permit_text` (the only `present.py` edit of the page tickets).

## Interfaces
Terminal arguments: `list_inspections(project, *, state=None, point=None, area=None, inspector=None, subject=None, for_key=None,
limit=200)`; `get_inspection(project, key)`; `list_permits(project, *, state=None, permit_kind=None, area=None, holder=None,
limit=100, offset=0)`; `get_permit_board(project, *, area=None)`; `get_permit(project, key)`; `list_gas_tests(project,
permit_key)`; `feed_page(scope, *, record_id=None, include_linked=False, tag=None, item_type=None, limit=50, before_seq=None)`.
- Inspections (`tl_api.routes.insp`) and permits (`tl_mod_permits.routes`) have nested `Reader` dependencies: use
  `self._call_view(route, reader, "document.read", project=..., ...)`, which does `reader(project, ctx, actor, principal)` then
  `route(ctx=, actor=, ...)`. Readers: `tl_api.routes.punch._view_reader` (inspections) and `tl_mod_permits.routes._view_reader`.
  `get_inspection`, `get_permit` also take `principal=self._principal`. Route names: `list_inspections(... for_=for_key)`,
  `list_gas_tests(..., key=permit_key, fmt=None)`.
- Feed: `self._call(tl_api.routes.feed.get_feed, scope=..., ...)`.
Pass every route parameter explicitly (`Query` defaults are not values). Return types under `TYPE_CHECKING`.
`operation_id`s: `list_inspections`, `get_inspection`, `list_permits`, `get_permit_board`, `get_permit`, `list_gas_tests`,
`get_feed`.

## Steps
1. `reads.py`: methods and seven `MIRRORS` rows. 2. `present.py`: add the two modules to the `from tl_tui import (...)` list and
`__all__`. 3. `pyproject.toml`: add `"tl-mod-permits"` and `"tl-mod-quality"`; `uv lock`.
4. Mirror test: pin `len(MIRRORS) == 77` becomes 84; `ABSENT` gains `get_inspection`, `get_permit`, `list_gas_tests`; one case each.

## Context (read these, nothing else)
- `reads.py`, `present.py`, `tests/test_web_reads_mirror.py`, `pyproject.toml`, `tl_api/routes/insp.py`,
  `tl_mod_permits/routes.py`

## Allowed paths
- `reads.py`, `present.py`, `tests/test_web_reads_mirror.py`, `pyproject.toml`, `uv.lock`, `docs/reports/P2-WEB/A-T02.md`

## Acceptance
```
just check
just gate packages/tl-web/tests
```
## Tests to add
The mirror comparison for each new method, as the file does for the others.

## Escalation triggers
- A route needs a parameter the request cannot give, or `uv lock` changes anything but `tl-web`: stop.
