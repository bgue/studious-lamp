# S6b preview read, reconfiguration-due read, traveler location

kind: piece | tier: builder | review: full | Branch `p2/register-rt2a-s6b` off `p2/register` (S6a merged) | Worktree `/home/user/wt/rt2a-s6b`
Size about 230 production lines, stop at 350. Gates: one schema event, two GET routes closed to agents (owner). Record no approval.

## Goal
A person sees what a reconfigure would do and which travelers are behind, and sets where a traveler is.

## Interfaces
```python
# S6a: route reconfigure.plan(conn, traveler, target_version) -> Plan(route_package, route_version, lines, added, dropped,
#   changed, kept, plan_inspections, cancel_inspections, earned_before, earned_after, completes, delta_hash)
# tl_api/routes/route.py: router, view_reader, VIEW_WORD = "route.view", MSG_NOT_FOUND = "no traveler", Ctx, Reader
# confidentiality.not_hidden_for(conn, "t.id", from_where_sql, params); current_viewer()
# route/projectors: cur_route_traveler.location_ref, written by Traveler.Created only; commands.MAX_ID = 40
```

## Reads (`route.view`; agents closed: `AGENT_MAY_NOT` rows)
`GET /projects/{project}/travelers/{key}/reconfiguration?target_version=` ->
`{route_package, target_version, added, dropped, changed, kept: [{step_key, why}], inspections_to_plan, inspections_to_cancel,
earned_before, earned_after, completes, delta_hash}`; step keys only (inspections by key, never an id); `completes`
means every included step is passed (a constraint may still refuse the command); `target_version` absent = the highest version of the route id in the
target package. Errors are the command's (409 or 422); hidden, missing, other project: 404 `no traveler`.
`GET /projects/{project}/reconfiguration-due?after=<key>&limit=1..100` (default 50) ->
`{rows: [{key, subject_key, route_version, why}], next}`. It examines the next `limit` Open or In progress travelers by key
**after** the viewer's filter (never filter after LIMIT), so a page may hold fewer rows than `limit`; `next` is the last key
examined, null at the end. No total. `why`:
- `version`: the in-force version of the pinned package name differs and holds a higher version of the route id;
- `values`: `configure_steps` of the composed pinned route with the subject's values differs from the stored included set, ignoring
  lines with `from` and steps with a `Step.Added` event;
- `unavailable`: the subject or the route cannot be read now (the values error).
Never a text from a record. Owned and long travelers are left out.

## Command
`SetTravelerLocation {traveler_id, location_ref: 1..40 one line}`, word `route.step.record`, `excluded:reserved`. Traveler Open or
In progress (`MSG_TRAVELER_STATE`). Event `Traveler.LocationSet {record_id, location_ref, set_by, at?, feed_policy: none}`; the
projector sets the column. No readiness, credit or flag change. It is not part of `delta_hash`.

## Lists to join
The command and event list of S6a; the read lists: `openapi.json`, `AGENT_MAY_NOT`, `test_auth_review` tables, the hidden walk of
`tests/confidentiality` (walking test as five kinds of reader), twin walk `_FULL` counts (owner edit: name it in the report),
`test_commands`. `WebReadClient` mirror: only if a method is added (none here).

## Tests (route `tests/test_reconfigure_reads.py`; both databases)
| Rule | Fails if |
|---|---|
| preview hash equals the command's; applying it succeeds | two computations |
| preview writes nothing | plan has a side effect |
| hidden traveler absent from due, `next` never names one; preview equals a made-up key | leak |
| pages of 1 walk all due travelers once | filter after LIMIT |
| v2 adopted: `version`; value change: `values`; item voided: `unavailable`; kept step after reconfigure: not due | wrong reason |
| agent refused on both reads and the command | open to agents |
| location set, shown in list, page and scan card; refused on Void; rebuild equals live | projector |

## Mutants (sentinel plus 5)
Filter applied after LIMIT; `from` lines counted in `values`; preview skips the subject-type check; `next` from the unfiltered
set; location allowed on Void.

## Gate
As S6a, plus `just gate tests/confidentiality/test_rt1_walk.py tests/confidentiality/test_twin_walk.py`.

## Allowed paths
`schema/modules/route/events.yaml`, generated output, `packages/tl-modules/route/**`, `tl_api/routes/route.py`, the list files,
`docs/reports/P2-RT2A/S6b.md`. Web and `tl traveler` verbs are later tickets. Not: viewers, assign source.
