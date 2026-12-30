# P2-REGISTER STATE  r=6 base=1e3fdaa40 C=C1 ck=0 gate=n/a wt=/home/user/wt/register
r6 (2026-12-25): planning only, no suite; ck=0 is the green base (not re-run). Specs T05, T03, T11, T12a, T12b; report hook stub committed.
README units and order of work hold except as changed here.
## BOARD
S1 p mrg f cc1ab049a spine; hand-written, ported by S1b
T01 t mrg l - weld forms, weld-visual checklist
K1 p mrg f e00dcc5ff kit needs G1 G4 G5 G6
S1b p mrg f c345c1ed4 port to the kit
S2b p mrg f c9ec85d65 pack item_types, loader
S2a p mrg f 7c75f1bc9 kit.yaml, walk, labels
S5 p mrg f 4135076ff SetItemClass; 1,000 items per act
S6a p mrg f 924ee3285 revise, supersede, void
S6b p mrg f a021f0c63 import; after S6a
S6c p mrg f ed96219a9 import: words to codes, warnings
S6d p mrg f 9a52e8f4b credit, key and supersede after a pack upgrade
SX1 p mrg f 408117cbd fixes of the first security review
S3 p mrg f ead6795f9 traveler class, `subject_reads`; headroom 1,217
S4a p mrg f a2538f808 travelers on items, required values, pack 1.1.0
S4b p mrg f a043ee364 roll-up, ITP, flag, void
S4c p mrg f 15c753334 `CreateTravelers`, cap 30 since PG4
S7a p mrg f c90ae4859 earned progress
S7b p mrg f c90ae4859 with S7a
S8 p abn f - sampling moved to REG-2
T02a t mrg l d034075ce pack 1.0.0
T02b t mrg l 10793dbec maps, samples
T03 p mrg f 8a8a8e223 report only; full list dropped, kit
T04 p mrg f ff823126c generator section techreg
PF1 p mrg f 1cba2ef3b class filter cost of two lists
PF2 p mrg f 1678c6155 eight lists at ten times the demo
PF3 p mrg f 10fc4acf0 register lists; many links, many own rows
T05 p mrg f 998fd8ca2 roll-up, ITP on record read
T06 t abn f - kit routes serve list and detail
T07 t abn f - kit client methods exist
T08 t abn f - kit web register page
T09 t abn f - kit web record page
T10 p mrg f 0db0f6315 QR card for items; none for agents
T11 p mrg f 6aa2e04f4 clauses 1-5 pass on both
S9 p mrg f dbc94bec7 new traveler clears CHANGED
T12a p mrg f f3e002980 clauses 8-10 pass on both
T12b p mrg f d31edce19 clause 6, credit legs
T13a t mrg l - DEFERRED rows, written by orch
T13 p mrg f 5ea784a77 runbook, reference, package pages
S10 p mrg f ed15f4885 confirm, refuse, void doors

## COUNT  estimated, not measured; hand-written production lines; tests, demo drivers (T11, T12) and docs (T13) not counted
| item | lines | item | lines |
|---|---|---|---|
| K1 | 250-350 | S4a / S4b | 450 / 300 |
| S1b (Python about 125, yaml 50) | 175 | S5 | 200 |
| S2a | 100 | S6a / S6b | 250 / 420 |
| S2b | 250 | S7 | 300 |
| S3 | 200 | T03 / T04 / T05 / T10 | 80 / 200 / 120 / 80 |
Total about 3,450 (r6: T03 shrunk, T05 one seam).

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
D23 2026-12-23 S6 split: S6a changes, S6b import (over 400 lines)
D24 2026-12-23 S5 (S2a F1, F5): never restricted parent with internal child; column `class_act`; kept = restricted by its own act; S6a carries the act on supersede
D25 2026-12-23 Import map is a file (`--map`), no `import_maps` pack section in this slice (A-REG-10 unused); `--skip-invalid` as tag import
D26 2026-12-23 T04 fails 01-tiers section 6 (1, 4, 7): a piece. Pack 1.0.0 lives in `dev/seed/demo_project/data/`, published and adopted, never under `schema/fixtures`; T02 splits, T02a before T04
D27 2026-12-23 `restricted` is read by admin and document_controller only: T11/T12 use mokafor or ipetrov, not lhartmann, for "visible" in clause 9
D28 2026-12-23 Reference lookup is 20,101 bytes at 500 ids: S6a chunks `kit.reads._look_up` at 200 (kit change); list page ceiling 5 statements. Hidden-SQL: S5, S6, T02, T04 cost 0 (headroom 1,403); next growth is S3 traveler class (about 180, D2), not S4 or S5
D30 2026-12-23 T02a: a property set applies to every item type (`applies_to` is the record type), so pack 1.0.0 has no `required` property; sets stay required at create by name

D37 2026-12-25 (S3) the traveler class lives in a new table `cur_route_traveler_class`, not a column of `cur_route_traveler` (design 2.5): inspections are planned before `Traveler.Created`, and a source row must exist by then. Optional event field `subject_class`; owner-class
D38 2026-12-25 (S4a) `ITEM_SUBJECT.values` is the one refusal door (not Active, pack gone, required value empty); no new `TravelerSubject` field. Bulk creation calls the route handler directly (the command is not proposable)
D39 2026-12-25 (S7) the credit figure and the one-path refusal read members with no viewer (R16, design F6), returning a fraction or yes/no only; every other register read keeps its filter
D40 2026-12-25 (S4a stop) `CreateTravelers` needs the register permission and the route permission (`CreateTraveler`), checked in its handler; `under` is a record input, not a target. Split off as S4c

D41 2026-12-25 (T05) roll-up and ITP are computed sections of the register record read (`ModuleSpec.detail_sections`), so every door has them and no route is added (Q27)
D42 2026-12-25 (T03) full list is `tl techreg export`; only the report is built, one for all types (Q29)
D43 2026-12-25 (T11, T12) demo drivers are pieces (01-tiers 6 items 1, 4); T12 split so clauses 8-10 do not wait for S7
## SEC
F1 LO fixed@SX1 (S6a review) old internal item replaced under a restricted parent: its readers see the hidden successor's bare id in events, history and activity; no key or text; that a successor exists already shows from the state. Decide at the wave review.
First review 2026-12-23 @9801e05bb: 0 HI, 2 MD, 5 LO; SR6 pass; not covered: Postgres, a person with a grant in another project only, live webhooks and stream, S6b.
F2 MD fixed@SX1: a restricted successor leaves the replaced item and its children readable
F3 MD fixed@SX1 (filing); generic agent reads Q17
F4 LO open -> Q18: a plain user changes a value by SetPsetValues, no controller word
F5 LO F6 LO F7 LO fixed@SX1: pack binds sets elsewhere; repeated YAML key; control characters in values
(reviews after S5 merges and at DONE, README SR1-SR6; SR1 includes the register routes, verbs and pages for `technical-items`)
D29 2026-12-23 S5 starts beside S2b (its code is committed, the overlap is `testing.py`). The column `class_act` is on a rebuildable table, no event change; schema gate logged at merge, owner review pending (Q14)
D31 2026-12-23 (was Q15) Required values per item type: S4 adds an optional list `required_values` (`<set>.<property>`) to an entry of `techreg.item_types` (additive, no core change), lints it, and refuses a traveler while one is empty; pack 1.1.0 fills it. Until S4 a missing value is neither refused nor marked for pack 1.0.0
D32 2026-12-23 (was Q16) shop welds come from import only (S6b); `CreateItem` makes field welds. T11/T12 follow
D33 2026-12-23 (S5 blk) `KitCase.moves` (state -> callable) in the conformance suite, only for a state no command reaches; S6a replaces it with `paths`. MAX_SUBTREE 5000 to 2000: on Postgres one act of 2,001 items holds the write lock 12 s; larger by parts
D34 2026-12-23 permissions snapshot: the orchestrator adds the one entry of a new command by hand (the tool also rewrites the owner-held baselines), logged owner review PENDING
D35 2026-12-23 (S5 review) an item restricted with no act under an internal parent is its own act; S6a gives such a successor a new `act_id`, so a raise and lower of its parent leaves it restricted. The class walk goes through the viewer filter (no exception to the AGENTS.md rule). One act sets at most 1,000 items: 2,000 took 12 s on Postgres, over the 10 s lock timeout
D36 2026-12-23 (S6a) the revise command is `ReviseRegisterItem` (`ReviseItem` is a materials command; names are global); `VoidItem` stays declared and answers in the kit's texts; the kit suite excuses an act from a terminal form only for a json input, as it does a create; a successor drops links to scope items the actor may not read, silently
## OPEN
Q8 DF1 (verbs list/show/export; demo clause 2 text) taken as default: review PENDING. needs owner raised r3
Q9 DF3 (terminal and web forms for SetItemClass and Void, each with `confirm`) taken as default: review PENDING. needs owner raised r3
Q10 KIT-2 addendum (K1 grammar) review PENDING; orchestrator adds the APPROVALS line at merge. needs owner raised r3
Q11 D22 against the design line "the pack's required psets are guards on every write door": default D22; the other answer is a core opt-in (`ModuleSpec.keeps_required`) that refuses to clear a required value. needs owner raised S2b
Q12 Children of a superseded or voided item stay under it; supersede does not move them: default yes. needs owner raised r4
Q13 D25 (no `import_maps` pack section) review PENDING. needs owner raised r4
Q14 D24 adds one column (schema gate); D28 changes kit code. needs owner raised r4
Q16 Revising `local_no` leaves a composed or allocated key as it was (FW09 on a key ending FW01), which create refuses. Default: S6b makes revise refuse it with create's text; a new number is a replacement. needs owner raised S6a review
Q17 Agents read internal items through the generic `get_record` and `search_records` though D8 closes slice 1 to agents. Default: as every record type, lowest class only. needs owner raised SX1
Q18 A user without `techreg.item.revise` can change an Active item's property value by `SetPsetValues` (kit `while_open`; in the history, credit quantity not updated). Recommended: controller only; until answered it stays. needs owner raised SX1
Q19 `SupersedeItem` of an open item under a restricted parent makes a restricted successor; the old item stays readable (existing test says so), so readers see it as replaced. Default: stays. needs owner raised SX1 review
Q15 Hidden-SQL statement is 18,597 bytes for `user:treyes`: under the 20,000 cap, 97 over the 1,500 warning margin (ADR-0041), so tl-core `test_the_alias_saving_keeps_headroom` is red since S1. Not loosened. Choices: ADR-0041 option C (HSQL-S2, stored subject column; schema, interface and confidentiality gates; first step a spike) or a smaller margin until then. needs owner raised checkpoint 2026-12-23
Q20 A traveler made before its item is superseded or voided stays live: steps can still be recorded and confirmed (credit counts Active items only). Default: stays until `VoidTraveler` (QUAL U0b). needs owner raised r5
Q21 Demo clause 10 says the ITP view shows the RT step; the pack's `nde` step has no `inspection` (ADR-0051 d9), so it is not listed. Default: not listed; T12 follows. needs owner raised r5
Q22 The refusal `scope item takes credit another way` tells a reader that something takes credit, even a member they may not read. Default: accepted (design F6); for the wave security review. needs owner raised r5
Q23 S7 reads members with no viewer for the stored credit figure and for the one-path refusal; AGENTS.md allows no read without the class filter. Precedent: `TravelerSource` (RT-1). Allow it for these two, or count only what the acting user may see? needs owner raised r5
Q23 answered 2026-12-30: yes for the stored figure, only the total is shown. The refusal half is Q33.
Q33 answered 2026-12-30: yes. It was: may the refusal of a second credit path (`scope item takes credit another way`) count an item the person may not read? It tells them that something hidden is there. The text names nothing.
Q34 answered 2026-12-30: both are fine for the initial version; asked again before first site use. It was (S7 review F1, F2): may a reader of a package see two more things about a restricted item behind its total? (a) `IWP.ProgressRecorded` carries who acted on it and when; (b) the refusal of an item of another type tells which type the hidden one is. Recommended: yes to both. If no to (a): a system actor and a fresh correlation id.
Q24 Until sampling exists the `nde` step is never in a traveler and its 15 leaves the denominator: a weld can show 100 % with no radiography. Default: kept, stated as a limit; alternative: every weld gets the `nde` step until sampling decides. needs owner raised S4a review
Q25 `RetireSchemaPackage` looks only at the project's adoption: after a project moved to a newer version the old one can be retired while travelers run on it; `route_of` then refuses every step of them (by reading: `source.py` `_PACKAGES_SQL`, `handlers/step.py`). Older than the register. Default: refuse retiring while a live traveler uses the version (a module hook in schemareg, own piece). needs owner raised S4b review
Q26 ANSWERED 2026-12-26 by the owner: yes. Table, switch, missing hides, one rebuild: `docs/tickets/P2-HSQL/`. More than two hops: a later, separate question.

Q27 T05 adds a core interface: `KitDetail.sections` and `ModuleSpec.detail_sections` (additive; API answers gain `sections`). Default: accept; alternative: two routes and four doors. needs owner raised r6
Q28 Roll-up counts of traveler steps need only `techreg.view`, not `route.view`. Default: yes. needs owner raised r6
Q29 Clause 8: report is `tl report technical-register`, all types (no `--type`), size = credit quantity, no NDE column. Default: accept. needs owner raised r6
Q30 The item's QR card records nothing; clause 5 records on the web traveler page. Default: accept for this slice. needs owner raised r6
Q31 (QUAL U1a) `test_the_alias_saving_keeps_headroom` (red, Q15) gets further off with the Issue row: spare 1,217 to about 290 (112 with a class source, which ADR-0050 d4 excludes). Default: stays red, not loosened; HSQL-S2 is Q26. needs owner raised r6
Q32 An agent token reads unrestricted records of every module, closed ones too, on the generic routes (`GET /records`, `/records/{id}`, `/history`: `record.read` is an `AGENT_MAY` row); "closed to agents" (R6, RT-1 D27) covers the module routes only. Restricted records stay hidden. Default: leave it, a printed known limit in demo clause 9; the other way: generic reads leave out the types of closed modules for agents (one core piece). needs owner raised T12a
Q35 (closing security review F2) A blocked readiness check names in its wording that a hold point was rejected, and counts inspections, also when the inspection belongs to a restricted item (`2/4 ... 2 hold point rejected`), on the API, MCP, the event history, live updates and webhooks; only the Checks read says `Some blocking records are not available to you.` It names no item. ADR-0016 lists it as a known limit, owner review PENDING. Default: kept for the initial version, asked again before first site use; the alternative drops the wording and leaves the counts, at every door. needs owner raised closing review

## NEXT
1. Dispatch T05 and T03 side by side (builder), beside QUAL U0b. T11 may take the next slot (needs nothing open).
2. `openapi.json`: T05 and U0b both regenerate it; the later merge runs `just gen`.
3. S7a, then S7b, then T12b.
4. T13 last.
5. Wave security review (SR1, SR3, SR4, SR5; with T03, T05, S10), range from the p2/kit merge (D20): running 2026-12-30.
6. P2-QUAL U0b owns the route module: no register ticket edits `tl_mod_route` beside it.

## REFS
r6 specs: T05-rollup-itp-doors.md, T03-report.md, T11-demo-1-5.md, T12a-demo-8-10.md, T12b-demo-credit.md; stub `report_rows.py`.
r5 specs: S3-traveler-class.md, S4a-travelers.md, S4b-views-flag-void.md, S7-credit-source.md, T13a-deferred-rows.md.
Specs S1b-kit-port.md, S2a-item-register.md, S2b-pack-item-types.md, S5-set-item-class.md, S6a-revise-supersede-void.md, S6b-import.md, T04-generator-section.md; K1: docs/tickets/P2-KIT/K1-register-needs.md (p2/kit-c3, /home/user/wt/kit-c3).
README; reports S1, T01; design technical-register.md (2.3-2.5, 3, 4, 5). Kit: module-kit.md, ADR-0046, P2-KIT/{FANOUT,STATE}.md.
Precedent: scaffold `kit.yaml`, `hooks.py`, `module.py`, `tests/kit/data/scaffold_script.json` (record then port).

## TRAPS
Gates take ~45 min over tests/tools or demo seeds; name explicit files. `just check` is green on the base.
check-pins reads added `len(...) == NN`: assert on names. `uv sync --all-packages` after a new package. Wide `just gen` rewrites
gen_pin_manifest. Postgres confidentiality tree exceeds its part cap (S1): name the files. Kit gates ran with no memory cap (systemd-run missing).
`just gate PATHS` is one process: set TL_GATE_PYTEST_ARGS="-n 2 --dist loadfile" for tl-api, tl-cli, tl-tui, tl-web; never for tests/tools.
Orchestrator shell: `set -e` does nothing at the top level of a tool command here; run guarded steps as `bash -euo pipefail <<'E'` (found 2026-12-24, T10 merge). A merge that adds an entry point needs `uv sync --all-packages` before its tests.
