# S5 on the way, on site, missed, reassigned from

kind: piece | tier: builder | review: full | Branch `p2/register-rt2a-s5` off `p2/register` (S4 and T7 merged) | Worktree `/home/user/wt/rt2a-s5`
Size about 250 production lines, stop at 350. Depends: S4, T7. Gates: owner class (events, states, a workflow guard; ADR-0070 d3).
Contract: ADR-0070 d3; design 2.3, 2.5; default 3. Record no approval. Read `S4-decline-counter.md` for the interfaces S4 added.

## Goal
The crew reports on the way and on site; the offerer or a controller marks work Missed after its window; a new offer names what it replaces.

## Interfaces as they are now (plus S4's and T7's)
`handlers/life.py`: `_require_may_report(uow, item, cmd)`, `_require_state`, `_act`, `handle_mark_assignment_done`,
`handle_cancel_assignment`. `handlers/common.py` `Assignment` (add `window_end: str` to it and to `_ROW_SQL`).
`crew_set.refused_set`; `step_guard.py` `_CITED_SQL`, `_OF_STEP_SQL`; `views.acts_of`; `tl_mod_route.names`
`ASSIGNMENT_OPEN_STATES`, `ASSIGNMENT_WORKING_STATES` (T7); `tl_web/pages/travelers.py` `ACCEPTED` (the record form's filter).
`tl_mod_route.handlers.common.move(uow, cmd, record_id, transition)` runs workflow guards (`GuardFailedError`).

## Commands (`delegation: excluded:reserved`, none proposable)
| Command | Fields | Word | Who beyond the word |
|---|---|---|---|
| `MarkOnTheWay` | `assignment_id` | `assign.accept` | `_require_may_report` (person; crew member today) |
| `MarkOnSite` | `assignment_id` | `assign.accept` | the same |
| `MarkMissed` | `assignment_id`, `reason` (1..300) | `assign.offer` | offerer or `controller`, not in `refused_set(conn, item.id)`; `today > window_end` |
| `OfferAssignment` | new `reassigned_from: str \| None` (1..40) | unchanged | below |

## States (same file, still `version: 2`)
| Transition | From | To | Guard |
|---|---|---|---|
| on_the_way | Accepted | On the way | `{kind: no_open_blocking_constraints, phase: start}` |
| on_site | Accepted, On the way | On site | none (owner question Q16) |
| done | Accepted, On the way, On site | Done | none |
| missed | Accepted, On the way, On site | Missed (final) | none |
| cancel | Offered, Countered, Accepted, On the way, Done | Cancelled | none |
On site cannot be cancelled. Additive only; existing records keep their state.

## Events and columns (`feed_policy: none`, `at` required)
`Assignment.OnTheWay {record_id, marked_by, at}`, `Assignment.OnSite {record_id, marked_by, at}`,
`Assignment.Missed {record_id, missed_by, reason, at}`; `Assignment.Offered` gains optional `reassigned_from`.
Columns, nullable: `on_the_way_at`, `on_site_at`, `missed_reason`, `reassigned_from`. No job, rule or agent writes Missed.

## Rules
- `WORKING_STATES = (ACCEPTED, ON_THE_WAY, ON_SITE)` in assign `names.py`: used by `_CITED_SQL`, `handle_mark_assignment_done`,
  `acts_of` (`done`), and the same three in route `ASSIGNMENT_WORKING_STATES` and the web `travelers.py` filter.
- Route `ASSIGNMENT_OPEN_STATES` and `views.OPEN_STATES` gain On the way, On site (not Missed). So the step is held while the crew
  travels or works, and re-offerable once Missed. `my_work_today` drops Missed.
- The proof of done is unchanged (own `refused_set`, current attempt, citing this assignment).
- Missed ends the set's window like Done or Cancelled (add to the events `refused_set` reads); `missed_by` is not added.
- **`reassigned_from`** names a Declined, Missed or Cancelled assignment of this project that the offerer can read
  (`load_assignment`; absent, hidden, other project: `MSG_UNKNOWN`; other state: `MSG_STATE`). Lines are not copied.
- **Old and new crew are both barred.** New `crew_set.refused_chain(conn, assignment_id, *, crews=None) -> frozenset[str]`: the union of
  `refused_set` over the assignment and each `reassigned_from` before it (read from the Offered events). `step_guard` (confirm,
  waive) and `handle_confirm_assignment` use it, so work-only lines are covered too. `WITHDRAWN_OFFER_BARS` acts per link.
  `MarkAssignmentDone` and the answer and missed checks keep `refused_set`.
- `AssignmentDetail` gains, default `None`: `reassigned_from_key` (a second filtered join as for the traveler key: hidden gives
  `None`, never an id), `missed_reason`, `on_the_way_at`, `on_site_at`. CLI prints them when set.

## Refusal texts
| Case | Text |
|---|---|
| not the person or a member today | `MSG_NOT_ASSIGNEE` |
| missed by neither offerer nor controller | `MSG_NOT_DECIDER` (S4) |
| missed by someone in the set | `MSG_OWN_WORK` (S4) |
| missed on or before the last day | new `AssignStateError` `MSG_NOT_PAST` = "the window has not ended yet" |
| on the way with an open start constraint | `GuardFailedError`, the engine's text (constraint keys only) |
| wrong state | `MSG_STATE` |
Order: project, load, who, state, date. Absent, hidden and other project answer `MSG_UNKNOWN` alike; no refusal names a person.

## Lists a new command or event must join
The same list as `S4-decline-counter.md` "Lists", for the three commands and three events. No `just compat-update`.

## Tests (assign `tests/test_travel_missed.py`; both databases)
| Rule | Fails if |
|---|---|
| member marks way and site; outsider and ex-member refused; site straight from Accepted works | wrong reporter |
| start constraint on the assignment can be raised, blocks on the way, cleared allows it | guard missing |
| record citing works in On the way and On site; done from each; refused without facts | `_CITED_SQL` or done left at Accepted |
| step under On the way and On site: offer again and `ConfirmStep` refused | open states |
| missed refused on `window_end`, passes the day after; refused for a member holding controller and for a plain third user | edge or who |
| missed step re-offers; a member of the missed crew cannot confirm, refuse or waive it | old crew free |
| work-only lines: the old crew cannot confirm the reassigned assignment; two links deep too | chain not walked |
| reassigned_from hidden equals made-up; Accepted as source refused; a reader of the new one sees no hidden key | leak |
| cancel passes On the way, refused On site | table |
| web traveler page offers "Record under" in On the way and On site | filter |
| my forms (T7) row present in On the way and On site | constant |
| rebuild equals live | projector |

## Mutants (sentinel plus 5)
`today >= window_end` accepted; chain not walked; guard removed from `on_the_way`; `_CITED_SQL` left at Accepted; On site left out of
the open states.

## Gate, size, paths
As `S4-decline-counter.md` "Gate", plus `packages/tl-web/tests/test_web_traveler.py test_web_record_step.py`
and route `tests/test_form_source.py`. Allowed: S4's allowed paths, plus `tl_web/pages/travelers.py` (the state filter only);
`docs/reports/P2-RT2A/S5.md`. Not: route handlers, viewers, `test_web_imports.py`.
