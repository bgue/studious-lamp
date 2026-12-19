# P2-RT1 — Route and Assignment, thin slice: a concrete pour in Controlled, self-perform, web and QR

Status (r6, 2026-12-19): S1 to S6, T0a, T0b, T1a, T1b, T2a, T2b, T2c, T3, T4, T5a, T5b merged; T5c is cut in T5c1 (clauses 1 to 4, ready) and T5c2 (clauses 5 to 8, after T5c1 and two answers); then the DONE round. Live board: `STATE.md`.
Branch `p2/rt1` from the head of `p2/mod3` (`bc022cf37`). Worktree `/home/user/wt/p2-rt1`. Supervisor rounds: r1 2026-12-15.
Contract: ADR-0040 (accepted by the owner 2026-12-15; open-question defaults RQ1 to RQ6 apply) and `docs/build-spec/specs/route-assignment.md`
sections 1 to 5 (plan check F1 to F20 answered there; not re-run). Owner defaults in force: the traveler's subject is an AWP scope item
(one traveler per scope item of commodity `concrete`, RQ1); a step is confirmed by a holder of `assign.confirm` and `route.step.confirm`
who is neither in the doer set nor the assignee (RQ2); Missed is set by a person only (RQ4, not built in RT-1); the event hash excludes `actor`
and the payload stamp stands (RQ6).

## Objective
A project can publish the route `concrete-pour` v1 in a schema package, create a traveler for a concrete scope item (the client hold is
created and linked as an inspection in the same unit), offer a ready step to a person, who accepts, records the step as a fact (web form or
QR card), and a controller who did not do it confirms it. The confirm moves the IWP's earned percent. Online only; a person assignee only; no
agent tools, no crew, no party reader.

## Demo (`dev/demos/P2-RT1.sh`, T5; both backends)
1. Publish `co.acme.routes@1.0.0`; a route with a cycle, an unknown key, a key not built yet (`labour`, `sign`) or a bad `when` is refused with fixed texts.
2. Create a traveler on a concrete scope item: configuration recorded (route id, version, hash, inputs, step list with reasons); the hold inspection exists and is linked.
3. Offer the formwork, rebar and embed steps to a person (any order); accept; the page "my work today" lists them.
4. Record formwork by the web form; record rebar from the QR card; the pour is not ready until the hold inspection is accepted and verified.
5. An internal account records the client hold result and a controller verifies it; the pour becomes ready; record the pour (m3, form evidence).
6. A doer cannot confirm own work (payload stamp), nor can the assignee; a controller with one of the two words is refused; a controller with both confirms; the assignment is confirmed in the same unit.
7. IWP earned percent moves by the weights of the confirmed steps only; a recorded but unconfirmed step moves nothing.
8. Hidden equals missing: a reader who may not read the scope item reads no traveler, assignment, card or feed line, and the refusal matches a missing id.

## Pieces (builder, `kind: piece`, review full; branches `p2/rt1-s<n>-<slug>`, worktrees `/home/user/wt/rt1-s<n>`)
| # | Piece | Content | Needs | Pts | Gate |
|---|---|---|---|---|---|
| S1 | `S1-route-format.md` | `routes` section of the schema package, closed keys, publish checks, `when` over the forms grammar, pure `tl_core.routes`; package `co.acme.routes@1.0.0` route `concrete-pour` v1; the pour form template and the gate checklist fixtures | trunk | 1.5 | format freeze |
| S2 | `S2-schema-route-assign.md` | modules `route` and `assign`: `route.Traveler`, step projection, `assign.Assignment` and its line projection, workflows, events, numbering `TRV` `ASG`, ten access words, offline classes, empty module specs | trunk (names only) | 2 | schema merge, two record types, access words |
| S3 | `S3-handlers-projector.md` | commands, handlers, projector, readiness, doer set, seen-fact refusals, two-word confirm | S1 S2 | 2.5 | security review |
| S4 | `S4-read-layer-confidentiality.md` | read layer (`views`) of both modules, subject rows, five-reader walks, two-word walk, generic-command check, a walk harness the surfaces extend | S2 S3 | 1.2 | confidentiality |
| S5 | `S5-credit-source.md` | progress-source interface in `awp`; the traveler as a source of `awp.IwpProgress` (confirmed steps only); parity on both adapters | S2 S3 | 1 | awp core interface |
Pieces total about 8.2 points; with the five tickets about 9.7 (plan row 9.5). S4 absorbs the read layer (plan check F3 put the five-reader walks on the "RT-1 surfaces"; the walk needs the views, and the web, QR and CLI tickets read through them): decision D3.

## Tickets (Haiku; the section 6 check runs in the round that writes each, when its interface is in the tree)
| Id | What | Needs | review | Checklist status |
|---|---|---|---|---|
| T0a `T0a-read-routes-api.md` | five GET read routes of travelers and assignments (code in `tl_api`, hook ref in the module package, D26; reads closed to agents, D27; gate 8) | S4 S5 | full | ready (r4); split from T0 at the check: item 4 |
| T0b `T0b-web-read-client.md` | five `WebReadClient` methods and mirror rows over the T0a routes (D22) | T0a | full | ready after T0a merges |
| T1a `T1a-web-traveler-pages.md` | web traveler list and detail pages (plain pages, D32); the record form markup posts to T1b's fixed path | T0b | full | ready after T0b (r5) |
| T1b `T1b-web-record-step.md` | `POST .../travelers/{key}/steps/{step_key}/record` through `run_command`; no evidence capture on the web (D32, DEFERRED) | T0b | full | ready after T0b (r5) |
| T2a `T2a-web-my-work.md` | `my-work` and the assignment page; accept, done and confirm forms and links point at fixed paths | T0b | full | ready after T0b (r5) |
| T2b `T2b-web-offer-accept-done.md` | accept and done POSTs, the offer page and POST | T0b | full | ready after T0b (r5) |
| T2c `T2c-web-confirm.md` | confirm page and POST with the seen fact ids read from `WebReadClient.history` (Q7, D34) | T0b | full | ready after T0b (r5) |
| T3 `T3-qr-cards.md` | `ScanCardProvider` for the traveler only (D28): next ready step, no state on labels (ADR-0030 d8); the assignment card waits on the hop depth (DEFERRED) | S4 | full | ready (r4) |
| T4 `T4-cli-reads.md` | `tl traveler` and `tl assign` read groups (code in the module packages, D26) | S4 | full (D30) | ready (r4) |
| T5a `T5a-demo-seed.md` | generator section `route` (package, two travelers, one accepted assignment) | S1 to S5 | full | staged (r5) |
| T5b `T5b-demo-script.md` | `dev/demos/P2-RT1.sh` and its text test | T5a | lite | staged (r5) |
| T5c1 `T5c1-demo-driver-a.md` | `dev/demos/p2_rt1_demo.py`: World, helpers, dispatcher, clauses 1 to 4 (publish create offer record) | T5a, T5b, all web | full | ready (r6) |
| T5c2 `T5c2-demo-driver-b.md` | `dev/demos/p2_rt1_demo_b.py`: clauses 5 to 8 (hold confirm credit hidden) | T5c1, Q8, Q9 | full | staged (r6; D40) |
Tickets after the section 6 checks: 13 (T0 in two at r4; T1 in two and T2 in three at r5 because item 4 failed on the pages, each with its test; T5 in three). Web pages are one module per ticket with a stub and its `PAGE_MODULES` lines committed by the supervisor at r5, so the five web tickets share no file but `walk.py`, where each has its own marked line (D33). T0a adds the five GET routes to the OpenAPI file (additions only); the QR and CLI tickets add none; a web page route is a gate 8 line on the `95` line at its merge (T1, T2).

## Order of work (at most 2 RT slots of the 3; a supervisor round is not an RT slot but is a heavy agent, rule 6)
| Wave | Slot A | Slot B | Starts when |
|---|---|---|---|
| W1 | S1 route format | S2 schema | now (r1). If they conflict at merge, S2 merges first and S1 is regenerated (phrase 131) |
| W2 | S3 handlers, projector | free (the rename piece RN-S may take it, outside this increment) | S1 and S2 merged |
| W3 | S4 read layer, confidentiality (merged) | S5 credit (merged) | done (C2b, r4) |
| W3b | T0a (one workflow), then T0b from the merged head | T3 and T4 (one workflow; disjoint paths) | S4, S5 merged: now (r4). T0a and T4 each add one line to the two `module.py` files, kept two lines apart |
| W4 | web batch 1: T1a, T1b, T2a (one workflow) | web batch 2: T2b, T2c (one workflow); T5a beside it when a slot is free | T0b merged |
| W5 | T5b, then T5c1, T5c2 (after the web batches merge) | the security review (Sec-2, 3, 4, 6) over the merged head | everything merged; `gate-pg` and the demo by the orchestrator |
Checkpoints: C1 S1 and S2 merged (schema and spec); C2 S3 merged (commands registered); C3 all pieces and tickets merged; C4 DONE (the orchestrator's whole-suite gate, `gate-pg` on touched directories, `just demo P2-RT1`, security review).

## Security rows (one fresh review at DONE over `bc022cf37..<head>`, first-parent; Sec-2, 3, 4, 6 of the plan; Sec-1 and Sec-5 are out)
Sec-2 signing words: confirm refuses every account of the doer set (payload stamp, proposer) and the assignee from the ledger, never the body (L-P1-SEC1-1); seen fact ids and the refusal list; both words; confirm and hold-lift not proposable (`delegation: excluded`), not queueable (S2, S3, S4). Sec-3 agent proposals: agent viewer at the lowest class; no propose tool exists in RT-1, so the check is that none is registered and that `proposable` names none of the route or assign commands (S2, S3, S4). Sec-4 new record types on generic commands: `require_generic_command` refuses both types (L-P1-I1-8) (S2, S4). Sec-6 late facts: the device clock never makes work more permitted; the late window is enforced; an act whose target moved is refused (S3). Confidentiality on every surface: L-P1-I7A-15, L-P1-I6-6 (S4, T1 to T4).

## Security review brief (RT-1, one fresh review at DONE, drafted r5)
Scope: `git diff --first-parent bc022cf37..<p2/rt1 head>`; `bc022cf37` is the head of `p2/mod3` the branch left (`git merge-base p2/rt1 p2/mod3`, verified r5). Rows: Sec-2, Sec-3, Sec-4, Sec-6 above, plus confidentiality on the surfaces. The stronger tier, one reviewer, at most 450 k tokens, findings `F<n> <HI|MD|LO> file:line` with a proof or a failing test each; read the diff and `.gate/summary.txt`, do not re-run suites except to prove a finding. Read order: this brief, ADR-0040 (the decisions on signing, delegation and confidentiality), `docs/build-spec/specs/route-assignment.md` section 5 (Security rows), then the paths below.
| Row | What to prove | Where |
|---|---|---|
| Sec-2 signing words | The confirmer is refused when in the doer set (every `recorded_by` and each fact's proposer, read from ledger events, never the body), when the assignee of a line for the step, and when missing either `route.step.confirm` or `assign.confirm`; the seen fact ids must be facts of that attempt and every fact not seen must agree with a seen one, else `MSG_FACT_CHANGED`; the assignment's confirm runs every line in one unit or none; confirm, refuse, hold-lift are `delegation: excluded` and in `proposable_exclusions.toml`; `confirmed_by` and the other stamps are no body field on any entry point (commands, web forms, CLI) | `route/handlers/confirm.py`, `common.py` (`facts_of`, `doer_set`, `check_seen`), `assign/handlers/confirm.py`, `life.py`, `commands.py` of both modules, `schema/settings/access-words.yaml`, `tests/tools/proposable_exclusions.toml`; web `pages/assignment_confirm.py`, `pages/steps.py`; tests `route/tests/test_confirm.py`, `assign/tests/test_assignment_flow.py` |
| Sec-3 agent proposals | No MCP or propose tool exists for the 11 commands; `proposable` names none; the five GET routes answer an agent token 403 (`AGENT_MAY_NOT` rows `route.view`, `assign.view`); an agent viewer reads at the lowest class and is never named; no page or route in RT-1 offers an agent a write | `tests/tools/proposable_exclusions.toml`, `packages/tl-api/src/tl_api/routes/route.py`, `assign.py`, `packages/tl-api/tests/test_auth_review.py`, `test_routes_rt1.py`, `tests/confidentiality/test_rt1_walk.py` (agent walk) |
| Sec-4 generic commands | `require_generic_command` refuses `route.Traveler` and `assign.Assignment` on link, upload, attach, update, pset and transition; a record reads and writes only through its own commands | `tests/confidentiality/test_rt1_walk.py` (generic-command cases), `tl_core/services/` guard, both `module.py` |
| Sec-6 late facts | `done_at` is never earlier than 72 h (`photo_window.BASE_HOURS`) nor more than 5 minutes ahead of the server clock; a fact for a step that is not ready, held, blocked or done by its inspection is refused; a recorded fact is never edited; evidence ids (submission, files, lots) are checked as the lowest viewer who reads the traveler and a refused id answers as a never-made one (S4 fix rounds closed F1 HI, F2 MD, round-2 F1, F2 MD: re-prove them); `RecordStep` of a hidden traveler answers as a missing one (D20) | `route/handlers/step.py` (`_field_time`, `_checked_evidence`, `evidence_audience`), `create.py` (`MSG_UNKNOWN`), tests `test_record_step.py`, walk `test_a_restricted_submission_stays_out_of_the_history...` |
| Confidentiality (L-P1-I7A-15, L-P1-I6-6) | Hidden equals missing on every surface, as five readers: the JSON reads (T0a), the web pages and their POSTs (T1a, T1b, T2a to T2c), the QR card (T3), the CLI (T4), history, events and the feed (`feed/cards.py` `POLICY_EVENT_TYPES`: the eleven names); the two `SUBJECT_LINKS` rows reach the scope item in two hops; the code on an assignment is NOT issued (D28); the confirm page reads `history` through the viewer filter and prints no record id; a hidden key never appears in a refusal text | `tl_core/confidentiality.py` (the two rows), `route/views.py`, `assign/views.py`, `scan_card.py`, `tl_web/pages/{travelers,steps,assignments,assignment_acts,assignment_confirm}.py`, `tl_mod_*/cli.py`, the walks of each ticket (`test_web_traveler.py`, `test_web_record_step.py`, `test_web_assignment.py`, `test_web_assignment_acts.py`, `test_web_assignment_confirm.py`, `test_scan_card.py`, `test_traveler_cli.py`, `test_assign_cli.py`) |
Web specifics to attack: every POST has `csrf.verify` and takes its stamped fields from the session, not the form; the page builds each command from the server's reads (traveler and assignment ids from `get_traveler` and `get_assignment`, never the body); a refusal text is the handler's own and holds no value the caller sent; the offer form lists no step of a traveler the reader cannot read; `history` returns `[]` for a hidden traveler and the confirm then refuses. Out of scope: Sec-1 and Sec-5 (plan rows), the OpenAPI baseline (additions only, `--compat` passes), the DEFERRED rows (agent propose tools, privileged evidence, the assignment card, web evidence capture).

## Human gates (owner approves; one APPROVALS line each; listed on the `95` line at the merge)
S1: the route format freeze; the new fixtures under `schema/fixtures/` (package `co.acme.routes@1.0.0`, form template, checklist). S2: schema merge of `schema/modules/route/**`, `schema/modules/assign/**`, two workflow files, numbering `TRV` and `ASG`, access words (`schema/settings/access-words.yaml`, ten words and the two-word note), the two new record types, offline-class rows. S3: human PR approval (access and security paths: confirm, refuse, hold, lift). S4: `tl_core/confidentiality.py` subject rows. S5: the progress-source interface in `awp` (core interface). Web routes (T1, T2): gate 8 lines at their merges. No MCP tool, no ADR-0031 amendment, no OpenAPI baseline break in RT-1 (it only adds paths, ADR-0040 spec section 4).

## Risks and escalation triggers
R1 S1 and S2 touch generated files and pinned lists (`just gen`, the package fixture count, the access-word count): expected merge friction only, regenerated, never hand-resolved. R2 S3 is the dearest piece (2.5): if the builder returns Blocked on readiness against the inspection states, split readiness out as S3b (supervisor decides in r3). R3 The `when` grammar reuses `tl_core.forms.rules`; S1 may add two public aliases there and nothing else (escalate if a behaviour change is needed). R4 Escalate: any ledger, hash or event-envelope change; a second `ModuleSpec` field; a change to `tl_core.workflow` engine; a dependency; the web needing a client interface change beyond one read method. R5 Web reads go through `WebReadClient`, the mirror of an API read route (P2-MOD3 T9b1), not through the views directly: a traveler or assignment page needs a read-client method and a GET route first (twin-walk pin, OpenAPI additions only; an addition is not a baseline break). Decided at r3 (D22, Q1) and split at r4 (T0a routes, T0b mirror; hooks and code placement D26): the mirror precedes T1 (about 0.5 point, one more gate 8 line): `pages/forms.py` calls module functions only for writes through `run_command`; every page read goes through `WebReadClient` and the twin-walk pin. R6 `awp` has no cross-module source and no recompute trigger (plan check F10): S5 may find the recompute needs a ledger-level hook; that is Blocked, not improvised.

R7 (r4) `route` and `assign` are not in `IN_TREE_SURFACES`: hook refs name the module's own package only, so API code stays in `tl_api` behind a shim and CLI code lives in the module packages (D26); adding the modules to that core list is an escalation. R8 (r4) A scan code on an assignment is three hops from the scope item and `_HOPS` is 2 (`tl_core/confidentiality.py`): no assignment card until a core decision (D28, DEFERRED). R9 (r4) Parallel surface tickets each keep their walk in their own test file (D29), so none edits `tests/confidentiality/test_rt1_walk.py`.

R10 (r5) The web cannot capture evidence (a form submission and photos): the pour step is recorded by the CLI, the QR card or the driver, not by the web form; a DEFERRED row records it (D32). R11 (r5) The five web tickets each own one page module (stubs committed at r5, D33); the seed grants no `route` or `assign` module role to the demo people, so the controller of the demo is the administrator (T5a).

## Points
Plan row: RT-1 about 9.5 (5 S + 5 t). Bottom-up at r1: S1 1.5, S2 2, S3 2.5, S4 1.2, S5 1, T1 to T5 about 1.5 = 9.7. The punch calibration (2 S + 6 t took 3 to 4 points) and MOD-2 and MOD-3 overruns (1.4 to 1.5 times plan) suggest 10 to 13; noted, not a blocker. The tranche reserve is spent (MOD-3 note); RT-1 sits in the tranche row that replaces row 4's withdrawn workflow-engine slice.

## Blocked / Decision
(none; decisions D1 onward are in `STATE.md`)
