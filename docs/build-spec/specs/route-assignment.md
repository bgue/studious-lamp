# Route and Assignment: build plan (roadmap rows 4 and 4a)

Purpose: the increments, order, gates and sizes that build ADR-0040 (`docs/adr/0040-route-step-traveler-assignment.md`).
Status: proposed, design only; revised 2026-12-13 to answer the plan check below. Owner decisions of 2026-12-13 are taken; no code here.

## Plan check
4 PLANCHK docs/build-spec/specs/route-assignment.md (planner-tier pass, 2026-12-13; answered in this revision)
| F1 HI | §1 sizes: "one point is about one ticket" but 4 S + 10 H is counted 6.5. By the punch calibration (2 S + 6 H = 3 to 4 points) RT-1 is about 9 to 10 and the fold-in about 5 (WorkOrder in 86 .py files, WeekCommitment in 18, three demos, seed, tour); total about 26 to 28, not 18.5. Restate the convention and resize. -> done: §1 convention line and every increment's points; total about 28 |
| F2 HI | §2 order: the fold-in needs On the way (start guard), a crew assignee (week commitments) and a party assignee (work order assigned_to), all RT-2 states, yet it sits before RT-2. Move it after RT-2a; split it into a work-order piece and a week-commitment piece. -> done: §1 fold-in (FI-WO, FI-WK), §2 item 5, ADR d24, d25 |
| F3 HI | RT-1 goes past the exit demo: propose tools (H9), MCP reads, waive, add/void step, Declined. Cut. RT-1 = S1 to S4, credit piece, web 2 t, QR 1 t, CLI read 1 t, demo 1 t. -> done: §1 RT-1 table; cut items moved to RT-2a; ADR d12, d17 |
| F4 MD | Cheapest increment that still exercises the Assignment: RT-1 as cut, Assignment for a person only (Offered, Accepted, Done, Confirmed, Cancelled), online only, on the web form fill already built (pages/forms.py). -> done: §1 S2, S3, t1-t2; ADR d22 |
| F5 HI | d12/d23 doer check: `actor` is outside the event hash (hashing.py:26-49, ADR-0026); an accepted proposal records actor = the accepting person. The server stamps the session account and the proposal source into the Step.Recorded payload; the doer is every recorder of the attempt. -> done: ADR d12 (`recorded_by`, `proposal`), d23 (doer set), OQ1; §6 RQ6 |
| F6 MD | d23 cross-stream confirm: one unit of work is sound (the writer lock serialises it, the chain is per scope). A per-traveler expected_version would refuse whenever a corroborating fact arrives: carry the fact event ids the confirmer saw; refuse on a new disagreeing fact, a held or void step, a hidden traveler (answered as missing) or another project. -> done: ADR d23 "what the confirmer saw"; §1 S3 |
| F7 MD | `assign.confirm` writes Step.Confirmed and bypasses `route.step.confirm`: require both words or state in access-words.yaml that one implies the other; add a walk test. -> done: both words required; ADR d23; §1 S2 (access-words.yaml note), S4 (walk) |
| F8 MD | ADR-0024 seam: constraints/errors.py:29 refuses a phase no guard of the subject's workflow names; the Traveler workflow (Open, Complete, Closed, Void) has no `start` guard. Add one in S2; the route projector consumes Constraint events. -> done: ADR d9 (In progress with the `start` guard); §1 S2, S3 |
| F9 MD | S3/S4 seam: readiness (S3) needs the inspection create-and-link that sits in S4; creating a quality.Inspection under route.traveler.create may skip the inspection plan word. Move create-and-link into S3 and check the actor's plan word. -> done: ADR d11; §1 S3 |
| F10 MD | H1 to H3 change the AWP progress engine; the cross-module source and the recompute trigger are not in the tree (fails 01-tiers §6 items 2 and 5). Builder piece S5 for the source interface, plus 1 t for parity. -> done: §1 S5 (interface, traveler source and parity in one piece); ADR d20 |
| F11 MD | ADR-0031 d14: TIGHTENING_COMMANDS is a closed list (owner decision 4) and d12/d16 queue HoldStep. Add an ADR-0031 amendment as a human gate; defer, since RT-1 is online only. -> done: ADR d12, d16; §4 gate (deferred) |
| F12 MD | d6 format: keys accepted but not enforced (labour, material, tools, documents) give false assurance. Publish refuses any key whose increment is not built, as it does for fine words; freeze the grammar, turn keys on per increment. -> done: ADR d6; §1 S1 |
| F13 MD | §4/§5 gates: no Sec subset per increment, no commit range; Sec-5 export (d26 completion rows) is in no increment; "route allows" has no approver. RT-1 = Sec-2, 3, 4, 6 over <trunk before RT-1>..<RT-1 head>; schedule or cut the export; MCP allow lines need an owner APPROVALS line. -> done: §5 subset table; export in RT-3 (ADR d26); §4 MCP allow line gate |
| F14 MD | No wave table, and RT-1 shares the 3 slots with the VP2 close, MOD-3, the SMS pilot and MCPREAD. W1 S1 and S2, W2 S3, W3 S4, S5 and the web batch, W4 QR and demo; start after the VP2 close, at most 2 RT slots. -> done: §2 wave table and start condition |
| F15 MD | RT-2 split: crew, Missed, reassign and reliability need neither external accounts nor the channel. RT-2a right after RT-1; RT-2b (party, nested, text) after the external-accounts ADR and the ADR-0037 build. -> done: §1 RT-2a, RT-2b; §2; ADR d22 |
| F16 MD | RT-1 party: the client hold names a "client" attending role but no client accounts exist. State that an internal account records the hold for the client; the party role is stored with no party reader; Sec-1 is out of RT-1. -> done: ADR d23, d27; §1 S1, t5; §5 |
| F17 LO | ADR-0037 d8 vs d18: a party supervisor's accept binds a company yet d18 makes it tier A. A person's accept stays tier A; a party's accept is tier B (link). -> done: ADR d18 |
| F18 LO | Baseline: the fold-in hits three MCP tools (list_work_orders, get_work_order, propose_week_commitment), the web route pair, CREATE_UI rows and the I4, I5, VP1 demos. List them in §4. The break merges once, with the orchestrator's baseline re-cut at a tranche release; RT-1 only adds paths. -> done: §4 affected-surface list |
| F19 LO | Rename: DomainRouting is the only non-cosmetic item (schema key, 4 fixtures, domains.py, json_schema; no event or baseline entry). schema/** cannot be a ticket: a separate schema-labelled piece outside RT-1, in parallel; the docs as 1 lite ticket. -> done: §1 rename row (RN-S, RN-t), §2 wave note |
| F20 LO | ADR-0029: "no delegation policy may name" needs a never-delegable list in the ADR-0029 build: add it to the row 9 brief and have a test walk both the proposable and the delegable lists. -> done: ADR d17; §2 item 8 (row 9 brief note) |
| COST | RT-1 after the cuts: 5 pieces + 5 tickets, about 5 rounds, 1 security review. Fold-in: 2 pieces + 6 tickets, about 3 rounds. Rename: 1 piece + 1 ticket. Dearest items: S3 (handlers and readiness; drop waive, add/void, reconfigure), S4 (walks; walk only the RT-1 surfaces), the fold-in (split, after RT-2a, one baseline break). -> done: §1 |
| OK | Sound: the word boundaries, Route as a versioned package file, steps as a rebuildable projection, facts vs acts aligned with ADR-0031 d10, agents never confirm, RT-1 is additive, ADR-0016 hidden equals missing kept, outside-party reading waits for its own ADR. |

## 1. Increments
Sizes: S = builder piece, t = ticket. Points follow the punch calibration (MOD-1: 2 S + 6 t took 3 to 4 points): a
piece is 1 to 2.5 points by weight (a new record type, schema or handlers weigh most), a ticket about 0.3.

**RT-1 thin slice: a concrete pour in Controlled, self-perform, web and QR, online only (5 S + 5 t, about 9.5 points, about 5 rounds).**
| # | Piece | Content | Pts | Gate |
|---|---|---|---|---|
| S1 | Route format | ADR-0040 d4 to d8: loader, publish checks (acyclic order, closed keys, `when` grammar of `tl_core/forms/rules.py`), refuse fine words and any key not built (on: `after`, `gate`, `when`, `evidence`, `inspection`, `credit`, `quantity`); route `co.acme.routes@1.0.0` `concrete-pour` v1: formwork, rebar, embeds (any order), client hold (gate, linked inspection, party role stored), pour (m3, form evidence), cure | 1.5 | format freeze; schema package |
| S2 | Schema `route`, `assign` | `route.Traveler` (Open, In progress with guard `no_open_blocking_constraints` phase `start`, Complete, Closed, Void), `cur_route_traveler_step`, the six RT-1 events of d12 with `recorded_by` and `proposal`; `assign.Assignment` person only (Offered, Accepted, Done, Confirmed, Cancelled); access words with the two-word note on `assign.confirm` and `route.step.confirm`; offline classes; numbering `TRV`, `ASG` | 2 | schema merge; record types; access words |
| S3 | Handlers, projector | create with configuration (d7) and the gate inspection created and linked (needs `quality.inspection.plan`); record step (fact, server stamp); confirm (doer set, seen fact ids, refusal list of d23, both words); refuse; hold; lift; assignment offer, accept, done, confirm, cancel; readiness (d11) from order, inspections and Constraint events. No waive, add/void, reconfigure | 2.5 | security review |
| S4 | Confidentiality | subject rows for both types; five-reader walks on the RT-1 surfaces only (web pages, QR cards, CLI reads, feed cards; L-P1-I7A-15, L-P1-I6-6); two-word walk | 1 | confidentiality |
| S5 | Credit | progress-source interface in `awp` (registration, recompute on a confirmed fact); traveler as a source of `awp.IwpProgress` (confirmed steps only); rules of credit untouched as fallback; parity on both adapters | 1 | |
| t1-t2 | Web | traveler page (steps, states, evidence via the step's form on `pages/forms.py`); **my work today**; offer, accept, done, confirm pages | 0.6 | |
| t3 | QR | `ScanCardProvider` for traveler and assignment: next ready step, no state on labels (ADR-0030 d8) | 0.3 | |
| t4 | CLI reads | `tl traveler`, `tl assign` (read only) | 0.3 | |
| t5 | Demo, seed | `dev/demos/P2-RT1.sh`: pour route, traveler on a scope item, offer, accept, record by QR, an internal account records the client's hold accepted and verified, confirm, IWP earned % moves; generator section | 0.3 | |

**RT-2a crew, more states, route acts, agents (2 S + 5 t, about 4; needs no external account or channel).** Crew record
(members by date), `crew` assignee; Declined, Countered, On the way, On site, Missed, reassign with `reassigned_from`;
`party` assignee as a reference, accept recorded by an internal account; reliability and weekly PPC; waive, add or void
step, reconfigure, location (keys turned on in S1's checks); MCP reads (after MCPREAD) and the propose tools of d17.

**RT-2b party sign-in, nested, text (1 S + 4 t, about 2.5; after the external-accounts ADR and the ADR-0037 build).**
A party's signed-in supervisor accepts; nested assignments hidden from all but the owning party; text codes of d18
(a person's accept tier A, a party's accept tier B).

**RT-3 weld route, Strict, lot genealogy, ITP, export (3 S + 7 t, about 6; waits on row 6 engine and piping pack).**
Weld route in the piping pack; Strict dial; `material`, `labour`, `tools`, `documents`, `on_reject` turned on; lot
genealogy walk; qualification check on world time; ITP generation and a generated rules-of-credit edition; earned
against actual hours; completion rows and the CSV export of d26 (1 t).

**Fold-in (2 S + 6 t, about 5; after RT-2a and REQ-1; one baseline break).**
| Piece | Changes | Stays |
|---|---|---|
| FI-WO (1 S + 3 t, 2.5) | `requisitions.WorkOrder`, workflow, `WO` numbering, `/work-orders` routes, `tl wo`, `pages/work_orders.py`, TUI `work_order_text.py` removed; approval opens an Assignment with the requisition as its line; `requisitions.schedule/assign/start/complete/close` become `assign.*`; the start guard moves to On the way; `assigned_to` becomes a reference | Requisition raise, edit, approve, reject, cancel, fulfil (REQ-1), workflows, propose tool; guard `no_open_blocking_constraints` phase `start` |
| FI-WK (1 S + 3 t, 2.5) | `awp.WeekCommitment` and `foreman` text removed; commitments are week-window Assignments (person or crew); `propose_week_commitment` becomes the offer proposal; CWP `assigned_party` a reference | `awp.WeeklyPlan`, close, PPC, miss reasons |

**Rename (1 S + 1 t, about 1; outside RT-1, in parallel).** RN-S: the `DomainRouting` key, its 4 fixtures, `domains.py`
and `just gen`, a schema-labelled piece. RN-t: the docs and comments of section 3, one lite ticket.

**Total about 28 points** (RT-1 9.5, rename 1, RT-2a 4, fold-in 5, RT-2b 2.5, RT-3 6; the plan check's range was 26
to 28). The tranche reserve (about 5, `tranche-2026-12-08.md`) is held for the web and security rounds, so none of
this fits in it. RT-1 and the rename (about 10.5) take the place of row 4's withdrawn workflow-engine slice in Phase 2;
RT-2a and the fold-in (about 9) follow in the next tranche; RT-2b and RT-3 are Phase 3 and replace Phase 3 I3 and I4.

## 2. Order and waves
1. ADR-0040 and this plan: plan check (answered here), then owner acceptance (row 4a).
2. SMS pilot (ADR-0035 to 0039) runs in parallel; it needs no route.
3. RT-1 starts after the P2-VP2 close, MOD-3 and P2-MCPREAD, using at most 2 of the 3 slots:

| Wave | RT slot A | RT slot B |
|---|---|---|
| W1 | S1 route format | S2 schema (drafted against S1's frozen grammar) |
| W2 | S3 handlers and projector | (free; RN-S may take it) |
| W3 | S4 confidentiality | S5 credit, then t1-t2 web |
| W4 | t3 QR, t4 CLI reads | t5 demo and seed; security review |

4. RT-2a right after RT-1. REQ-1 (row 3) merges before the fold-in.
5. Fold-in after RT-2a: FI-WO then FI-WK, one OpenAPI baseline re-cut by the orchestrator at a tranche release.
6. RT-2b once the external-accounts ADR and the pilot's ADR-0037 build exist.
7. Row 5 quality: Issue engine (NCR) independent; rework links to an NCR when it exists; no ITP template. Row 6
   design after RT-1, re-cut around routes; RT-3 on its piping pack.
8. Row 9: the fine-word ADR, designed with ADR-0029 as one grant model; the `sign` slot is ready from S1. Brief note:
   the ADR-0029 build states a never-delegable list (`delegation: excluded`) holding the signing words of ADR-0040
   d17, and a test walks both the proposable and the delegable lists.

## 3. Message-routing rename inventory (nothing renamed yet)
Checked at `51ba75064`. No setting key, event type, API path, MCP tool or OpenAPI baseline entry contains "routing".
| File | Kind | Rename | Touches |
|---|---|---|---|
| `schema/modules/correspondence/domain.yaml` (`DomainRouting`, attribute `routing`) | schema key | to `DomainMessageRouting`, `message_routing` | RN-S: schema gate, `just gen` (`json_schema/correspondence.domain.schema.json`); no event, pin or baseline |
| `schema/fixtures/correspondence/domains/{general,technical,commercial,document-control}.yaml` (`routing:`) | schema key (fixture data) | follows the key | RN-S |
| `packages/tl-modules/correspondence/src/tl_mod_correspondence/domains.py:5,10,132,170` | code name | `DomainMessageRouting`, field `message_routing` | RN-S; tests `test_domains.py:77,135` |
| `docs/adr/0028-insight-providers-routing-telemetry.md` (title, d2 "router") | doc | "message-routing" for the request router; file name kept | RN-t; router not built, future name `message_router` |
| `docs/build-spec/specs/insights-and-activity.md:4`, `docs/adr/0038-outbound-notices-minimal.md:32,60`, `docs/build-spec/specs/field-channel.md:126`, `docs/modules/correspondence/README.md:65` | doc | "message router", "message-routing" | RN-t, cosmetic |
| `packages/tl-tui/src/tl_tui/app.py:3,985`, `tests/test_app_shell.py:1` (UI events) | code comment | "UI event handling" | RN-t, cosmetic |
| `roadmap-2026-11-07.md:113`, `07-phase1-plan.md:176`, the two memos, `projection/types.py:24`, `0001-*.md:29`, `02-task-protocol.md:104`, pipe "routing" in test data, `fastapi.routing` | history, other meanings, library | leave | none |
| `docs/brief-v0.4.md:839,892,925` | brief | humans only; flag to the owner (RQ5) | none by agents |

## 4. Human gates (owner, each with an APPROVALS line)
ADR-0040 acceptance; route format freeze (S1); schema merges of `route`, `assign`, the requisitions and awp reshape and
the `DomainRouting` key (RN-S); the two new record types; access words; confidentiality subject rows and walks; the
MCP allow lines of any route or assign tool (RT-2a); the rules-of-credit edition generated from a route (RT-3); the
ADR-0031 amendment that adds `HoldStep` to `TIGHTENING_COMMANDS` (deferred until the outbox); external accounts and
party visibility (own ADR, before RT-2b); the SMS provider (ADR-0039) and spend cap before any text reply; the
security review of each increment (section 5); the fold-in's single OpenAPI baseline break. RT-1 only adds paths.
Surfaces the fold-in breaks: MCP tools `list_work_orders`, `get_work_order`, `propose_week_commitment`; web routes
`/p/{project}/work-orders` and the API `/projects/{project}/work-orders*` and `/awp/weeks*`; the `CREATE_UI` rows in
`tl_tui/create_ui.py` that reach work orders or week commitments; demos `dev/demos/P2-I4.sh` (`p2_i4_demo.py`),
`P2-I5.sh`, `P2-VP1.sh`; seed and tour.

## 5. Security rows (one review per increment, over `<trunk before it>..<its head>`)
| Row | Check |
|---|---|
| Sec-1 Assignments to outside parties | a party reads only its assignments and inspections; step copies carry no other party's names, steps or values; nested ones hidden from the CM; five readers plus a party reader; hidden equals missing on routes, tools, QR, feed, export |
| Sec-2 Signing words | confirm refuses every account of the doer set (payload stamp, proposer, channel sender) and the assignee, from the ledger, never the body (L-P1-SEC1-1); seen fact ids and refusal list; both words; waive, lift, confirm, inspection verify not proposable, `delegation: excluded`, not queueable, tier B or C only |
| Sec-3 Agent proposals | agent viewer at the lowest class; a traveler an agent creates takes its subject's class; proposals counted in the queue cap; jobs never resolve text as the system (L-P1-I7A-17) |
| Sec-4 New record types on generic commands | generic link, file and pset commands check the module types (L-P1-I1-8) |
| Sec-5 Completion export | CLI controller act, class filter, formula cells quoted, no HTTP or MCP route (ADR-0019 d8) |
| Sec-6 Late facts | device clock never makes work more permitted; late window enforced; acts refused when the target moved |
Subsets: RT-1 Sec-2, 3, 4, 6 (Sec-1 out: no party reader); RT-2a Sec-2, 3, 6; fold-in Sec-3, 4; RT-2b Sec-1, 2, 3;
RT-3 Sec-2, 4, 5, 6; rename none.

Learnings for supervisors: L-P1-I1-8, L-P1-I7A-15, L-P1-I7A-17, L-P1-I6-6, L-P1-SEC1-1, L-P1-UX-1 (pins on
renamed words), L-P2-I1-1.

## 6. Open owner questions (defaults apply if unanswered)
| # | Question | Default |
|---|---|---|
| RQ1 | The pour traveler's subject: an AWP scope item, or the IWP? | One traveler per scope item of commodity `concrete` |
| RQ2 | Who confirms in RT-1 self-perform? | A project controller holding `assign.confirm` and `route.step.confirm` who is neither in the doer set nor the assignee |
| RQ3 | Pull the external-accounts design forward so parties can sign in (RT-2b)? | Yes, as its own ADR after RT-1; until then a party assignee's accept is recorded by an internal account (RT-2a) |
| RQ4 | May a person (not a job) be the only way an assignment becomes Missed? | Yes; the list shows overdue lines, no automatic Missed |
| RQ5 | Rename the brief's "routing" (§ domain layer) to message-routing in the next brief edition? | Yes, by the owner; agents cite it as is |
| RQ6 | Cover the envelope `actor` by the event hash (ADR-0040 OQ1, the ADR-0026 d7 hash v2 coverage question)? | No change here; the doer check reads the payload stamp; hash v2 covers `actor` when built |
