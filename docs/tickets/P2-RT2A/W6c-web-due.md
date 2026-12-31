# W6c web: travelers whose route or values moved

kind: ticket | tier: haiku | review: full | Status: ready (base: the W6a branch) | Branch `p2/register-rt2a-w6c`
Size about 80 lines plus 100 of tests

## Goal
`GET /web/p/{project}/reconfiguration-due?after=<key>` lists the travelers that are due, each linking to its preview.

## Brief (pasted)
S6b read: `{rows: [{key, subject_key, route_version, why}], next}`; `limit` 1..100, default 50; `next` is the last key examined or
null. `why`: `version` (a newer route version), `values` (the item's values changed), `unavailable` (cannot be read now).
No total. A page may hold fewer rows than the limit, even none, with `next` set.

## Page rules
| Rule | Fails if |
|---|---|
| one row per traveler: key (link to W6a's preview), item key, version, why in words | column missing |
| `More` link with `after=next` whenever `next` is set, also on an empty page | travelers lost |
| no count shown; an `after` value is escaped in links | count leaks hidden |
| empty and last page: `No traveler is due.` | |

## Interfaces
```python
# pages/step_confirm.py: router, Reader, _client; PROJECT_ID, not_found_page, render
# reads.py: WebReadClient._call_view(route_fn, route_routes.view_reader, route_routes.VIEW_WORD, **params)
# tl_api/routes/route.py (as route_routes):
#   list_reconfiguration_due(ctx, actor, project, after: str | None = None, limit: int = 50) -> DuePage
# DuePage (tl_mod_route.reconfigure_reads, exported by route_routes): rows: list[DueRow]; next: str | None
# DueRow: key: str; subject_key: str | None; route_version: int; why: str ("version" | "values" | "unavailable")
# pages/step_confirm.py after W6a: RECONFIGURE path, _reconfigure_page; its GET is /p/{project}/travelers/{key}/reconfiguration
```
## Context
`pages/step_confirm.py`, `reads.py`, `templates/travelers.html`, `tests/walk.py`, `tests/test_web_reconfigure.py`.
## Allowed paths
`pages/step_confirm.py`, `reads.py`, `templates/reconfiguration_due.html` (create), `tests/walk.py` (one `NO_RECORD_TEXT` line),
`tests/test_web_reconfiguration_due.py` (create), report. Mirror-count pin: consequential. Never edit `test_web_imports.py`.
## Tests
Hidden traveler absent for a lower reader; `after` walks all due travelers once with `limit` patched to 1; the three `why` words.
## Acceptance
`just check`; `just gate` the new test, `test_web_imports.py`, the walk tests; `just pins`.
