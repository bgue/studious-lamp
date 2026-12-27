# Increment plan — P2-REQ1 Material requisitions fulfilled from stock, first in, first out

Status: wave 1 ready to dispatch (see "Re-plan r1" at the end). Plan check 2026-12-19, GO AFTER FIXES, F1 to F12 answered below.
Purpose: the units, order, gates and security rows that build roadmap row 3, the way of `docs/build-spec/process-v3.md`
(demo first, units not tickets). Contract: ADR-0060 (proposed). Design
`docs/build-spec/module-designs/req-1-stock-fulfilment.md` (v0.2). Integration branch `p2/req1` (cut from trunk once
P2-RT1 is on it; RT-1 does not touch requisitions or materials); unit branches `p2/req1-<unit>-<slug>`, worktrees
`/home/user/wt/req1-<unit>`.

## Objective
On the P200 demo project a storekeeper fulfils an approved material requisition from stock lots, oldest first, in
part and then in full; what is short before the work starts becomes a constraint that blocks the start and points at a
PO line or a purchase need; the IWP the requisition serves is not ready until it is met, and ready again after; a
requisition for a restricted IWP answers as missing. Quantities go to cost codes; no money moves.

## Demo (`dev/demos/P2-REQ1.sh`, driver `dev/demos/p2_req1_demo.py`; SQLite then Postgres; the acceptance test of every unit)
1. **FIFO.** Item FLG-6-150 has lot A (6 EA, received 2026-11-02) and lot B (10 EA, received 2026-11-09) at laydown
   L2. An approved requisition for 8 EA is fulfilled: 6 from lot A, then 2 from lot B; the requisition shows both
   picks, lot A first, and the movement log shows two issues under the line's cost code. (U1b)
2. **Partial, and two lines of one item.** A second requisition has two lines of FLG-6-150, 5 EA and 7 EA; 8 are left
   in lot B: line 1 gets 5, line 2 gets 3 and is short 4 (no stock is claimed twice). Lot C (10 EA) is received and
   accepted; a second fulfil gives line 2 its 4 from lot C. (U1b)
3. **Reservations.** Stock reserved for an MTO line of the requisition's own IWP is issued first and that reservation
   falls; stock reserved for another IWP's MTO line is never taken, even when nothing else is left. (U1b)
4. **Units and costs.** Raising a line whose unit is not the item's is refused naming the line; fulfilling a consumable
   line with no cost code is refused naming the line; the issues appear in `tl mat report consumables_by_cost_code`
   under the line's cost code; the requisition, the event and the movements carry no price or value field. (U1b)
5. **Shortage to a purchase need, and its refresh.** A short Scheduled requisition with no covering PO line gets one
   blocking constraint, phase `start`, category `materials`, target `buy FLG-6-150 4 EA`; starting its work order is
   refused naming the constraint key. A second partial fulfil that leaves the same lines short keeps the same key;
   one that leaves a different set of lines short clears that key and raises a new one with the new count. (U1b)
6. **Shortage to a PO line, the waive and the clear.** With PO line 4471-3 promised before `need_by`, the constraint
   targets it; after the receipt and a full fulfil it is Cleared (`fulfilled`) and the work order starts. On another
   short requisition a controller waives the constraint; a later partial fulfil of the same lines does not re-raise
   it; the work starts short, and the completion leaves no open shortage. (U1b)
7. **Auto-constraint.** The IWP the requisition serves evaluates `requisitions_fulfilled` blocked and carries a
   readiness constraint (phase `ready`); with the PO line promised before the IWP's planned start it is pending (still
   not ready); after the full fulfil it is ok and the IWP constraint is cleared. (U3)
8. **Hidden equals missing.** A requisition for a restricted IWP: as the lowest viewer, `tl req fulfil` on its key
   answers the same text as an unknown key; its shortage constraint is absent from `tl constraint` lists and counts;
   the history of the lots it took from, the webhook body of those movements and the movement export carry no
   requisition id; the IWP readiness detail names none of it. (U4p)
9. **Access and agents.** A person without `requisitions.fulfil` is refused; a person with it but without
   `materials.move` is refused; an agent token is refused and has no propose tool for it; cancel after an issue is
   refused. (U1b command, T1 CLI leg)
10. **Rebuild and agreement.** `just rebuild-projections` gives the same fulfilled quantities, stock and constraints;
    API, CLI and TUI (requisition panel at 170 columns) show the same Fulfilment lines. (U4t, T1)

The driver stub with all ten clauses (red) lands in U1a (process-v3 rule 3e); each unit turns its clauses green; the
last unit to merge (T3) runs all ten on both databases (no separate demo ticket, F11).

## Units (process-v3 rule 2; `p` builder piece, `t` cheapest-tier ticket per `docs/build-spec/01-tiers.md` section 6)
| Unit | Tier | What | Clauses | Review | Gate (approver: owner) |
|---|---|---|---|---|---|
| U1a schema and materials reads | p | Schema: `Requisition.Fulfilled` reshape (3.3), `start` guard on `requisitions-requisition-material.yaml`, `feed_policy: none` and its `POLICY_EVENT_TYPES` row; `tl_mod_materials.api.pick_fifo` (running `taken`, Python sort, location tie-break, `Decimal`) and `coverage`; dependency `tl-mod-requisitions` -> `tl-mod-materials`; driver stub with clauses 1 to 10; the U1a pin files below | none alone (prepares 1 to 7) | full | A-REQ1-1, A-REQ1-2 |
| U1b fulfil and shortage | p | `FulfilRequisition` (two words, states, line selection with refusals, issue batch with no `requisition_id`, event, projector set); the shortage (raise in Approved or Scheduled, hash of `(line, item)`, clear then raise on a new hash, readable PO line target by `(promised_date, id)`, reference target); clears on full fulfil, start, complete, cancel; cancel refused after an issue; unit check at raise and edit; delegation mark `excluded:reserved` on the command | 1 to 6, 9 (command) | full | A-REQ1-3 |
| U3 auto-constraint | p | Readiness check `requisitions_fulfilled` (entry point, `watches`, reads through `coverage`, ids in `resolve_via`), awp `CATEGORY` row, `readiness/hooks.py` `WORK_PACKAGE_TABLES` as `{type: (table, column)}` with the material requisition row; generator: seeded material requisitions moved to a CWP or no work package, except the named demo set; every moved test and demo fixed (list below) | 7 | full | A-REQ1-4 |
| U4p hidden | p | The pin test that no fulfilment movement carries `requisition_id` (payload and row); walk rows (five readers and an agent) for fulfil, the shortage constraint, lot history, the movement webhook body and export, the readiness detail; written, not run in gates | 8 | full | none |
| U4t reads | t | Requisition detail view and API payload with per-line fulfilled, short and picks and the shortage key; TUI panel Fulfilment section; web page section; MCP read fields (no new tool) | 10 | full | none |
| T1 CLI and action | t | `tl req fulfil <key> [--line N[:QTY]]... [--at]` in `packages/tl-cli/src/tl_cli/req_write.py` (takes the key a read prints, L-P2-I3-3; refuses a repeated line or a quantity not above zero before sending), one `ACTION_UI` row in `packages/tl-tui/src/tl_tui/action_ui.py` and its pin tests | 9 (CLI), 10 (CLI) | full (write verb) | none |
| T3 docs and demo green | t | Requisitions and materials READMEs (fulfil, `pick_fifo`, `coverage`; drop `shortage_qty`), `docs/runbooks/requisitions.md` fulfil section, AGENTS.md row, DEFERRED rows (design section 10), tour shot in `dev/tour/phase2.py`; all ten clauses on both databases | all | lite | none |
Count (re-costed after F11): 4 builder pieces (U1a, U1b, U3, U4p) and 3 tickets (U4t, T1, T3); about 5 supervisor
rounds. U2 of v0.1 is folded into U1b (it was thin and shared the handler file), U4 is split by tier, and the demo
ticket is folded into the units and T3.

Why each `p` is a piece: U1a changes schema, two public interfaces and a dependency (section 6 items 2, 6); U1b
writes core constraints from a module and checks access (the builder-authored table of `01-tiers.md` section 3); U3
is a readiness plugin, an awp hook shape and a seed fix across modules; U4p is confidentiality proof. U4t, T1 and T3
pass all seven checklist items once U1b is merged (fact block: command fields, fixed texts, view fields, the key a
read prints).

## Waves and order (at most 2 REQ-1 slots of the 3 heavy agents)
| Wave | Slot A | Slot B | Starts when |
|---|---|---|---|
| W0 | owner answers Q1 to Q12 and A-REQ1-ADR; U1a spec with fact block | U3 spec | now |
| W1 | U1a schema and materials reads | — | W0 answered |
| W2 | U1b fulfil and shortage | U3 auto-constraint (needs `coverage` from U1a; the seed issues no stock) | U1a merged |
| W3 | U4p hidden | U4t reads, then T1 CLI and action | U1b merged |
| W4 | T3 docs and demo green | — | U3, U4p, U4t, T1 merged |
Merge order into `p2/req1`: U1a, U1b, U3, U4t, T1, U4p, T3, then `p2/req1` to trunk after the DONE gates. Conflicts at
merge are resolved by the orchestrator; generated files are regenerated, never merged by hand. U1b and U3 share no
file (U1b: requisitions commands and handlers; U3: a new `readiness.py`, its entry point, awp `engine.py` and
`hooks.py`, the seed). U4p and U4t share no file (U4p: test files only; U4t: views, routes, TUI and web text). REQ-2
waits for REQ-1 at trunk (tranche F8).
Critical path: W0 answers -> U1a -> U1b -> U4p (beside U4t) -> T3 -> DONE gates -> trunk. U3 and T1 are off it.

## Security rows (one review per wave at DONE, range `<trunk at cut>..<p2/req1 head>`, first-parent)
| Row | What the reviewer proves | Units |
|---|---|---|
| SR1 | Hidden equals missing: fulfil on a hidden requisition answers as unknown before any pick; its constraint absent from lists, counts, events, feed, links; a PO line the actor cannot read is never a target and never rolls back a fulfil; no fulfilment movement carries `requisition_id` in its payload, row, lot history, webhook body or export; readiness `resolve_via` ids only, filtered; five readers and an agent token, texts and counts equal | U1b, U3, U4p, U4t |
| SR2 | Both words checked server-side (`requisitions.fulfil`, `materials.move`); `FulfilRequisition` `excluded:reserved`, no MCP propose tool | U1b, T1 |
| SR3 | Stock integrity: no negative balance; another MTO line's reservation never taken; two lines of one item never claim the same stock; two concurrent fulfils of one lot on Postgres leave equal sums | U1a, U1b |
| SR4 | No money: no price, value or currency field in the event, the rows, the CLI output, the API payload or a CSV | U1b, U4t, T1 |
| SR5 | Error and constraint texts name line positions and counts, never another record's text, lot key or location | U1b |
Confidentiality test runs are deferred to the pre-live checklist (`DEFERRED.md`; `process-v3.md` section 9): the walk
rows are written in U4p and not run in gates. No unit touches `tl_core/confidentiality.py` or `SUBJECT_LINKS`, so no
sqlite confidentiality run is due; the hidden-SQL size pin stays in `just pins` and must not move.

## Human gates (approver: the owner; the orchestrator never approves them; each gets an APPROVALS line)
| Id | Gate |
|---|---|
| A-REQ1-ADR | ADR-0060 accepted |
| A-REQ1-1 | Schema merge: `schema/modules/requisitions/events.yaml` (`Requisition.Fulfilled`) and `schema/fixtures/workflows/requisitions-requisition-material.yaml` (guard). No materials schema row (F4: `at` stays on `Fulfilled`) |
| A-REQ1-2 | Public interfaces: `tl_mod_materials.api.pick_fifo` and `coverage` (contracts section 4); the dependency edge (`pyproject.toml`, `uv.lock`) |
| A-REQ1-3 | Access and rules: first use of `requisitions.fulfil`, the two-word rule, the `excluded:reserved` mark, cancel refused after an issue, unit check at raise and edit |
| A-REQ1-4 | Readiness: the `requisitions_fulfilled` entry point, the awp `CATEGORY` row and the `WORK_PACKAGE_TABLES` shape in `readiness/hooks.py` |
| A-REQ1-SEC | The wave security review verdict |
No migration (ADR-0034), no spend, no contractual workflow.

## Access words
| Word | New? | Table word | Used by |
|---|---|---|---|
| (none) | — | — | REQ-1 adds no access word |
| `requisitions.fulfil` | exists, first use | user | `FulfilRequisition` |
| `materials.move` | exists | user | `FulfilRequisition` (second word, Q2) |
| `core.constraint.waive` | exists | controller | waiving a shortage (clause 6); the waiver is the constraint's `cleared_by` |

## Pin-list files each unit moves (from `docs/tickets/P2-RT1/STATE.md` TRAPS, L-P2-RT1-2, L-P2-VP2-1; `ls`-checked)
| Unit | Files |
|---|---|
| U1a | Generated catalog and `packages/tl-schema/compat/event-schemas.json` (intended break of a never-emitted event goes to the orchestrator; the baseline refresh is a pre-live row); `packages/tl-testkit/src/tl_testkit/webhooks/scenario.py` (sample for the reshaped `Fulfilled`); `dev/accept/P2-I4A/S1.py` (names the old payload); `packages/tl-core/src/tl_core/feed/cards.py` `POLICY_EVENT_TYPES` (L-P2-RT1-3); `docs/reports/P2-TOOLS/durations-baseline.txt` row `mod-requisitions` (and `mod-materials` if it moves); `packages/tl-modules/requisitions/pyproject.toml`, `uv.lock` |
| U1b | `packages/tl-api/tests/test_api_proposals.py` (agent command count +1, printed signed diff); `tests/tools/proposable_exclusions.toml` (+`FulfilRequisition`); `packages/tl-modules/requisitions/tests/test_actions_and_words.py`, `test_module_spec.py`, `test_commands.py`; the delegation mark on the requisitions command base (`_Strict` has no `meta` today) and `packages/tl-api/tests/test_module_conformance_walk.py`, `packages/tl-mcp/tests/test_module_conformance_walk.py`; `docs/reference/openapi.baseline.json` compat check (additive) |
| U3 | `packages/tl-core/tests/test_readiness_registry.py` (+`requisitions_fulfilled`); `packages/tl-modules/awp/src/tl_mod_awp/readiness/engine.py` (`CATEGORY`), `readiness/hooks.py` (`WORK_PACKAGE_TABLES`) and `packages/tl-modules/awp/tests/readiness/test_readiness_engine.py` (it patches the map); `dev/seed/demo_project/requisitions.py`; every seeded IWP that a test or demo expects ready: `dev/seed/demo_project/constraints.py` IWPs 8 to 11, the readiness and KPI tiles (`packages/tl-api/tests/test_api_awp_progress.py` and the tile tests the U3 spec greps), `dev/demos/P2-I2.sh`, `P2-I4.sh`, `P2-I5.sh`, `dev/tour/phase2.py` |
| T1 | `packages/tl-tui/tests/test_action_ui_pure.py`, `test_log_actions.py` |
| T3 | Module READMEs and `docs/tickets/P2-I4A/S1-schema-and-module.md` is history (not edited); the generated event catalog regenerates |
| all | Not moved, and a red there is a defect: `packages/tl-core/tests/test_hidden_sql_size.py`, `packages/tl-core/tests/auth/test_access_words.py`, `tests/services/test_modules_offline.py`, `tests/pins/manifest.json` (no new package) |

## Learnings passed to every unit
L-P2-RT1-2 and L-P2-VP2-1 (pins move in the same unit), L-P2-RT1-3 (`POLICY_EVENT_TYPES`), L-P2-I4B-3 (a blocking
check breaks seeds), L-P2-I3-3 (CLI takes the key a read prints), L-P2-VP1-2 (name the event counted), L-P2-RT1-6
(`ls` every gate path), L-P2-RT1-1 and L-P2-RT1-8 (long gates detached), L-P2-RT1-9 (no Postgres confidentiality run).

## Gates per unit (process-v3 sections 3b, 3c, 9)
`just check`, `just gate-changed`, `just pins` when the diff adds a command, event row or readiness check (U1a, U1b,
U3). The two-lines and concurrent-fulfil tests (SR3) run on Postgres once in U1b. The whole-suite gate starts detached
at C2 (U1a, U1b, U3 merged). DONE: C2 head green, `just check`, `gate-changed` and `just pins` over everything after
C2, the demo on both databases, the speed budget for the requisition and movement lists.

## Open owner questions (defaults recommended; design section 9)
| # | Question | Default |
|---|---|---|
| Q1 | FIFO key | Receipt received date, then accept time, lot id, location code |
| Q2 | Fulfil needs `materials.move` too | Yes |
| Q3 | A shortage blocks the work's start | Yes, blocking, phase `start`; a controller with `core.constraint.waive` may waive |
| Q4 | Reserve for a requisition at approval | No; DEFERRED row |
| Q5 | Auto-constraint for general and CWP-level requisitions | No; DEFERRED rows |
| Q6 | Fulfil location when none named | Anywhere in the project |
| Q7 | One line across several heats | Yes |
| Q8 | Value issued material | No; money stops at the completion line (ADR-0040 d26) |
| Q9 | A return lowers `fulfilled_qty` | No |
| Q10 | Advisory constraint on the schedule activity | No |
| Q11 | Cancel after a partial issue | Refused; complete it after a waive |
| Q12 | Movements name the requisition (heat trace "for" column) | No, until per-viewer redaction of event fields exists |

## Risks and escalation triggers
| Trigger | Action |
|---|---|
| U3: a seeded IWP that a test or demo expects ready turns not ready | move that requisition off the IWP or fulfil it in the seed, in U3; never weaken the check |
| The work order fold-in (ADR-0040 d24) is specced without moving the requisition's `start` | the orchestrator adds the condition to that piece; the shortage would silently stop blocking |
| U1b estimate over one sitting | move the shortage (design 4) into its own piece U1c, after U1b |
| `just pins` shows the hidden-SQL statement moved | stop: REQ-1 adds no source part; find what did |
| A unit sets `requisition_id` on a movement | review refusal (SR1); the link lives in `Fulfilled` only |
| REQ-2 dispatched before REQ-1 reaches trunk | hold REQ-2 (same `module.py`, `action_ui.py`) |
| The owner answers Q4 yes | a materials schema piece (reservation key) joins with its own schema gate |

## What not to build
A requisition reservation kind; FEFO or expiry; heat matching; UOM conversion; auto-fulfil on receipt; any price,
value, invoice, payment, charge-back or tax; `requisition_id` on movements; a web fulfil form; an MCP propose tool;
constraints on schedule activities; fulfil across projects or from a company store; changes to `materials_reserved`
or `MAX_CONSTRAINT_CALLS`; REQ-2 or REQ-3 items.

## Plan check
4 PLANCHK docs/tickets/P2-REQ1/README.md | verdict go after fixes
F1 HI design 2.2/2.3: picks for all lines run before any issue; two lines of one item (allowed) take the same free stock, batch fails "movement n" with stock present. Fix: pick_fifo takes a running `taken` ledger across lines.
F2 HI design 2.4/4.1: `start` guard gates only Scheduled to In progress; fulfil allowed In progress, so a shortage raised there never gates, never clears at Done/Closed (2.4 claim false). Fix: raise only in Approved/Scheduled; clear on start and complete.
F3 HI design 4.1: core `exists` keeps old description, target, due_at; 2nd partial fulfil leaves stale "n lines"/PO target; clause 5 "same key" conflicts with changed facts_hash. Fix: clear (module) then re-raise when hash differs; restate clause 5.
F4 HI design 2.1/2.3: `StockLot.Moved` and PostedMovement have no `at`; Pick gives lot_id/location_id but PostedMovement takes lot_key and location code. Fix: `at` on Fulfilled only (or add schema row to A-REQ1-1); Pick carries key and code.
F5 HI design 6.2: Moved payload `requisition_id` stays readable by lowest viewer in event reads, webhook, export (first populated by REQ-1): hidden requisition existence leaks beyond the For cell. Fix: filter or null it for non-readers; add to SR1 and walk rows.
F6 HI U3/design 5: pending (any Requested open requisition) also makes an IWP not ready; seed has Requested material requisitions on random IWP/CWP, so "fulfil or Done" is insufficient. Fix: seed for_record_id None/CWP or fulfil a named set; list tests moved (constraints.py IWPs 8-11, tiles, P2-I2/I4/I5, tour).
F7 MD U3 seam: awp `hooks.py` WORK_PACKAGE_TABLES has no requisition row, so each Fulfilled/Moved event falls back to 200-IWP queue; not in U3 paths or A-REQ1-4; check also reads cur_materials_* directly (ADR-0010). Fix: add hooks row and a materials `coverage` read; engine MAX_CONSTRAINT_CALLS=9 vs 11 checks (LO).
F8 MD design 2.2: order key ends at lot id but a lot may sit at several locations; SQL ORDER BY puts NULL received_on differently on SQLite and Postgres. Fix: add location code tie-break; sort and compare decimals in Python.
F9 MD design 4.2: raise `_visible` uses the actor viewer, so an unreadable PO line rolls back the whole fulfil; candidate order and double claims on one PO line unspecified. Fix: pick among readable PO lines, order (promised, id); allow shared claims.
F10 MD design 2.4/4.3: cancel after partial issue strands issued stock; line uom != item uom is unfixable after approval (edit only Requested); waived hash holds short_qty so next partial fulfil re-blocks. Fix: refuse cancel when fulfilled>0; check uom at raise; hash (line, item) only; name the controller who waives.
F11 MD tiers/waves: U4 mixes cheapest-tier reads (detail view, API, TUI, web, MCP; t after U1) with For-filter and walks (p); U2 is thin (fold into U1b); T2 repeats clause-green work; U3 needs no U1 if seed avoids fulfil; U4 needs no U2. Fix: split U4, fold U2 and T2, run U3 beside U1: path U1, U4 with U2, T3.
F12 LO pins: add durations baseline, webhook MODULE_STREAMS sample for reshaped Fulfilled, dev/accept/P2-I4A/S1.py, test_module_conformance (RequisitionCommand has no `meta` for delegation), READMEs naming shortage_qty; reject duplicate or non-positive `--line` qty. Fix: list in U1 paths; compat break to orchestrator.
73 sound: zero SUBJECT_LINKS holds (requisition and IWP hops exist); Fulfilled never emitted, readers are projector no-op, catalog, testkit scenario; ADR-0040 d24 condition recorded; gates name owner; Sec list and range scoped; waves at most 2 slots; no money.
30

Answers (2026-12-19; design v0.2, ADR-0060 and this plan revised; nothing waived in substance, F5 fixed in another form):
- F1 fixed: `pick_fifo` takes and extends a running `taken` ledger across the lines of one call; clause 2 proves two
  lines of one item; SR3. Design 2.2.
- F2 fixed: the shortage is raised only in Approved or Scheduled; the start and complete handlers clear any open one
  (`work started`, `work completed`); fulfil In progress issues and raises nothing; the false claim of 2.4 is replaced.
  Design 2.4, 4.1; ADR d5.
- F3 fixed: an open shortage with another facts hash is cleared by the module and a new one raised (new key, new
  text and target); the same hash keeps the key; clause 5 restated. Design 4.1.
- F4 fixed: `at` is on `Requisition.Fulfilled` only, movements keep their recorded time, so A-REQ1-1 has no materials
  row; `Pick` carries `lot_key` and `location_code`. Design 2.1, 2.2.
- F5 fixed in another form: REQ-1 never writes `requisition_id` on a movement (no per-viewer field filter exists in
  ADR-0016); the link lives in `Fulfilled` (hidden with the requisition); U4p pins it null and walks lot history,
  webhook body and export; SR1 and clause 8 extended; Q12 asks the owner. Design 6.2; ADR d4.
- F6 fixed: pending keeps an IWP from Ready, stated; U3 moves the seeded material requisitions to a CWP or no work
  package except the named demo set, and lists the moved tests and demos (`constraints.py` IWPs 8 to 11, tiles,
  P2-I2, P2-I4, P2-I5, tour). Design 5, 10.
- F7 fixed: `readiness/hooks.py` `WORK_PACKAGE_TABLES` becomes `{type: (table, column)}` with a material requisition
  row, in U3 paths and A-REQ1-4; the check reads materials through the new `coverage` read (U1a). The
  `MAX_CONSTRAINT_CALLS` limit is a DEFERRED row (T3), not changed. Design 2.2, 5.
- F8 fixed: sort in Python with the location code as the last key; a null `received_on` sorts last on both databases;
  `Decimal` comparisons. Design 2.2.
- F9 fixed: target candidates are PO lines the actor can read, ordered `(promised_date, id)`, claims shared; an
  unreadable one is never chosen and never rolls back. Design 4.2; SR1.
- F10 fixed: cancel refused once anything is issued (Q11); unit checked at raise and edit; hash of `(line, item)` only,
  so a waiver holds; the waiver is a controller with `core.constraint.waive`, recorded as `cleared_by`. Design 2.4,
  2.5, 4.1.
- F11 fixed: U2 folded into U1b; U4 split into U4p (piece: the null pin and walks) and U4t (ticket: reads); the demo
  ticket folded into the units and T3; U3 runs beside U1b (it needs `coverage` from U1a, so not beside U1a); path U1a,
  U1b, U4p with U4t, T3. Re-costed: 4 pieces, 3 tickets, about 5 rounds.
- F12 fixed: U1a and U1b paths add the durations baseline, the webhook scenario sample, `dev/accept/P2-I4A/S1.py`, the
  conformance walks and the delegation mark on the command base, READMEs naming `shortage_qty` (T3); the CLI refuses a
  repeated `--line` or a quantity not above zero (T1). The compat break goes to the orchestrator.

## Blocked / Decision
None yet.

## Re-plan r1 (2026-12-27; this section wins over the text above and over the design where they differ)

**Owner answers.** Q1 to Q12 are answered "use defaults" (`docs/reports/APPROVALS.md`, 2026-12-19); ADR acceptance rides the first schema commit. The status line at the top is history: dispatch is open. Code gates per unit still apply.

**What changed since the design.** Integration branch is `p2/register` (no `p2/req1`); unit branches `p2/register-req1-<unit>`. The hidden rule reads `cur_core_subject`; requisitions already declares its subjects in `module.py`, so REQ-1 adds no
`ModuleSpec.subjects` row and needs no `core_subject` rebuild. The module kit does not apply (requisitions and materials are hand-written; no `kit.yaml`). The chain depth rule (`require_depth`, `ROOM_CONSTRAINT` = 2) cannot refuse a shortage:
requisition to IWP or CWP is one hop and neither names a subject; S3 still pins it with a restricted IWP.

**Design claims that do not hold against the tree (decisions D3 to D9 in `STATE.md`).**
1. Removing `shortage_qty` is a breaking schema change and `just check` refuses it. The field stays, optional, never written; `short_lines` and `feed_policy` are optional.
2. A requisition line takes "0" and 4 decimals today (`QTY_PATTERN`); a movement takes neither. Refused at raise and edit (T01), with the unit; case of the unit is folded to the item's (the demos send "ea").
3. The materials surface was short: target choice needs PO lines and texts need item code and unit. Added `po_cover` and `item_facts` (S1), so requisitions reads no materials table.
4. A lot keeps the unit it was received in while an item's unit can be revised: the pick filters on the line's unit. Hidden locations and hidden MTO lines must be skipped like hidden lots, or the issue batch refuses the whole call.
5. The design and ADR disagree on reservations (per lot or first overall). Taken: all own-package reservations first, then free stock (demo clause 3).
6. Clearing the shortage at start and completion (design 2.4) is dead code: the guard refuses a start while one is open and none is raised after Scheduled. S3 has no such clear and tests that none is open after a start.
7. A call that issues nothing wrote no event, so its replay would run again and could write nothing at all. `Requisition.Fulfilled` is always appended (empty picks), which moves the version.

**For wave 2 (recorded now, specced after S1 and S2 are merged).**
- *Concurrency.* Both databases serialise write units on one lock taken by the first statement (SQLite `BEGIN IMMEDIATE`, Postgres advisory lock), so pick and issue in one unit cannot interleave. S3 tests two requisitions on one lot with two threads, both databases, as `acc_s3.check_concurrent_issues`.
- *Replay.* The API's idempotency key replays the stored answer; without a key the same `expected_version` is stale after the first call (D8).
- *Refusals.* S3 checks everything before `post_movements`, so a materials text ("movement 3 ...") never reaches a person. Lines are named by position. A company-scope cost code (which requisitions accepts and a movement refuses) is refused naming the line. No lot, location or PO line in any text.
- *Agents.* No propose tool; `FulfilRequisition` is closed to agents by default and marked `excluded:reserved` in `tests/tools/delegation_marks.toml` and `proposable_exclusions.toml`. An agent may still propose a requisition; accepting one with a wrong unit is refused.
- *Money.* No price exists on PO lines, movements or requisitions; none is added.
- *Leak to rule on at SR1.* One fulfil's movements share a correlation id and a time (the requisition is not named); an issue from an MTO reservation carries that line's `iwp_id`, as a manual issue does.
- *Constraint targets.* A reader of the requisition who cannot read the PO line sees no target (`constraints/queries.py` does this already). The `buy <code> <qty> <uom>` text names only the item of the line.
- *Known limit (DEFERRED row in T3).* A shortage is raised only by a fulfil: an approved requisition nobody tried to fulfil starts without a constraint. The readiness check covers its IWP.

**Units and order.**
| Wave | Unit | What | Needs | Spec |
|---|---|---|---|---|
| 1 | S1 piece | materials reads and the dependency | - | written |
| 1 | S2 piece | event, start guard, feed row, demo stub, ADR amendments | - | written |
| 1 | T01 Haiku | quantity and unit at raise and edit, seed and demo units | S1 | written |
| 2 | S3 piece (was U1b) | fulfil command and shortage; over 600 production lines: stop after fulfil | S1, S2, T01 | next round |
| 2 | S4 piece (was U3) | readiness check `requisitions_fulfilled`, awp rows, seed | S1 | next round |
| 3 | S5 piece (was U4p), T02 (was U4t), T03 (was T1) | hidden pins; reads; CLI and action | S3 | later |
| 4 | T04 (was T3) | docs, runbook, all ten clauses | all | later |

**Parallel seams.** S1 (materials package, requisitions `pyproject.toml`) and S2 (schema, workflow, feed row, demo) share no file. S4 may run beside S3 (`readiness.py`, awp, seed against requisitions handlers); both extend nothing of the other's.
T01 and S3 share `handlers/` of requisitions: T01 first.

**Files against the running pieces.** P2-QUAL U1a: S1 shares `uv.lock` only (different package entry; keep both on merge, or `uv lock --offline`); S2 shares generated catalog files (`asyncapi.json`, `index.json`, `event-catalog.md`: regenerate with `just gen`, never merge by hand);
T01 none; U1a's route files and `tl_core/modules.py` are not touched. Later, S3 shares `tests/tools/proposable_exclusions.toml` with U1a (append rows). P2-HSQL S (tl-api `startup.py`, `main.py`, MCP main, CLI lake, webhook, integration): no shared file. P2-HSQL L (tl-lake): none.

**Security rows** (one review per wave): SR1 to SR5 stand. Wave 1 range is S1, S2, T01: SR1 = each read of S1 answers hidden exactly as absent; SR3 = picks never exceed free stock or take a foreign reservation; SR5 = the T01 texts name positions only.
**Owner gates.** Wave 1: A-REQ1-1 (S2: event schema, workflow guard; the guard also lets a person raise a blocking constraint on a material requisition), A-REQ1-2 (S1: public reads, dependency), A-REQ1-3 (T01: new refusals at raise and edit). No new question.

## Re-plan r2 (2026-12-27; wins over everything above where they differ)

**Board.** S1, S2 and T01 are on `p2/register` (523f63ca5). Wave 2 is S3, S4 and T06, three at once. S3 stays one piece (about 400 production lines). Specs: `S3-fulfil.md`, `S4-readiness.md`, `T06-stock-hidden.md`.

**Decisions** (`STATE.md` D10 to D16). The one that changes the design: fulfil reads materials (item, lot, location, MTO line, PO line) as the **lowest** viewer, not as the actor (design 2.2 rule 5, 4.2 F9). Nothing the event or the
constraint names is then hidden from any reader of the requisition, so nothing has to be left out. Dropping a hidden pick from a payload would let `issued_qty` minus the visible picks tell that hidden stock exists; blanking all picks tells it too. For a source classed after the issue, `PAYLOAD_REFS` drops the pick whole and
the difference can show: accepted. No materials record can be classed today, so no behaviour changes now. It joins gate A-REQ1-3. ADR-0060 d4's "no per-viewer filter of an event field exists" is wrong (`intent.PAYLOAD_REFS`); d4 itself stands.
Also: `coverage` gains `work_package_id` (A-REQ1-4), so stock reserved for the IWP counts for its requisition.

**Clashes.** P2-QUAL U1a (built, not merged): `tests/tools/proposable_exclusions.toml`, generated `openapi.json` and catalog, `uv.lock` (S3, S4: append rows, `just gen`, never hand-merge generated files). P2-QUAL Q1: `tests/tools/*.toml` (S3 appends rows); route and quality: no shared file.
P2-HSQL S (tl-api `startup.py`, `main.py`, MCP, lake and dispatcher entry points): no shared file.

**Wave 3 (outline).**
| Unit | What | Needs |
|---|---|---|
| S5 piece | hidden pins: walk rows for five readers and an agent (written, not gated), movements carry no `requisition_id`, demo clause 8 | S3 |
| T02 Haiku | Fulfilment lines in view, API, TUI panel, requisition web page (not a viewer page), MCP read; picks come only from history after `redact_for_viewer`, never from rows; clause 10 | S3 |
| T03 Haiku | `tl req fulfil <key> [--line N[:QTY]]... [--at]`, the `ACTION_UI` row and `ACTION_UI_KEYS` pin | S3 |
| T04 Haiku | READMEs, runbook (line 43: a constraint on the material requisition refuses the start too), DEFERRED rows, tour shot, clause 7, all ten on both databases | all |

## Re-plan r3 (2026-12-27; specs of the last units; wins over the text above)

| Unit | Spec | Tier, review | Needs | Shares files with |
|---|---|---|---|---|
| T02 | `T02-fulfilment-reads.md` | builder, full | `p2/register` as is | QUAL U1a (`openapi.json`: merge, then `just gen`); demo driver |
| T03 | `T03-cli-fulfil.md` | cheapest, full | T02 | none |
| S5 | `S5-hidden-pins.md` | builder, full | T02, T03, C1 | demo driver |
| T04 | `T04-docs-and-demo.md` | builder, full | T02, T03, S5, C1 | demo driver |

- Order T02, T03, S5, T04. T02 runs beside C1 (no common file: T02 does not edit `intent.py`, `feed/` or `constraints/`) and beside U1a (generated files only; U1a also appends `tests/tools/proposable_exclusions.toml`, which no unit here edits).
- T03 has no `ACTION_UI` row (STATE D17): on the web `ACTION_UI` commands are built with `version=None`, which `FulfilRequisition` refuses, and the terminal requisition screens read no `ACTION_UI`. So `test_action_ui_pure.py` does not move.
- Demo driver `p2_req1_demo.py` and `P2-REQ1.sh`: T02 (clause 10), S5 (8), T04 (7) each append one function; serial order above means no conflict.

### Security review of the wave (SR1 to SR5)
Range: first-parent `423a65587^1..<p2/register head after S5>`, the P2-REQ1 merges only (S1, S2, T01, T06, S3, S4, C1, T02, T03, S5). Open after the per-piece reviews, to rule on: (1) one fulfil's movements share a correlation id and a time, so a reader of lot history can group them; with a restricted IWP, does that reveal a hidden requisition? (2) the detail's `fields.lines_json` carries item ids of lines, also of an item the reader may not read (there since raise). (3) line quantities above the sum of the picks show that a lot was classed later (D11). (4) fulfil reads stock as the lowest viewer (D10): can a cleared actor's shortage or PO text differ from what is stored for others? (5) `constraints` raised or cleared by fulfil: every reader of a constraint, its events and its webhook body filters by subject (SR1, SR5). (6) no price or value on any new surface (SR4).

