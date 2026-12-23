# Increment plan — P2-REGISTER Technical register, first slice: the piping pack with a weld route

Status: planning (plan check done 2026-12-19, GO AFTER FIXES, answered below; no unit is dispatched before the owner's answers)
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
Clause 9 and the per-unit walk rows come early (U1b and U5), not last (RT-1 Q9 lesson).

## Prerequisites (critical path starts here)
| # | Prerequisite | Owner of it | Why |
|---|---|---|---|
| P1 | ADR-0041 HSQL-S1 merged, with the real worst-case statement size recorded; the orchestrator runs the cap test on trunk now so option A or C is known before U1a is specced | process-v3 session; approver the owner (A-REG-0) | two new source parts must fit under the 20,000-byte cap (design 2.6) |
| P2 | P2-RT1 DONE and on trunk | orchestrator | the route, assign, credit source and S7 `form_code` |
| P3 | Owner answers R1 to R19 and accepts ADR-0043, ADR-0044 | owner | schema, words, core interfaces |
| P4 | RT-2a reconfigure, add-step and `on_reject` merged | RT-2a | clause 7 only; U6 waits or moves to REG-2 |
| P6 | P2-QUAL piece U0 merged first: the Route subject registry and `applies_to.subtype` (ADR-0051 d1, d2) | P2-QUAL; approver the owner (ADR-0051 gates) | U3a and U3b consume them; the register builds no route interface |
| P5 | R17 neutral core key text, if the owner says yes (a small core piece, outside this increment) | orchestrator; approver the owner | clause 9 `CreateItem` leg |
Safe to start before P1 (F16): the pure `plan_register_import` (inside U2), the `techreg` section loader and publish
checks (U1b), the fixture ticket and the unit specs. Only the two `ConfidentialSource` declarations, the hidden
walks and reads over items wait for P1.

## Units (process-v3 rule 2: one sitting each; `p` builder piece, `t` cheapest-tier ticket)
Tier rule: `docs/build-spec/01-tiers.md` section 6. A unit is a builder piece when it fails item 2, 5 or 6 (an
interface designed here, schema, access, confidentiality, numbering, a public interface); a ticket when all seven pass
once the pieces it reads are merged. No supervisor-built piece beyond the page stubs (RT-1 D33).
| Unit | Tier | What | Demo clauses green | Review | Gate (approver: owner, APPROVALS id) |
|---|---|---|---|---|---|
| U1a spine | p | Step zero: measure the hidden statement with the item source, record it, stop if it does not fit. Schema `techreg` (record type, two tables, seven events with `class` in `Created`), numbering incl. `allocate_key` for `FW`, eight access words, item `ConfidentialSource`, `child_class(parent)`, `CreateItem` (field `scope_item` writes the link), the neutral key text, the depth lint, all commands `excluded:reserved` | 1 (part) | full | A-REG-1 schema merge; A-REG-2 record type; A-REG-3 words; A-REG-4 item source; A-REG-5 numbering |
| U1b loader and views | p | `techreg` package section loader and publish checks (`item_types`), `views.py` list and detail with hidden filter before every aggregate (visible children counts), the walk world with a restricted item, the `LABEL` constant and its walk test | 1, 9 (CLI leg) | full | A-REG-6 section freeze `item_types` |
| U3a traveler class | p | `cur_route_traveler.class` (second source) written from the subject by the route projector, following `Item.ClassSet`; one Assignment per traveler stated in the offer check; on top of P2-QUAL U0 (subject registry, `applies_to.subtype`, ADR-0051 d1, d2), which the register consumes and does not build | none alone (prepares 4, 9) | full | A-REG-7 schema of `route` (class column); A-REG-8 traveler source |
| U3b travelers | p | the `techreg.Item` row in the route subject registry of ADR-0051 d1 (`when` reader incl. `samples.*`, subtype field `item_type`, IWP through the scope item), `CreateTravelers`, `Item.ReconfigFlagged` and the reconfiguration-due list, the roll-up view and the ITP view (both read-time, filtered) | 3 (flag), 4 (but the both-paths text), 5 (CLI leg), 10 | full | none beyond A-REG-7 |
| U5 confidentiality | p | `SetItemClass` (internal or restricted, one `ClassSet` per item, own-act children kept, 1,000 cap), five-reader walks for CLI, import plan, feed, roll-ups and report rows, the QR-on-inspection and gas-test chains, the IWP walk of R16 | 9 (non-web legs) | full | A-REG-9 confidentiality walks |
| U2 import | p | `plan_register_import` (viewer-scoped rows and counts), direct door (CSV, XLSX), apply re-planned under the applier, `Item.Revised` with before/after, fixed texts incl. `parent not found` and `scope item not found`, external and composed keys, `techreg.import_maps` freeze, `ReviseItem` (no `parent_id`), `SupersedeItem` (class copied), `VoidItem` | 2, 3 | full | A-REG-10 section freeze `import_maps` |
| U4 credit | p | register progress source (Active members, one item type, `None` on zero), both-paths refusals with one neutral text on `CreateTraveler` and the member link, the generic `AddLink` bypass test, parity on both adapters | 4 (refusal), 6 | full | A-REG-11 awp source registration |
| U6 sampling | p | `techreg.samples` freeze, selection job (proposes to a person in slice 1 through the review queue, no agent token), `SelectSample`, penalty on an NDE reject, the RT step via reconfigure, one NDE Assignment per traveler | 7 | full | A-REG-12 section freeze `samples` |
| T-fix | t | piping pack fixture, forms and checklist fixtures, import maps, sample CSV and XLSX (from tables in the spec) | feeds 1, 2 | lite | none |
| T-cli | t | `tl techreg ls`, `show`, `import` groups and `tl report techreg` under `techreg.export` (CSV, formula cells quoted) | 2, 8 | full | none |
| T-gen | t | generator section `techreg` (about 2,000 welds, one restricted iso) and seed `registry.py` ORDER | 8, 9 | full | none |
| T-drv1, T-drv2 | t | demo driver clauses 1 to 5 and 6 to 10 (RT-1 cut its driver in two: 8 clauses were over 400 lines) | all | full | none |
| T-api1, T-api2 | t | GET routes (list, detail, roll-up, ITP, reconfiguration due) with walk rows, `AGENT_MAY_NOT` rows and pins (split as RT-1 T0a: section 6 item 4) | 9 (API leg) | full | none |
| T-webc | t | `WebReadClient` methods and mirror | — | full | none |
| T-web1, T-web2 | t | register list page; item page with traveler steps (plain pages, RT-1 D32) | 5 (web), 9 (web) | full | none |
| T-qr | t | `ScanCardProvider` for `techreg.Item` | 5 (QR), 9 (QR) | full | none |
| T-done | t | module README and AGENTS rows, runbook `docs/runbooks/technical-register.md`, tour shots, DEFERRED rows | all | lite | none |
Count (F14, re-costed): 8 builder pieces (the check's 6 plus the two splits it asked for, U1 and U3) and 12 tickets
(T-drv, T-api and T-web count two each); about 10 to 11 supervisor rounds. The derived import door and its
compensation move to REG-2.

## Waves and order (at most 2 register slots of the 3 heavy agents; F13)
| Wave | Slot A | Slot B | Starts when |
|---|---|---|---|
| W0 | owner answers; specs for U1a, U1b, U3a | T-fix; P1 measured by the orchestrator | now |
| W1 | U1a spine | U3a traveler class (after P2-QUAL U0; if RT-2a's route pieces are in flight, after them) | P1, P2, P3; P6 for U3a |
| W2 | U1b loader and views | U3b travelers | U1a merged (U1b); U1a and U3a merged (U3b) |
| W3 | U5 confidentiality | U2 import | U1b merged |
| W4 | U4 credit | T-cli, T-gen, then T-api1, T-api2 | U3b merged (U4); U1b merged (tickets) |
| W5 | U6 sampling | T-webc, T-web1, T-web2, T-qr | U4 and P4 (U6, else REG-2); T-api2 merged (web, QR) |
| W6 | T-drv1, T-drv2 | T-done | all pieces merged |
Merge order into `p2/register`: T-fix, U1a, U3a, U1b, U3b, U5, U2, U4, T-cli, T-gen, T-api1, T-api2, T-webc, T-web1,
T-web2, T-qr, U6, T-drv1, T-drv2, T-done. P2-QUAL U0 is on the base before U3a; U3a merges against RT-2a in the order the orchestrator names in STATE
(never both in one wave on the route files). Conflicts at merge: the orchestrator resolves them; generated files are
regenerated, never merged by hand (if U5 and U2 both move generated files, U5 merges first and U2 regenerates).
Critical path: P1 and P3 -> U1a -> U1b and U3b -> U4 -> (U6) -> T-drv2 -> DONE gates -> trunk. U2 is off it.

## Security rows (two reviews, F14: one after U5 merges, over `<base>..<U5 merge>`, before U3b's surfaces widen it;
one at DONE over `<U5 merge>..<p2/register head>`, first-parent)
| Row | What the reviewer proves | Units |
|---|---|---|
| SR1 | Hidden equals missing for items and every record that hangs on them (traveler, inspection, assignment, submission, scan codes on item, traveler and inspection, permit and gas test, feed card, report row, import plan row and count, roll-up and child counts), as five readers and an agent token; texts and counts equal | U1a, U1b, U5, U2, T-api, T-web, T-qr |
| SR2 | Import files: size and cell limits through `tl-extract`, no formula evaluation, report cells quoted, no file path from a cell | U2, T-cli |
| SR3 | Words: each command checks its word server-side; slice 1 closed to agents; `VoidItem`, `SetItemClass` never proposable or delegable; a lowered class is a controller act with a reason | all pieces |
| SR4 | Credit only from confirmed steps of Active members; the doer never confirms; one credit path per scope item; the `AddLink` bypass closed; a revision never changes a traveler | U3b, U4 |
| SR5 | A pack cannot declare words, commands, a route key not built, a pset bound outside `techreg.Item`, or code | U1b, U2, U6 |
| SR6 | Keys: one text for a key or parent held by a hidden item in import, create, revise, supersede and `allocate_key`; the core text if R17 is yes | U1a, U2 |

## Human gates (approver: the owner; the orchestrator never approves them itself; each gets an APPROVALS line)
| Id | Gate |
|---|---|
| A-REG-0 | ADR-0041 option chosen and HSQL-S1 merged (prerequisite) |
| A-REG-ADR | ADR-0043 and ADR-0044 accepted |
| A-REG-1 to A-REG-12 | as named in the units table (schema merge, record type, words, item source, numbering, three section freezes, route interface, traveler source, walks, awp registration) |
| A-REG-R17 | the neutral core key text (if yes) |
| A-REG-MCP | any MCP allow line (none in slice 1) |
| A-REG-SEC1, A-REG-SEC2 | the two security reviews' verdicts |

## Gates per unit (process-v3 rules 5, 7)
`just gate-changed` plus the pins the diff moves, `ls`-checked and named in the spec (design section 5 lists them,
F9: the durations-baseline row, `test_hidden_sql_equal_old.py` `TABLES`, `test_module_hooks_api`, `AGENT_MAY_NOT`,
event-catalog `feed_policy` rows, the agent-command count as a printed signed diff); `just gate-pg
tests/confidentiality` for U1a, U3a, U5; the speed budget at U1b (lists), U3b (roll-ups) and at DONE. The whole-suite
gate starts detached as soon as the last piece merges (L-P2-MOD2-6).

## Learnings passed to every unit
L-P2-MOD2-1 and L-P2-MOD3-1 (pins move in the same unit), L-P2-MOD2-2 (pset guards on every write door),
L-P2-MOD3-4 (a copied label takes the class of its source), L-P2-MOD2-5 (both backends in drivers), L-P2-MOD3-3
(run every driver mode before review), L-P2-MOD2-12 (MCP reads at the lowest class), L-P2-I1-2 and L-P2-MOD2-13
(gate per package, detached runs).

## Risks and escalation triggers
| Trigger | Action |
|---|---|
| U1a step zero: the source parts do not fit after HSQL-S1 | stop; the owner decides ADR-0041 option C before any further register unit |
| The depth lint finds a chain ending at a record that is not a source | stop; a subject rule or a source, never a deeper chain |
| A list or roll-up read over 1 s on the full demo project | gate-red; the unit re-cuts its statements |
| P2-QUAL U0 or RT-2a changes the route module files U3a touches | the orchestrator orders the merges and names the owner of each file |
| A pack section shape changes after its freeze | new ADR |

## Plan check
4 PLANCHK docs/tickets/P2-REGISTER/README.md | verdict GO AFTER FIXES (F1 to F6 before U1 is specced; the rest in the unit specs)
F1 HI 2.5 clause 9: `cur_techreg_rollup`, children counts, `last_seq` and the IWP percent count hidden items under a visible parent (restricted iso under a visible line); fix: roll-ups and counts computed in `views.py` with the hidden filter before the aggregate, no stored per-parent totals read as-is, the IWP aggregate rule stated by the owner and walked
F2 HI 3.3: a hidden parent has no fixed text; `removed`/`unchanged` counts and keys may include unreadable items; fix: hidden parent answers `parent not found`, plan lists and counts visible rows only, apply re-plans under the applier's viewer (agent plan differs), import never writes class; limit `SetItemClass` to internal/restricted (privileged has no clearance table: unreadable by all, admin too)
F3 HI 2.5 depth: table omits `qr.ScanCode` on an inspection (code to inspection to traveler stops at the traveler, not a source, so it reads visible), permit/gas test and requisition `for_record_id` chains, and a multi-traveler NDE Assignment (one `traveler_id`); fix: declare `route.Traveler` a `ChildSource` of the techreg source (`root_column subject_id`, measured in step zero) so any chain ending at a traveler is hidden, add a generated depth lint over SUBJECT_LINKS, one Assignment per traveler. Note punch.py:80 `SOURCE_REFUSED` already refuses a punch from a traveler or inspection: verify, do not assume the break
F4 HI seam: nothing creates the item to scope-item link; `route._iwp_of` reads `belongs_to` item to IWP (`IWP_RELATION`), the design says item to scope item; no import-map column, no unit; fix: name the relation, add a `scope_item` column to the weld map and the link write in U2 (and `CreateItem`), U3 provider and U4 source read it
F5 HI seam U1/U2/U5: class copy-down at create and import sits in U5 but U1 owns `CreateItem` and U2 the import, W2 runs U2 and U5 in parallel; fix: a `child_class(parent)` helper in U1 used by U1 and U2; U5 keeps `SetItemClass`, the depth test and the walks
F6 HI/MD credit: (a) supersede or revise leaves old and new item both counting (W012 and W012A); fix: source counts Active items only, numerator and denominator, current `credit_qty`, percent may fall, stated; (b) one scope item with members of two units (iso count, weld inch-dia) sums mixed units; fix: members of one item type per scope item, refused otherwise; (c) zero denominator returns None; (d) engine already first-source-wins (`progress/sources.py`), so both-paths is a guard, but the generic `belongs_to` link command bypasses it: guard the link path, test the bypass; the refusal text is an oracle for hidden members: one neutral text
F7 MD 2.2 events: `Item.Created` has no `class`, `ClassSet` is one event with `root_id`, so rebuild cannot recompute a subtree; fix: `class` in `Created`, one `ClassSet` per item in the unit, lowering never flattens a separately restricted child, `SupersedeItem` copies the old item's class, `ReviseItem` may not change `parent_id`, subtree size bounded per unit
F8 MD R6 vs plan: agents read at the lowest class and propose import, create, revise, sample, but no unit builds an MCP read tool, a `propose_*` tool or the allow line, and routes are closed to agents until allowed (AGENTS.md, RT-1 D27); clause 9 asserts an agent read; fix: slice 1 marks all seven `AGENT_MAY_NOT` or `excluded:reserved` like RT-1 and moves R6 and propose tools to REG-2, or add a named MCP unit with its APPROVALS line
F9 MD pins (5): add `docs/reports/P2-TOOLS/durations-baseline.txt` row `mod-techreg` (S8 fix 3), `test_hidden_sql_equal_old.py` `TABLES` rows for the new source, `test_module_hooks_api` route set, `AGENT_MAY_NOT` rows, event-catalog `feed_policy` rows; the agent-command count is a printed signed diff (S8 fix 1: +N, loop unchanged); name all in the U1 gate, `ls`-checked
F10 MD words (R14): seven are not redundant (supersede under `.item.revise`, publish-derived under `.import`) and delete is `.item.void` (no hard delete: right); missing: export; `tl report techreg` is a bulk CSV under `techreg.view`, ADR-0019 d8 wants a controller CLI act; fix: add `techreg.export` (controller) or state the report needs a controller; the plan view needing `techreg.import` is right
F11 MD tiers: pieces hold cheapest-tier work; after U1b merges these pass 01-tiers 6: pack and form and checklist fixtures, import maps, sample CSV and XLSX (from tables), `tl techreg ls/show/import` groups, `tl report` template, generator section, demo drivers, DEFERRED and docs; U7 T1 (five routes, walk rows, pins, openapi) fails item 4: split as RT-1 T0a/T0b; U7 is about 6 tickets (RT-1 needed 5 page tickets); stay `p`: planner, loaders, handlers, rollup projector, provider, source, selection job; no supervisor-built piece beyond the stubs
F12 MD gaps: the rollup projector, the ITP view and the reconfig-due list (clause 10) belong to no unit; clause 4's both-paths refusal is U4 but U3 is green on it; allocated numbering (`allocate_key`) is built in U1 `CreateItem` but its gate is listed on U2; fix: assign each, move the gate to U1
F13 MD waves: U2 is off the critical path (U3 needs U1 items and the seed only; the flag clause needs `ReviseItem`); fix: W2 U3 + U5, W3 U2 + U4, path U1, U3, U4, U6, U8; RT-2a edits the route files U3 edits but P4 only blocks U6: split U3 into a route-interface piece first in W2, order merges against RT-2a; no wave exceeds 3 slots
F14 MD cost: about 10 supervisor rounds, 6 pieces, 9 to 11 tickets (plan says 5); three dearest: U1 (too big for one sitting: schema, words, source, loader, views, CLI, report, generator, walk; split U1a spine + U1b loader and views, rest to tickets), U3 (core interface under RT-2a contention; interface piece, then fixtures as tickets), U2 (planner, two doors, five commands, XLSX; split derived door and its compensation into its own later piece or REG-2); 'full + security' on U1, U2, U5 plus the wave review is four fresh security reviews, rule 4 allows one per wave: run one after U5 (before U3 widens the surface) and one at DONE on U3 to U7
F15 LO names: `techreg` (module, words, CLI), "Technical register" (UI), `register` (pack section) and `co.acme.techreg.*` are four words; fix: one `LABEL` constant for all user text, a walk test that no rendered page, CLI help or error contains `techreg`, section name `techreg` or document the pair
F16 LO gates and start: gates name no approver; fix: write "owner" and an APPROVALS id per gate; P1 can be measured now by the orchestrator on trunk (the cap test) so A or C is known before U1 is specced; safe to start first: the pure `plan_register_import`, the `techreg` section loader and publish checks, pack fixtures and import maps; only the `ConfidentialSource` and the hidden walk wait for P1; U6 for P4
F17 LO keys: `CreateItem`, `ReviseItem`, `SupersedeItem` and `allocate_key` must raise one text for a key held by a hidden item (core unique rule); a tag or document create naming a hidden item's key is the same oracle; test both
73 sound: zero new SUBJECT_LINKS rows holds for travelers, inspections, assignments, submissions (hops 1 and 2 checked against `_chain_sql`); one planner, two doors; demo-first; clause 9 early; one wave security review scoped to SR rows and a commit range; at most 2 register slots
30

Answers (2026-12-19; design, ADR-0043, ADR-0044 and this plan revised; nothing waived in substance, one fix taken in
another form):
- F1 fixed: no stored per-parent totals (`cur_techreg_rollup` dropped); roll-ups, children counts and report totals are
  computed in `views.py` with the hidden filter before each aggregate; `last_seq` is the item's own; the IWP figure is
  owner question R16 (default: one IWP-level figure, walked so no key, text or count of a hidden member shows); design
  2.1, 2.4, 1.4, 6; clause 9; U1b, U3b, U5.
- F2 fixed: hidden parent answers `parent not found`; plans and counts cover readable rows only; apply re-plans under
  the applier; import never writes a class; `SetItemClass` takes `internal` or `restricted` only; design 2.3, 3.1, 3.3;
  ADR-0044 d1, d3.
- F3 fixed in another form: a `ChildSource` with `root_column subject_id` would hide every traveler on an AWP scope
  item (a child with no root is hidden, `ChildSource` docstring), so `route.Traveler` gets its own `class` column, a
  second `ConfidentialSource` written from its subject by the route projector (owner question R18); QR on an
  inspection, permit, gas test, requisition and scaffold chains listed; one Assignment per traveler; generated depth
  lint in U1a. `punch.py:81` read: `SOURCE_REFUSED` refuses every `SUBJECT_LINKS` type as a punch source, so the
  first draft's three-hop punch row was wrong and is removed. Design 2.5, 1.5; ADR-0043 d4.
- F4 fixed: relation `belongs_to` from item to scope item, written by `CreateItem` (field `scope_item`) and the import
  (map column `scope_item`); the provider reads item -> scope item -> IWP; design 1.4, 3.1, 3.5; U1a, U2, U3b, U4.
- F5 fixed: `child_class(parent)` in U1a, used by `CreateItem` and the import; U5 keeps `SetItemClass`, walks.
- F6 fixed: Active members only, current `credit_qty`, the percent may fall (stated); one item type per scope item;
  zero members returns `None`; only register-written links count (generic `AddLink` bypass tested); one neutral text
  `scope item takes credit another way`; design 1.4; U4.
- F7 fixed: `class` in `Item.Created`; one `ClassSet` per item with `act_id`; lowering keeps own-act children;
  supersede copies the class; `ReviseItem` never changes `parent_id`; 1,000 items per unit; design 2.2; ADR-0043 d4.
- F8 fixed: slice 1 closed to agents (every command `excluded:reserved`, every read `AGENT_MAY_NOT`); R6 now asks to
  open reads and propose tools in REG-2 with an MCP unit; clause 9 says an agent token is refused; design 2.3, 6.
- F9 fixed: the five pins added to design section 5 and the gate paragraph above.
- F10 fixed: eighth word `techreg.export` (controller, CLI only, ADR-0019 d8), owner question R19; clause 8.
- F11 fixed: fixtures, CLI groups and report, generator, demo drivers, docs are tickets; T1 split into T-api1 and
  T-api2; surfaces are six tickets; pieces keep planner, loaders, handlers, provider, source, selection job.
- F12 fixed: roll-up and ITP views and the reconfiguration-due list are U3b; the both-paths refusal is U4 (clause 4
  green on it only after U4); allocated numbering and its gate are in U1a.
- F13 fixed: U3a (now the traveler class only; the route interface is P2-QUAL U0, consumed) in W1 beside U1a and ordered against RT-2a; U3b in W2; U5 and U2 in W3; U2 off the
  critical path; no wave over 2 register slots.
- F14 fixed: re-costed at 8 pieces, 12 tickets, about 10 to 11 rounds; U1 and U3 split; the derived door and its
  compensation go to REG-2; two security reviews (after U5 and at DONE) replace the per-piece security reviews.
- F15 fixed: one `LABEL` constant and a walk test; pack section and packages renamed `techreg`
  (`co.acme.techreg.piping`), so the code name is one word; design 1.1.
- F16 fixed: every gate names the owner and an APPROVALS id (A-REG-0 to A-REG-12, R17, MCP, SEC1, SEC2); P1 measured on
  trunk now; the safe-to-start list is under Prerequisites.
- Coordinator ruling 2026-12-19 (from the quality design, P2-QUAL): a traveler as a confidentiality subject leaks;
  ADR-0043 d4 now says the subject of any record raised against register work is the item only, never the traveler;
  the subject registry and `subtype` come from P2-QUAL U0 (ADR-0051 d1, d2), merged first (prerequisite P6).
- F17 fixed: one text for a hidden key in create, revise, supersede and `allocate_key` (U1a, U2, SR6); the core
  `DuplicateKeyError` text is owner question R17 (a small core piece, prerequisite P5), tested from a tag and a
  document create.

### Second check (2026-12-22, on STATE r2: kit re-plan; GO AFTER FIXES; every finding accepted)
- F1 no `closed` on `Item`; revise, supersede and void take `from: [Active]`; `SetItemClass` takes all three states (walk: a superseded item can still be restricted); property sets on Superseded or Void are refused by a `generic_guards` override in S6.
- F2 R19 stands: the bulk CSV is CLI only (`export: cli`, `export_word: techreg.export`, piece K1); DF4 is gone.
- F3, F4 K1 is a kit piece built first on p2/kit-c3, before the kit's whole suite and security review: G1, G4, G5, G6, conformance rules, ADR-0046 addendum; KIT-2 addendum, owner review PENDING (`docs/tickets/P2-KIT/K1-register-needs.md` on the kit branch).
- F5 `route` is optional in `item_types`; pack 1.0.0 has none, 1.1.0 follows U0.
- F6 S2 is split: S2a (`kit.yaml`, walk, labels; after S1b and K1) and S2b (section, loader, `PackRules`; after S1b).
- F7 order: S5, S6, S4.
- F8 S6 leaves a named seam for `ReconfigFlagged` that S4 fills; the name "S4b" is now S4.
- F9 the S1b port has no allowed difference; custom event hooks move `last_seq`; `parent_id` is `in: [Active]`.
- F10 the reference filter resolves its key inside the count and page statements: no extra statement; unknown and hidden give one empty page.
- F11 T11 names the traveler step and the revision history; IWP and step-state filters get DEFERRED rows (T13).
- F12 the kit is merged here once, after K1 and S12; the security range starts at that merge.
- F13 the kit group help names plurals only (G6, in K1).
- F14 STATE has a line count per item, K1 at 250 to 350.

## Blocked / Decision
None yet. Owner questions R1 to R19: design section 6 (R16 to R19 new from the plan check).
