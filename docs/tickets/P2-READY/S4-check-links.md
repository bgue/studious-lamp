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

## Round 2 (security review of 45d900dd3: no leak; changes requested)
| F | Where | Do |
|---|---|---|
| F1 MD | `views.py`, both pages | A confirmation signs EVERY fact of the attempt, so the page shows the evidence of every fact, not only the first. `StepRow` gets `sheets`, a list of `{id, key}` in the order recorded, without doubles, in place of `submission_id` and `submission_key` (not released yet); `photos` counts the files of all facts, each once. One recorder: `evidence_json` as now. More than one: read the facts of the newest attempt from the ledger the way the confirm handler does (`facts_of`), for all such steps of the traveler in one statement. Same viewer filter, same agent rule |
| F1b | both pages | A cited sheet the reader may not see, or that was returned or voided since, gets no link and no hint for a plain reader. On the check page, when the newest sheet no longer stands, the POST refuses as today: leave that |
| F2 MD | `tl_web/pages/submissions.py` | When `sel` names a sheet that is not among the rows read, read it by key (`client.get_form_submission`), add and select its row; a 404 adds nothing. When `sel` is given and not found, select nothing: never the first row that happens to match. The link sends `sel` only, no `q` |
| F3 LO | templates | "Files (n), in the traveler's files": the count is of cited files, photos or not. Field name `files` in place of `photos` |
| F4 LO | `route/cli.py`, `scan_card.py` | `cited=False` where no evidence is shown |
F5 (an agent's record lookup gives the envelope of a sheet) is older and goes to DEFERRED.

Tests: two recorders with a sheet each; only the second cites one; the second sheet hidden from the reader; one sheet
cited twice; statement count with five such steps; the submissions log with its limit patched to 2 and an older `sel`, a
hidden `sel`, an unknown `sel`, and a `sel` that is a prefix of another number. Mutants: sentinel and one per F1, F2.
Allowed paths, added: `tl_web/pages/submissions.py`, `tl_web/log.py` only if `sel` cannot be handled in the page,
`tl_mod_route/cli.py`, `scan_card.py`, `packages/tl-web/tests/test_web_submissions.py`, `docs/reference/openapi.json`
(generated).
