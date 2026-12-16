# P2-RT1-S4 — the read layer, confidentiality subject rows and the five-reader walks

Status: staged (r1 2026-12-15; dispatch in wave W3 after S3 merges; the dispatching round pastes the as-built S2 columns and S3 signatures into *Built facts* and removes this line)
kind: piece
tier: builder
review: full
Labels: core (module reads, confidentiality), security
Depends on: S2 and S3 merged
Branch: `p2/rt1-s4-read-layer`
Worktree: `/home/user/wt/rt1-s4`
Approver: the repository owner, one APPROVALS line for the `tl_core/confidentiality.py` subject rows and the walks (confidentiality gate); human PR approval.

## Goal
Every read of a traveler, a step, an assignment or a line goes through one read layer that applies the viewer's class filter before LIMIT and before counting; both types are hidden through their subjects (a traveler with its scope item, an assignment with its traveler); a hidden record answers exactly as a missing one on every surface that exists after S3; and a walk harness exists that the web, QR and CLI tickets reuse to add their own surface. The plan put the five-reader walks "on the RT-1 surfaces" (plan check F3); those surfaces are built after this piece, so each surface ticket adds its one walk row with this piece's harness (decision D3).

## Brief references (pasted, abridged; ADR-0040 d9, d23, d27; plan Sec-2, Sec-4; learnings L-P1-I7A-15, L-P1-I6-6, L-P1-I1-8)
d27: the Traveler stays internal; a hidden traveler, assignment or inspection answers as one that never existed (ADR-0016) on every route, tool, QR card, feed card and export. Per-step visibility is not built. d23: a traveler hidden from the confirmer is answered as missing. L-P1-I7A-15: every reader of records after a confidentiality rule exists is a leak until it reads as a viewer; the event log, the error text of a lookup and "no such account" are the three places that leak without showing in the record reads; test each surface with one restricted and one privileged record and compare the hidden answer with the missing one. L-P1-I6-6: an event that names no record in its payload makes a card nobody can hide; look at the feed. L-P1-I1-8: a module record type allows no generic command unless its spec lists it, checked by `require_generic_command`. Sec-4: generic link, file and pset commands check the module types.
`confidentiality.py` `SUBJECT_LINKS` rows: `(record type, table, id column, subject column)`, `_HOPS = 2`; the punch row is `("quality.PunchItem", "cur_quality_punch_item", "id", "source_id")`; a record with no subject is its own subject.

## Design fixed by the supervisor (change only by *Blocked*)
- **Subject rows** in `packages/tl-core/src/tl_core/confidentiality.py`: `("route.Traveler", "cur_route_traveler", "id", "subject_id")` and `("assign.Assignment", "cur_assign_assignment", "id", "traveler_id")`. An assignment is hidden when its traveler is (hop one) and so when the traveler's scope item is (hop two); an assignment with no traveler (plain work lines) is its own subject at the lowest class. No other row; no change to `_HOPS`, `ALSO_SUBJECT_LINKS` or the filters themselves. Any change beyond the two rows is *Blocked*.
- **Read layer** (pattern: `tl_mod_quality.views` and `api.py`; every read takes keyword-only `viewer=`, default `confidentiality.LOWEST`, joins the hidden filter before LIMIT and before counting, at most two statements per call, no per-row query; `scope` is checked so another project's key answers `None`; a hidden record is absent from lists, `None` in detail and not counted; the views never read the clock and never print an id the caller does not hold):
  - `tl_mod_route.views`: frozen dataclasses `TravelerRow` {`id`, `key`, `subject_id`, `subject_key`, `subject_title`, `route_id`, `route_version`, `state`, `location_ref`, `steps_total`, `steps_confirmed`}, `StepRow` {`step_key`, `name`, `instruction`, `attempt`, `state` (the effective state of S3), `quantity`, `quantity_planned`, `unit`, `done_at`, `recorders` (count, never names), `disagrees`, `held_reason`, `refused_reason`, `assignment_key`, `inspection_key`}, `TravelerDetail` {`row`, `steps: list[StepRow]`, `route_package`, `route_hash`, `version`}, `TravelerPage` {`rows`, `total`}; functions `traveler_list(conn, scope, *, state=None, subject_key=None, limit=200, viewer=LOWEST) -> TravelerPage` (ordered by key, limit clamped 1..500, unknown state is `ValueError`), `traveler_detail(conn, scope, key, *, viewer=LOWEST) -> TravelerDetail | None`, `next_ready_step(conn, scope, key, *, viewer=LOWEST) -> StepRow | None` (the first `ready` step in file order; the QR card uses it).
  - `tl_mod_assign.views`: `AssignmentRow` {`id`, `key`, `state`, `assignee_id`, `window_start`, `window_end`, `shift`, `place`, `traveler_key`, `lines_total`}, `LineRow` {`line_no`, `kind`, `traveler_key`, `step_key`, `step_name`, `step_state`, `text`, `qty`, `unit`}, `AssignmentDetail` {`row`, `lines`, `offered_by`, `accepted_at`, `done_at`, `confirmed_by`, `confirmed_at`, `cancel_reason`, `version`}, `AssignmentPage`; functions `assignment_list(conn, scope, *, state=None, assignee_id=None, on=None, limit=200, viewer=LOWEST)` (`on` is an ISO date inside the window), `assignment_detail(conn, scope, key, *, viewer=LOWEST) -> AssignmentDetail | None`, `my_work_today(conn, scope, assignee_id, today, *, viewer=LOWEST) -> list[AssignmentDetail]` (open assignments, states `Offered`, `Accepted`, `Done`, whose window holds `today`; ordered by window start then key; `today` is a parameter).
  - A step's `name` and `instruction` come from the pinned `steps_json` of the traveler (the configured list), never from re-reading the package.
- **Walk harness** (`packages/tl-modules/route/tests/walk_world.py`, importable by other packages' tests as `tl_mod_route.testing` if that is how `tl_mod_schemareg.testing` is shared: follow that precedent and name it in the report): builds, through commands only, an open scope item and a restricted one (a class above the lowest), a traveler on each, an assignment on each and the five readers (user, controller, agent, admin, system as the viewers the existing walks use); `assert_hidden_equals_missing(hidden, missing)` compares status, body text and counts. Document in the module README how a surface ticket adds a row.
- **Walks in this piece** (reader × surface, hidden compared with missing): the views of both modules (list totals, detail, `next_ready_step`, `my_work_today`); the generic record read, history and event routes of the API for both types (existing `tl_api` routes, no new route); the event log (`hidden_event_streams`, payload scan: `Step.Recorded` carries evidence file ids and lot ids); the feed (none of the new events makes a card; assert counts equal a reader who may read nothing); every S3 command called against a hidden traveler or assignment answers the text of an id that never existed (offer with a hidden traveler, accept, done, confirm, cancel, record, hold, lift, refuse); `OfferAssignment` to an account that cannot read the traveler answers as an unknown account; the generic commands: for each generic command in `GENERIC_COMMANDS` (link, file, pset, tag and the rest the core lists) a `route.Traveler` and an `assign.Assignment` target is refused by `require_generic_command` (L-P1-I1-8, Sec-4), and a link or file attach to a hidden one answers as missing; the **two-word walk**: an actor holding only `assign.confirm` and an actor holding only `route.step.confirm` are each refused by `ConfirmAssignment`, one holding both succeeds when not the doer, and `ConfirmStep` refuses an actor with only `assign.confirm`; the doer walk: the recorder, a corroborating recorder and the assignee are refused whichever words they hold.
- **Agent walk (Sec-3)**: an agent viewer reads at the lowest class; no route or assign command is in any `proposable` list (walk `module_proposables()` and the delegable list: none of the eleven names), and `ConfirmStep`, `RefuseStep`, `LiftHold` and `ConfirmAssignment` are `delegation: excluded`.

## Built facts (the dispatching round fills in; read first)
`confidentiality.py` lines 140 to 215 (the subject rows and their comments); `tl_mod_quality.views` and its tests (`punch_world.py`, `test_punch_visibility.py`) as the pattern; `docs/reports/P2-RT1/S2.md` (columns) and `S3.md` (`effective_states`, `read_effective`, the error texts); `tests/confidentiality/` (the existing twin walks, and which GET routes list record types).

## Context (at most 10)
`packages/tl-core/src/tl_core/confidentiality.py` (140 to 260); `packages/tl-modules/quality/src/tl_mod_quality/views.py` and `api.py`; `packages/tl-modules/quality/tests/{punch_world.py,test_punch_visibility.py}`; `packages/tl-modules/route/src/tl_mod_route/{readiness.py,module.py}`; `docs/reports/P2-RT1/{S2,S3}.md`; `packages/tl-api/tests/test_confidentiality_walk.py` (lines 1 to 80).

## Allowed paths
`packages/tl-core/src/tl_core/confidentiality.py` (the two rows and their comment only); `packages/tl-modules/route/**` and `packages/tl-modules/assign/**` (`views.py`, `testing.py` or `tests/walk_world.py`, tests, README); `tests/confidentiality/test_core.py` (a pin that counts `SUBJECT_LINKS` rows); `tests/confidentiality/test_rt1_walk.py` (create) if the cross-package walk lives there; `docs/reports/P2-RT1/S4.md`. Not allowed: `schema/**`, the S3 handlers (a fix that belongs there is *Blocked*: write the finding with `file:line`), any web, CLI, MCP, TUI or API source file, `pyproject.toml`.

## Pins
Expected: the count of `SUBJECT_LINKS` rows (two more). Expected NOT to move, asserted in the report: the twin walks `_FULL` lists (no new GET route), `docs/reference/openapi.json` and the baseline.

## Tests to add
`packages/tl-modules/route/tests/test_views.py`, `packages/tl-modules/assign/tests/test_views.py` (ordering, filters, totals equal rows before LIMIT, limit clamp, `on` window, `my_work_today` states and order, other project key `None`, hidden absent and uncounted, statements per call at most two), `tests/confidentiality/test_rt1_walk.py` (the walks above), and the harness self-test. Both adapters for the walks (SQLite and Postgres).

## Mutation cap
Sentinel (drop the hidden filter from `traveler_list`: the walk fails) plus at most 5, 3 lines: (1) count taken before the filter; (2) `assignment_list` joins the filter after LIMIT; (3) assignment subject column points at `id`; (4) `my_work_today` ignores `viewer`; (5) the `route.Traveler` row removed from `SUBJECT_LINKS`.

## Gate
`just check`, then once: `just gate packages/tl-modules/route/tests packages/tl-modules/assign/tests tests/confidentiality packages/tl-api/tests/test_confidentiality_walk.py` and `just gate-pg packages/tl-modules/route/tests packages/tl-modules/assign/tests`. Run what is named, once. Run the pin-list tests your diff moves in this gate and name them in the report (reviews of S1 and S2 found only gate gaps).

## Report
Builder return at most 15 lines; report at most 60 lines at `docs/reports/P2-RT1/S4.md`; first line deviations or none. Name the view signatures as built (T1 to T5 paste them), how a surface adds a walk row, the findings in S3 if any (`F<n> <HI|MD|LO> file:line`), the pins moved, three mutation lines, gate lines. Commits `P2-RT1-S4: <summary>`, ending with the attribution trailer your harness requires; no model names in committed files. Do not merge; do not push.

## Escalation triggers
Blocked if: a hidden assignment can be inferred from a list of another reader without changing the filter engine; the hidden filter cannot take a two-hop chain for assignment -> traveler -> scope item; an S3 handler leaks (write the finding, do not fix); a ledger, hash or event-visibility change is needed; two failed gates.

## Blocked
(builder writes here)

## Decision
D3 (r1): the read layer moves from the surface tickets into S4 (a security-relevant filter, and every surface reads through it); each surface ticket adds its own walk row with this piece's harness. D9 (r1): one traveler per assignment of step lines in RT-1, so the assignment's subject is one column.
