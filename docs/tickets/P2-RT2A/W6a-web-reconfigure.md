# W6a web: preview a reconfigure, then apply it

kind: ticket | tier: haiku | review: full | Status: ready (base: the S6b branch) | Branch `p2/register-rt2a-w6a` | Size about 140 lines plus 150 of tests

## Goal
`GET /web/p/{project}/travelers/{key}/reconfiguration?target_version=` shows what a reconfigure would do; its form
`POST` to the same path applies it with the hash the page showed.

## Brief (pasted)
Preview response (S6b): `{route_package, target_version, added, dropped, changed, kept: [{step_key, why}], inspections_to_plan,
inspections_to_cancel, earned_before, earned_after, completes, delta_hash}`. `why` is `work|assignment|inspection|linked`.
Command `ReconfigureTraveler {traveler_id, target_version, delta_hash, reason (1..300, one line)}`; word
`route.traveler.reconfigure`; stale hash answers `the traveler changed; preview again`.

## Page rules
| Rule | Fails if |
|---|---|
| shows target version and package; lists Added, Dropped, Changed, Kept (step, why in words), Inspections to plan, Inspections to cancel; an empty list says `none` | a list missing |
| earned before and after as percent (the values are fraction text or null: `-`); `This completes the traveler` when `completes` | figure or line missing |
| hidden fields `target_version` and `delta_hash` are those of the rendered preview; POST sends them, never a fresh preview | page recomputes the hash |
| step names from `get_traveler` where the key exists, else the key; no record id, no hash in visible text | id shown |
| POST goes through `_send` (csrf, `run_command`); success redirects to the traveler; refusal shows the command's text | own checks |
| hidden, missing traveler: the one 404 on GET and POST; a refused preview (Void, not in force) shows its text | leak |

## Interfaces (verbatim)
```python
# pages/step_confirm.py: router, Reader = guard("route.view"), _client(request) -> (client, principal), _form(request),
#   _send(request, project, key, name, fields, done, invalid) -> Response  (adds traveler_id, actor, source, scope)
# reads.py: WebReadClient._call_view(route_fn, route_routes.view_reader, route_routes.VIEW_WORD, **params)
# tl_api/routes/route.py (as route_routes):
#   preview_reconfiguration(ctx, actor, project, key, target_version: int | None = None) -> ReconfigurationPreview
#     raises RecordNotFoundError (404) for a hidden or missing traveler; the command's own errors otherwise (409, 422)
# ReconfigurationPreview (tl_mod_route.reconfigure_reads, exported by route_routes): route_package: str; target_version: int;
#   added, dropped, changed: list[str]; kept: list[KeptStep(step_key, why)]; inspections_to_plan: list[str] (step keys);
#   inspections_to_cancel: list[str] (inspection keys); earned_before, earned_after: str | None; completes: bool; delta_hash: str
```
Walk: add the two routes to `NO_RECORD_TEXT` in `tests/walk.py` under the traveler rows, each with one line of reason.

## Context
`pages/step_confirm.py`, `reads.py` (list_travelers, get_traveler), `templates/step_confirm.html`, `tests/walk.py` (traveler rows),
`tests/test_web_step_confirm.py`.

## Allowed paths
`pages/step_confirm.py`, `reads.py`, `templates/reconfigure.html` (create), `tests/walk.py`, `tests/test_web_reconfigure.py`
(create), report. A mirror-count pin of `reads.py` is a consequential pin. Never edit `test_web_imports.py`.

## Tests
`test_web_reconfigure.py`: each page rule; apply succeeds; a change between GET and POST is refused; a `user` without the word is
refused. Make versions as `packages/tl-modules/route/tests/test_reconfigure.py` does.

## Acceptance
`just check`; `just gate packages/tl-web/tests/test_web_reconfigure.py packages/tl-web/tests/test_web_imports.py
packages/tl-web/tests/test_web_walk*.py`; `just pins`.

## Stop
The S6b response lacks `completes` or a step key the page needs; a sixth file.
