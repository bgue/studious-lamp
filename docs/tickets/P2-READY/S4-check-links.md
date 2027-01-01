# S4: the check page links to what was done

kind: piece | tier: builder | review: full | Branch `p2/ready-s4` | Worktree `/home/user/wt/ready-s4` | after `T2`

## Read
`tl_mod_route/views.py`, `tl_mod_route/projectors/__init__.py` (`evidence_json`), `tl_web/pages/step_confirm.py`,
`travelers.py`, their templates, ADR-0016.

## Do
1. The traveler detail read gives, per step, the cited submission (id and key) and the number of photos, from
   `evidence_json`, only for what the viewer's own reads return. Hidden or unclaimed: as if not there. No schema change.
2. `step_confirm.html` and `traveler.html`: "Check sheet <key>" to that submission's page and "Photos (<n>)" to where
   the reader can open them (the traveler's files tab; verify it lists them), and make the inspection and assignment keys
   links to `/web/p/{project}/records/{key}`. No link where the read returns nothing. Keep `?mode=`.
3. The terminal is out of scope. No new route.

## Tests to add or extend
| Touched | Test |
|---|---|
| `views.py` | `packages/tl-modules/route/tests/test_views.py` (hidden submission and photo, five kinds of reader) |
| `step_confirm.py`, template | `packages/tl-web/tests/test_web_step_confirm.py` (each link followed answers 200 for who sees it) |
| `travelers.py`, template | `packages/tl-web/tests/test_web_traveler.py` |

## Allowed paths
The files above, `tl_api` read route models of the traveler only if the web client needs the fields (additive), the
tests, `docs/reports/P2-READY/S4.md`.

## Gate
`just check`; `just gate packages/tl-modules/route/tests packages/tl-web/tests packages/tl-api/tests`.
