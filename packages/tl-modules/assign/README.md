# tl-mod-assign

Purpose: assignments of work to people (ADR-0040, P2-RT1). One record type, `assign.Assignment` (`P123-ASG-0001`): an offer of
lines (steps of one traveler, or plain work) to one person for a window, accepted, done and confirmed.

## Commands (hook `commands` = `tl_mod_assign.module:ASSIGN_COMMANDS`; all `delegation: excluded:reserved`; `OfferAssignment` proposable)
| Command | Word | Purpose |
|---|---|---|
| `OfferAssignment`, `CancelAssignment` | `assign.offer` | offer lines to a person for a window; cancel an offered, countered, accepted, on the way or done one (not one on site) |
| `AcceptAssignment`, `MarkAssignmentDone` | `assign.accept` | the assignee accepts, then marks the work done (every line needs a fact) |
| `DeclineAssignment`, `CounterAssignment` | `assign.accept` | the assignee (crew: foreman) declines with a reason, or proposes another window |
| `MarkOnTheWay`, `MarkOnSite` | `assign.accept` | the assignee (a crew member today) reports; an open start constraint holds `on the way` |
| `MarkMissed` | `assign.offer` | the offerer or a controller, outside the assignee set, after the window's last day |
| `AnswerCounter` | `assign.offer` | the offerer or a controller, outside the assignee set, accepts or rejects the proposed window |
| `ConfirmAssignment` | `assign.confirm` | confirm every line in one unit or none; needs `route.step.confirm` too; never the doer or the assignee |

An agent may **propose** an offer (MCP `propose_assignment_offer`); a person with `assign.offer` accepts and is the one who
offered. It proposes no other command of this module, and no act on a crew.

## Files
- Schema: `schema/modules/assign/` (`module.yaml`, `assignment.yaml`, `events.yaml`); workflow
  `schema/fixtures/workflows/assign-assignment.yaml`; numbering block `ASG` in `schema/fixtures/numbering/patterns.yaml`;
  the four `assign.*` words in `schema/settings/access-words.yaml`.
- `tl_mod_assign.module:spec` (entry point `throughline.modules`): `ASSIGN_COMMANDS`, `projectors()`, hooks `read_routers` (`routes.py`, a shim
  over `tl_api.routes.assign`) and `cli_groups` (`cli.py`, `tl assign`).
- `handlers/` (offer, accept, done, confirm, cancel), `testing.py` (`RtWorld`, shared test world).
- `projectors/__init__.py`: `AssignmentProjector` (handles `Assignment.*`).
- `names.py`: type, table, event, state and word constants.

## Tables (generated; never hand-write DDL, use `ddl_for`)
- `cur_assign_assignment` (record row): traveler, assignee, window, place, the accept, done and confirm stamps.
- `cur_assign_assignment_line` (projection, not a record): one row per assignment and line number.

## Read views (S4)
`tl_mod_assign.views`; the same rules as the route views (keyword-only `viewer=`, filter before `LIMIT` and the count, at most
five statements a call). An assignment is hidden with its traveler and so with the traveler's scope item (the subject link
`assign.Assignment` in `ModuleSpec.subjects`); one with no traveler is its own subject at the lowest class.
- `assignment_list(conn, scope, *, state=None, assignee_id=None, on=None, limit=200, viewer=LOWEST) -> AssignmentPage`
  (`on` is a `YYYY-MM-DD` day inside the window), `assignment_detail(conn, scope, key, *, viewer=LOWEST) -> AssignmentDetail | None`,
  `my_work_today(conn, scope, assignee_id, today, *, viewer=LOWEST) -> list[AssignmentDetail]` (`Offered`, `Countered`, `Accepted`, `On the way`, `On site`, `Done`,
  whose window holds `today`, by window start then key; `today` is a parameter, nothing reads the clock).

## The walk harness (`tl_mod_assign.walk_world`)
`WalkWorld(db)` (an `RtWorld`): `people()`, `editions()`, `build()` (two scope items, a traveler and an assignment on each, as `uma`),
then `classify(monkeypatch)` makes the second scope item `restricted` by a test-only class source (no awp record carries a class, so
the real subject links (`ModuleSpec.subjects`) hide the traveler and the assignment with it). `READERS` are the five viewers (`user`, `controller`,
`agent`, `admin`, `system`); `MAY_READ_SECRET` names those that read the restricted item. `Answer`, `answer_of_response`,
`answer_of_error` and `assert_hidden_equals_missing(hidden, missing, swap=...)` compare two answers (status, text, count).

**A surface ticket adds one walk row** to `tests/confidentiality/test_rt1_walk.py` (the web, QR and CLI tickets do): build the world
as the `world` fixture there does, call the surface as each reader for the open record, the restricted one (`world.secret_*`) and
`MISSING_ID`, wrap each reply in an `Answer`, and call `assert_hidden_equals_missing(hidden, missing, swap={hidden id or key: missing})`
for the readers not in `MAY_READ_SECRET`; for those in it assert the surface does answer. A surface that prints record text adds a
marker scan (`hidden_things`): no word of the restricted line in anything a reader outside `MAY_READ_SECRET` is given.

## Surfaces
- API: the read routes are shared with `route` (`tl_api/routes/assign.py`); an agent reads the list and
  the detail (also MCP `list_assignments`, `get_assignment`), not `my-work`.
- Web (`tl_web/pages/`): `assignments` (my work today, the assignment page and its history lines), `assignment_acts` (the offer page
  for a traveler, accept, decline, counter, answer, on the way, on site, missed, done; the offer takes a crew and `?from=` offers again),
  `assignment_confirm`. The web acts are P2-RT2A T2, T3a, T3b and S10.
- MCP (`tl_mod_assign/tools.py`): reads `list_assignments`, `get_assignment` (not `my-work`); proposal `propose_assignment_offer`. Runbook: `docs/runbooks/route-and-assign.md`.
- CLI: `tl assign ls`, `show-assignment` and `today`. No scan card for an assignment yet (three hops; DEFERRED). Demo: `dev/demos/P2-RT1.sh`.
- Demo `dev/demos/P2-RT2A.sh`, nine clauses: 1 a crew is formed and its refusals hold; 2 an offer to the crew, the foreman accepts,
  members record; 3 the crew's work is signed by an outsider only; 4 decline and counter; 5 on the way to confirm; 6 missed and
  offered again; 7 a traveler reconfigured; 8 an agent reads and proposes; 9 hidden equals missing for a crew's work, on a ledger
  of its own (`CLAUSES=9`).
- Crews (`assign.Crew`, `P123-CRW-0001`; ADR-0070 decision 1): declared in `schema/modules/assign/kit.yaml`, rules in
  `hooks.py`, texts in `crew_errors.py`. `tl assign list`, `show`, `form`, `add-member`, `end-member`, `set-foreman`,
  `disband`; the crew list, page and forms on the web and terminal and the API routes come from the kit. Members and
  foreman are spans of days (`to_day` is the last day); nothing changes a past day. Word `assign.crew.manage`
  (controller). The commands are closed to agents; the register and the generic record, history and event reads are not.
  An assignment can name a crew (`crew_set.py`): the foreman accepts, a member records and reports it done, and
  everyone of the crew on a day of the work is barred from signing it.

## Depends on / used by
Depends on: `tl-core`, `tl-mod-route` (the confirm runs the route checks). Used by: `tl-api`, `tl-web`, the demo project seed.

## Commands to run
```
just gate packages/tl-modules/assign/tests
```

## Status
Introduced in P2-RT1 (ADR-0040). Last interface change: P2-RT2A T2 (`views.open_step_keys`, a read for the web). P2-RT2A S10 changed no command, handler, schema,
route or `openapi.json`.
