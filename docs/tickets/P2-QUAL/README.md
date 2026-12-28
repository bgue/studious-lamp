# P2-QUAL — Quality: one Issue engine on Routes, punch folded in, calibration, ITP views

Status: re-planned (2026-12-27), see "Re-plan r2". Process: `docs/build-spec/process-v3.md` (demo first, units not tickets).
Design: `docs/build-spec/module-designs/quality-issue-engine.md`. Contracts: ADR-0050 and ADR-0051 (accepted,
2026-12-20). Roadmap row 5. Plan check: GO AFTER FIXES, answered below.

## Re-plan r2 (2026-12-27)
Binding: `PLANCHECK-r2.md` (findings, rulings O1 to O5, order). Where it or this section differs from anything below, it wins. Board and gates: `STATE.md`.
Proposed ADR lines: `ADR-AMENDMENTS.md` (not applied). Specs: `Q1-route-sign.md`, `Q2-issue-register.md`, `G1-gate-follows-reinspection.md`,
`t2-quality-routes.md` (files in `provided/`), `G2-gate-last-step.md`, `G3-checklist-code.md`, `Q3a-void-hold-propose.md`, `Q3b-issue-step-acts.md`,
`Q4-demo-review.md`. Order from 2026-12-28: G3 beside Q3a, then Q3b, Q4 with the security review, U4a, U4b.

| Item (of the tables below) | r2 |
|---|---|
| U0a, U0b, U2a, U2c, t1 | merged |
| U1a | being built; as built: `RaiseIssue` is `excluded:reserved`, `punch` is not raisable |
| U1b | replaced by Q2 (kit register); `open_issues`, `itp_compliance` parked (P2-COMPLETIONS); impact dropped |
| U2b | replaced by Q1 (sign, blocker seam, waive rule, log filter), Q3 (issue acts, VoidIssue, CAR blocker); `addresses`, `escalated_from`, `from_issue_id` dropped; `LinkAffected` parked |
| U3a, U3c, U3d, t7 (punch route), t8 (punch fold) | parked until after the owner's viewer work (O1) |
| U4 | U4a instruments on the kit, U4b block rule and CAL issue, after Q4; impact dropped |
| t3, t11, t13, t14, t15, report rows of t16 | dropped (the kit gives them) |
| t5 | folded into t2 (forms travel in the package) |
| U6-T6 (issue QR card), t10 (`itp_of` move), `propose_issue` | QR card and `itp_of` are tickets after Q4; `propose_issue` moved into Q3 |
| t4, t6, t9, t12, t17 | after Q4 and U4, rewritten then |
| G1 | new: a gate step follows the newest reinspection (fault in weld and pour travelers) |

Security rows of the plan check, placed: waive past a sign step or a blocker, Q1; assignment and scan code on an issue without a subject, Q1; blocker text under
a restricted root, Q1 (seam) and Q3 (real); link from an issue to a hidden record and its history, Q2; full `kit_tests` on Issue, Q2; evidence picker, Q3;
pending proposal under a root that turns restricted, Q3.

Findings checked against the code of U1a. F1 to F9, F11, F14, F15 hold. Refinements:
- F1: recovery exists today only by `VoidTraveler` and a new traveler, which loses the confirmed steps.
- F3: prospective (no route can carry `sign` yet). ADR-0051 d3 says no awp word qualifies, but `awp.iwp.signoff` is a controller word: Q1 refuses awp routes by name.
- F13: not re-counted exactly; the conclusion holds.

Seen while checking, outside these specs (default: one later ticket each, not in this increment):
- A cancelled first gate inspection is also a dead end (`ReinspectInspection` takes only a Done or Verified one).
- `ScheduleInspection` takes any published checklist, not the one the route step names, on first inspections and reinspections.
- `VerifyInspection` neither completes a traveler nor recomputes credit: a route that ends in a gate never completes.
- CAR "someone other than the owner signs effectiveness" is an instruction only; the engine knows the doer, not the owner.

## Re-plan r1 (2026-12-24)
Where this section and the text below differ, this section holds. Board: `STATE.md`.

- Branch: `p2/qual` is cut from `p2/register` @`10fc4acf0`, not from trunk. It reaches trunk after the register does.
- HSQL-S1: merged in that base. Spare measured by `dev/tools/hidden_sql_headroom.py`: **1,403 bytes** (about 1,223
  after register S3). An Issue row is about 1 KB, so U1a measures again first. `test_the_alias_saving_keeps_headroom`
  is already red on the base (register Q15).
- ADR-0050 and ADR-0051 are accepted (2026-12-20). Start order: U0a, then register S3 and S4; U0b and t1 alongside,
  except that U0b, U2a and register S3 and S4 all edit the route module and never run at the same time.
- The module kit (ADR-0046) post-dates this plan. "Kit" rows below hold only if the U1a spec confirms that the
  hand-written quality module can carry a `kit.yaml`; otherwise they stay as written.
- Owner gates are pending. No agent approves one.

| Item | Verdict | What changes | Owner gate |
|---|---|---|---|
| U0 | split | U0a (d1, d2: `U0-route-subjects.md`), then U0b (d8: `U0b-route-acts.md`) | route format, module interface, events, new word, SR1 |
| U1a | keep | Commands stay custom; declare the Issue register with the kit | schema, numbering, words, `SUBJECT_LINKS`, headroom |
| U1b | shrink | Kit gives list, detail, export, filters; `open_issues`, `itp_compliance`, impact fields stay hand-written | impact word |
| U2a | keep | Needs U0b | sign word, module interface |
| U2b | keep | | SR2 |
| U3a | keep | Stage only; removing six `PunchItem.*` events needs the owner's `just compat-update` | schema break, words, row swap |
| U3c | keep | `/punch` bodies are not the kit's fixed addresses | MCP allow lines |
| U3d | split | qr, testkit, `photo_window` stay. models `xref_locator` and fragment target **wait for the owner's viewer work**, so the U3 stage cannot merge (question Q1) | yes |
| U4 | shrink | Instrument register by kit; calibrate and fail stay custom | record type, `block_mode` |
| U6-T6 | keep | | SR3 |
| t1 | shrink | `record_id` only; the midnight punch test is already fixed | none |
| t2, t7 | keep | | route package publish |
| t3, t9 | shrink | Kit CLI group gives reads and verbs; only wording or missing verbs remain | none |
| t4, t6, t8, t10, t17 | keep | | none |
| t5 | keep | | forms fixtures (schema) |
| t11, t13, t15 | drop (kit) | Kit routes, client and terminal screens | none |
| t12 | shrink | ITP read route only | none |
| t14 | shrink (kit) | Only the links to the traveler pages, if the kit screens lack them | none |
| t16 | shrink | Report rows; webhook and feed rows move with U1a | none |

## Objective
A project raises an NCR, a CAR, a QSR, a deficiency, a punch item or a calibration finding as one `quality.Issue` whose
states are the steps of an adopted route; sign-offs follow the doer-never-confirms rule and the route's sign words; a
CAR blocks its NCR's close until it is closed; the punch list works as before on the new engine; instruments carry
calibration and an impact read; an ITP is a generated read of a route. Hidden issues answer as missing on every surface.

## Preconditions and start order
1. **ADR-0041 HSQL-S1 merged first** (XS piece, owner gate on that piece). On `p2/qual` the Issue row is +1 between
   U1a and U3a (spare about 1.6 KB after HSQL-S1, unverified; a row about 1 KB). Trunk sees one merge that adds the
   Issue row and removes the PunchItem row, so trunk keeps 22 rows. Every unit report prints the
   `test_hidden_sql_size` spare; the orchestrator owns the spare.
2. Then quality U0 and the technical register's U1 start in parallel (the register's U1 measures the spare first).
   The register adds no source part or subject row before quality's DONE merge reaches trunk, unless its own
   measurement shows the spare; its traveler and issue subjects are items only, never a traveler (ADR-0051 d1;
   the register's ADR-0043 d4 "item or traveler" must change, relayed by the orchestrator). Register U3 consumes U0.
3. HSQL-S2 (ADR-0041 option C) before OQ9 (assigning issue steps) is ever built.
4. P2-RT1 on trunk; ADR-0050 and ADR-0051 accepted; design owner questions OQ1 to OQ14 answered or defaulted.

## Branches
Integration branch `p2/qual`, cut from `p2/register` @`10fc4acf0`. Unit branches `p2/qual-u<n>-<slug>`, worktrees
`/home/user/wt/qual-u<n>` (prefixed ids, L-P2-MOD3-2). The punch fold uses a staging branch `p2/qual-u3` cut from
`p2/qual`: U3a to U3d merge into it, it runs the whole suite, and it merges into `p2/qual` in one step, so `p2/qual`
keeps the old punch (and the P2-PUNCH demo) until the new one is complete. Builders push after each green step; only
the orchestrator merges. The orchestrator resolves conflicts; a generated file is regenerated by the later side
(`just gen`), never hand-merged.

## Demo (`dev/demos/P2-QUAL.sh`, both adapters; clause table in the design, section 6)
1 punch walkdown; 2 inspection reject raises a deficiency and the gate inspection carries `record_id`; 3 NCR route with
`when`; 4 disposition sign word and the doer refusal; 5 NCR to CAR to closure; 6 calibration failure and impact; 7 ITP
and compliance; 8 hidden equals missing on every surface; 9 agent proposals only; 10 the report equals the list, with
no impact fields, and impacts shown to a holder of `quality.issue.impact` only.

## Pieces (builder; review full)
| Piece | What | Needs | Clauses |
|---|---|---|---|
| U0 route | ADR-0051 d1 (subject registry, a traveler never a subject), d2 (`applies_to.subtype`), d8 (`WaiveStep`, `AddStep`, `VoidTraveler`, word `route.traveler.void`); pin that RT-1 route hashes and traveler fixtures are unchanged. Consumed by the technical register | HSQL-S1 | none (route tests) |
| U1a spine | Schema `quality.Issue`, `Issue.*` events, numbering `NCR CAR QSR DEF CAL`; `RaiseIssue` (root resolution and refusals, internal traveler and gate inspections: ADR-0051 d5, d7, d10), `EditIssue`; projector (`status`, `stage`); the Issue `SUBJECT_LINKS` row; the Q9 depth test | U0 | 3 |
| U1b views | `issues`, `issue`, `issue_export`, `open_issues`, `itp_compliance`; links per viewer; impact fields for holders of `quality.issue.impact` only; the walk world the surfaces extend | U1a | 8 (CLI), 10 |
| U2a route acts | ADR-0051 d3 (`sign`, refused on awp routes), d4 (ready blocker, batched per list), d6 (assignment and QR refusals) | U0 | 4 (refusals) |
| U2b lifecycle | CAR `addresses`, escalation, `LinkAffected`, `SetIssueImpact`, `VoidIssue` (internal void), the quality ready blocker, the Disposition column through the submission's class | U1b, U2a | 4, 5 |
| U3a engine swap | Design 3.8 row U3a, on `p2/qual-u3`: quality schema, handlers, projector, punch view functions with the same shapes, row swap, words, `tl_testkit` `punch_world` | U1a, U0 (d8) | 1 |
| U3c API and MCP | `/punch` routes re-pointed, MCP issue read tools, `propose_issue` rename, proposable and delegation lists, `openapi.json` (was U6 T4) | U3a | 9 |
| U3d models, qr, testkit | models `xref_locator` and fragment target, qr types and provider, forms `photo_window`, remaining testkit users | U3a | 2 |
| U4 calibration | `quality.Instrument`, events, commands (`RecordCalibration` controller), `block_mode`, `instrument_ids`, `cur_quality_inspection_instrument`, impact read, `issue-calibration` route | U1b | 6 |
| U6-T6 QR card | Issue scan card provider (two hops: code, issue, root); traveler code refusal re-proved | stage merged | 8 (QR) |

## Tickets (cheap tier, after their interface is in the tree; the section 6 check runs when each is written)
| Ticket | What | After |
|---|---|---|
| t1 | `Inspection.Planned` `record_id` fix (handler) and the midnight punch test on a fixed clock | now (wave 1) |
| t2 | Route YAMLs `issue-ncr`, `issue-car` in `co.acme.quality-routes@1.0.0` (conformance test provided) | U0 |
| t3 | `tl issue raise|ls|show|edit` CLI | U1b |
| t4 | Generator section (issues) and demo script and driver clauses 3, 8 (CLI) | U1b |
| t5 | Forms fixtures `ncr-disposition`, `ncr-correction`, `car-*` (schema label: owner) | U1a |
| t6 | Demo driver clauses 4, 5 | U2b |
| t7 | Route YAMLs `issue-punch`, `issue-deficiency`, `issue-qsr` | U0 |
| t8 | U3b terminal: punch text, log, `d` key, create row and their tests | U3a |
| t9 | `tl instrument` CLI and driver clause 6 | U4 |
| t10 | `itp_of(route)` (pure) and `tl itp show|compliance`; driver clause 7 | U1b |
| t11 | U6 T1a API issue read routes with walk rows | stage merged |
| t12 | U6 T1b API instrument and ITP read routes with walk rows | t11 |
| t13 | U6 T2 `WebReadClient` methods and mirror count | t12 |
| t14 | U6 T3 web issue list and detail (record and confirm link to the RT-1 traveler pages) | t13 |
| t15 | U6 T5 terminal issue register and record screen (`tui-layout` skill) | U1b |
| t16 | U6 T7 `tl report quality` issue rows (no impact columns); U6 T8 webhook scenario and feed rows | stage merged |
| t17 | U7 runbook `docs/runbooks/quality-issues.md`, reference page, README and AGENTS rows, DEFERRED rows | last |

Cost, honestly: 10 pieces (at most 3 at once), 17 tickets, 7 to 8 rounds. Costliest: U3 (three pieces and a
whole-suite run on the stage), U2 (route and quality split in two), U1 (split in spine and views).

## Waves (at most three heavy agents and two heavy test runs at once)
| Wave | Pieces | Tickets | Note |
|---|---|---|---|
| 0 | HSQL-S1 (outside) | | precondition |
| 1 | U0 | t1 | register U1 runs beside it |
| 2 | U1a, U2a | t2, t7 | |
| 3 | U1b | t5 | security review SR1 over U0, U1a, U2a, U1b |
| 4 | U2b, U3a, U4 | t3, t4, t10, t15 | U3a on the stage |
| 5 | U3c, U3d | t6, t8, t9 | stage whole suite, then one merge into `p2/qual`; security review SR2 over U2b, U3a to U3d, U4 |
| 6 | U6-T6 | t11 to t14, t16 (merged one after another) | |
| 7 | | t17 | demo on both adapters; DONE security review SR3 over the whole range |

Critical path: HSQL-S1, U0, U1a, U1b, U3a (needs only U0's d8 and U1a), U3c and U3d, stage merge, t11, t13, t14, t17.
Merge order into `p2/qual`: t1, U0, t2, t7, U1a, U2a, U1b, t5, U2b, U4, t3, t4, t10, t15, stage (U3a to U3d, t8), t6,
t9, U6-T6, t11, t12, t13, t14, t16, t17. The whole suite runs detached after the stage merge, not only at DONE
(L-P2-MOD2-13, L-P2-I1-2).

## Security rows (one security review per wave that touches access or confidentiality: SR1, SR2, SR3)
| Row | What is proved | Where |
|---|---|---|
| Q1 | Hidden equals missing for issues, issue travelers, gate inspections, evidence and codes; totals after the filter; five readers on every read | U1b, every surface walk |
| Q2 | Doer never confirms an issue step; a `sign` step needs both words; one word alone is refused; internal acts need only the quality word | U2a, U2b |
| Q3 | No agent tool or delegation mark reaches confirm, refuse, waive, add, void, disposition, close, impact, calibrate or calibration failure | U2b, U3c |
| Q3b | Impact fields absent for non-holders of `quality.issue.impact`, from exports, reports, MCP, agent reads and feed | U1b, t16 |
| Q4 | Disposition text copied from a submission is read through the submission's own class per reader | U2b |
| Q5 | The punch fold keeps every punch read hidden-as-missing; the row swap reaches trunk in one merge | U3a to U3d |
| Q6 | Feed cards: `Inspection.Planned` and `Issue.*` name their record; `feed_policy: none` rows listed | t1, U1a |
| Q7 | Calibration impact lists only readable inspections; `LinkAffected` refuses a hidden record with the missing text, all or nothing | U4, U2b |
| Q8 | Web pages and the QR card take ids and actors from the server; CSRF on any POST; no record id or actor string in a page | t14, U6-T6 |
| Q9 | Depth test: every type that hangs on an issue is governed by the root; three-chains, scopes, viewpoints, submissions as `about_id`, traveler codes and assignment lines on issue travelers are refused | U1a (built), U2a, U3d, U6-T6 (extended) |

## Human gates (approver: the owner, each an APPROVALS line naming the commit range; the orchestrator never approves them)
ADR-0050 and ADR-0051; HSQL-S1 (precondition); schema merge of the quality reshape and the route format change
(`subtype`, `sign`); record types `quality.Issue`, `quality.Instrument` and the removal of `quality.PunchItem`;
numbering patterns; access words added (`quality.issue.*`, `quality.ncr.disposition`, `quality.instrument.*`,
`route.traveler.void`) and retired (`quality.punch.*`); the `SUBJECT_LINKS` swap and ADR-0051 d5 to d7 with the Q9
test; the route module interfaces (subject registry, ready blocker; core interface review); the forms fixtures (t5,
schema label); the route package publish `co.acme.quality-routes@1.0.0`; the setting `quality.calibration.block_mode`;
MCP allow lines for the new tools; the intended break in `packages/tl-schema/compat/event-schemas.json` (to the
orchestrator, then the owner); security reviews SR1 (range `<p2/qual base>..<U1b merge>`), SR2 (`..<stage merge>`), SR3
(`<p2/qual base>..<head>`). No spend, migration or contractual workflow is involved.

## Learnings to pass to each builder
L-P2-MOD3-1, L-P2-VP2-1, L-P2-MOD2-1 (pins moved by the diff, named and `ls`-checked; design 7.1 lists them);
L-P2-MOD2-13, L-P2-I1-2 (gates detached and per package); L-P1-I6-6 (an event that names no record makes a card nobody
can hide); L-P2-MOD3-4 (copied text re-checked per reader); L-P1-I7A-15 (every new reader reads as a viewer);
L-P2-MOD2-12 (MCP reads at the lowest clearance); L-P1-UX-3 (pass `today`, never read the clock); L-P2-MOD3-3 (run
every demo mode once before review); L-P2-MOD3-7 (a docs ticket names only merged files). Also P2-RT1 `STATE.md` TRAPS.

## Risks
See the design, section 9. The largest: the hidden-SQL headroom (precondition 1) and the size of the punch fold (U3).

## Plan check
4 PLANCHK docs/tickets/P2-QUAL/README.md | verdict GO AFTER FIXES (F1, F2, F4, F5, F6, F7 before U1 is dispatched)
F1 HI 3.6/ADR-0051 d5,d7 | 3-hop leaks: evidence naming the traveler (submission>traveler>issue), a QR code on an issue traveler or on its gate inspection (code>inspection>issue) stop at the classless issue; fix: evidence subject = issue only, gate inspection subject = the issue's ROOT, traveler QR refused, depth test over every type that hangs on an issue (as register U5)
F2 HI 3.6 | "walks up at most two hops" truncates: a chain of 3 gives a non-root; fix: refuse when the last record still names a subject; honour ALSO_SUBJECT_LINKS (models.Scope/Viewpoint) and refuse about_id of OWN_CLASS_TYPES (forms.Submission); EditIssue never touches subject_id, about_id, from_issue_id, issue_type; about and affects links shown per viewer
F3 MD OQ7/clause 10 | cost impact visible to every issue reader and in the CSV (clause 10 lists impacts) against "no money export"; fix: cost fields only for holders of quality.issue.impact, absent from CSV, MCP, agent reads, feed; walk row; decide OQ4 with it
F4 HI 3.8/U3 | punch fold is not one unit: 262 code/test/schema files mention punch (167 PunchItem) over 9 packages; tl_testkit punch_world feeds route, assign, qr and models tests; fix: U3a engine swap in quality (schema, handlers, projector, row, words), U3b..c per-package surface pieces (tui; api+mcp; models+qr+testkit+photo_window WINDOWED); name them in the plan
F5 MD 3.6/precond 1 | after HSQL-S1 spare is ~1.6 KB (unverified), U1 row ~1 KB, register source part more, no owner of the spare; fix: swap the PunchItem row for the Issue row in ONE merge (rows stay 22) or order register after quality U3; measure spare in each report; HSQL-S2 (option C) before OQ9
F6 MD register clash | both designs add the route subject registry and applies_to.subtype (ADR-0051 d1,d2 vs register U3), both move access-words count, module-roles, proposable pins, route files with RT-2a; fix: ADR-0051 owns d1/d2 as piece U0 merged first, register U3 consumes; ADR-0043 d4 says "item or traveler" but a traveler as issue subject leaks (issue traveler stops at it): make it "item only". 3-hop rule otherwise agrees (root = item, 1 hop); words: no name clash (techreg.* +7)
F7 MD 5.2/8 words | RaiseIssue nested CreateTraveler needs route.traveler.create (+ quality.inspection.plan with a gate step) and VoidIssue two words: field punch roles and NCR raisers break; RecordCalibration is a user word yet clears the hard block; fix: nested route acts internal under quality.issue.raise/void; only sign steps need two words; RecordCalibration controller; state punch close sign
F8 MD ADR-0051 vs RT-1 | d1,d2,d4,d8 additive, d3,d5 touch RT-1 rules (create.py load_record SCOPE_ITEM; RouteAppliesTo has no subtype); fix: pin that existing RT-1 route hashes and traveler fixtures are unchanged, blocker batched per list (D24), say d3 refuses sign on awp routes
F9 MD tiers | U1 bundles 10 things; t after interface: route YAMLs (conformance test provided), tl issue/instrument/itp CLI, generator section, demo driver, forms fixtures (schema label), Planned record_id fix and midnight test, itp_of (pure), U6 T2,T3,T5,T7,T8; T1 spans 3 route files, split (RT-1 D31); T4,T6 and views stay p; no supervisor-built piece
F10 MD waves/cost | no wave over 3 slots (wave 3 = U3+U5+wave-2 security = 3); path HSQL,U1,U2,U3,U6,U7: U3 needs only d8 from U2, so U0 route piece, then U2b ∥ U3a ∥ U4, saving one serial piece. Estimate ~10 pieces (cap 5), ~16 tickets, 7-8 rounds. Costliest: U3 (3 pieces, whole-suite reruns), U2 (route+quality sign, blocker, 6 commands, walks), U1 (registry+schema+views); cheaper: staged U3a/b/c, U2 split route vs quality, U1 split spine/views. Security: plan says per unit (4)+wave; rule 4 allows one per wave: cut
F11 LO 7.1 pins | add packages/tl-schema/compat/event-schemas.json (6 PunchItem refs: intended break, to orchestrator), tests/tools/valid_time_baseline.toml (Instrument.Calibrated), generated type_labels, offline_classes, qr types and qr conftest provider, photo_window WINDOWED, models xref_locator type list; durations baseline refreshed at phase exit, not by units
F12 LO gates | each gate has the owner as approver, Sec rows Q1-Q8 and range named; add Q9 (F1 depth test) and name block_mode setting approver; ordering: HSQL-S1 first (XS), then quality U0/U1 and register U1 in parallel (register U1 measures first); register U3 waits for quality U0
73 sound: ADR-0051 d1,d2,d4,d6,d8 small and additive; punch keeps names; doer rule reuses RT-1; hidden-as-missing and walks planned per surface; agent exclusions closed
30

### Answers (2026-12-19)
- F1 fixed: evidence names the issue only (ADR-0051 d7); a gate inspection on an issue traveler names the issue's root
  (d5); a QR code on an issue traveler is refused (d6); depth test Q9 in U1a, extended in U2a, U3d and U6-T6 (design 3.6).
- F2 fixed: root resolution refuses when the record reached after two steps still names a subject, and refuses
  `ALSO_SUBJECT_LINKS` and `OWN_CLASS_TYPES` records as `about_id`; `EditIssue` never changes `subject_id`, `about_id`,
  `from_issue_id`, `issue_type`; links shown per viewer (design 3.6, ADR-0050 d4). New owner question OQ12.
- F3 fixed: impact fields only for holders of `quality.issue.impact`; absent from CSV, report, MCP, agent reads, feed;
  walk row Q3b; clause 10 rewritten; OQ7 restated and decided with OQ4 (no own class).
- F4 fixed: U3a engine swap, U3b terminal (t8), U3c API and MCP, U3d models, qr, testkit, on staging branch
  `p2/qual-u3`; design 3.8 says what keeps the punch demo working at each step. New owner question OQ13.
- F5 fixed: one trunk merge swaps the rows (22 stay); spare printed in each report and owned by the orchestrator;
  the register waits or measures; HSQL-S2 before OQ9 (precondition 3).
- F6 fixed in this plan and ADR-0051 d1, d2: piece U0, merged first, consumed by the register. Handed to the
  orchestrator: the register's ADR-0043 d4 must read "item only" (not editable from this branch).
- F7 fixed: traveler create, gate planning and void are internal under `quality.issue.raise` and `quality.issue.void`
  (ADR-0051 d10); only `sign` steps need two words; `RecordCalibration` uses the controller word
  `quality.instrument.calibrate`; punch `close` names no `sign` (design 3.5). New owner questions OQ11, OQ14.
- F8 fixed: ADR-0051 says which decisions are additive and that d3, d5 to d7 touch RT-1 rules for issue travelers only;
  U0 pins RT-1 route hashes and traveler fixtures; blocker batched per list; d3 refuses `sign` on awp routes.
- F9 fixed: route YAMLs, CLIs, generator section, demo drivers, forms fixtures, the record_id fix and midnight test,
  `itp_of`, U6 T2, T3, T5, T7, T8 are tickets; T1 split into t11 and t12; pieces are U0, spine, views, route acts,
  lifecycle, U3a, U3c (with T4), U3d, U4, T6.
- F10 fixed: 10 pieces, 17 tickets (one more than the check's 16: t17 docs kept separate), 7 to 8 rounds; no wave over
  three pieces; U3a starts beside U2b and U4; one security review per wave (SR1 to SR3).
- F11 fixed: the listed pin files are in design 7.1; durations baseline at phase exit only.
- F12 fixed: approver named (owner) with ranges; Q9 added; `block_mode` setting gate named; start order in
  preconditions 1 and 2.
- Waived: none.
