# P2-REGISTER STATE  r=2 base=6baf295af C=C1 ck=1 gate=n/a wt=/home/user/wt/register
r2 (2026-12-22): planning only, no build, no suite; ck=1 is S1's recorded owner-held red, not run here. S1 and T01 merged and checked against git log. Re-planned on the module kit
(p2/kit, ADR-0046; read in /home/user/wt/kit-s11 and kit-s10). Order of work and units in README hold except as changed here.

## BOARD
S1 p mrg f cc1ab049a spine; hand-written, ported by S1b
T01 t mrg l - weld forms, weld-visual checklist
S1b p stg f - port to kit; waits kit merge, PLANCHK
S2 p stg f - register on kit + pack item_types; after S1b
K1 p todo f - kit gaps G1 G4 G5; spec r3
S3 p blk f - traveler class; waits QUAL U0 (Q1)
S4 p blk f - travelers, roll-up, ITP; smaller; U0
S5 p todo f - SetItemClass, walks; smaller; after S2
S6 p todo f - import, revise, supersede, void; after K1
S7 p todo f - register credit source; after S4
S8 p abn f - sampling moved to REG-2 (Q4)
T02 t todo l - pack yaml, maps, samples; after S2, S6
T03 t todo f - `tl report techreg` only; after S4, K1
T04 t todo f - generator section, seed order, budget
T05 t todo f - roll-up and ITP routes+CLI verbs; after S4
T06 t abn f - kit routes serve list and detail
T07 t abn f - kit client methods exist
T08 t abn f - kit web register page
T09 t abn f - kit web record page
T10 t todo f - QR card for items; after S2
T11 t todo f - demo driver clauses 1-5
T12 t todo f - demo driver clauses 6, 8-10
T13 t todo l - docs (less: no surface docs)

## KIT  what moves, what stays
Moves to `kit.yaml`: item columns, filters, lists (incl. reconfiguration due), detail sections, child items and samples, projector,
confidentiality source, closed states, CLI reads and command verbs, API reads, client, web and terminal log, record page and forms,
conformance case. Declared commands with hooks (S6): revise, supersede, void. Declared as `custom` (own handler): CreateItem (FW key needs
the record id before the create), SetItemClass (many streams), CreateTravelers (bulk), ApplyRegisterImport.
Stays hand-written: pack section loader and publish checks, `PackRules`, import planner and file doors, roll-up and ITP reads with their
two routes and verbs, `tl report`, credit source, traveler class and subject reader (route module is no kit module), QR card, generator,
drivers, `depth_lint`, walks of the register.
S1b ported first as its own piece (yes): S2 declares on a kit module; S1b records old events, rows and refusals before changing (S8 way).

## GAPS  grammar (smallest change; clause). One user each: ADR-0046 bar is two, so Q5.
G1 `choice` filter on a `ref_key` column: the typed key resolved as the viewer, bound on the id; unknown or hidden gives an empty page
   (compile.py, reads.py). Clause 2 `ls --parent`. In K1.
G4 record key `export_word` (default `view_word`) for the export route, verb and link. Clause 8, R19: generic CSV would pass under `techreg.view`. K1.
G5 kit verbs join a module's own CLI group of the same name (verb clash refused); today the whole kit group is skipped. Clause 2
   `tl techreg import` (kit_group.py). K1, before S6.
G6 kit group help carries the module name; design 1.1 LABEL rule. One line, done in S2.
Not taken: record id handed to `prepare` (CreateItem stays custom); psets on kit `show` and terminal page; IWP and step-state filters.

## DIFF  design vs kit, not silently taken (owner or orch may veto, Q6)
DF1 verbs `tl techreg list|show|export` and one per command, not `ls`; clause 2 text changes.
DF2 reads at `/projects/{p}/registers/technical-items` and `/web/p/{p}/registers/technical-items`, no techreg GET routes or client methods.
DF3 terminal log, record page and forms appear; command verbs and forms reach SetItemClass and Void on web and terminal (agents refused).
DF4 until K1 (G4) the item CSV export is open to `techreg.view`.
DF5 no IWP or step-state list filter in slice 1; parent filter from K1.
DF6 item page: no traveler steps (traveler page has them); terminal page and `show` carry no psets or links (web tabs do).
DF7 declared acts answer a missing or hidden target `no such record` and state refusals in kit wording.
DF8 Superseded and Void items refuse SetPsetValues and links.
DF9 web log and export stop at 500 rows, no paging: demo filters by type and parent.
DF10 roll-up and ITP are API and CLI only; no web section.
DF11 design 2.4 `views.py` is the only read layer: now `tl_core.kit.reads`; `views.py` holds roll-up and ITP only.
DF12 commands with a `json` input (CreateItem, import) have no web or terminal form.

## COUNT  estimated, not measured; hand-written production lines, tests excluded
| | before (r1 plan) | after (r2) |
|---|---|---|
| open pieces | 7 (S2-S8) | 8 (S1b S2 K1 S3 S4 S5 S6 S7) |
| open tickets | 12 (T02-T13) | 8 (T02 T03 T04 T05 T10 T11 T12 T13) |
| lines, rest of slice | about 5,000 | about 3,100 (with K1 150 and yaml 100; 400 of the drop is S8 leaving by Q4) |
| merged S1 spine after S1b | 326 (projector, commands, module) | about 125 Python (74 of it the kept model) + 50 yaml |
| new surface files (routes, client, web, CLI reads) | about 12 | about 3 (roll-up and ITP route, verbs, report) |

## DEC
D1 2026-12-21 Owner defaults answer R1-R19; ADR-0043/0044/0041/0050/0051 accepted. Holds: no compat-update, no baseline refresh, no merge to default.
D2 2026-12-21 Hidden-SQL cap: headroom 1,579 before S1; S1 measured 1,403 after the item source, 1,223 with the traveler part (S1 report). Use these (Q2).
D5 2026-12-21 `CreateItem` reads item types through `PackRules`; S2 gives the adopted-package reader.
D6 2026-12-21 siteforms seam (`package_loaders`, `PackageDoc` sections) arrives with p2/kit; `techreg.Item` in LOOKUP_TYPES stays a later ticket with an ADR-0080 line.
D8 2026-12-21 Slice 1 closed to agents; REG-2 carries reads, propose tools, derived door.
D10 2026-12-22 (Q4) clause 7 and S8 go to REG-2. (Q2) S1's measured figure stands. (Q3) p2/kit, holding p2/siteforms, merges here before S1b and S2.
D11 2026-12-22 (Q1) b in principle; S3/S4 keep waiting. They consume of ADR-0051: d1 = the subject registry entry for `techreg.Item` and its pure
    `when` reader (`key`, `credit_qty`, `psets.*`, `samples.*`, IWP via scope item), refusal of undeclared types (S3 needs it to have a traveler
    on an item, S4 to create them); d2 = `applies_to.subtype` matching `item_type`, never with `commodity` (S4; also the route in T02's pack).
    d8 is not consumed. T02's pack publishes its `routes` section only after U0.
D12 2026-12-22 The technical register is built on the kit (S1b, S2 specs); README surface tickets T06-T09 dropped.
## SEC
(none yet; reviews after S5 merges and at DONE, README SR1-SR6; SR1 now includes the five register routes, verbs and pages for this slug)
## OPEN
Q5 G1, G4, G5 have one user each; ADR-0046 sets two for a grammar key. Accept an addendum for the register? needs orch/owner raised r2
Q6 DF1-DF12 accepted? DF3 and DF4 are access matters. needs owner raised r2
Q7 p2/kit is not DONE (S12, wave review, whole suite): merge its head now or at its DONE? S1b starts after. needs orch raised r2
## NEXT
1. Orchestrator: PLANCHK on this file (KIT, GAPS, DIFF); answer Q5-Q7.
2. Orchestrator: merge p2/kit into p2/register; regenerate generated files and pins (S1 and kit both moved module pins); `uv sync`, `just check`.
3. Dispatch S1b (piece), then S2 after it merges. Both `review: full`.
4. r3: specs K1 (may run beside S2: disjoint but for kit_group.py help line, so merge S2 first), S5, T04.
5. r4: S6 after K1 and S2; T02 after S6 freeze; first security review after S5.
6. S3, S4 on QUAL U0; then S7, T05, T03.
## REFS
Specs S1b-kit-port.md, S2-register-items.md; README; reports S1, T01; design technical-register.md (2.3-2.5, 3, 4, 5).
Kit: docs/build-spec/module-kit.md, ADR-0046, P2-KIT/FANOUT.md, reports S7-S11 (p2/kit; S10 web on kit-s10).
Precedent: scaffold `kit.yaml`, `hooks.py`, `module.py`, `tests/kit/data/scaffold_script.json` (record then port).
## TRAPS
Gates take ~45 min over tests/tools or demo seeds; name explicit files. `just check` red at tl_schema.compat and openapi --check (owner-held).
check-pins reads added `len(...) == NN`: assert on names. `uv sync --all-packages` after a new package. Wide `just gen` rewrites
gen_pin_manifest. Postgres confidentiality tree exceeds its part cap (S1): name the files. Kit gates ran with no memory cap (systemd-run missing).
