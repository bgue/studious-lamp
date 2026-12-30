# P2-RT2A — Route and Assignment, second increment: crews, more states, step guards, route acts, agents, the RT-1 follow-ups

## Re-plan r2 (2026-12-30)
This section wins over everything below. The old plan is kept for detail on slices 3 and 4. ADR-0070 and the 12 owner
defaults are accepted (G0 met). Base: `p2/register` plus earned progress (S7), as merged into `p2/rt2a-plan`.
### The old plan against the code
| Old | Today |
|---|---|
| U5 web evidence | built (`StepRow.evidence`, web record with form and photos). Its 7-day window was cut: still to build (S9) |
| QUAL preconditions, subject registry, `sign`, ready blockers, waive/add/void, author of a check sheet is a doer | built. `WaiveStep` is a new door the crew rule must cover; quality uses `check_step` and `check_waive` too |
| Register `CreateTravelers`, traveler class column, `reconfig_due` flag and list | built. Reconfigure must clear the flag |
| Adoption resolver | mostly built: module subjects must be in force; quality, completions, techreg pick the version in force. Left: scope items and the command body (S8) |
| U1a stubbed command rows, file-order table, waves, units, pin-list table, preconditions | void. Pins are `just pins` and `dev/pins.list`; pieces add their own commands |
| Module kit (ADR-0046) | a crew is a kit record beside the hand-written assignment (as quality does it) |
| Guards, crews, states, reconfigure, location, agent reads, `form_code` lock, open-line filter | not built |
The kit gives the crew, from the declaration: projector, command handlers, list, detail and export routes, `tl assign`
verbs, two generic agent tools (off until `agent_read`), terminal and web log, record page and forms, conformance suite.
So the old crew routes, crew CLI ticket, `list_crews`/`get_crew` tools and crew walk rows are gone.
### Slices (one script `dev/demos/P2-RT2A.sh`, both databases; each slice adds clauses)
| Slice | Smallest useful result | Demo clauses |
|---|---|---|
| 1 | Crews, crew assignments, and their guards | 1 a controller forms "Concrete A"; a planner, an agent member and a past date are refused. 2 offer formwork and rebar to the crew; only the foreman accepts; a member records; an outsider citing it is refused. 3 no one who was in the crew confirms, even after removal; a step under an open assignment cannot be confirmed; the assignment confirm by an outsider moves earned |
| 2 | Declined, countered, on the way, on site, missed, reassign | 4 decline; counter, and the offerer accepts it. 5 on the way (refused while a start constraint is open), on site, done, confirm. 6 missed refused before the window ends, then marked, then re-offered |
| 3 | Reconfigure and location (adoption is S8) | 7 preview, controller reconfigures with the hash, stale hash refused, location set |
| 4 | Agents | 8 an agent reads at the lowest class and proposes; no tool confirms or accepts |
| last | Adoption break | 9 a body with a package version is refused; an unadopted package is refused |
### Pieces and tickets
| Id | Kind | What | Needs | Review | Size | Seams and main files |
|---|---|---|---|---|---|---|
| S1 | piece | step guard group, fail closed; assign's person guard; reject of done work | base | full | 220 | `throughline.route.step_guards`, `tl_adapters.db.read_only`; route `handlers/{step,confirm,acts}.py`, assign `step_guard.py` |
| S2 | piece | `assign.Crew` on the kit | base | full | 320 | `schema/modules/assign/{crew,events,kit}.yaml`, word, `CRW` |
| S3 | piece | crew as assignee; refused set; open lines per step | S1, S2 | full | 300 | assign `crew_set.py`, `handlers/*`, `step_guard.py`, `views.py` |
| T1 | ticket | demo script and driver, clauses 1 to 3 | S3 | full | tests | `dev/demos/P2-RT2A.sh`, `p2_rt2a_demo.py` |
| T2 | ticket | web offer: crew choice; view `open_lines_by_step`, leaves out steps on an open line | S3 | full | 150 | `pages/assignment_acts.py`, its template |
| S4 | piece | workflow v2; decline, counter, answer counter | S3 | full | 220 | `assignment.yaml`, `events.yaml`, assign `handlers/life.py` |
| S5 | piece | on the way, on site, missed, `reassigned_from` | S4 | full | 250 | same files; new states join the open states and the guard |
| T3 | ticket | web forms: decline, counter, answer; on the way, on site, missed, reassign (T4 merged into it) | S5 | full | 250 | new page module |
| T5 | ticket | demo clauses 4 to 6 | S5 | full | tests | driver |
| T7 | ticket | a crew member's due step forms in "my forms" (`form_source.py` still matches the person only) | S3 | full | 40 | route `form_source.py` |
| T6 | ticket | runbook, module pages, `AGENTS.md` row, DEFERRED rows | T5 | lite | docs | |
| S6 | piece (slice 3) | preview, `ReconfigureTraveler`, due list, `SetTravelerLocation`, clears `reconfig_due` | S3 | full | 400 | old U3b; location and the due list as a ticket |
| S7 | piece (slice 4) | `agent_read` on crews, `AGENT_MAY` rows, four read tools, five propose tools | S6 | full | 200 | old U4 and T1 |
| S9 | piece (any time after S1) | 7-day window for a step with the actor's own fresh photo | S1 | full | 60 | `photo_window.WINDOWED`, `handlers/step.py` |
| S8 | piece, last | adoption break (below) | S7 | full | 80 + callers | |
Slices 1 and 2: 5 pieces, 6 tickets. Later: S6, S7, S8, S9 and about 4 tickets (two web reconfigure pages with location,
route v2 fixture (schema), demo 7 to 9, `form_code` lock). Specs written: `S1-step-guards.md`, `S2-crew-record.md`,
`S3-crew-assignee.md`. S1 and S2 run side by side; S6 may run beside S4 (S5 then rebases one line in route `names.py`).
Merge order: S1, S2, S3, T1, T2, T7, S9, S4, S6, S5, T3, T5, T6, then S7, S8. **Integration branch: `p2/register`, as for P2-COMPLETIONS**, so no
new branch is listed; piece branches are `p2/register-rt2a-<id>`. The slice 2 security review covers `<base of S1>..<merge of T6>`.
### S8, the adoption break (default 9): everything that sends a route package version
Change: `CreateTraveler.route_package` takes the package name only; the handler takes the version in force, for scope
items too. `Traveler.Created` keeps `name@version` (so stored travelers and `dev/accept/P2-RT1/S2.py` stay).
- Built from inside: `techreg/handlers/travelers.py`, `completions/handlers/{create,members}.py`, `quality/handlers/issue.py`.
- Send the body: `dev/seed/demo_project/route.py` (must also adopt `co.acme.routes`; nothing does today),
  `dev/demos/p2_rt1_demo.py`, `p2_register_demo.py` (two), `p2_register_demo_c.py` (two, one a raw body).
- Tests: `assign/testing.py`; route `test_{create_traveler,projector,reinspection,scan_card,traveler_subjects,views}`;
  techreg `test_{travelers,void_refusal,create_travelers}`; quality `test_issue_commands`; completions
  `test_{create_system,generate_itrs}`; `tests/confidentiality/test_{rt1_walk,issue_depth,techreg_sections}`.
- `docs/reference/openapi.json` and the baseline (owner). `CreateTravelers`, `RaiseIssue`, `GenerateItrs` send no version.
### Security rows (one review at the end of slice 2, one at the end of the increment)
Sec-2 nobody in the set of any assignment of the step confirms, refuses or waives (spans from events; cancelled counts).
Sec-G guards only refuse; exception or missing guard refuses; a guard cannot write. Sec-4 no generic command on a crew
or assignment. Sec-C hidden equals missing; refusals name no member's clearance; disband never refuses on assignments;
no `SUBJECT_LINKS` row. Sec-3 (S7) agents never confirm or accept, all commands stay `excluded:reserved`. Sec-6 (S9)
only the actor's own unclaimed upload received inside the window widens it.
### Owner gates (one APPROVALS line each with the commit range; never the orchestrator's to approve)
G2 route interface and read-only helper (S1). G1 crew schema, record type, `CRW`, word (S2). G1b assignee kind (S3),
states and events (S4, S5). G5 route v2 fixture, route events (S6). G3 agent rows and tools (S7). G4 `WINDOWED` (S9).
G6 adoption break and OpenAPI baseline (S8). G7 security reviews. New questions: `OWNER-QUESTIONS.md`, "New".
### Cost and risks
Estimate: slice 1 about 3 rounds and 16 agent runs; slices 1 and 2 about 6 rounds and 30; whole increment about 10 and 48.
Risks: a stale venv lacks the new entry point and every record and confirm is refused (`uv sync --all-packages`); the
crew set read wrong lets a member self-confirm (mutant at each span edge); COMPLETIONS slice 1b also edits
`confirm.py` (one branch at a time, note in STATE); crew member names show in record history to any signed-in reader
(a crew is at the lowest class, ADR-0070 d1).

### Plan check (2026-12-30, GO AFTER FIXES, 17 findings)
All taken: F1, F2 the refused set spans the whole life of the work, not its window; F3 the CLI verb clash; F4 readers at the offer; F5, F6
disband day and future foremen; F7 the amendments of ADR-0070; F8 to F11 tests, mutants, gates; F12 T7; F13 the title; F14 load once; F15 the
wording of Q13; F16, F17. The read-only helper was tried on both databases and works.

Status: planning (2026-12-19), not started; revised after the plan check (GO AFTER FIXES, F1 to F14 answered at the end).
Process: `docs/build-spec/process-v3.md` (demo first, units, stack do not wait, one fast gate; confidentiality test RUNS wait
for the pre-live checklist, section 9; confidentiality stays designed in). Design:
`docs/build-spec/module-designs/route-crew-and-agents.md` (v0.2). Contracts: ADR-0040 (accepted), ADR-0051 (proposed,
quality), ADR-0070 (proposed, this increment). Spec `docs/build-spec/specs/route-assignment.md` RT-2a row.

## Objective
A controller forms a crew with a foreman; work is offered to a person or a crew; the assignee accepts, declines or
counters, goes on the way and on site, and reports done with its own facts; the offerer or a confirmer marks a broken
promise Missed and re-offers it; a controller outside the doer set and the assignee set confirms. Route checks who may
record or confirm through fail-closed step guards. A traveler is reconfigured by a previewed delta that never touches
worked or assigned steps. Agents read and propose, never confirm or accept. The web records a step with its form
evidence and photos. Hidden records answer as missing.

## Preconditions and branches
1. P2-RT1 on the trunk candidate.
2. **P2-QUAL U0, t1 and U2a** merged to the trunk candidate on their own (RQ-A7), with **ADR-0051 accepted** by the owner
   (G0). RT-2a builds none of their parts. U1a, U5 and T5 need none of them except U5 (after U2a: `step.py`).
3. ADR-0070 accepted, or its owner questions defaulted, at G0. No HSQL piece is needed: RT-2a adds no `SUBJECT_LINKS` row.

Integration branch **`p2/rt2a`** (listed in `dev/integration-branches.txt` at G0), cut from that base. Unit branches
`p2/rt2a-<unit>-<slug>`, worktrees `/home/user/wt/rt2a-<unit>` (prefixed ids, L-P2-MOD3-2). Builders push after each
green step; only the orchestrator merges, under `docs/build-spec/approval-matrix.md`. **The orchestrator resolves
conflicts**; a generated file or a count pin is regenerated by the later side (`just gen`, `just pins`), never
hand-merged (F13).

## Demo (`dev/demos/P2-RT2A.sh`, both adapters; stub with every clause red at C1 (T0), each unit turns clauses green)
People: offerer `lhartmann`; confirmer `mokafor` (holds both confirm words); inspector `hsato`; crew "Concrete A" with
foreman `pnair` and members `cbrooks`, `ipetrov`; outsider `odoyle` (holds `assign.offer`); restricted-world reader
`treyes`; the demo agent token. Dates come from an injected server date in the driver, never the wall clock.
1. **Crew.** `mokafor` forms "Concrete A" (foreman `pnair`, members `cbrooks`, `ipetrov`); an agent account is refused
   with the unknown-assignee text and a start date in the past with a fixed text; `tl crew show` lists members and
   foreman by date.
2. **Crew assignment and the guards.** `lhartmann` offers formwork and rebar of a traveler to the crew; `cbrooks`
   (member, not foreman) cannot accept; `pnair` accepts; `ipetrov`'s my-work lists both lines; `ipetrov` records rebar
   citing the assignment; `odoyle` citing it is refused; `pnair`, `cbrooks` and `ipetrov` are each refused at confirm
   (assignee set); ConfirmStep of rebar by `mokafor` is refused while the line is open ("confirm the assignment").
3. **Decline and counter.** An offer to `cbrooks` is declined with a reason; an offer to `ipetrov` is countered with a
   new window; `odoyle` cannot answer the counter; `lhartmann` accepts it and the assignment is Accepted with the
   countered window.
4. **On the way, on site, done.** With an open start constraint on the crew assignment, On the way is refused; cleared;
   On the way, On site by `cbrooks`; Done by `pnair` is refused until formwork has a fact by a crew member, then accepted;
   `mokafor` confirms the assignment and the IWP earned percent moves.
5. **Missed and reassign.** Before the window ends Missed is refused; after it, `pnair` (assignee set) and `odoyle`
   (offer word only) are refused; `lhartmann` marks it Missed; a new offer names `reassigned_from`; a member of the
   missed assignment who later records is still refused at confirm of that step.
6. **Reconfigure and location.** `concrete-pour` v2 (adds a slump test when `psets.pour.class` is `C40`; rebar weight
   changes) is published; the traveler is in "reconfiguration due"; the preview lists added `slump`, changed `rebar`
   kept as worked (confirmed), a step on an open line as kept_worked, earned before and after; a `user` with
   `route.traveler.create` only is refused; `mokafor` reconfigures with the hash; a stale hash is refused ("preview
   again"); the location is set as a fact. (Once U3a merges, the project adopts v2 first and the clause also shows an
   unadopted package refused.)
7. **Web evidence.** The pour is recorded on the web with its form submission (picked from the form code's readable
   submissions) and a photo; `done_at` 100 h back with the actor's photo uploaded inside the window is accepted, 200 h
   back is refused, and 100 h back with an upload made by someone else is refused; the offer page no longer lists a step
   already on an open line.
8. **Agents.** The agent token lists travelers, assignments and crews at the lowest class; `my-work` and the
   reconfiguration-due list refuse it; it proposes a step record from a photo, a location and an offer; `lhartmann`
   accepts the record proposal and is then refused at confirm (doer); no tool exists to confirm, refuse, waive, lift,
   accept or mark Missed; every route and assign command shows `delegation: excluded:reserved`; an offer to an agent
   account is refused.
9. **Hidden equals missing.** For a reader who may not read the scope item (`treyes` in the restricted world): the
   traveler, its crew assignment lines, the reconfiguration-due row, the crew's assignment list and its counts, every
   MCP read and propose tool, the web pages and `tl report assign` answer exactly as for a never-made id and the counts
   drop by the hidden ones; disbanding the crew is not refused by the hidden assignment; the agent token likewise.

## Units: 7 builder pieces, 13 cheap-tier tickets (`01-tiers.md` sections 3 and 6)
| Unit | Kind | What | Needs | Clauses | Review | Pts |
|---|---|---|---|---|---|---|
| U1a assign spine | piece | Schema `assign`: `assign.Crew` (events, workflow `assign-crew.yaml`, `CRW`, member and foreman projections), `AssigneeKind` crew, workflow v2 and fields (`reassigned_from`, counter window); word `assign.crew.manage`; every new assign command row with a stub handler refusing "not built", marked `excluded:reserved`; offline, feed-policy and scenario rows | trunk base (no route change) | none | full | 1.5 |
| U5 evidence | piece | `StepRow.evidence` (additive); `RecordStep` upload claim (photo_attach hooks, actor's own unclaimed uploads, receipt inside the window); `late_window_hours` replaces the 72 h of `_field_time`; `RecordStep` in `WINDOWED`; web record form with submission picker and photo | QUAL U2a on base | 7 | full | 1.5 |
| U1b route spine | piece | Schema `route`: events `Traveler.Reconfigured`, `Traveler.LocationSet`; word `route.traveler.reconfigure`; the `throughline.route.step_guards` group, fail closed (refusals only, exception refuses, read-only connection, refuse all when assign's guard is missing); `step.py` and `confirm.py` call it and lose `assignee_id = actor` (the RT-1 SQL kept only as a test guard); new route command rows stubbed | U5 merged (`step.py`) | 2 (refusals) | full | 1.2 |
| U2 assignment acts | piece | Crew commands; crew offer with the readability check (`MSG_UNKNOWN_ASSIGNEE`); decline, counter, answer counter, on the way (guard), on site, done with its proof, Missed (offerer or `assign.confirm`), reassign; assignee set from crew events; assign's step guard; my-work for crew members; views and GET routes for crews and `open_lines_by_step` with `AGENT_MAY_NOT` rows where closed; walk rows | U1a; guard registration on U1b | 1 to 5 | full | 2.5 |
| U4 agents | piece | `AGENT_MAY` rows for the opened reads; five propose tools; `proposable_exclusions.toml`; the never-delegable walk; agent rows in the walks | U1a, U1b stubs | 8 | full | 1 |
| U3b route acts | piece | `reconfigure_preview` (added, voided, changed, kept_worked incl. open lines, earned before and after, `delta_hash`), `ReconfigureTraveler` with nested gate plan and cancel, `reconfiguration_due`, `SetTravelerLocation`; `AGENT_MAY_NOT` rows; walk rows | U1b, U2 (open lines), register U3a merged | 6 | full | 2 |
| U3a adoption resolver | piece | `resolve_adopted_route`; `CreateTraveler`, `ReconfigureTraveler`, quality `RaiseIssue`, register `CreateTravelers` and every seed switched in the same merge; the compatibility break to the orchestrator | U3b; QUAL U1a and register `CreateTravelers` on base | 6 (adoption part) | full | 1 |
| T0 | ticket | demo script, driver stub (clauses 1 to 9 red), seed stub | U1a | all red | lite | 0.3 |
| T1 | ticket | six MCP read tools (`list_travelers`, `get_traveler`, `list_assignments`, `get_assignment`, `list_crews`, `get_crew`) | U2, U4 | 8 | full | 0.4 |
| T2a | ticket | web decline, counter, answer-counter forms (`pages/assignment_acts.py` block) | U2 | 3 | full | 0.3 |
| T2b | ticket | web on the way, on site, missed, reassign forms (own page module, stub committed by U2) | U2 | 4, 5 | full | 0.3 |
| T2c | ticket | offer page: crew assignee choice and the open-lines filter | U2 | 2, 7 | full | 0.3 |
| T3a | ticket | traveler page location form | U3b | 6 | full | 0.2 |
| T3b | ticket | reconfigure preview and confirm page (hash carried from the preview read) | U3b | 6 | full | 0.4 |
| T4 | ticket | `tl crew` reads and manage verbs, `tl assign` additions, `tl report assign` (hidden left out, process-v3 rule 6) | U2 | 1, 9 | full | 0.4 |
| T5 | ticket | `form_code` locked on a revision (forms handler, fixed text, test) | none | none | lite | 0.2 |
| T6a | ticket | seed section (crew, v2 package) and driver clauses 1 to 5 | U2, T2a, T2b | 1 to 5 | full | 0.4 |
| T6b | ticket | driver clauses 6 to 9 | U3b, U4, U5, T1, T3b | 6 to 9 | full | 0.4 |
| T7 | ticket | runbook `docs/runbooks/route-and-assign.md` crew and states sections, AGENTS.md row, module READMEs, DEFERRED rows (moved, closed and the offline half kept) | all | none | lite | 0.2 |
| T8 | ticket (schema label, owner) | `concrete-pour` v2 in a new version of the route package fixture, with its conformance test provided | U1b | 6 | full | 0.2 |
Pieces 7 (about 10.7 points), tickets 13 (about 4); total about 15 points, about 8 rounds, about 30 agent runs (plan check
F12; the spec row said 4; RT-1 ran 1.4 to 1.5 times its plan). Dearest: U2, U3b, U1b. Each ticket passes the section 6
checklist when it is written, after its interface merges; one that fails is split (RT-1 D31, D33, D40). Cut already
applied (F12): party kind and `assign.party.record`, `eligible` marks, reliability, web crew pages, web waive, hold and
lift forms. Kept: U5 (closes field blockers).

## Waves (RT-2a uses at most 2 of the 3 global heavy-agent slots and 1 of the 2 heavy test runs; the third slot stays with P2-QUAL and P2-REGISTER)
| Wave | RT slot A | RT slot B | Starts when |
|---|---|---|---|
| W0 | G0: owner reads ADR-0070, ADR-0051 and the owner questions | | now |
| W1 | U1a assign spine, then T0 stub | U5 evidence, then T5 | G0; QUAL U0, t1, U2a on the base |
| W2 | U1b route spine, then U2 assignment acts (U2 starts on U1a and rebases its guard on U1b) | U4 agents (on the U1 stubs), then T8 fixture | U1a merged (C1); U1b after U5 merges |
| W3 | U3b route acts | T1, T2a, T2b, T2c, T4 (one workflow, file-disjoint) | U2 merged (C2: whole suite detached, `gate-bg`); U3b after register U3a merges |
| W4 | T3a, T3b, then T6b | T6a; security review; T7 last | U3b merged |
| W5 | U3a adoption resolver | | QUAL U1a and register `CreateTravelers` on the base; else U3a becomes a follow-up unit and clause 6 runs without its adoption part |
Critical path: U1a, U2, T2a and T2b, T6a, T6b, DONE (about 8 rounds). U5, U4 and U1b run beside it; U3b waits on the register.
Merge order into `p2/rt2a`: U1a, T0, U5, T5, U1b, U2, U4, T8, (register U3a on the base), U3b, T1, T2a, T2b, T2c, T4, T3a,
T3b, T6a, T6b, U3a, T7. Checkpoints: C1 U1a merged (schema, red stub); C2 U2 merged (commands registered; whole suite);
C3 all merged; C4 DONE (`just check`, `gate-changed` and `just pins` after C2, demo on both adapters, security review).

**Route files: one open branch per file at a time, recorded in STATE.md** (F6). Order across increments:
| File (`packages/tl-modules/route/src/tl_mod_route/`) | Order of the branches that edit it |
|---|---|
| `handlers/step.py` | QUAL U0, QUAL U2a, RT-2a U5, RT-2a U1b |
| `handlers/confirm.py` | QUAL U0, QUAL U2a, RT-2a U1b, COMPLETIONS C4a |
| `handlers/create.py` | QUAL U0, register U3a, RT-2a U3b, RT-2a U3a |
| `module.py`, `names.py`, `commands.py` | QUAL U0, QUAL U2a, RT-2a U1b, COMPLETIONS C4a, register U3a, RT-2a U3b, RT-2a U4 (marks only), RT-2a U3a |
| `views.py`, `readiness.py` | QUAL U2a, RT-2a U5, register U3a, RT-2a U3b |
| `route_source.py` | RT-2a U3a only |
| `errors.py`, new `attest.py`, `schema/modules/route/events.yaml` (`Step.Confirmed.attest`) | COMPLETIONS C4a (after RT-2a U1b on `errors.py`; added 2026-12-19 by the P2-COMPLETIONS plan check F5) |
`photo_window.WINDOWED` is edited by U5 and by QUAL U3d: the later one rebases.

## Security rows (one review at DONE over `<p2/rt2a base>..<head>`, first-parent; walks written per unit, runs deferred)
| Row | What to prove | Units |
|---|---|---|
| Sec-2 signing | Confirm and refuse reject the doer set and the assignee set of every assignment that held a line for the attempt (crew spans from events, Missed and Cancelled included); ConfirmStep refused under an open line; both confirm words; Done needs a fact by the set on every line; Missed and AnswerCounter only by the offerer or an `assign.confirm` holder outside the set, Missed only after the window; reconfigure needs its controller word and never voids or redefines kept_worked; none proposable but the five | U1b, U2, U3b, U4 |
| Sec-G step guards | The group only refuses; an exception refuses and rolls back; the guard's connection cannot write; with assign's guard missing or failing to load every guarded command is refused; assign registers exactly one (test); route has no `assignee_id = actor` check left | U1b, U2 |
| Sec-3 agent proposals | Agents read the opened reads at the lowest class and are never named; `AGENT_MAY_NOT` rows for my-work, due list, open lines, preview; five propose tools; every route and assign command `excluded:reserved`; the never-delegable walk; no agent or sim account as assignee or crew member; proposals in the queue cap; the acceptor of a record proposal joins the doer set and passes the record guard only when in the set | U2, U3b, U4, T1 |
| Sec-4 generic commands | `require_generic_command` refuses `assign.Crew` on link, upload, attach, update, pset, transition (L-P1-I1-8) | U1a, U2 |
| Sec-6 late facts | 168 h only with an upload the actor made, received inside the window and unclaimed; 72 h otherwise; device clock never widens; evidence ids checked as the lowest reader of the traveler (RT-1 rule kept) | U5 |
| Sec-C confidentiality (designed in) | Hidden equals missing on every new route, MCP tool, propose tool, web page, CLI verb, report and feed card; counts after the filter; refusals name no hidden key and no member's clearance (`MSG_UNKNOWN_ASSIGNEE`); Disband never refuses on assignments; no `SUBJECT_LINKS` row (spare printed in every unit report); `POLICY_EVENT_TYPES` rows | all |

## Human gates (approver: the owner; one APPROVALS line each, naming the commit range; the orchestrator never approves them)
| Gate | Item | At |
|---|---|---|
| G0 | ADR-0070 acceptance; **ADR-0051 acceptance** (precondition: RT-2a builds on its U0, t1, U2a); QUAL U0, t1, U2a merged to the trunk candidate (RQ-A7); the owner questions below | before W1 |
| G1 | Schema merge of `assign` (crew, workflow v2, assignee kind); record type `assign.Crew`; numbering `CRW`; word `assign.crew.manage` | U1a merge |
| G2 | Schema merge of `route` (two events); word `route.traveler.reconfigure`; the route module interface `throughline.route.step_guards` (core interface review) | U1b merge |
| G3 | `AGENT_MAY` and `AGENT_MAY_NOT` rows, `MCP_ACTIONS` allow lines, proposable exclusions (permission-pin class; printed PERMISSION DELTA) | U2, U3b, U4, T1 merges |
| G4 | `WINDOWED` member (core file) | U5 merge |
| G5 | Route package fixture `concrete-pour` v2 (schema label) | T8 merge |
| G6 | The adoption compatibility break (OpenAPI and command bodies of `CreateTraveler`, `RaiseIssue`, `CreateTravelers`), to the orchestrator and then the owner as a baseline break | U3a merge |
| G7 | Security review at DONE (Sec-2, G, 3, 4, 6, C) | DONE |
No migration, no spend, no contractual workflow (the party kind is cut, F12). The rename's schema gate belongs to P2-RN.

## New access words and delegation classes (for the owner's permission and access review)
| Command or read | Module | Access word (table word) | New word? | Proposable | Delegation mark |
|---|---|---|---|---|---|
| `CreateTraveler` | route | `route.traveler.create` (user) | no | yes `propose_traveler` | `excluded:reserved` |
| `RecordStep` | route | `route.step.record` (user), plus the `record` guard when citing an assignment | no | yes `propose_step_record` | `excluded:reserved` |
| `SetTravelerLocation` | route | `route.step.record` (user) | no | yes `propose_traveler_location` | `excluded:reserved` |
| `ReconfigureTraveler` | route | `route.traveler.reconfigure` (controller) | **yes** | yes `propose_reconfigure` | `excluded:reserved` |
| `ConfirmStep`, `RefuseStep` | route | `route.step.confirm` (controller), plus the `confirm` guard | no | no | `excluded:reserved` |
| `LiftHold` | route | `route.step.confirm` (controller) | no | no | `excluded:reserved` |
| `HoldStep` | route | `route.step.hold` (user) | no | no | `excluded:reserved` |
| `WaiveStep`, `AddStep`, `VoidTraveler` | route (QUAL U0) | as ADR-0051 | no (U0's) | no | `excluded:reserved` |
| `OfferAssignment` (with `reassigned_from`, crew assignee) | assign | `assign.offer` (user) | no | yes `propose_assignment_offer` | `excluded:reserved` |
| `AcceptAssignment`, `DeclineAssignment`, `CounterAssignment` | assign | `assign.accept` (user), the acceptor of the kind | no | no | `excluded:reserved` |
| `MarkOnTheWay`, `MarkOnSite`, `MarkAssignmentDone` | assign | `assign.accept` (user), the reporter of the kind | no | no | `excluded:reserved` |
| `AnswerCounter`, `MarkMissed` | assign | `assign.offer` as the offerer, or `assign.confirm` (controller); outside the assignee set | no | no | `excluded:reserved` |
| `ConfirmAssignment` | assign | `assign.confirm` and `route.step.confirm` (controller) | no | no | `excluded:reserved` |
| `CancelAssignment` | assign | as RT-1 | no | no | `excluded:reserved` |
| `FormCrew`, `AddCrewMember`, `EndCrewMember`, `SetForeman`, `DisbandCrew` | assign | `assign.crew.manage` (controller) | **yes** | no | `excluded:reserved` |
| reads: travelers and assignments (list, detail), crews (list, detail) | route, assign | `route.view`, `assign.view` (read) | no | n/a | agents allowed (`AGENT_MAY`; was closed, RT-1 D27) |
| reads: my work today, reconfiguration due, open lines per step, reconfigure preview | route, assign | `assign.view`, `route.view` (read) | no | n/a | closed to agents (`AGENT_MAY_NOT`) |
| `EditFormTemplate` `form_code` lock | forms | unchanged | no | unchanged | unchanged |

## Pin-list files this increment moves (from `docs/tickets/P2-RT1/STATE.md` TRAPS and L-P2-RT1-2; name and `ls` each in the gate line, L-P2-RT1-6)
**The orchestrator owns every count pin** (agent-command count, access-word count, twin-walk counts, mirror count, module
roles snapshot); they are shared with P2-QUAL and P2-REGISTER, and the later merge regenerates them with `just pins` and
prints the delta (F13). Builders name the pins their diff moves and run them; they do not hand-edit a count another
branch also moves.
| File | Moved by | Note |
|---|---|---|
| `packages/tl-api/tests/test_api_proposals.py` (agent-command count) | U4 only (earlier units add no proposable command; U1a, U1b add excluded rows) | printed, signed delta |
| `tests/tools/proposable_exclusions.toml` | U1a, U1b (new excluded rows), U4 (the five proposables leave the list) | permission-pin class |
| `packages/tl-core/tests/auth/test_access_words.py`, `schema/settings/access-words.yaml` | U1a, U1b | +1 each; shared count |
| `tests/services/test_modules_offline.py` | U1a | `assign.Crew` offline `none` |
| `tests/services/test_module_role_seams.py`, module-roles log snapshots (`packages/tl-tui/tests/__snapshots__/test_module_roles_log/*.raw`) | U1a, U1b | snapshot is OWNER (permission-pin) |
| `packages/tl-testkit/src/tl_testkit/webhooks/scenario.py` (`MODULE_STREAMS`) | U1a, U1b | crew stream, new events |
| `tl_core/feed/cards.py` `POLICY_EVENT_TYPES` | U1a, U1b | rows for `feed_policy: none` events (L-P2-RT1-3) |
| `packages/tl-core/tests/test_hidden_sql_size.py` | none | print the spare only |
| `tests/confidentiality/test_twin_walk.py` (`_FULL` counts) | U2, U3b | new GET routes (an edit of an existing walk is OWNER) |
| `AGENT_MAY` and `AGENT_MAY_NOT` rows (`packages/tl-api/tests/test_auth_review.py` and the guard tables it reads) | U2, U3b, U4 | every new GET route has a row |
| `WebReadClient` mirror count; `PAGE_MODULES` (both lists); `packages/tl-web/tests/walk.py` `NO_RECORD_TEXT` marked blocks | U2, U3b, T2a to T3b | stubs and lines committed with U2 and U3b so tickets share no file (RT-1 D33); `ruff format` after each merge (L-P2-RT1-4) |
| `tl_mcp/identity.py` `MCP_ACTIONS` | U4, T1 | allow lines (OWNER) |
| `tl_core/files/photo_window.py` `WINDOWED` | U5 | one member |
| numbering patterns (`CRW`) | U1a | |
| `tests/pins/pins.txt` | U1a | add any of the above not yet listed |
| `docs/reports/P2-TOOLS/durations-baseline.txt` | none by units | phase exit |

## Learnings to pass to each builder
L-P2-RT1-1 (detached long gates), L-P2-RT1-2 (pin-list paths), L-P2-RT1-3 (`POLICY_EVENT_TYPES`; no forms slot `code`),
L-P2-RT1-4 (`walk.py` markers and ruff), L-P2-RT1-5 (punch midnight flake), L-P2-RT1-6 (explicit, `ls`-checked test
paths), L-P2-RT1-7 (a driver reaches state as users do), L-P2-RT1-8 (part cap), L-P2-RT1-9 (no Postgres confidentiality
run before pre-live); L-P1-SEC1-1 (doer from the ledger, never the body), L-P1-I1-8 (generic commands), L-P1-I7A-15
(every new reader reads as a viewer), L-P1-I6-6 (an event naming no record makes an unhideable card), L-P1-UX-3 (pass
`today`, never read the clock), L-P2-MOD3-2 (prefixed ids), L-P2-MOD3-3 (run every demo mode once before review). Also
P2-RT1 `STATE.md` TRAPS.

## Owner questions (one batch at G0; the default applies if unanswered)
| # | Question | Recommended default |
|---|---|---|
| RQ-A1 | Who forms and changes crews? | New word `assign.crew.manage` (`controller`): membership decides who may accept for a crew and who may not confirm |
| RQ-A2 | Who marks Missed? | Orchestrator ruling taken as the default: the offerer or a holder of `assign.confirm`, outside the assignee set, after the window (as `CancelAssignment`) |
| RQ-A3 | Must a project adopt a route package before creating travelers on it (RT-1 Q5), accepting the compatibility break of the command bodies? | Yes; one resolver for route, quality and the register; seeds adopt; U3a merges last |
| RQ-A4 | Any route or assign command delegation `eligible` now? | No: all `excluded:reserved` until the ADR-0029 build, asked again then |
| RQ-A5 | Crews per project or per company? | Per project; company crews and rosters with hours wait for the `labour` key (RT-3) |
| RQ-A6 | Cut the party assignee (and an internal account recording a company's accept) to RT-2b? | Yes; RT-2b builds it with the party's own sign-in |
| RQ-A7 | Merge P2-QUAL U0, t1 and U2a to the trunk candidate on their own, so RT-2a, quality and the register share one base? | Yes |
| RQ-A8 | Reconfigure word: ADR-0040 named `route.traveler.create` (user)? | New `route.traveler.reconfigure` (`controller`) |
| RQ-A9 | Late window for an online step recorded with a photo? | 168 h (`forms.late_accept_hours_with_photo`) with an upload the actor made inside the window, 72 h without; the offline half stays deferred |
| RQ-A10 | Confirm the cuts: reliability to FI-WK, web crew pages, web waive, hold and lift forms? | Yes; crews by CLI, waive and hold by CLI |

## Risks and escalation triggers
R1 Four increments edit route files: the file-order table above, one open branch per file in STATE; a conflict in
`handlers/confirm.py`, `step.py` or `create.py` goes to the orchestrator before it is resolved.
R2 The assignee set over crew spans (Sec-2): read from crew events at the check; a mutant at each span edge.
R3 A guard fails open (Sec-G): the fail-closed tests are part of U1b's gate, assign's registration test of U2's.
R4 `assign/module.py` and `route/module.py` rows: U1a and U1b commit every command row (stub handler, `excluded:reserved`);
later units swap handlers; U4 changes proposable lists only.
R5 Reconfigure's nested plan and cancel (RT-1 D17 pattern): a refusal rolls back; a word the plan did not foresee is
Blocked, not improvised. The earned figures in the preview call the S5 source rules; a needed change there escalates.
R6 The upload claim reuses the create route's `photo_attach` hooks; a needed `tl_core/files` change escalates (OWNER).
R7 U3a depends on two other increments' callers; if they are not on the base by W5, U3a becomes a follow-up unit and the
DEFERRED Q5 row stays open.
R8 Size about 15 points, about 8 rounds. Further cuts if needed, in order: T3a location form, T2c crew choice on the web
(CLI keeps it), U3a (to the follow-up).
Escalate: any ledger, hash or envelope change; a new `ModuleSpec` field (the guard is an entry-point group); a
`SUBJECT_LINKS` row; a change to `tl_core.workflow`; a dependency.

## What not to build
Party assignees and their recorder, nested assignments, a party's own sign-in, text codes (RT-2b); reliability (FI-WK);
web crew pages; web waive, hold and lift forms; `on_reject`, Strict, `labour`, qualifications, completion rows and
export (RT-3); company crews, rosters, hours; any automatic Missed; the assignment scan card (three hops, ADR-0041
option C); any `eligible` mark, a policy accept or the ADR-0029 build; the work-order and week-commitment fold-in; the
subject registry, `subtype`, waive, add, void, `sign`, ready blockers (P2-QUAL); the traveler class column (register
U3a); a photo answer on a form draft (next forms piece); the offline half of the photo window (outbox); the
message-routing rename (P2-RN, below).

## Separate unit: P2-RN message-routing rename (not part of RT-2a)
RN-S (piece, schema label, owner schema gate): `DomainRouting` key to `DomainMessageRouting` / `message_routing` in
`schema/modules/correspondence/domain.yaml`, its four domain fixtures, `domains.py`, `just gen`. RN-t (lite ticket):
docs and comments of `specs/route-assignment.md` section 3. Re-check the inventory on the base first (taken at
`51ba75064`). Shares no file with RT-2a; runs in the third global slot when free; merges before the field channel puts
"routing" in a user-facing text.

## Plan check
4 PLANCHK docs/tickets/P2-RT2A/README.md | verdict GO AFTER FIXES (F1 to F6 before U2 and U3 are specced; the rest in the unit specs)
F1 HI 2.5/3.4: ConfirmStep and RecordStep match `assignee_id = actor` only (`confirm.py` `_is_assignee`, `step.py` `_ASSIGNED_SQL`); crew or party members pass after Missed or Cancelled. Fix: guard takes the actor, refuses by assignee set and open line, every assignee kind
F2 HI 3.2: one pin redefines weights and quantities of worked steps and moves earned percent; open assignment lines on voided steps strand. Fix: preview lists changed definitions, earned before and after, open lines (as kept_worked), all inside delta_hash
F3 HI 2.3/RQ-A2: any `assign.offer` holder may mark another person's assignment Missed, hurting a named person's reliability. Fix: the offerer or `assign.confirm` holder only, as CancelAssignment
F4 MD 4.2/RQ-A4: CreateTraveler `eligible` flips a scope item from manual credit to route credit (first source wins); no demo clause needs any `eligible`. Fix: keep all `excluded:reserved` until the ADR-0029 build
F5 MD 3.4/ADR-0070 d5: guard group fails open if assign's guard is missing or fails to load; a plugin shares the unit's connection. Fix: refusals only, exception refuses, test that assign registers one, read-only conn, a Sec row
F6 MD seams/R1: U3 needs U2's guard file yet runs beside it; `step.py`, `confirm.py`, `create.py`, `module.py` are edited by QUAL U2a, register U3a, U2, U3, U5. Fix: guard interface in U1; RQ-A7 adds U2a to trunk; order U0, t1, U2a, U5, register U3a, U3, U2; one open branch per file, named in STATE
F7 MD 5/U5: `_field_time` hard-codes 72 h and `WINDOWED` serves only `check_window` on queued creates; any dummy upload would widen a claim. Fix: U5 calls `late_window_hours`, claims receipt-bounded uploads; DEFERRED row stays open for the offline half
F8 MD 3.1: dropping the package version from CreateTraveler breaks QUAL RaiseIssue, register CreateTravelers, seeds and OpenAPI compat ("only gains paths" is wrong). Fix: one shared `resolve_adopted_route`, compat break to the orchestrator, every seed adopts, merge after those units
F9 MD 2.1/2.2/6: crew offer text "member may not read this work" leaks member clearance; Disband refusal tells of hidden open assignments; per-person reliability is open to every reader and agents. Fix: reuse MSG_UNKNOWN_ASSIGNEE; never refuse Disband; reliability controller-only and closed to agents
F10 MD waves: U1 waits on QUAL U0 (HSQL-S1, ADR-0051 acceptance behind it) though crew and states need no route; U4 needs only U1 stubs, U5 only U1. Fix: split U1 (assign first), U5 to W1, U4 to W2 beside U2 and U3 (path U1, U2, T6, DONE); state RT-2a's share of the 3 global slots
F11 MD tiers: T2a (7 forms) and T3 (5 forms) fail checklist item 4; six MCP reads, v2 route fixture, demo and seed stubs, reconfiguration-due read pass as `t`; no docs ticket. Fix: split T2a and T3, move those to `t`, add T7 lite (runbook, AGENTS row, DEFERRED rows)
F12 MD cost: about 13 pts; 5 pieces become 7, 8 tickets 12, about 8 rounds, about 30 agent runs; dearest U2, U3, U4. R6 cuts U5 first, but U5 closes field blockers. Fix: cut party kind and `assign.party.record` (G2), eligible marks, reliability, T1 pages, T3 waive and hold forms; keep U5
F13 LO pins: `test_api_proposals` count moved by U1 to U3 though only U4 adds proposables; new GET routes need `AGENT_MAY_NOT` rows in U2 and U3; word-count pins are shared with QUAL and register. Fix: orchestrator owns count pins, later side regenerates
F14 LO gates: MarkAssignmentDone's proof of work for crew and party is unstated (RT-1 needs the reporter's own fact); no gate names ADR-0051 acceptance. Fix: state the rule in U2; add the G0 line naming owner and U0 trunk merge
73 sound: doer set from the ledger, assignee set from crew events, previewed hash with controller word, zero SUBJECT_LINKS rows, closed never-delegable walk, gates name owner, Sec range named
30


### Answers (2026-12-19; design v0.2, ADR-0070 revised, this plan)
- F1 fixed: step guards (design 3.4, ADR-0070 d4): route loses both `assignee_id = actor` checks; assign's guard refuses
  `record` unless the actor is in the assignee set of an Accepted, On the way or On site assignment holding the line, and
  `confirm` when the line is open or the actor is in the set of any assignment that held the attempt (Missed and
  Cancelled included, design 2.5); all kinds; clause 2.
- F2 fixed: the preview lists `changed` (before and after), `kept_worked` including open assignment lines,
  `earned_before` and `earned_after`, all inside `delta_hash` (design 3.2, ADR-0070 d5); clause 6.
- F3 fixed: Missed and AnswerCounter only by the offerer or an `assign.confirm` holder outside the set (design 2.3,
  ADR-0070 d3); RQ-A2 records the ruling; clauses 3, 5.
- F4 fixed: no `eligible` mark; every route and assign command `excluded:reserved` until the ADR-0029 build (design 4.3,
  ADR-0070 d7); RQ-A4 default is now "none"; clause 8.
- F5 fixed: fail closed (refusals only, exception refuses, read-only connection, refuse all when assign's guard is
  missing, registration test); row Sec-G; R3.
- F6 fixed: guard interface in U1b (route spine); preconditions add QUAL U2a to the trunk candidate (RQ-A7); the route
  file-order table, one open branch per file in STATE; U5 before U1b before register U3a before U3b.
- F7 fixed: U5 calls `late_window_hours`, counts only the actor's own unclaimed uploads received inside the window; the
  DEFERRED row stays open for the offline half (design 5; ADR-0070 d8); clause 7.
- F8 fixed: one `resolve_adopted_route` for route, quality `RaiseIssue`, register `CreateTravelers` and seeds; the
  compatibility break goes to the orchestrator and owner (G6); U3a merges last with its callers, or becomes a follow-up
  (R7); "only gains paths" removed.
- F9 fixed: the crew offer refusal is `MSG_UNKNOWN_ASSIGNEE`; Disband never refuses on assignments (clause 9);
  reliability, when built in FI-WK, is controller-only and closed to agents (design 2.4).
- F10 fixed: U1 split into U1a (assign, no route need, W1) and U1b (route, after U5); U5 in W1; U4 in W2 on the stubs;
  RT-2a takes at most 2 of the 3 global slots and 1 of the 2 heavy test runs; path U1a, U2, T2a/T2b, T6a, T6b.
- F11 fixed in part: T2a split (T2a, T2b, T2c), T3 split (T3a, T3b; waive and hold forms cut); six MCP reads (T1), the
  v2 fixture (T8, schema label) and the demo and seed stubs (T0) are tickets; T7 lite added. **Waived:** the
  reconfiguration-due read stays in U3b, because it shares the preview's pure configuration code and the walk world;
  a separate ticket would duplicate its fact block. Ticket count is 13, one over the ruling's 12, for T0 and T8.
- F12 fixed: re-costed at 7 pieces, 13 tickets, about 15 points, about 8 rounds, about 30 agent runs; cut party kind and
  `assign.party.record` (G2 of the first plan gone), `eligible` marks, reliability, web crew pages, waive and hold forms;
  U5 kept; RQ-A6 and RQ-A10 ask the owner to confirm the cuts.
- F13 fixed: the agent-command count moves in U4 only; `AGENT_MAY_NOT` rows in U2 and U3b; the orchestrator owns
  count pins shared with P2-QUAL and P2-REGISTER, the later side regenerates (pin section).
- F14 fixed: the Done proof (a fact by the set on every step line) is stated in design 2.3 and ADR-0070 d2, built in U2,
  clause 4; G0 names ADR-0051 acceptance and the trunk merge of QUAL U0, t1, U2a, approver the owner.
