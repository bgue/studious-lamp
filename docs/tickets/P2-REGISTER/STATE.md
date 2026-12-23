# P2-REGISTER STATE  r=3 base=6baf295af C=C1 ck=1 gate=n/a wt=/home/user/wt/register
r3 (2026-12-22): planning only, docs; no build, no suite; ck=1 is S1's recorded owner-held red, not run here. S1 and T01 merged (checked against git log).
Plan check on r2: GO AFTER FIXES, all accepted (README, second check). K1 spec is on p2/kit-c3. README units and order of work hold except as changed here.

## BOARD
S1 p mrg f cc1ab049a spine; hand-written, ported by S1b
T01 t mrg l - weld forms, weld-visual checklist
K1 p mrg f e00dcc5ff kit needs G1 G4 G5 G6
S1b p mrg f c345c1ed4 port to the kit
S2b p disp f - pack item_types, loader
S2a p mrg f 7c75f1bc9 kit.yaml, walk, labels
S5 p todo f - SetItemClass all three states; after S2a
S6 p todo f - import, revise, supersede, void; after S5
S3 p blk f - traveler class; waits QUAL U0
S4 p blk f - travelers, roll-up, ITP, flag seam; U0
S7 p todo f - register credit source; after S4
S8 p abn f - sampling moved to REG-2
T02 t todo l - pack 1.0.0, maps, samples; after S2b, S6
T03 t todo f - `tl report techreg`, full list; after S4
T04 t todo f - generator section, seed order, budget
T05 t todo f - roll-up and ITP routes, verbs; after S4
T06 t abn f - kit routes serve list and detail
T07 t abn f - kit client methods exist
T08 t abn f - kit web register page
T09 t abn f - kit web record page
T10 t todo f - QR card for items; after S2a
T11 t todo f - demo clauses 1-5; step, revision history
T12 t todo f - demo clauses 6, 8-10
T13 t todo l - docs; DEFERRED: IWP, step-state filters

## COUNT  estimated, not measured; hand-written production lines; tests, demo drivers (T11, T12) and docs (T13) not counted
| item | lines | item | lines |
|---|---|---|---|
| K1 | 250-350 | S4 | 550 |
| S1b (Python about 125, yaml 50) | 175 | S5 | 300 |
| S2a | 100 | S6 | 600 |
| S2b | 250 | S7 | 150 |
| S3 | 200 | T03 / T04 / T05 / T10 | 150 / 200 / 200 / 80 |
Total about 3,200 to 3,300.

## DEC
D1 2026-12-21 Owner defaults answer R1-R19; ADR-0043/0044/0041/0050/0051 accepted. Holds: no compat-update, no baseline refresh, no merge to default.
D2 2026-12-21 Hidden-SQL cap: S1 measured 1,403 headroom after the item source, 1,223 with the traveler part.
D5 2026-12-21 `CreateItem` reads item types through `PackRules`; S2b gives the adopted-package reader.
D6 2026-12-21 siteforms seam arrives with p2/kit; `techreg.Item` in LOOKUP_TYPES stays a later ticket with an ADR-0080 line.
D8 2026-12-21 Slice 1 closed to agents; REG-2 carries reads, propose tools, derived door.
D10 2026-12-22 Clause 7 and S8 go to REG-2.
D11 2026-12-22 S3/S4 wait for P2-QUAL U0: subject registry entry for `techreg.Item` with its `when` reader (ADR-0051 d1), `applies_to.subtype` (d2); d8 not consumed.
D12 2026-12-22 The register is built on the kit; README surface tickets T06-T09 dropped.
D13 2026-12-22 (F1) No `closed` on Item. Revise, supersede, void `from: [Active]`; SetItemClass all three states (walk row: superseded can be restricted). S6 refuses psets on Superseded/Void by a `generic_guards` override.
D14 2026-12-22 (F2, R19) Item CSV is CLI only: `export: cli`, `export_word: techreg.export`. DF4 gone. DF9: HTTP export not paged, `tl` export pages; full list is T03.
D15 2026-12-22 (F3, F4) K1 first, on p2/kit-c3, branch p2/kit-k1-register-needs, before the kit's whole suite and security review. KIT-2 addendum, owner review PENDING.
D16 2026-12-22 (F5, F6) `route` optional; pack 1.0.0 without, 1.1.0 after U0. S2 split into S2a, S2b.
D17 2026-12-22 (F8) S6 leaves the seam `flag_reconfig(uow, item_id, inputs)` in `tl_mod_techreg/reconfig.py`, a no-op; S4 fills it (`Item.ReconfigFlagged`).
D18 2026-12-22 (F12) One merge of p2/kit, after K1 and S12; the register's security range starts at that merge.
D19 2026-12-22 (Q5) G1, G4 accepted with one user each (ADR-0046 addendum, in K1). (Q6) CreateItem stays custom; DF2, DF5-DF12 accepted as corrected. (Q7) S1b starts when the kit's whole suite and review are done.
D20 2026-12-23 p2/kit (closed) merged into p2/register: the one merge of D18, the register security range starts at that merge. The merge took the kit's schema-derived lists; `patterns.yaml` keeps both patterns, each `gap_free: true`
D21 2026-12-23 S1b: `Item.Created` stays a declared insert; class `internal` reads as NULL, an unknown word is hidden from all. S6 import writes class through `classes.normal`, `key_status` never "" (F2), and its tests compare `updated_at` of the envelope (F3)
D22 2026-12-23 S2b: a create names the required property SETS; a missing or cleared required VALUE is accepted and shown as not conforming, as everywhere else in the core (`services/psets.BLOCKING_KEYWORDS`), and stays in the history. No core change. S4 refuses to offer a traveler on an item whose required values are missing (Q11)

## SEC
(none yet; reviews after S5 merges and at DONE, README SR1-SR6; SR1 includes the register routes, verbs and pages for `technical-items`)

## OPEN
Q8 DF1 (verbs list/show/export; demo clause 2 text) taken as default: review PENDING. needs owner raised r3
Q9 DF3 (terminal and web forms for SetItemClass and Void, each with `confirm`) taken as default: review PENDING. needs owner raised r3
Q10 KIT-2 addendum (K1 grammar) review PENDING; orchestrator adds the APPROVALS line at merge. needs owner raised r3
Q11 D22 against the design line "the pack's required psets are guards on every write door": default D22; the other answer is a core opt-in (`ModuleSpec.keeps_required`) that refuses to clear a required value. needs owner raised S2b

## NEXT
1. done (K1, S12, kit suite and review).
2. done (D20).
3. S2a and S2b are out, side by side. `review: full`.
4. Next round: specs S5, S6, T04; order S5, S6, S4. S5 and S6 confirm forms carry `confirm` (DF3); S6 carries D13, D17.
5. T02 after S2b and S6; first security review after S5.
6. S3, S4 on QUAL U0; then S7, T05, T03.

## REFS
Specs S1b-kit-port.md, S2a-item-register.md, S2b-pack-item-types.md; K1: docs/tickets/P2-KIT/K1-register-needs.md (p2/kit-c3, /home/user/wt/kit-c3).
README; reports S1, T01; design technical-register.md (2.3-2.5, 3, 4, 5). Kit: module-kit.md, ADR-0046, P2-KIT/{FANOUT,STATE}.md.
Precedent: scaffold `kit.yaml`, `hooks.py`, `module.py`, `tests/kit/data/scaffold_script.json` (record then port).

## TRAPS
Gates take ~45 min over tests/tools or demo seeds; name explicit files. `just check` red at tl_schema.compat and openapi --check (owner-held).
check-pins reads added `len(...) == NN`: assert on names. `uv sync --all-packages` after a new package. Wide `just gen` rewrites
gen_pin_manifest. Postgres confidentiality tree exceeds its part cap (S1): name the files. Kit gates ran with no memory cap (systemd-run missing).
`just gate PATHS` is one process: set TL_GATE_PYTEST_ARGS="-n 2 --dist loadfile" for tl-api, tl-cli, tl-tui, tl-web; never for tests/tools.
