# W6b web: set where a traveler is; links to reconfigure

kind: ticket | tier: haiku | review: full | Status: ready (base: W6c, W6d, S6b, T8a and the slice-2 fixes) | Branch `p2/register-rt2a-w6b`
Size about 60 lines plus 90 of tests

## Goal
The traveler page shows the location, lets a person set it, and links to `Reconfigure` and `Due for reconfiguring`.

## Brief (pasted)
`SetTravelerLocation {traveler_id, location_ref: 1..40 one line}`, word `route.step.record`; traveler Open or In progress only.
`TravelerRow.location_ref: str | None`.

## Rules
| Rule | Fails if |
|---|---|
| `Location: <text>` shown when set, in every state | hidden on Complete |
| form (field `location`, maxlength 40, csrf) and both links only when state is Open or In progress | shown on Void |
| `POST /p/{project}/travelers/{key}/location` through `_send`; done `Location set`; invalid `give a place of one line, at most 40 characters`; the value is not echoed | own checks |
| hidden or missing traveler: the one 404 | leak |

## Interfaces
```python
# pages/step_confirm.py: router, Reader, _form(request), _send(request, project, key, name, fields, done, invalid)
# pages/travelers.py: traveler_page(...) renders traveler.html with void=..., offer=... (same pattern for location, reconfigure)
# W6a path: /web/p/{project}/travelers/{key}/reconfiguration ; W6c: /web/p/{project}/reconfiguration-due
```
## Context
`pages/step_confirm.py`, `pages/travelers.py`, `templates/traveler.html`, `tests/walk.py`, `tests/test_web_traveler.py` (head only).
## Allowed paths
`pages/step_confirm.py`, `pages/travelers.py`, `templates/traveler.html`, `tests/walk.py`, `tests/test_web_location.py` (create),
report. Never edit `test_web_imports.py`.
## Tests
Each rule; a refused user (no `route.step.record`); the location appears on the page after the POST.
## Acceptance
`just check`; `just gate` the new test, `test_web_traveler.py`, `test_web_imports.py`, the walk tests.
