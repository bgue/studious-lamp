# P2-RT1 — Route and Assignment, thin slice: a concrete pour in Controlled, self-perform, web and QR

Status (r3, 2026-12-16): S1, S2, S3 merged (C2); S4 and S5 dispatched together (W3); T0 (read routes and client mirror, D22) and T1 to T5 staged. Live board: `STATE.md`.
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
| T0 `T0-read-routes-client.md` | five GET read routes of travelers and assignments, `read_routers` lines, five `WebReadClient` methods (D22; gate 8) | S4 S5 | full | staged: item 2 open until S4 merges |
| T1 `T1-web-traveler.md` | web traveler page: steps and states, record a step through the step's form on `pages/forms.py` | S3 S4 T0 | full | staged: items 2, 3, 6 open until S3 and S4 merge |
| T2 `T2-web-assignment.md` | web "my work today" and the offer, accept, done, confirm pages | S3 S4 T1 | full | staged: as T1; serial after T1 (same router files) |
| T3 `T3-qr-cards.md` | `ScanCardProvider` for traveler and assignment: next ready step, no state on labels (ADR-0030 d8) | S4 | full | staged: item 2 open until S4 merges |
| T4 `T4-cli-reads.md` | `tl traveler` and `tl assign` read groups | S4 | lite | staged: item 2 open until S4 merges |
| T5 `T5-demo-seed.md` | generator section, seeds, `dev/demos/P2-RT1.sh` and its driver | S1 to S5 T1 to T4 | full | staged; expected to split into seed, script and driver at the check (P2-MOD3 T7 split in four) |
Expected after the section 6 checks: 5 to 8 tickets. The web, QR and CLI tickets add no new route to the OpenAPI file; a web route is a gate 8 line on the `95` line at its merge (none is named now). If the web reads need a read-client method, that is one more ticket before T1, decided at the W3 check.

## Order of work (at most 2 RT slots of the 3; a supervisor round is not an RT slot but is a heavy agent, rule 6)
| Wave | Slot A | Slot B | Starts when |
|---|---|---|---|
| W1 | S1 route format | S2 schema | now (r1). If they conflict at merge, S2 merges first and S1 is regenerated (phrase 131) |
| W2 | S3 handlers, projector | free (the rename piece RN-S may take it, outside this increment) | S1 and S2 merged |
| W3 | S4 read layer, confidentiality | S5 credit (r3: both dispatched together; no shared file); then T0 alone in the slot that frees first, then the web batch T1, T2 | S3 merged (done); T0 needs S4 and S5 merged; the web batch needs T0 |
| W4 | T3, T4 (one workflow) | T5 demo and seed; the security review (Sec-2, 3, 4, 6) | S4 merged; T5 needs everything |
Checkpoints: C1 S1 and S2 merged (schema and spec); C2 S3 merged (commands registered); C3 all pieces and tickets merged; C4 DONE (the orchestrator's whole-suite gate, `gate-pg` on touched directories, `just demo P2-RT1`, security review).

## Security rows (one fresh review at DONE over `bc022cf37..<head>`, first-parent; Sec-2, 3, 4, 6 of the plan; Sec-1 and Sec-5 are out)
Sec-2 signing words: confirm refuses every account of the doer set (payload stamp, proposer) and the assignee from the ledger, never the body (L-P1-SEC1-1); seen fact ids and the refusal list; both words; confirm and hold-lift not proposable (`delegation: excluded`), not queueable (S2, S3, S4). Sec-3 agent proposals: agent viewer at the lowest class; no propose tool exists in RT-1, so the check is that none is registered and that `proposable` names none of the route or assign commands (S2, S3, S4). Sec-4 new record types on generic commands: `require_generic_command` refuses both types (L-P1-I1-8) (S2, S4). Sec-6 late facts: the device clock never makes work more permitted; the late window is enforced; an act whose target moved is refused (S3). Confidentiality on every surface: L-P1-I7A-15, L-P1-I6-6 (S4, T1 to T4).

## Human gates (owner approves; one APPROVALS line each; listed on the `95` line at the merge)
S1: the route format freeze; the new fixtures under `schema/fixtures/` (package `co.acme.routes@1.0.0`, form template, checklist). S2: schema merge of `schema/modules/route/**`, `schema/modules/assign/**`, two workflow files, numbering `TRV` and `ASG`, access words (`schema/settings/access-words.yaml`, ten words and the two-word note), the two new record types, offline-class rows. S3: human PR approval (access and security paths: confirm, refuse, hold, lift). S4: `tl_core/confidentiality.py` subject rows. S5: the progress-source interface in `awp` (core interface). Web routes (T1, T2): gate 8 lines at their merges. No MCP tool, no ADR-0031 amendment, no OpenAPI baseline break in RT-1 (it only adds paths, ADR-0040 spec section 4).

## Risks and escalation triggers
R1 S1 and S2 touch generated files and pinned lists (`just gen`, the package fixture count, the access-word count): expected merge friction only, regenerated, never hand-resolved. R2 S3 is the dearest piece (2.5): if the builder returns Blocked on readiness against the inspection states, split readiness out as S3b (supervisor decides in r3). R3 The `when` grammar reuses `tl_core.forms.rules`; S1 may add two public aliases there and nothing else (escalate if a behaviour change is needed). R4 Escalate: any ledger, hash or event-envelope change; a second `ModuleSpec` field; a change to `tl_core.workflow` engine; a dependency; the web needing a client interface change beyond one read method. R5 Web reads go through `WebReadClient`, the mirror of an API read route (P2-MOD3 T9b1), not through the views directly: a traveler or assignment page needs a read-client method and a GET route first (twin-walk pin, OpenAPI additions only; an addition is not a baseline break). Decided at r3 (D22, Q1): the mirror is ticket T0 before T1 (about 0.4 point, one more gate 8 line): `pages/forms.py` calls module functions only for writes through `run_command`; every page read goes through `WebReadClient` and the twin-walk pin. R6 `awp` has no cross-module source and no recompute trigger (plan check F10): S5 may find the recompute needs a ledger-level hook; that is Blocked, not improvised.

## Points
Plan row: RT-1 about 9.5 (5 S + 5 t). Bottom-up at r1: S1 1.5, S2 2, S3 2.5, S4 1.2, S5 1, T1 to T5 about 1.5 = 9.7. The punch calibration (2 S + 6 t took 3 to 4 points) and MOD-2 and MOD-3 overruns (1.4 to 1.5 times plan) suggest 10 to 13; noted, not a blocker. The tranche reserve is spent (MOD-3 note); RT-1 sits in the tranche row that replaces row 4's withdrawn workflow-engine slice.

## Blocked / Decision
(none; decisions D1 onward are in `STATE.md`)
