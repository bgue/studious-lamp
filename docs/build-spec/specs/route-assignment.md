# Route and Assignment: build plan (roadmap rows 4 and 4a)

Purpose: the increments, order, gates and sizes that build ADR-0040 (`docs/adr/0040-route-step-traveler-assignment.md`).
Status: proposed, design only (2026-12-13). Owner decisions of 2026-12-13 are taken; no code here.

## Plan check
4 PLANCHK docs/build-spec/specs/route-assignment.md (planner-tier pass, 2026-12-13; answers in the revision that follows this commit)
| F1 HI | §1 sizes: "one point is about one ticket" but 4 S + 10 H is counted 6.5. By the punch calibration (2 S + 6 H = 3 to 4 points) RT-1 is about 9 to 10 and the fold-in about 5 (WorkOrder in 86 .py files, WeekCommitment in 18, three demos, seed, tour); total about 26 to 28, not 18.5. Restate the convention and resize. |
| F2 HI | §2 order: the fold-in needs On the way (start guard), a crew assignee (week commitments) and a party assignee (work order assigned_to), all RT-2 states, yet it sits before RT-2. Move it after RT-2a; split it into a work-order piece and a week-commitment piece. |
| F3 HI | RT-1 goes past the exit demo: propose tools (H9), MCP reads, waive, add/void step, Declined. Cut. RT-1 = S1 to S4, credit piece, web 2 t, QR 1 t, CLI read 1 t, demo 1 t. |
| F4 MD | Cheapest increment that still exercises the Assignment: RT-1 as cut, Assignment for a person only (Offered, Accepted, Done, Confirmed, Cancelled), online only, on the web form fill already built (pages/forms.py). |
| F5 HI | d12/d23 doer check: `actor` is outside the event hash (hashing.py:26-49, ADR-0026); an accepted proposal records actor = the accepting person. The server stamps the session account and the proposal source into the Step.Recorded payload; the doer is every recorder of the attempt. |
| F6 MD | d23 cross-stream confirm: one unit of work is sound (the writer lock serialises it, the chain is per scope). A per-traveler expected_version would refuse whenever a corroborating fact arrives: carry the fact event ids the confirmer saw; refuse on a new disagreeing fact, a held or void step, a hidden traveler (answered as missing) or another project. |
| F7 MD | `assign.confirm` writes Step.Confirmed and bypasses `route.step.confirm`: require both words or state in access-words.yaml that one implies the other; add a walk test. |
| F8 MD | ADR-0024 seam: constraints/errors.py:29 refuses a phase no guard of the subject's workflow names; the Traveler workflow (Open, Complete, Closed, Void) has no `start` guard. Add one in S2; the route projector consumes Constraint events. |
| F9 MD | S3/S4 seam: readiness (S3) needs the inspection create-and-link that sits in S4; creating a quality.Inspection under route.traveler.create may skip the inspection plan word. Move create-and-link into S3 and check the actor's plan word. |
| F10 MD | H1 to H3 change the AWP progress engine; the cross-module source and the recompute trigger are not in the tree (fails 01-tiers §6 items 2 and 5). Builder piece S5 for the source interface, plus 1 t for parity. |
| F11 MD | ADR-0031 d14: TIGHTENING_COMMANDS is a closed list (owner decision 4) and d12/d16 queue HoldStep. Add an ADR-0031 amendment as a human gate; defer, since RT-1 is online only. |
| F12 MD | d6 format: keys accepted but not enforced (labour, material, tools, documents) give false assurance. Publish refuses any key whose increment is not built, as it does for fine words; freeze the grammar, turn keys on per increment. |
| F13 MD | §4/§5 gates: no Sec subset per increment, no commit range; Sec-5 export (d26 completion rows) is in no increment; "route allows" has no approver. RT-1 = Sec-2, 3, 4, 6 over <trunk before RT-1>..<RT-1 head>; schedule or cut the export; MCP allow lines need an owner APPROVALS line. |
| F14 MD | No wave table, and RT-1 shares the 3 slots with the VP2 close, MOD-3, the SMS pilot and MCPREAD. W1 S1 and S2, W2 S3, W3 S4, S5 and the web batch, W4 QR and demo; start after the VP2 close, at most 2 RT slots. |
| F15 MD | RT-2 split: crew, Missed, reassign and reliability need neither external accounts nor the channel. RT-2a right after RT-1; RT-2b (party, nested, text) after the external-accounts ADR and the ADR-0037 build. |
| F16 MD | RT-1 party: the client hold names a "client" attending role but no client accounts exist. State that an internal account records the hold for the client; the party role is stored with no party reader; Sec-1 is out of RT-1. |
| F17 LO | ADR-0037 d8 vs d18: a party supervisor's accept binds a company yet d18 makes it tier A. A person's accept stays tier A; a party's accept is tier B (link). |
| F18 LO | Baseline: the fold-in hits three MCP tools (list_work_orders, get_work_order, propose_week_commitment), the web route pair, CREATE_UI rows and the I4, I5, VP1 demos. List them in §4. The break merges once, with the orchestrator's baseline re-cut at a tranche release; RT-1 only adds paths. |
| F19 LO | Rename: DomainRouting is the only non-cosmetic item (schema key, 4 fixtures, domains.py, json_schema; no event or baseline entry). schema/** cannot be a ticket: a separate schema-labelled piece outside RT-1, in parallel; the docs as 1 lite ticket. |
| F20 LO | ADR-0029: "no delegation policy may name" needs a never-delegable list in the ADR-0029 build: add it to the row 9 brief and have a test walk both the proposable and the delegable lists. |
| COST | RT-1 after the cuts: 5 pieces + 5 tickets, about 5 rounds, 1 security review. Fold-in: 2 pieces + 6 tickets, about 3 rounds. Rename: 1 piece + 1 ticket. Dearest items: S3 (handlers and readiness; drop waive, add/void, reconfigure), S4 (walks; walk only the RT-1 surfaces), the fold-in (split, after RT-2a, one baseline break). |
| OK | Sound: the word boundaries, Route as a versioned package file, steps as a rebuildable projection, facts vs acts aligned with ADR-0031 d10, agents never confirm, RT-1 is additive, ADR-0016 hidden equals missing kept, outside-party reading waits for its own ADR. |

## 1. Increments
Sizes: S = builder piece, H = ticket; one point is about one ticket (field-channel convention), S about 0.75.

**RT-1 thin slice: a concrete pour in Controlled, self-perform, web and QR (4 S + 10 H, about 6.5 points).**
| # | Piece | Content | Gate |
|---|---|---|---|
| S1 | Route format | File format of ADR-0040 d4 to d8, loader, publish checks (acyclic order, closed keys, `when` grammar reused from `tl_core/forms/rules.py`, refuse fine words until row 9), one route file `co.acme.routes@1.0.0` `concrete-pour` v1: formwork, rebar, embeds (any order), client hold (gate, linked inspection), pour (quantity m3, form evidence), cure | format freeze; schema package |
| S2 | Schema `route` and `assign` | `route.Traveler`, `cur_route_traveler_step`, events of d12, `assign.Assignment` minimal (person only; Offered, Accepted, Declined, Done, Confirmed, Cancelled), workflow files, access words, offline classes, numbering `TRV`, `ASG` | schema merge; record types; access words |
| S3 | Handlers and projector | create with configuration record (d7), record step (fact), confirm (never the doer, ledger check), hold, waive, add or void step, readiness (d11) incl. constraints and the linked inspection's verified accept | security review |
| S4 | Confidentiality and links | subject rows for both types; inspection created and linked when the gate step is configured; five-reader walks on every new route, tool, QR card and feed card (L-P1-I7A-15, L-P1-I6-6) | confidentiality |
| H1-H3 | Credit | traveler as a progress source of `awp.IwpProgress` (confirmed steps only); fallback to rules of credit untouched; parity on both adapters | |
| H4-H6 | Web | traveler page (steps, states, evidence via the step's form), **my work today** (assignments of the signed-in person), offer, accept, done, confirm pages | |
| H7 | QR | `ScanCardProvider` for traveler and assignment: next ready step, no state on labels (ADR-0030 d8) | |
| H8-H9 | CLI and MCP reads | `tl traveler`, `tl assign`; read tools; propose tools of ADR-0040 d17 (closed by default) | route allows |
| H10 | Demo and seed | `dev/demos/P2-RT1.sh`: pour route, traveler on a scope item, offer, accept, record by QR, hold inspection accepted and verified, confirm, IWP earned % moves; generator section | |

**RT-2 assignment to others, text replies, missed and reliability (2 S + 6 H, about 3.5 points; waits on external accounts and the pilot's ADR-0037 build).**
Crew record (members by date) and `crew` assignee; party assignee accepted by the party's signed-in supervisor;
Countered, On the way, On site, Missed, reassign with `reassigned_from`; reliability and weekly PPC from kept promises;
text codes of ADR-0040 d18 tier A, tier B links; nested assignments hidden from all but the owning party.

**RT-3 weld route, Strict, lot genealogy, ITP (3 S + 8 H, about 5 points; waits on row 6 engine and piping pack).**
Weld route in the piping pack; Strict dial (predecessors, operator and time on and off); `material` lot recording and
the genealogy walk (weld, filler lot, welder, procedure, radiograph); `labour` qualification check on world time;
`on_reject` repair steps; ITP generation and a generated rules-of-credit edition; earned against actual hours.

**Fold-in (1 S + 5 H, about 3 points; after REQ-1 merges, before RT-2).**
| Changes | Stays |
|---|---|
| `requisitions.WorkOrder`, its workflow, `WO` numbering, `/work-orders` routes, `tl wo`, web `pages/work_orders.py`, TUI `work_order_text.py` removed; approval opens an Assignment with the requisition as its line | Requisition record, raise, edit, approve, reject, cancel, fulfil (REQ-1), its workflows and the propose tool |
| `requisitions.schedule/assign/start/complete/close` become `assign.*`; the start constraint guard moves to On the way | `no_open_blocking_constraints` phase `start` |
| `awp.WeekCommitment` and `foreman` text removed; commitments are week-window Assignments; `propose_week_commitment` becomes the offer proposal | `awp.WeeklyPlan`, close, PPC, miss reasons (code list) |
| CWP `assigned_party` and the work order `assigned_to` free text become references | |

Rename (section 3): about 1 H for code and docs; the `DomainRouting` key is 1 H inside a schema-gated piece.

**Total about 18.5 points** (RT-1 6.5, fold-in 3, RT-2 3.5, RT-3 5, rename 0.5). The tranche reserve (about 5,
`tranche-2026-12-08.md`) is already held for the web and security rounds, so none of this fits in it. RT-1 and the
fold-in (about 9.5) take the place of row 4's withdrawn workflow-engine slice and are Phase 2 work beside the SMS
pilot; RT-2 and RT-3 are Phase 3 and replace Phase 3 I3 and I4 as written (piping states become routes). The
orchestrator rechecks the sizes at the plan check.

## 2. Order against the roadmap
1. ADR-0040 and this plan: plan check, then owner acceptance (row 4a).
2. SMS pilot (ADR-0035 to 0039, notices first, F2 loop) runs in parallel; it needs no route.
3. RT-1 (row 4 first slice). REQ-1 (row 3) merges before the fold-in, which touches the same module.
4. Fold-in, then RT-2 once the pilot's replies (ADR-0037) and the external-accounts design exist.
5. Row 5 quality: Issue engine (NCR) is independent; rework links to an NCR when it exists; no ITP template.
6. Row 6 design after RT-1, re-cut around routes; RT-3 on its piping pack.
7. Row 9: the fine-word ADR, designed with ADR-0029 as one grant model; the `sign` slot is ready from S1.

## 3. Message-routing rename inventory (nothing renamed yet)
Checked at `51ba75064`. No setting key, event type, API path, MCP tool or OpenAPI baseline entry contains "routing".
| File | Kind | Rename | Touches |
|---|---|---|---|
| `schema/modules/correspondence/domain.yaml` (`DomainRouting`, attribute `routing`) | schema key | to `DomainMessageRouting`, `message_routing` | schema gate, `just gen` (generated `json_schema/correspondence.domain.schema.json`); no event, pin or baseline |
| `schema/fixtures/correspondence/domains/{general,technical,commercial,document-control}.yaml` (`routing:`) | schema key (fixture data) | follows the key | schema gate |
| `packages/tl-modules/correspondence/src/tl_mod_correspondence/domains.py:5,10,132,170` | code name | `DomainMessageRouting`, field `message_routing` | code; tests `test_domains.py:77,135` |
| `docs/adr/0028-insight-providers-routing-telemetry.md` (title, d2 "router") | doc | "message-routing" for the request router; file name kept (cited by P2-INS, roadmaps) | cosmetic; router code not built, future name `message_router` |
| `docs/build-spec/specs/insights-and-activity.md:4` | doc | "router" to "message router" | cosmetic |
| `docs/adr/0038-outbound-notices-minimal.md:32,60` | doc | "before any message-routing" | cosmetic (proposed ADR) |
| `docs/build-spec/specs/field-channel.md:126` (ADR-H4 "Outbound routing") | doc | "Outbound message-routing" | cosmetic |
| `docs/modules/correspondence/README.md:65` ("Routing roles") | doc | "Message-routing roles" | cosmetic |
| `docs/build-spec/roadmap-2026-11-07.md:113`, `07-phase1-plan.md:176` | doc (history) | leave; superseded plans | none |
| `docs/brief-v0.4.md:839,892,925` | doc (brief) | humans only; flag to the owner | none by agents |
| `docs/build-spec/specs/route-memo.md`, `dispatch-memo.md` | doc (memo) | leave; they record the clash | none |
| `packages/tl-tui/src/tl_tui/app.py:3,985`, `tests/test_app_shell.py:1` ("message routing" of UI events) | code comment | different meaning (UI event delivery); reword to "UI event handling" to avoid a false hit | cosmetic |
| `packages/tl-core/src/tl_core/projection/types.py:24` (events to projectors) | code comment | different meaning; leave | none |
| `docs/adr/0001-*.md:29`, `02-task-protocol.md:104` (work to tiers) | doc | process meaning; leave | none |
| Pipe "routing" and "re-routing" in correspondence test data, seed, tour, generated samples | domain text | construction word; leave | none |
| `fastapi.routing`, `starlette.routing` imports | library | never | none |

## 4. Human gates (owner, each with an APPROVALS line)
ADR-0040 acceptance; route format freeze (S1); schema merges of `route`, `assign`, the requisitions and awp reshape and
the `DomainRouting` key; the two new record types; access words; confidentiality subject rows and walks; the OpenAPI
baseline break (`/work-orders`, `/awp/weeks`) and the MCP tool rename; the rules-of-credit edition generated from a
route (schema package pin, RT-3); external accounts and party visibility (own ADR, before RT-2); the SMS provider
(ADR-0039) and spend cap before any text reply; the security review below.

## 5. Security rows (one review per increment)
| Row | Check |
|---|---|
| Sec-1 Assignments to outside parties | a party reads only its assignments and inspections; step copies carry no other party's names, steps or values; nested ones hidden from the CM; five readers plus a party reader; hidden equals missing on routes, tools, QR, feed, export |
| Sec-2 Signing words | confirm refuses the doer and the assignee from ledger facts, never the body (L-P1-SEC1-1); waive, lift, confirm and inspection verify are not proposable, not delegable, not queueable, tier B or C only |
| Sec-3 Agent proposals | agent viewer at the lowest class; a traveler an agent creates takes its subject's class; proposals counted in the queue cap; jobs never resolve text as the system (L-P1-I7A-17) |
| Sec-4 New record types on generic commands | generic link, file and pset commands check the module types (L-P1-I1-8) |
| Sec-5 Completion export | CLI controller act, class filter, formula cells quoted, no HTTP or MCP route (ADR-0019 d8) |
| Sec-6 Late facts | device clock never makes work more permitted; late window enforced; acts refused when the target moved |

Learnings for supervisors: L-P1-I1-8, L-P1-I7A-15, L-P1-I7A-17, L-P1-I6-6, L-P1-SEC1-1, L-P1-UX-1 (pins on
renamed words), L-P2-I1-1.

## 6. Open owner questions (defaults apply if unanswered)
| # | Question | Default |
|---|---|---|
| RQ1 | The pour traveler's subject: an AWP scope item, or the IWP? | One traveler per scope item of commodity `concrete` |
| RQ2 | Who confirms in RT-1 self-perform? | Any project controller holding `assign.confirm` who is neither the doer nor the assignee |
| RQ3 | Pull the external-accounts design forward so RT-2 can assign to subcontractors? | Yes, as its own ADR after RT-1; until then no party assignment is offered |
| RQ4 | May a person (not a job) be the only way an assignment becomes Missed? | Yes; the list shows overdue lines, no automatic Missed |
| RQ5 | Rename the brief's "routing" (§ domain layer) to message-routing in the next brief edition? | Yes, by the owner; agents cite it as is |
