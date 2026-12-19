# Increment plan — P2-REQ1 Material requisitions fulfilled from stock, first in, first out

Status: planning (plan check pending; no unit is dispatched before the plan check is answered and the owner answers
Q1 to Q10)
Purpose: the units, order, gates and security rows that build roadmap row 3, the way of `docs/build-spec/process-v3.md`
(demo first, units not tickets). Contract: ADR-0060 (proposed). Design
`docs/build-spec/module-designs/req-1-stock-fulfilment.md`. Integration branch `p2/req1` (cut from trunk once P2-RT1
is on it; RT-1 does not touch requisitions or materials); unit branches `p2/req1-u<n>-<slug>`, worktrees
`/home/user/wt/req1-u<n>`.

## Objective
On the P200 demo project a storekeeper fulfils an approved material requisition from stock lots, oldest first, in
part and then in full; what is short becomes a constraint that blocks the work from starting and points at a PO line
or a purchase need; the IWP the requisition serves goes not-ready until it is met, and ready again after; a requisition
for a restricted IWP answers as missing. Quantities go to cost codes; no money moves.

## Demo (`dev/demos/P2-REQ1.sh`, driver `dev/demos/p2_req1_demo.py`; SQLite then Postgres; the acceptance test of every unit)
1. **FIFO.** Item FLG-6-150 has lot A (6 EA, received 2026-11-02) and lot B (10 EA, received 2026-11-09) at laydown
   L2. An approved requisition for 8 EA is fulfilled: 6 from lot A, then 2 from lot B; the movement log shows two
   issues naming the requisition, lot A first. (U1)
2. **Partial.** A second requisition for 12 EA gets the 8 left in lot B: Fulfilled 8, Short 4. A receipt of lot C
   (10 EA) is accepted; a second fulfil issues 4 from lot C; the line shows 12 of 12. (U1)
3. **Reservations.** Stock reserved for an MTO line of the requisition's own IWP is issued first and that reservation
   falls; stock reserved for another IWP's MTO line is never taken, even when nothing else is left. (U1)
4. **Units and costs.** A line whose unit differs from the item's is refused naming the line; a consumable line with no
   cost code is refused naming the line; the issues appear in `tl mat report consumables_by_cost_code` under the line's
   cost code; the requisition, the event and the movements carry no price or value field. (U1)
5. **Shortage to a purchase need.** A short requisition with no covering PO line gets one blocking constraint, phase
   `start`, category `materials`, target `buy FLG-6-150 4 EA`; starting its work order is refused naming the
   constraint key; a second short fulfil answers with the same key. (U2)
6. **Shortage to a PO line, and the clear.** With PO line 4471-3 promised before `need_by`, the constraint targets it;
   after the receipt and a full fulfil the constraint is Cleared (`fulfilled`) and the work order starts. A controller's
   waive on another short requisition lets it start short. (U2)
7. **Auto-constraint.** The IWP the requisition serves evaluates `requisitions_fulfilled` blocked and carries a
   readiness constraint (phase `ready`); with the PO line promised before the IWP's planned start it is pending; after
   the full fulfil it is ok and the IWP constraint is cleared. (U3)
8. **Hidden equals missing.** A requisition for a restricted IWP: as the lowest viewer, `tl req fulfil` on its key
   answers the same text as an unknown key; its shortage constraint is absent from `tl constraint` lists and counts;
   the movement log's For cell of its issues is empty, as for an issue with no requisition; the IWP readiness detail
   names none of it. (U4)
9. **Access and agents.** A person without `requisitions.fulfil` is refused; a person with it but without
   `materials.move` is refused; an agent token is refused and has no propose tool for it. (U1 command, T1 CLI leg)
10. **Rebuild and agreement.** `just rebuild-projections` gives the same fulfilled quantities, stock and constraints;
    API, CLI and TUI (requisition panel at 170 columns) show the same Fulfilment lines. (U4, T1)

The driver stub with all ten clauses (red) lands in U1 (process-v3 rule 3e); each unit turns its clauses green.

## Units (process-v3 rule 2; `p` builder piece, `t` cheapest-tier ticket per `docs/build-spec/01-tiers.md` section 6)
| Unit | Tier | What | Clauses | Review | Gate (approver: owner) |
|---|---|---|---|---|---|
| U1 spine | p | Schema: `Requisition.Fulfilled` reshape, `start` guard on `requisitions-requisition-material.yaml`, `feed_policy: none` and its `POLICY_EVENT_TYPES` row; `tl_mod_materials.api.pick_fifo`; `FulfilRequisition` command, handler (two words, states, line selection, issue batch, event), projector set of `fulfilled_qty`; dependency `tl-mod-requisitions` -> `tl-mod-materials`; `excluded:reserved` row; driver stub with clauses 1 to 10 | 1, 2, 3, 4, 9 (command) | full | A-REQ1-1, A-REQ1-2, A-REQ1-3 |
| U2 shortage | p | Raise in the fulfil unit (target choice PO line or purchase reference, facts hash, `due_at`), clear on full fulfil, clear on cancel (`handle_cancel_requisition`), the waive path proven | 5, 6 | full | none beyond A-REQ1-1 |
| U3 auto-constraint | p | Readiness check `requisitions_fulfilled` (entry point, `watches`, ids in `resolve_via`, one query per kind), awp `CATEGORY` row, demo generator: open material requisitions for IWPs fulfilled or Done so the seeded IWPs keep their readiness (L-P2-I4B-3), affected demos named and run | 7 | full | A-REQ1-4 |
| U4 reads and hidden | p | Requisition detail view and API payload with per-line fulfilled and short, the shortage key; TUI panel Fulfilment section; movement log `For` cell through the record filter; walk rows (five readers and an agent) for fulfil, the constraint, the movement log and the readiness detail, written, not run in gates | 8, 10 | full | none |
| T1 CLI and action | t | `tl req fulfil <key> [--line N[:QTY]]... [--at]` in `packages/tl-cli/src/tl_cli/req_write.py` (takes the key a read prints, L-P2-I3-3), one `ACTION_UI` row in `packages/tl-tui/src/tl_tui/action_ui.py` and its pin tests | 9 (CLI), 10 (CLI) | full (write verb) | none |
| T2 demo green | t | `dev/demos/P2-REQ1.sh` and the driver: clauses 1 to 10 green on both databases; tour shot in `dev/tour/phase2.py` | all | lite | none |
| T3 docs | t | Requisitions and materials READMEs (fulfil, `pick_fifo`), `docs/runbooks/requisitions.md` fulfil section, AGENTS.md row, DEFERRED rows (section "What not to build") | — | lite | none |
Count: 4 builder pieces, 3 tickets, about 5 supervisor rounds. U1 is the largest; if its spec estimate passes one
sitting, cut `pick_fifo` out as U1a (materials only) ahead of U1b (requisitions), the same files split.

Why each `p` is a piece: U1 changes schema, a public interface, a dependency and access (section 6 items 2, 5, 6);
U2 writes core constraints from a module (`by_module`, the builder-authored table of `01-tiers.md` section 3); U3 is a readiness plugin and seed fix across
modules; U4 is confidentiality reads. T1 to T3 pass all seven checklist items once U1 and U4 are merged (fact block:
command fields, the fixed texts, the view fields, the key a read prints).

## Waves and order (at most 2 REQ-1 slots of the 3 heavy agents)
| Wave | Slot A | Slot B | Starts when |
|---|---|---|---|
| W0 | owner answers Q1 to Q10 and A-REQ1-ADR; U1 spec with fact block | U3 spec; `pick_fifo` pure tests can be written | now |
| W1 | U1 spine | — | W0 answered |
| W2 | U2 shortage | U3 auto-constraint | U1 merged |
| W3 | U4 reads and hidden | T1 CLI and action | U2 merged (U4); U1 merged (T1) |
| W4 | T2 demo green | T3 docs | U3, U4, T1 merged |
Merge order into `p2/req1`: U1, U2, U3, T1, U4, T2, T3, then `p2/req1` to trunk after the DONE gates. Conflicts at
merge are resolved by the orchestrator; generated files are regenerated, never merged by hand. U2 and U3 share no file
(U2: requisitions handlers; U3: a new `readiness.py`, its entry point, the awp engine row, the seed). REQ-2 waits for
REQ-1 at trunk (tranche F8).
Critical path: W0 answers -> U1 -> U2 -> U4 -> T2 -> DONE gates -> trunk. U3 and T1 are off it.

## Security rows (one review per wave at DONE, range `<trunk at cut>..<p2/req1 head>`, first-parent)
| Row | What the reviewer proves | Units |
|---|---|---|
| SR1 | Hidden equals missing: fulfil on a hidden requisition answers as unknown before any pick; its constraint absent from lists, counts, events, feed, links; a hidden PO line target shows as no target; movement `For` cell empty as for no requisition; readiness `resolve_via` ids only, filtered; five readers and an agent token, texts and counts equal | U1, U2, U3, U4 |
| SR2 | Both words checked server-side (`requisitions.fulfil`, `materials.move`); `FulfilRequisition` `excluded:reserved`, no MCP propose tool, no `AGENT_MAY_NOT` hole | U1, T1 |
| SR3 | Stock integrity: no negative balance; another MTO line's reservation never taken; two concurrent fulfils of one lot on Postgres leave equal sums | U1 |
| SR4 | No money: no price, value or currency field in the event, the rows, the CLI output, the API payload or a CSV | U1, U4, T1 |
| SR5 | Error and constraint texts name line positions and counts, never another record's text, lot key or location | U1, U2 |
Confidentiality test runs are deferred to the pre-live checklist (`DEFERRED.md`; `process-v3.md` section 9): the walk
rows are written with U4 and not run in gates. U1 to U4 do not touch `tl_core/confidentiality.py` or `SUBJECT_LINKS`,
so no sqlite confidentiality run is due; the hidden-SQL size pin stays in `just pins` and must not move.

## Human gates (approver: the owner; the orchestrator never approves them; each gets an APPROVALS line)
| Id | Gate |
|---|---|
| A-REQ1-ADR | ADR-0060 accepted |
| A-REQ1-1 | Schema merge: `schema/modules/requisitions/events.yaml` (`Requisition.Fulfilled`) and `schema/fixtures/workflows/requisitions-requisition-material.yaml` (guard) |
| A-REQ1-2 | Core and module interfaces: `tl_mod_materials.api.pick_fifo` (contracts section 4) and the new dependency edge (`pyproject.toml`, `uv.lock`) |
| A-REQ1-3 | Access: first use of `requisitions.fulfil`, the two-word rule, the `excluded:reserved` mark |
| A-REQ1-4 | Readiness: the `requisitions_fulfilled` entry point and the awp `CATEGORY` row |
| A-REQ1-SEC | The wave security review verdict |
No migration (ADR-0034), no spend, no contractual workflow.

## Access words
| Word | New? | Table word | Used by |
|---|---|---|---|
| (none) | — | — | REQ-1 adds no access word |
| `requisitions.fulfil` | exists, first use | user | `FulfilRequisition` |
| `materials.move` | exists | user | `FulfilRequisition` (second word, Q2) |
| `core.constraint.waive` | exists | controller | waiving a shortage (clause 6) |

## Pin-list files each unit moves (from `docs/tickets/P2-RT1/STATE.md` TRAPS, L-P2-RT1-2, L-P2-VP2-1; `ls`-checked)
| Unit | Files |
|---|---|
| U1 | `packages/tl-api/tests/test_api_proposals.py` (agent command count +1, printed signed diff); `tests/tools/proposable_exclusions.toml` (+`FulfilRequisition`); `packages/tl-modules/requisitions/tests/test_actions_and_words.py` and `test_module_spec.py` (word per command); `packages/tl-core/src/tl_core/feed/cards.py` `POLICY_EVENT_TYPES` (L-P2-RT1-3); generated catalog and `packages/tl-schema/compat/event-schemas.json` (intended break of a never-emitted event goes to the orchestrator; baseline refresh is a pre-live row); `docs/reference/openapi.baseline.json` compat check (additive); `packages/tl-modules/requisitions/pyproject.toml`, `uv.lock` |
| U3 | `packages/tl-core/tests/test_readiness_registry.py` (+`requisitions_fulfilled`); `packages/tl-modules/awp/src/tl_mod_awp/readiness/engine.py` `CATEGORY`; `dev/seed/demo_project/requisitions.py` and every demo or test that expects a seeded IWP ready (`dev/demos/P2-I2.sh`, `P2-I4.sh`, `P2-I5.sh`, `dev/tour/phase2.py`; the U3 spec greps and lists them) |
| T1 | `packages/tl-tui/tests/test_action_ui_pure.py`, `test_log_actions.py` |
| all | Not moved, and a red there is a defect: `packages/tl-core/tests/test_hidden_sql_size.py`, `packages/tl-core/tests/auth/test_access_words.py`, `tests/services/test_modules_offline.py`, `tests/pins/manifest.json` (no new package) |

## Learnings passed to every unit
L-P2-RT1-2 and L-P2-VP2-1 (pins move in the same unit), L-P2-RT1-3 (`POLICY_EVENT_TYPES`), L-P2-I4B-3 (a blocking
check breaks seeds), L-P2-I3-3 (CLI takes the key a read prints), L-P2-VP1-2 (name the event counted), L-P2-RT1-6
(`ls` every gate path), L-P2-RT1-1 and L-P2-RT1-8 (long gates detached), L-P2-RT1-9 (no Postgres confidentiality run).

## Gates per unit (process-v3 sections 3b, 3c, 9)
`just check`, `just gate-changed`, `just pins` when the diff adds a command, event row or readiness check (U1, U3).
The concurrent-fulfil test (SR3) runs on Postgres once in U1. The whole-suite gate starts detached at C2 (U1, U2, U3
merged). DONE: C2 head green, `just check`, `gate-changed` and `just pins` over everything after C2, the demo on both
databases, the speed budget for the requisition and movement lists.

## Open owner questions (defaults recommended; design section 9)
| # | Question | Default |
|---|---|---|
| Q1 | FIFO key | Receipt received date, then accept time, then lot id |
| Q2 | Fulfil needs `materials.move` too | Yes |
| Q3 | A shortage blocks the work's start | Yes, blocking, phase `start`; a controller may waive |
| Q4 | Reserve for a requisition at approval | No; DEFERRED row |
| Q5 | Auto-constraint for general and CWP-level requisitions | No; DEFERRED rows |
| Q6 | Fulfil location when none named | Anywhere in the project |
| Q7 | One line across several heats | Yes |
| Q8 | Value issued material | No; money stops at the completion line (ADR-0040 d26) |
| Q9 | A return lowers `fulfilled_qty` | No |
| Q10 | Advisory constraint on the schedule activity | No |

## Risks and escalation triggers
| Trigger | Action |
|---|---|
| U3: a seeded IWP that a demo expects ready turns blocked | fix the seed in U3 (fulfil or complete the requisition), never weaken the check |
| The work order fold-in (ADR-0040 d24) is specced without moving the requisition's `start` | the orchestrator adds the condition to that piece; the shortage would silently stop blocking |
| U1 estimate over one sitting | split `pick_fifo` into U1a before U1b |
| `just pins` shows the hidden-SQL statement moved | stop: REQ-1 adds no source part; find what did |
| REQ-2 dispatched before REQ-1 reaches trunk | hold REQ-2 (same `module.py`, `action_ui.py`) |
| The owner answers Q4 yes | a materials schema piece (reservation key) joins as U5 with its own schema gate |

## What not to build
A requisition reservation kind; FEFO or expiry; heat matching; UOM conversion; auto-fulfil on receipt; any price,
value, invoice, payment, charge-back or tax; a web fulfil form; an MCP propose tool; constraints on schedule
activities; fulfil across projects or from a company store; changes to `materials_reserved`; REQ-2 or REQ-3 items.

## Plan check
pending

## Blocked / Decision
None yet.
