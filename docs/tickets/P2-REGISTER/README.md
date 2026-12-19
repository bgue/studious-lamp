# Increment plan — P2-REGISTER Technical register, first slice: the piping pack with a weld route

Status: planning (plan awaiting a plan check, below; no unit is dispatched before it and the owner's answers)
Purpose: the units, order, gates and security rows that build the first slice of roadmap row 6, the way of
`docs/build-spec/process-v3.md` (demo first, units not tickets). Contract: ADR-0043 and ADR-0044 (proposed); design
`docs/build-spec/module-designs/technical-register.md`. Integration branch `p2/register` (cut from trunk after P2-RT1
is DONE and HSQL-S1 is merged); unit branches `p2/register-u<n>-<slug>`, worktrees `/home/user/wt/register-u<n>`.

## Objective
On the P200 demo project a controller publishes the piping pack, imports a line list and a weld list, revises the
weld list, creates weld travelers, and a foreman records welds that a controller confirms; the IWP's weld scope item
earns by inch-dia from confirmed steps only; a restricted iso and everything on it answer as missing. Online only;
person assignees only; no material lots, welder qualification, tool calibration, Strict dial or test packages.

## Demo (`dev/demos/P2-REGISTER.sh`, both backends; the acceptance test of every unit)
Clauses 1 to 10 of the design, section 4: 1 publish, 2 import, 3 revise, 4 travelers, 5 record, 6 credit,
7 sample (needs RT-2a reconfigure; else moved to REG-2), 8 report, 9 hidden, 10 ITP and roll-up.
Clause 9 and the per-unit walk rows come early (U1 and U5), not last (RT-1 Q9 lesson).

## Prerequisites (critical path starts here)
| # | Prerequisite | Owner of it | Why |
|---|---|---|---|
| P1 | ADR-0041 HSQL-S1 merged, with the real worst-case statement size recorded | process-v3 session; owner gate (confidentiality) | the register's source part must fit under the 20,000-byte cap (design 2.6) |
| P2 | P2-RT1 DONE and on trunk | orchestrator | the route, assign, credit source and S7 `form_code` |
| P3 | Owner answers R1 to R15 and accepts ADR-0043, ADR-0044 | owner | schema, words, core interfaces |
| P4 | RT-2a reconfigure, add-step and `on_reject` merged | RT-2a | clause 7 only; U6 waits or moves to REG-2 |

## Units (process-v3 rule 2: one sitting each; `p` builder piece, `t` cheapest-tier ticket)
Tier rule: `docs/build-spec/01-tiers.md` section 6. Every unit below except U7 fails item 5 or 6 (schema, access,
confidentiality, numbering, a public interface) or item 2 (the interface is designed here, not in the tree), so it is a
builder piece. U7's tickets pass all seven once U1 and U5 are merged.
| Unit | Tier | What | Demo clauses green | Review | Sec rows | Human gate |
|---|---|---|---|---|---|---|
| U1 spine | p | Step zero: measure the hidden-record statement with and without the `techreg` source, record both in the report; stop if it does not fit. Then module `techreg`: schema (record type, three tables, seven events, numbering, workflow `Active/Superseded/Void`), seven access words, `ConfidentialSource`, `register` package section loader and publish checks (`item_types` only), sample pack fixture, `CreateItem`, `views.py` list and detail, `tl techreg ls/show`, `tl report techreg`, generator section (about 2,000 welds), demo script skeleton, the module's walk world with a restricted item | 1, 8, 9 (CLI and report legs) | full + security | SR1, SR3, SR5 | schema merge; record type; access words; section freeze (`item_types`); confidentiality source |
| U2 import | p | `plan_register_import`, direct door (CSV, XLSX), apply, `Item.Revised` with before/after, fixed invalid texts incl. `key not available`, composed and external numbering, `register.import_maps` freeze, derived door `PublishDerivedRegisterItems` and compensation, `ReviseItem`, `SupersedeItem`, `VoidItem` | 2, 3 (without the reconfig flag) | full + security | SR1, SR2, SR3 | numbering; section freeze (`import_maps`) |
| U3 travelers | p | route subject provider interface (route module), `techreg` provider (`when` values incl. `samples.*`, IWP via `belongs_to`), `applies_to.subtype`, `CreateTravelers`, `Item.ReconfigFlagged` on revision, the weld route `cs-butt-weld` v1 and its forms and checklist fixtures | 3 (flag), 4, 5 (CLI leg) | full | SR3, SR4 | core interface (`route`) |
| U4 credit | p | register progress source over member scope items; the both-paths refusals; credit rule per item type; parity on both adapters | 6 | full | SR4 | awp source registration (APPROVALS line, interface exists) |
| U5 confidentiality | p | `SetItemClass` with subtree, class copied down at create and import, the depth test over every record type that can hang on an item, five-reader walks for CLI, report, import plan, feed | 9 (all non-web legs) | full + security | SR1, SR3 | confidentiality |
| U6 sampling | p | `register.samples` freeze, the selection job (proposes), `SelectSample`, penalty on an NDE reject, the RT step via reconfigure; NDE steps offered as an Assignment to a person | 7 | full | SR3 | section freeze (`samples`) |
| U7 surfaces | 4 t | T1 API GET routes (list, detail, roll-up, ITP, reconfiguration due) with their walk rows; T2 `WebReadClient` methods and mirror; T3 web register list and item page (plain pages, RT-1 D32) with `PAGE_MODULES` stubs committed by the supervisor; T4 `ScanCardProvider` for `techreg.Item` (1 hop) | 5 (web, QR legs), 9 (web, QR, API legs), 10 | full each (access word and viewer path) | SR1 | MCP allow lines only if T1 adds tools (it does not) |
| U8 done | t | module README and AGENTS rows, runbook `docs/runbooks/technical-register.md`, tour shots, DEFERRED rows, `just demo P2-REGISTER` both backends | all | lite | none | none |
Count: 6 builder pieces and 5 tickets (U7 is four, U8 one). The demo driver is part of each piece (each adds its
clauses), not a ticket of its own (RT-1 cut its driver three times; module-acceleration idea 10).

## Waves and order (at most 2 register slots of the 3 heavy agents)
| Wave | Slot A | Slot B | Starts when |
|---|---|---|---|
| W0 | owner answers; the orchestrator writes U1 and U2 specs (one page each) | HSQL-S1 (prerequisite P1, not a register unit) | now |
| W1 | U1 spine | free | P1, P2, P3 |
| W2 | U2 import | U5 confidentiality | U1 merged (file split: U2 owns `handlers/import*`, `plan.py`; U5 owns `handlers/classify.py`, walk files; neither edits `views.py`) |
| W3 | U3 travelers | U7 T1 then T2 (sequential tickets) | U2 merged (U3); U5 merged (T1) |
| W4 | U4 credit | U7 T3, T4 | U3 merged (U4); T2 merged (T3) |
| W5 | U6 sampling | U8 done | U4 merged and P4 (U6); else U6 goes to REG-2 |
Merge order into `p2/register`: U1, U2, U5, U3, T1, T2, U4, T3, T4, U6, U8. Conflicts at merge: the orchestrator
resolves them; generated files are regenerated, never merged by hand (if U2 and U5 both move generated files, U2
merges first and U5 regenerates).
Critical path: P1 and P3 -> U1 -> U2 -> U3 -> U4 -> (U6) -> U8 -> DONE gates -> trunk.

## Security rows (one wave review at DONE over `<trunk before REGISTER>..<p2/register head>`, first-parent)
| Row | What the reviewer proves | Units |
|---|---|---|
| SR1 | Hidden equals missing for items and every record that hangs on them (traveler, inspection, assignment, submission, scan code, feed card, report row, import plan row), as five readers and an agent token; counts and texts equal | U1, U2, U5, U7 |
| SR2 | Import files: size and cell limits through `tl-extract`, no formula evaluation, CSV report cells quoted against formula injection, no file path from a cell | U2 |
| SR3 | Words: each command checks its word server-side; `VoidItem` and `SetItemClass` are never proposable or delegable; agents propose import, revise, create and sample only; a lowered class is a controller act with a reason | U1 to U6 |
| SR4 | Credit only from confirmed steps; the doer never confirms; one credit path per scope item; a revision never changes a traveler | U3, U4 |
| SR5 | A pack cannot declare words, commands, a route key not built, a pset bound outside `techreg.Item`, or code | U1, U2, U6 |

## Human gates (named; the orchestrator never approves them itself)
ADR-0043 and ADR-0044 acceptance; schema merge `schema/modules/techreg/`; the record type `techreg.Item`; the seven
access words; the `register` package section freezes (`item_types`, `import_maps`, `samples`); the route subject
provider (core interface); the confidentiality source and walks (with the security review); numbering allocation of
field-added items; any MCP allow line (none planned); the ADR-0041 option the owner picks (prerequisite).

## Gates per unit (process-v3 rules 5, 7)
`just gate-changed` plus the pins the diff moves, `ls`-checked and named in the spec (design section 5 lists them);
`just gate-pg tests/confidentiality` for U1 and U5; the speed budget at U1 (lists and report) and at DONE. The
whole-suite gate starts detached as soon as the last piece merges (L-P2-MOD2-6).

## Learnings passed to every unit
L-P2-MOD2-1 and L-P2-MOD3-1 (pins move in the same unit), L-P2-MOD2-2 (pset guards on every write door),
L-P2-MOD3-4 (a copied label takes the class of its source), L-P2-MOD2-5 (both backends in drivers), L-P2-MOD3-3
(run every driver mode before review), L-P2-MOD2-12 (MCP reads at the lowest class), L-P2-I1-2 and L-P2-MOD2-13
(gate per package, detached runs).

## Risks and escalation triggers
| Trigger | Action |
|---|---|
| U1 step zero: the source part does not fit after HSQL-S1 | stop; the owner decides ADR-0041 option C before any further register unit |
| A record type needs a third hop to reach an item | stop; the subject rule of ADR-0043 decision 4 or a design change, never a deeper chain |
| A list read over 1 s on the full demo project | gate-red; the unit re-cuts its statements |
| RT-2a changes the route module files U3 touches | the orchestrator orders the merges and names the owner of each file |
| A pack section shape changes after its freeze | new ADR |

## Plan check
pending (a planner-tier pass over this plan, the design and ADR-0043 and ADR-0044 before any spec is written).

## Blocked / Decision
None yet. Owner questions R1 to R15: design section 6.
