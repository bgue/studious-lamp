# S3 an assignment can name a crew, and the crew never signs its own work

kind: piece | review: full | Branch `p2/register-rt2a-s3` off `p2/register` (S1 and S2 merged) | Worktree `/home/user/wt/rt2a-s3`
Stop: 380 production lines. Gates: owner class (assignee kind in the schema; ADR-0070 d2). Do not record an approval.
Plan: `README.md` "Re-plan r2". Contract: ADR-0070 d2; design section 2.2; defaults 4, 5.

## Goal
Work is offered to a crew; its foreman accepts; members record and report; nobody of the crew confirms.

## Schema and command
`AssigneeKind` gains `crew`. `OfferAssignment` gains `assignee_kind: "person" | "crew" = "person"`; for a crew
`assignee_id` is the crew's record id. The event carries both. No new event or workflow state.

## The sets (`assign/crew_set.py`, read from the crew's ledger events, never from the projection)
- `members_on(crew, day)`, `foreman_on(crew, day)`; "day" is `sitetime.site_day(conn, scope, utcnow())`.
- `refused_set(assignment)`: person: the assignee. Crew: every account that was a member or foreman on any
  site day from the earlier of `window_start` and the day it was accepted, to the later of `window_end` and the day of its Done or Cancelled event
  (today while neither exists), plus whoever accepted it or marked it done (taken from its events).

Folding the crew's events (each carries its day, `from_day` or `to_day`): `MemberAdded` opens a span; `MemberEnded` closes
the span that covers its `to_day`; `ForemanSet` closes the foreman span at the day before and drops foreman spans that start
on its day or later; `Disbanded` closes every open span at its `to_day` and drops the spans that start after it. A span that
covers no day is no span. Same answers as the projection for any day (one property test over random act orders).
Open owner question: does an offer withdrawn before anyone accepted it bar the person? Until it is answered the strict rule
of S1 stands (it does). Keep that in one condition in `refused_set`, with a test, so the answer is a one-line change.

## Rules
| Act | Who | Refusal |
|---|---|---|
| offer | crew Active, of this project, readable by the offerer, with a foreman today; every account that is member or foreman today or on any window day, as known at the offer, reads each line's traveler | `no such account` for every one of these (tells no clearance) |
| accept | the foreman today | member: `only the crew's foreman may accept it`; other: existing `only the person the work was offered to may do that` |
| record citing it (guard `record`) | Accepted, line held, actor a member today | existing `that assignment does not give this person this step` |
| done | a member today; each step line has a fact of the current attempt citing this assignment recorded by one of `refused_set` | other: existing not-the-person text; no fact: existing `every step line needs a recorded fact before the work is done` |
| confirm, refuse, waive a step (guard) | actor not in `refused_set` of any assignment with a line for the step | existing assignee text (waiver: `MSG_DOER`) |
| confirm the assignment | actor not in `refused_set`, not a doer | existing doer text |
| cancel | unchanged | |
The proof of done takes only facts of the current attempt, for a person assignee too (today `life.py` checks no attempt).
The title of an offer to a crew is `Work for <crew key> <name>`, cut to 200; never an id.
A disbanded crew: spans ended, so no one accepts, records or reports after that day; cancel still works; past sets stand.

## Reads
- `AssignmentRow` gains `assignee_kind` and `assignee_name` (person: account id text as today; crew: crew key and name).
  No screen or line prints a crew's record id (`show-assignment`, `ls`, web pages).
- `my_work_today(assignee)` also gives assignments of crews the account is in on that day.
- Web `pages/assignments.py` offers accept and done by what the command would allow (foreman; member), not by
  `actor == assignee_id`. Keep that in one assign view function.
- `CancelAssignment`'s docstring says which states it takes since S1, Done included (it feeds OpenAPI).

## Left from S1's review
`tl_adapters.db.read_only` on SQLite: read the former pragma with `conn.exec_driver_sql("PRAGMA query_only").scalar_one()`,
so that SQLAlchemy has begun its transaction before the raw SAVEPOINT. Test: `read_only` as the first statement of a
connection, then a write and a rollback leaves nothing.

## Tests (both databases)
Every row above; who joins after `window_end` while the work is open may record, their fact proves done, and they may not confirm; exact texts at
confirm, refuse, waive and `ConfirmAssignment` for a member who recorded nothing; a member removed before the confirm is still refused; a member ended before both `window_start` and the day it was accepted may confirm;
one added inside the window may not; the edges `from_day = window_end` and `to_day = window_start` are in the set;
a member of a Cancelled crew assignment is refused at confirm, refuse and waive; a restricted traveler with one uncleared
member answers `no such account`, the same bytes as a made-up crew id; `tl assign show-assignment` and the web page print no id.

## Mutants (sentinel plus 5)
A member who joined after `window_end` while the work was open may confirm; start edge off by one; end edge off by one; any member may accept; readability
checked for the foreman only.

## Gates (one at a time in this worktree)
`just gen`; openapi as in S2; `just check`; `just gate packages/tl-modules/assign/tests packages/tl-modules/route/tests
packages/tl-schema/tests/test_route_assign_schema.py packages/tl-web/tests/test_web_assignment*.py tests/confidentiality/test_rt1_walk.py` (all three web assignment test files;
`TL_GATE_PYTEST_ARGS="-n 2 --dist loadfile"` for tl-web); `just pins`; `just gate-pg` on your test files;
`just demo P2-RT1` on both databases.

## Allowed paths
`schema/modules/assign/{assignment,events}.yaml` and generated output; `packages/tl-modules/assign/**`;
`packages/tl-adapters/src/tl_adapters/db.py` (`read_only` only) and `tests/test_read_only.py`; `packages/tl-api/src/tl_api/routes/assign.py`; `tl_web/pages/assignments.py`, its template, `reads.py` if needed;
`docs/reference/openapi.json`; pins `just pins` names; `docs/reports/P2-RT2A/S3.md`. Not: route source, `AGENTS.md`,
`DEFERRED.md`, techreg, viewers.

## Stop (report Blocked)
A route file must change; the guard interface of S1 lacks something; an offer refusal would tell who cannot read what.
