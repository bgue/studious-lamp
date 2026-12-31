# S6a reconfigure a traveler: the plan, the composed route, the command

kind: piece | tier: builder | review: full | Branch `p2/register-rt2a-s6a` off `p2/register` (S5 merged) | Worktree `/home/user/wt/rt2a-s6a`
Size about 340 production lines, stop at 400 (split and report). Gates: schema event and word (owner), ADR-0070 d5. Record no approval.
Contract: ADR-0070 d5, ADR-0040 d15, design `route-crew-and-agents.md` 3.2. This spec wins where they are wider.

## Goal
`ReconfigureTraveler` moves an Open or In progress traveler to the current route version and subject values. Worked and assigned
steps are never removed or redefined.

## Interfaces as they are now
```python
# route: readiness.TravelerRow(id, scope, subject_id, subject_type, route_package, route_id, route_version, route_hash, inputs,
#   steps: [{key, included, reason, quantity_planned?}], gate_inspections: {key: first id}, location_ref, ..., status, rows)
# route_source: resolve_route(package, route_id, version) -> RouteDef; require_in_force(scope, package); route_of(traveler)
# tl_core.routes: configure_steps(route, values) -> [StepConfig(key, included, reason)]; route_hash(route)
# subjects.subjects()[type].values(conn, subject_id)  (raises UnsupportedRecordTypeError); .quantity_field, .subtype_field
# handlers/create.py: resolve, applies_to checks, PlanInspection through run_nested_command (args title, subject_id, for_iwp_id, point)
# handlers/confirm.py: complete_if_finished(uow, cmd, traveler_id); credit_source: traveler_fraction, recompute_for_traveler
# readiness.read_chains(conn, ids), linked_of(conn, traveler); names.ASSIGNMENT_LINE_TABLE, ASSIGNMENT_TABLE, ASSIGNMENT_OPEN_STATES
# resolve_route + hash is also called by: views._route, subject_reads._route, credit_source._pinned_route
# techreg/projectors: RegisterProjector clears reconfig_due on Traveler.Created only
```

## Command (word `route.traveler.reconfigure`, `controller`, new; `excluded:reserved`)
`ReconfigureTraveler {traveler_id, target_version: int >= 1, delta_hash: 64 hex, reason: 1..300 one line}`.
Package: the version of the pinned package name in force for the scope, else the pinned one. Route id never changes.

## Composed route (the one new idea)
A steps line may carry `from: [package, route_version]`: that step's definition comes from there. `route_source.pinned_route(package,
route_id, version, steps)`: no line has `from` -> the published route unchanged (old hashes stay); else one `StepDef` per steps line,
in line order. `route_hash` of the result is stored. All four readers (`route_of`, `views._route`, `subject_reads._route`,
`credit_source._pinned_route`) use it. No DDL change.

## Plan (new `reconfigure.py`: `plan(conn, traveler, target_version) -> Plan`; writes nothing; S6b shows it)
Checks in order: traveler Open or In progress; not `OWNED_TRAVELER` and not `is_long_traveler`; target resolves; `applies_to` as
create; `values` of the subject (not Active, pack gone, required value missing: that error, nothing changes, the flag stays).
Stored `inputs` are kept; a new input name reads as unset. `touched(step)` = any `Step.*` event names it, or a linked record holds it,
or its gate inspection chain has a result. `lined` = any assignment line, any state, any viewer. `open` = a line in an open state.
| Old step | New | Outcome |
|---|---|---|
| included | included, same definition | stays; planned quantity recomputed unless touched or open |
| included | included, definition differs | touched or open: `kept`, old definition (`from`); else `changed`, new |
| included | excluded or gone | touched or lined: `kept`, stays included with `from`; else `dropped` |
| excluded or absent | included | `added`, attempt 1 |
Order: the new route's; a kept step the new route lacks goes after its nearest earlier old neighbour, else first. A cycle in `after`
of the composed included steps refuses. Kept reason: `work`, `assignment`, `inspection` or `linked`.
Gates: a gate step with an inspection and none stored: plan one. A stored one whose step is dropped (no result) or lost its
inspection: cancel the current one (`CancelInspection`). Both nested as the actor: a missing word refuses the whole act.
`earned_before`, `earned_after`: `traveler_fraction` of the old and the composed traveler as `str(Fraction)`, or null.
`delta_hash`: SHA-256 of canonical JSON of the pins, inputs, new lines, the four lists, inspections to plan and cancel, both figures.

## What happens to the rest
Recorded, confirmed, held, failed, waived attempts and added steps: touched, so kept as they are. Facts, assignment lines and
assignments are never written. So `refused_set` and the step guard of every step still hold, and a key that returns is the same
step. Traveler class: not written (it follows the subject). Then `recompute_for_traveler` and `complete_if_finished`. An earned
figure may go down. Nothing to change is allowed (it clears the register flag).

## Event and projectors
`Traveler.Reconfigured {record_id, subject_id, subject_type, from_package, from_version, route_package, route_version, route_hash,
steps, gate_inspections, added, dropped, changed, kept, earned_before, earned_after, reason, reconfigured_by, at?, feed_policy: none}`.
Route projector: update pin, steps, gates, `last_seq`; delete the step rows of `dropped`; insert `not_ready` rows for `added`.
Register projector also handles it (`subject_type == techreg.Item` clears `reconfig_due`).

## Refusal texts (new in `errors.py`)
`this traveler cannot be reconfigured`; `the traveler changed; preview again` (hash); `these route versions cannot be combined`
(cycle). Others as create. Hidden, absent, other project: `MSG_UNKNOWN`. No text names a person or an assignment.

## Lists to join
As S4 "Lists" for one command and one event (route `module.py`, `proposable_exclusions.toml`, `POLICY_EVENT_TYPES`, webhooks
scenario, `test_commands`, `test_api_proposals`, `test_module_hooks_api`, `test_start_subject_check`, module role seams, access
words yaml and test, route module tests, `test_route_assign_schema.py`, `openapi.json`, generated output). Print the pins delta.

## Tests (route `tests/test_reconfigure.py`, v1/v2 packages built in the test; register flag in techreg; both databases)
| Rule | Fails if |
|---|---|
| every row of the plan table | wrong outcome |
| a step with only a declined line, or a held-then-lifted one, survives removal; its old crew still cannot confirm | refused set lost |
| kept steps read old name, evidence, credit on the page, at confirm and in credit, after a second reconfigure too | new text used |
| stale hash (a fact, offer or value change after planning) refused, nothing written | hash not checked |
| no `from` anywhere: every existing traveler's hash is unchanged | composition always rebuilds |
| gate added plans, gate dropped cancels; missing inspection word rolls back | half done |
| user with `route.traveler.create` only refused; hidden equals missing; Complete, Void, issue traveler refused | guard |
| dropping the last open step completes the traveler; rebuild equals live | projector |
| item flag cleared; missing required value refuses and keeps it | flag |

## Mutants (sentinel plus 5)
`lined` narrowed to open states; hash not compared; touched changed step takes the new definition; `_pinned_route` ignores
`from`; assignment lines read through the viewer filter.

## Gate
`just gen`; `uv run python -m tl_api.openapi`; `just check`; `just gate` route, techreg, assign tests, `test_route_assign_schema.py`,
`tests/services`, tl-core auth; `-n 2 --dist loadfile` the tl-api and tl-cli files of the list; `just pins`; `just gate-pg` new tests;
`just demo P2-RT1`. No `just compat-update`.

## Allowed paths
`schema/modules/route/events.yaml`, `schema/settings/access-words.yaml`, generated output, `packages/tl-modules/route/**`,
`techreg/projectors/__init__.py` and its tests, the list files, `docs/reports/P2-RT2A/S6a.md`. Not: `handlers/confirm.py`, assign
source, viewers, fixtures. Stop if a kit or `tl_core.workflow` change is needed.
