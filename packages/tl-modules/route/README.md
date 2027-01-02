# tl-mod-route

Purpose: travelers (ADR-0040, P2-RT1; brief §14 work packaging). One record type, `route.Traveler` (`P123-TRV-0001`): one scope item
carried through the steps of a pinned route; a step is recorded as a fact and confirmed by a person who did not do it, and the confirm
moves the IWP's earned percent. Online only, a person assignee only.

## Commands (hook `commands` = `tl_mod_route.module:ROUTE_COMMANDS`; all `delegation: excluded:reserved`; three proposable)
| Command | Word | Purpose |
|---|---|---|
| `CreateTraveler` | `route.traveler.create` | pin a route, plan and link the gate inspections in one unit |
| `RecordStep` | `route.step.record` | record a step as a fact (quantity, evidence by form code and photo) |
| `HoldStep` | `route.step.hold` | hold a step |
| `ConfirmStep`, `RefuseStep`, `LiftHold` | `route.step.confirm` | sign off, refuse, lift a hold; never the doer or the assignee |
| `AddStep` | `route.step.confirm` | another attempt of a finished step, or a step of the pinned route that was left out |
| `WaiveStep` | `route.step.waive` | the open attempt needs no work and earns no credit; not on a strict route |
| `SetTravelerLocation` | `route.step.record` | say where the carried thing is |
| `ReconfigureTraveler` | `route.traveler.reconfigure` | move an unfinished traveler to another version of its route |
| `VoidTraveler` | `route.traveler.void` | void an unfinished traveler |

`CreateTraveler.route_package` is the package name alone (`co.acme.routes`). The traveler takes, and keeps, the version the
project has in force (adopted, or of the schema directory); `name@version` and a package that is not in force are refused. A
running traveler keeps its version whatever is adopted later.

An agent may **propose** `CreateTraveler`, `RecordStep` and `SetTravelerLocation` (MCP `propose_traveler`, `propose_step_record`,
`propose_traveler_location`); a person with the command's word accepts and is the one who did it. Nothing else of this module.
A proposed record keeps the time and the attempt the agent saw; `Step.Recorded.proposal` names the proposal and its proposer,
who then counts as a doer. Arguments name records by key; a value shaped like a record id is refused.
`assign.confirm` also confirms a step, and only when the actor holds both words (see `tl_mod_assign`).
Step guards (P2-RT2A S1, `tl_mod_assign.step_guard`): a step on an open assignment line is confirmed only through the assignment, and a person barred from its work is refused.
Crews (P2-RT2A): an assignment may name a crew; the foreman accepts, a member records and reports done, and the crew of a work day is barred from signing it.

## Files
- Schema: `schema/modules/route/` (`module.yaml`, `traveler.yaml`, `events.yaml`); workflow
  `schema/fixtures/workflows/route-traveler.yaml`; numbering block `TRV` in `schema/fixtures/numbering/patterns.yaml`;
  the six `route.*` words in `schema/settings/access-words.yaml`.
- `tl_mod_route.module:spec` (entry point `throughline.modules`): `ROUTE_COMMANDS`, `projectors()`, hooks `read_routers` (`routes.py`, a shim over
  `tl_api.routes.route`) and `cli_groups` (`cli.py`, `tl traveler`).
- `handlers/` (create, step, confirm, common), `readiness.py` (a step's `ready` is computed on read), `credit_source.py` (the traveler as an
  `awp` progress source, confirmed steps only), `route_source.py` (route from the schema package), `scan_card.py` (QR card of a traveler).
  `form_source.py` (form source `route.Traveler`, entry point `throughline.form_sources`: no form by key, only `my_rows`, the step-evidence forms due from the viewer's Accepted assignments for `my forms`).
- `projectors/__init__.py`: `TravelerProjector` (handles `Traveler.Created` and `Step.*`).
- `names.py`: type, table, event, state and word constants.

## Tables (generated; never hand-write DDL, use `ddl_for`)
- `cur_route_traveler` (record row): subject, pinned route, inputs, steps, gate inspections, activity and location refs.
- `cur_route_traveler_step` (projection, not a record): one row per traveler, step key and attempt. The stored `state` never
  holds `ready`; the readiness function computes it on read (S3).

## Read views (S4)
`tl_mod_route.views`; every read takes keyword-only `viewer=` (default `confidentiality.LOWEST`), joins the class filter before
`LIMIT` and before counting, and asks a fixed number of statements (at most five a call, never one per row).
- `traveler_list(conn, scope, *, state=None, subject_key=None, limit=200, viewer=LOWEST) -> TravelerPage` (by key; limit 1..500;
  an unknown state is `ValueError`), `traveler_detail(conn, scope, key, *, viewer=LOWEST) -> TravelerDetail | None`,
  `next_ready_step(conn, scope, key, *, viewer=LOWEST) -> StepRow | None` (the first `ready` step in file order).
- `steps_of(conn, travelers, *, viewer=LOWEST)` is the step read the assign views share (three statements for any number of
  travelers). A step's name, instruction and unit come from the route the traveler pinned (its hash must still match); a traveler
  whose package is gone still reads, with the stored states and the step key for a name.
- A traveler is hidden with its scope item (its subject link `route.Traveler` in `ModuleSpec.subjects`): absent from lists, uncounted, `None` in a detail.

## Surfaces
- API: five GET read routes of travelers and assignments (`tl_api/routes/route.py`, `assign.py`) and the reconfiguration preview and due list. An agent reads
  the list and the detail of both at the lowest class (REST and MCP; not the traveler of an issue); preview, due and my-work are closed to it.
- Web (`tl_web/pages/`): `travelers`, `steps`, `assignments`, `assignment_acts`, `assignment_confirm`, `step_confirm` (check, refuse, void, the reconfiguration page `/travelers/{key}/reconfiguration`, the due list `/reconfiguration-due`, the location form `/travelers/{key}/location`); reads through `WebReadClient`.
- CLI: `tl traveler ls`, `show`, `confirm`, `refuse`, `void`, `preview`, `reconfigure`, `due` and `location`. QR: the traveler card shows the next ready step. Demo: `dev/demos/P2-RT1.sh`, 8 clauses.
- MCP (`tl_mod_route/tools.py`): reads `list_travelers`, `get_traveler`; proposals `propose_traveler`, `propose_step_record`, `propose_traveler_location`. Closed to agents: the reconfiguration preview and due list. Runbook: `docs/runbooks/route-and-assign.md`.

## Depends on / used by
Depends on: `tl-core`, `tl-schema`, `tl-adapters`, `tl-mod-awp` (credit source). It reads the quality inspection and forms tables for gates
and evidence (by `form_code`) and gives the QR layer a card provider. Used by: `tl-mod-assign`, `tl-api` (read routes), `tl-web`, the demo project seed.

## Commands to run
```
just gate packages/tl-modules/route/tests
```

## Status
Introduced in P2-RT1 (ADR-0040). Last interface change: P2-RT1 S7 (evidence matches a form by `form_code`).
