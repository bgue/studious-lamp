# Technical register: one engine of technical items, a pack per discipline

Purpose: the design of roadmap row 6 (named "technical data app" until 2026-12-19), from which the increment plan
`docs/tickets/P2-REGISTER/README.md` and the ADRs 0043 (engine and packs) and 0044 (import, revisions, numbering)
are cut. Status: design v0.1, 2026-12-19, proposed; plan check pending (in the README). No code here.
It replaces Phase 3 I3 and I4 as written in `09-phase3-plan.md`, and the record and state lists of `piping.md` and
`pressure-testing.md` (section 1.7). Brief §9 M6, §9 M7, §9 M2, §10.5, §12, §25.5.

Inputs read: roadmap `roadmap-2026-12-10.md` rows 5, 6, 8; ADR-0040 and `specs/route-memo.md`; the module designs
`piping.md`, `pressure-testing.md`, `quality.md`, `systems-completion.md`, `materials.md`; the engineering tags
(`schema/modules/engineering/tag.yaml`, `tag_class.yaml`, `docs/modules/engineering/tags.md`); `tl_core/confidentiality.py`
(`SUBJECT_LINKS`, `ConfidentialSource`, `_HOPS = 2`); ADR-0041 (branch `p2/process-v3`, proposed); the RT-1 board
`docs/tickets/P2-RT1/STATE.md` and reports S5, S7, S8, S9; `process-v3.md`; the RT-1 module-acceleration study.

## 0. The answer in one paragraph

One module, code name `techreg` (owner question R1), holds one record type, `techreg.Item`: a uniquely keyed technical
item with an `item_type` that a **pack** defines. A pack is a schema package (the registry, adoption pins and the
workbench exist) that declares item types, their parent types, property sets, numbering rules, import maps, the credit
quantity and the model mapping, plus the Routes of its item types in the `routes` section (ADR-0040 d4). An item has
no discipline state list: what has been done to a weld is its Traveler's step history (ADR-0040 d9, d10). The engine
owns identity, numbering, import, revisions, confidentiality, progress credit, roll-ups and the basic report once, so
electrical and structural steel are packs, not modules. The register adds **no** `SUBJECT_LINKS` row (an item is its
own confidentiality source), but its build still waits on the ADR-0041 headroom work (section 2.6).

## 1. The concept and its relations

### 1.1 What an item is
| Part | Where | Rule |
|---|---|---|
| Identity | `cur_core_record` envelope (id, scope, key, title, status, psets) + `cur_techreg_item` | key unique in the scope (the core rule, `record.yaml` unique `scope, key`); never reused after a void or supersede |
| Type | `item_type` = `<pack discipline>.<type>` (`piping.weld`) | a value, not a record type: item types never need a schema change, a DDL table or a subject row |
| Containment | `parent_id` (one parent; the pack names the allowed parent types per item type) | line > iso > spool > weld; cable > termination; member > connection > bolt group |
| Other ties | existing link relations only (`references`, `belongs_to`, `same_as`, `supersedes`) | no new relation (README §3 "Links") |
| Properties | psets of the pack, bound to `techreg.Item`, required per item type | the pack's required psets are guards on every write door (create, revise, `SetPsetValues`, import; L-P2-MOD2-2) |
| Work done | the item's Traveler (`route.Traveler`, subject = the item) | at most one live traveler per item (RT-1 S6 F4 rule kept) |
| Credit quantity | `credit_qty`, `credit_unit` computed by the pack rule at create and revise | weld: nominal size in inches (inch-dia); cable: length m; member: mass t; default count 1 |
| Class | `class` column, NULL = `internal` | section 2.6 |

Record status (workflow engine, record status only, ADR-0040 d2): `Active`, `Superseded`, `Void`. No other state.
What a person reads as "the state of a weld" (Fit-up done, Visual held, NDE ready) is derived from its traveler steps.

### 1.2 What a pack is
A pack is one schema package, published and adopted through the registry as today (`co.acme.register.piping@1.0.0`).
It may hold these sections, each checked at publish:
- `register.item_types`: key, label, parent types, numbering rule (section 3.4), required psets, credit rule, the
  route id that its travelers use by default, the model mapping, whether a tag stands for it (`tag_family`).
- `psets`: property sets bound to `techreg.Item` (the existing pset section).
- `routes`: the Routes of its item types (ADR-0040 d4, the format frozen at RT-1 S1), `applies_to: {record_type:
  techreg.Item, subtype: piping.weld}`.
- `register.import_maps`: column maps from a line list, iso list, weld list, cable schedule (section 3).
- `register.samples`: sampling rules (the NDE percentage per piping class, the lot and the penalty rule).
- Form templates and checklists that the routes name, as fixtures beside the package (the route names them by
  `form_code`, RT-1 S7).

A pack declares no command, no access word, no state list and no code. A new discipline is a pack; a new kind of
behaviour (say, cable drum genealogy) is an engine change with its own ADR.

### 1.3 Relation to the engineering module's tag classes and tags (decided)
Tags stay in `engineering`; register items do not become tags and tags do not become items.
- **Why separate.** A tag is the operating identity that the owner keeps after handover (instrument, valve, pump,
  equipment), with rename, split and merge, class conformance and ITR templates per class (M8). A register item is a
  construction quantity (10^4 to 10^5 welds on a unit), made by import and driven by a Route. Merging them would
  give every weld the tag lifecycle, or every tag a traveler it does not need.
- **How they meet.** (1) An item type may set `tag_family` (`cable`, `line`): then the item names its tag in `tag_id`
  and its key equals the tag number (one number, never two); the import refuses an item whose tag does not exist.
  (2) Loops and terminations name the instrument and equipment tags they connect by `references` links.
  (3) The register checks keys against the same numbering patterns of the standards edition that tags use
  (`pattern_code`, `segments`, `key_status` ok or violation as `number_status` on tags): one pattern engine.
  (4) The owner's decision "lines are not tags" (`piping.md`) holds by default: `piping.line` has no `tag_family`;
  a project whose client tags lines sets it in its own pack version.

### 1.4 Relation to AWP scope items (decided)
The AWP scope item stays the **budget line** (IWP, commodity, quantity, unit, cost code). Register items are its
**population**: each register item of an IWP has a `belongs_to` link to one scope item of that IWP (the relation
`_IWP_SQL` already reads). A register progress source (the S5 interface, `tl_mod_awp/progress/sources.py`) claims a
scope item that has register members and returns
`fraction = sum(credit_qty x earned fraction of the item's traveler) / sum(credit_qty)`, where the earned fraction
counts **confirmed** steps only (ADR-0040 d20). Consequences: no change to the AWP engine; the manual rules of credit
stay for scope with no register; a scope item is credited by route travelers on itself (RT-1) **or** by register
members, never both (`CreateTraveler` on a scope item with members is refused, and so is a member link to a scope
item with a traveler).

### 1.5 Relation to Routes, Travelers and Assignments (ADR-0040)
- The Traveler's subject becomes a `techreg.Item` (ADR-0040 d9 already names "a technical item from row 6"). The
  route module today loads only `awp.ScopeItem` subjects (`handlers/create.py`, `load_record(..., (SCOPE_ITEM,))`,
  `subject_values`, `_iwp_of`). The register adds a **subject provider** interface to `route`: per record type, the
  `when` values (`item_type`, `key`, `credit_qty`, `psets.*`), the IWP of the subject, and the one-live-traveler
  check. Core interface of the route module: an owner gate (APPROVALS), ADR-0043 decision 5.
- A traveler is created from the register in bulk (`CreateTravelers` for a selection: an iso, a spool, an IWP),
  as the item's pack route says; it is the route's act word `route.traveler.create`.
- A design revision never rewrites a traveler: the register marks the traveler "reconfiguration due" when a `when`
  input changed, and a person or an agent proposes `ReconfigureTraveler` (ADR-0040 d15; built in RT-2a).
- An NDE request to the examination contractor is an **Assignment** of the selected welds' NDE steps (ADR-0040
  d22). A person assignee now; a party assignee once RT-2b lands. No `NDERequest` record.
- A repair is a new attempt on the same traveler, from the step's `on_reject` (ADR-0040 d13): the failed attempt
  stays, the repair index (R1, R2) is the attempt number shown with the key.

### 1.6 Relation to forms, quality and models
- **Forms.** Evidence on a step is a form submission named by `form_code` and version (RT-1 S7). The piping pack
  ships `weld-fitup-record`, `weld-record` (welder stamp, WPS, filler batch as answers), `pwht-record`,
  `nde-report-record`. A field-added weld may be created by a form bound to `CreateItem` (later, section 7).
- **Quality.** ITPs are generated views of a route (ADR-0040 d3; roadmap row 5): the register shows, per item type,
  the ITP of its pack route (inspection steps, point kind, party, checklist). Hold and witness points are linked
  `quality.Inspection` records with the traveler as subject (RT-1 S3). An NCR names the affected items; the Issue
  engine is the quality design's (worktree `p2/des-quality`), and the register only offers "raise against items".
- **Models.** Each pack owns its model-object mapping (owner 2026-12-11, fork 4: no element index): `model_map`
  says which model property carries the item key (spool number on a pipe segment). The `xref` pset (P2-MOD2) is
  bound to `techreg.Item` by the pack, so `GET /records/{id}/locations` and `viewer/open` work for items unchanged.
  Create-from-fragment (P2-MOD3) for items is later.

### 1.7 What happens to the existing designs
| Existing design (v0.1) | Becomes |
|---|---|
| `piping.md` records `Line`, `Isometric`, `Spool`, `Weld`, `BoltedJoint` | item types of the piping pack; their state lists are replaced by routes (`cs-butt-weld`, `spool-fab`, `boltup`) |
| `piping.md` `NDESelectionRule`, `NDERequest`, `NDEResult` | a sampling rule in the pack (`register.samples`), an Assignment of NDE steps, a step fact with a report file |
| `piping.md` `WelderQualification`, continuity | out of the register: a qualification belongs to the crew and roster design (RT-2a) and the route `labour` key; until then the welder is a form answer |
| `piping.md` `BoltupRecord`, tool calibration | a boltup step fact; the calibration check is the route `tools` key (not built) |
| `piping.md` weld log, daily log, NDE backlog, spool tracker, line list, joint register | register lists filtered by item type, with route-step columns; the fast-entry daily log is a later surface |
| `pressure-testing.md` `TestPackage` and its readiness | a later pack item type `piping.test-package` whose members are lines, with a test route (pre-test hold, test, certificate sign, reinstatement); readiness subject as designed |
| `pressure-testing.md` certificate signing | waits for the route `sign` key and the fine-word grants (roadmap row 9) |
| `systems-completion.md` (row 8) | subsystems take tags and register items as members; an item's route is its ITR; ITRs per tag class stay on tags |
| `materials.md` heat to lot to weld | the route `material` key (lot on the step fact), not built; out of the first increment |

## 2. Data model (schema terms)

### 2.1 Tables and projections (generated DDL, AGENTS.md rule 4)
| Table | One row per | Columns (beyond the envelope) |
|---|---|---|
| `cur_techreg_item` | item | `id`, `scope`, `item_type`, `pack` (package id@version), `key`, `local_no`, `parent_id`, `tag_id`, `revision` (the design revision label, `C`), `source_ref` (document revision or import run), `credit_qty`, `credit_unit`, `class`, `key_status`, `pattern_code`, `origin` (`created`, `import`, `supersede`), `superseded_by`, `reconfig_due` (bool), `last_seq` |
| `cur_techreg_sample` | item and examination | `item_id`, `exam` (`rt`, `ut`, `mt`, `pt`, `vt`), `lot`, `reason` (`random`, `penalty`, `full`), `selected_by_event` |
| `cur_techreg_rollup` | parent item, item type of children, step key | `total`, `ready`, `done`, `confirmed`, `held`, `failed` (rebuilt from traveler step rows; read by the line and iso views) |

Indexes: `(scope, item_type, key)`, `(scope, parent_id)`, `(scope, item_type, revision)`. No stored step state: steps
stay in `cur_route_traveler_step` (RT-1).

### 2.2 Streams and events (catalog under module `techreg`, schema gate)
One stream per item (the record id). Events, with the fact-or-act rule of ADR-0031 d10:
| Event | Kind | Payload (main) |
|---|---|---|
| `Item.Created` | act | `item_type`, `pack`, `key`, `local_no`, `parent_id`, `tag_id`, `revision`, `source_ref`, `values` (pset values), `origin` |
| `Item.Revised` | act | `revision`, `source_ref`, `changes` as `{field: [before, after]}` (the before values make an import compensable, ADR-0014 §6) |
| `Item.Superseded` | act | `by_item_id`, `reason` (key change, cut-out) |
| `Item.Voided` | act | `reason`; refused when the traveler has a confirmed step (owner question R8) |
| `Item.ClassSet` | act | `class`, `root_id` (the item the act was made on), `reason` |
| `Item.SampleSelected` | act | `exam`, `lot`, `reason`, `rule` (pack rule id), `trigger` (the reject event id for a penalty) |
| `Item.ReconfigFlagged` | fact (server-written) | the inputs that changed, the traveler id; read by the "reconfiguration due" list |

Import runs write the ordinary events with source `import:<run>` and one correlation id (as the tag import does).

### 2.3 Commands, access words and delegation class
Every write is a module command with its own word (README §3: a controlling act is never a `roles` guard).
| Command | Word | Level | Delegation (ADR-0029 meta) | Offline |
|---|---|---|---|---|
| `CreateItem` (one item, a field weld `FW`) | `techreg.item.create` | user | proposable (an agent drafts from a photo or a text) | none |
| `ApplyRegisterImport` (plan in, events out) | `techreg.import` | controller | proposable (`propose_register_import`, accepted by a controller) | none |
| `PublishDerivedRegisterItems` (ADR-0014 path, create only) | `techreg.import` | controller | proposable | none |
| `ReviseItem` | `techreg.item.revise` | controller | proposable | none |
| `SupersedeItem` | `techreg.item.revise` | controller | proposable | none |
| `VoidItem` | `techreg.item.void` | controller | `excluded:reserved` | none |
| `SetItemClass` (item and its subtree, one unit) | `techreg.item.classify` | controller | `excluded:reserved` | none |
| `SelectSample` (manual, or accepting the selection job's proposal) | `techreg.sample.select` | controller | proposable (the job proposes; a person accepts) | none |
| `CreateTravelers` (a selection of items) | `route.traveler.create` (existing) | user | as RT-2a decides for `CreateTraveler` | none |
| `CompensatePublication` | existing `admin` command | admin | existing | none |

Reads, word `techreg.view` (read): item list (filters item type, parent, IWP, revision, step state), item detail
(fields, psets, parent chain, children counts, traveler steps, samples, links), roll-up by parent, ITP view per item
type, reconfiguration-due list, import plan view (needs `techreg.import`), `tl report techreg`. Offline class of
`techreg.Item`: `none` (items come by import; facts go on the traveler, which is `draft_only`).

### 2.4 Read paths
`tl_mod_techreg/views.py` is the only read layer (RT-1 D3 precedent): API GET routes, the web client, CLI, QR card,
MCP and the report read through it under the viewer. A list is at most 5 statements per page (RT-1 D24); the hidden
filter runs before `LIMIT` and before counts. The speed budget (`tests/perf/test_budget.py`, under 1 s for lists and
the report on the full demo project) is the unit gate for every read (process-v3 rule 5), with the piping demo section
sized at about 2,000 welds so the budget is meaningful.

### 2.5 Confidentiality hops and `SUBJECT_LINKS` rows
Decision: **zero new `SUBJECT_LINKS` rows.** `techreg.Item` is a `ConfidentialSource` (`table cur_techreg_item`,
`class_column class`, `null_class internal`, no children), so an item governs itself (hop 0). The class is copied down:
an item made under a parent takes the parent's class, and `SetItemClass` writes the class on the item and its whole
subtree in one unit. Records that hang on items use the rows that exist:
| Record | Chain | Hops |
|---|---|---|
| `techreg.Item` | itself (source) | 0 |
| `route.Traveler` on an item | traveler -> item (existing row `route.Traveler subject_id`) | 1 |
| `quality.Inspection` of a gate | inspection -> traveler -> item | 2 |
| `assign.Assignment` (NDE request) | assignment -> traveler -> item | 2 |
| `forms.Submission` (step evidence, subject the traveler) | submission -> traveler -> item | 2 |
| `qr.ScanCode` on an item or a traveler | code -> item (1) or code -> traveler -> item (2) | 1 or 2 |
| `quality.PunchItem` raised from a gate inspection's failed answer | punch -> inspection -> traveler (stops) | **3: breaks** |

The last row is the one depth problem: with `_HOPS = 2` the traveler governs, and the traveler has no class of its own.
Rule (ADR-0043 decision 4): a record raised from a register traveler or its inspection names the **item** (or the
traveler) as its subject, never the inspection; the quality design must follow it, and the register's walk test lists
every record type that can hang on an item and asserts its depth is at most 2. A budget-lint check (module-acceleration
idea 5) makes this a design-time check for the next pack.

### 2.6 Dependency on ADR-0041 (stated)
The register's build **depends on the ADR-0041 headroom work landing first** (HSQL-S1, option A, at least). Reasons:
the hidden-record statement is within about 347 bytes of its 20,000-byte cap after RT-1 S8 (unverified base; HSQL-S1
records the real figure first); a new `ConfidentialSource` adds a part to the same statement (its size is not measured:
the `_allowed` clause plus the source join, estimated a few hundred bytes); and a `SUBJECT_LINKS` row costs about 900.
The register needs no row, so option A's roughly 1,200 bytes cover its source part. If the measured source part does not
fit after A, the register waits for option C (stored subject column). Unit U1 of the plan measures the statement with
and without the source and records both figures before any other register code.

## 3. Import, revisions and numbering

### 3.1 One planner, two doors
One pure planner, `plan_register_import(rows, pack, map, existing) -> Plan`, compares a file with the scope's items and
classifies each row `new`, `changed`, `unchanged`, `removed` (in the scope, not in the file, never touched) or
`invalid`, as `tl tag import` does. It is reached by two doors:
1. **Direct** (`tl techreg import FILE --pack P --map M --project P [--apply]`): CSV or XLSX (`tl-extract` readers),
   plan printed; `--apply` (`techreg.import`, controller) writes new and changed rows in one unit, all or nothing,
   source `import:<run>`. This is the revision path.
2. **Derived** (ADR-0014): the line list or weld list is a document revision; a `DocumentSchema` of `target_kind`
   `techreg_items` validates it; `PublishDerivedRegisterItems` publishes the **new** rows only (create only, compensable,
   provenance pset and `derived_from` link). A row that exists is `exists` in the preview, never updated.

### 3.2 Revisions
A changed row is `Item.Revised` with the design revision label from the file (`iso rev C to D`) and before/after values.
A revision never touches the traveler: when a changed field is a `when` input of the item's route configuration,
the register writes `Item.ReconfigFlagged` and the item appears in "reconfiguration due"; the reconfiguration is a
person's act (RT-2a `ReconfigureTraveler`; an agent may propose it). A removed row is listed in the plan and never
voided by the import; a controller voids or supersedes it.

### 3.3 Invalid rows and duplicates (fixed texts; hidden equals missing)
| Case | Plan answer |
|---|---|
| key blank, cells unreadable, unit not the pack's | `invalid: <column> <reason>` |
| the same key twice in the file | both rows `invalid: key repeated in file` |
| parent key in neither the file nor the scope | `invalid: parent not found` |
| parent of a type the item type does not allow | `invalid: parent type not allowed` |
| key held by a voided or superseded item, by an item of another type, by any other record of the scope, **or by an item the viewer cannot read** | `invalid: key not available` (one text for all four, so a hidden item is indistinguishable from a used key; ADR-0016) |
| tag named by a tagged item type does not exist or is hidden | `invalid: tag not found` |
| key breaks the pattern | `new` with `key_status violation` (as tag imports keep violations), shown in the plan |

### 3.4 Numbering rules (per item type, in the pack)
- `external`: the key is a file column, checked against an optional pattern (`line`: `6"-P-200-1045-A1A`).
- `composed`: `{parent.key}-{local}` where `local` is a file column (weld `200-1045-01-W012` under iso `200-1045-01`):
  keys are unique in the scope without a per-iso namespace.
- `allocated`: `{parent.key}-FW{seq:02}` for field-added items, through the core `allocate_key` (numbering
  allocation: builder tier with a human gate, AGENTS.md "Never").
A key is never reused; a key change is `SupersedeItem` (new item, `supersedes` link), never a rename.

### 3.5 Sample piping pack, file layout
```
schema/fixtures/packages/co.acme.register.piping@1.0.0.yaml   # item types, psets, numbering, credit, samples, model map, routes
schema/fixtures/forms/templates/weld-fitup-record.yaml        # form_code weld-fitup-record
schema/fixtures/forms/templates/weld-record.yaml              # welder stamp, WPS, filler batch
schema/fixtures/forms/templates/nde-report-record.yaml        # method, result, report file
schema/fixtures/quality/checklists/weld-visual.yaml           # the visual hold checklist
dev/seed/templates/register-piping-lines.yaml                 # import map: line list
dev/seed/templates/register-piping-welds.yaml                 # import map: weld list (iso, weld no, size, schedule, type, class)
dev/seed/legacy/p200-line-list.csv                            # sample line list of the P200 demo project
dev/seed/legacy/p200-weld-list.xlsx                           # sample weld list, rev C, and a rev D copy for the revision clause
```
The package, in outline (the route uses only keys RT-1 built: `after`, `gate`, `when`, `evidence`, `inspection`,
`credit`, `quantity`; the dial is `controlled`, the only one publish accepts today, RT-1 D1):
```yaml
package: co.acme.register.piping
version: 1.0.0
kind: company
register:
  item_types:
    - key: piping.line
      parents: []
      numbering: {rule: external, pattern: line-number}
      required_psets: [piping_line]          # class, size, service, fluid code
      credit: {unit: count}
    - key: piping.iso
      parents: [piping.line]
      numbering: {rule: external}
      credit: {unit: count}
    - key: piping.spool
      parents: [piping.iso]
      numbering: {rule: composed, local: spool_no}
      credit: {unit: count}
    - key: piping.weld
      parents: [piping.iso, piping.spool]
      numbering: {rule: composed, local: weld_no, field: allocated}
      required_psets: [weld]                 # size_in, schedule, weld_type, shop_or_field, pwht_required
      credit: {unit: inch-dia, from: psets.weld.size_in}
      route: cs-butt-weld
      model_map: {property: Pset_Throughline.WeldNumber}
  samples:
    - id: rt-by-class
      exam: rt
      item_type: piping.weld
      lot: [psets.weld.welder, parent.psets.piping_line.class]
      percent: {A1A: 10, B2C: 5}
      penalty: {on_reject: 2}                # two more welds of the same lot per reject
routes:
  - id: cs-butt-weld
    version: 1
    title: Carbon steel butt weld
    applies_to: {record_type: techreg.Item, subtype: piping.weld}
    dial: controlled
    steps:
      - {key: fitup, name: Fit-up, evidence: {form: weld-fitup-record, version: 1}, credit: {weight: 15}}
      - {key: weld, name: Weld, after: [fitup], evidence: {form: weld-record, version: 1}, credit: {weight: 45}}
      - {key: visual, name: Visual inspection, gate: true, inspection: {point: hold, checklist: weld-visual, party: contractor-qc}, credit: {weight: 15}}
      - {key: pwht, name: Post-weld heat treatment, after: [visual], when: {q: psets.weld.pwht_required, is: true}, credit: {weight: 10}}
      - {key: nde, name: Radiography, after: [visual], when: {q: samples.rt, is: true}, evidence: {form: nde-report-record, version: 1}, credit: {weight: 15}}
```
Two points the format needs and the plan builds: the `subtype` part of `applies_to` (ADR-0040 d4 allows it; RT-1
checks only `awp.ScopeItem`), and the `samples.*` leaf in `when` (a subject value the register provider supplies).
`on_reject` repair steps are added when RT-2a turns that key on.

### 3.6 Electrical and structural steel, in outline (later packs, no engine change expected)
| Pack | Item types (parent) | Key rule | Credit | Route |
|---|---|---|---|---|
| `co.acme.register.electrical` | `elec.cable` (none; `tag_family: cable`), `elec.termination` (cable, two per cable), `elec.loop` (none; references instrument tags) | cable: tag number; termination: `{cable}-{end}` | m, count | `cable-pull` (pull, megger, gland, terminate), `loop-check` |
| `co.acme.register.steel` | `steel.member` (none), `steel.connection` (member), `steel.boltgroup` (connection) | piece mark; composed | t, count | `steel-erect` (set, plumb, bolt snug, pretension, inspect); pretension needs the `tools` key |

## 4. Demo script clauses (demo first; demo project P200 North Refinery)
The acceptance test of every unit (process-v3 rule 1). People: `mokafor` admin, `lhartmann` project engineer
(controller grants by the driver), `cbrooks` piping foreman, `hsato` quality inspector, `treyes` the restricted reader
(the speed-budget viewer), an agent token. Each clause on SQLite and Postgres.
| # | Clause | Expected result |
|---|---|---|
| 1 | publish | `co.acme.register.piping@1.0.0` publishes and P200 adopts it; a pack whose item type names an unknown parent type, a route key not built (`labour`), or a pset not in the package is refused with fixed texts |
| 2 | import | `tl techreg import p200-line-list.csv` then `p200-weld-list.xlsx` (rev C): plan prints `new 1 line, 4 isos, 6 spools, 48 welds`, 2 invalid rows (key repeated; parent not found); `--apply` writes them in one unit; `tl techreg ls --type piping.weld --parent 200-1045-01` lists 12 |
| 3 | revise | the rev D weld list: plan `changed 3, new 2, removed 1, unchanged 42`; apply; weld `200-1045-01-W012` shows rev D with before/after; its traveler is unchanged and listed under "reconfiguration due" because `pwht_required` changed |
| 4 | travelers | `CreateTravelers` for iso `200-1045-01`: 12 travelers, the visual hold inspections created and linked; a second traveler on a weld is refused; a traveler on the IWP's weld scope item (which has register members) is refused |
| 5 | record | `cbrooks` records fit-up and weld on W012 (forms evidence by `form_code`) from the web traveler page and the item's QR card; visual is not ready until `hsato` records and verifies the hold |
| 6 | credit | `lhartmann` confirms fit-up and weld on 4 welds; the IWP's weld scope item earned percent moves by `sum(inch-dia x confirmed weight) / sum(inch-dia)`; a recorded but unconfirmed weld moves nothing; the doer cannot confirm own work (ADR-0040 d23) |
| 7 | sample | the selection job proposes RT on 10 % of the lot (welder `J. Lee`, class A1A); `lhartmann` accepts; the selected welds' travelers are flagged; after reconfiguration the NDE step appears only on them (needs RT-2a reconfigure; else this clause moves to REG-2) |
| 8 | report | `tl report techreg --type piping.weld` writes one row per weld (key, iso, rev, size, credit qty, steps confirmed, NDE) in CSV under 1 s on the full demo project, as `treyes` and as `lhartmann` |
| 9 | hidden | `SetItemClass restricted` on iso `200-1045-02`: as `treyes` (internal) the iso, its welds, travelers, inspections, assignments, QR cards, feed lines, report rows and the import plan's key all answer exactly as missing ids (`key not available` for an import row); as `lhartmann` they are visible; an agent token reads at the lowest class |
| 10 | ITP and roll-up | the ITP view of `piping.weld` lists the visual hold and the RT step with points and parties; line `6"-P-200-1045-A1A` shows the roll-up `fitup 12/48 confirmed, weld 8/48, visual 4/48` |

Clause 9 fixes RT-1's open Q9 for this module: an item carries a real class in a running server, so the hidden clause
runs against the real API, not a patched source.

## 5. Pin list and surface effects
What adding the module moves (RT-1's 54 small shared-file edits, `module-accel.md` section 1; S8 and S9 existed only for
this class; L-P2-MOD2-1, L-P2-MOD3-1). Every unit's gate names the pins its diff moves, `ls`-checked (RT-1 D15, D16).
| Registration or pin | Moved by | A manifest generator would produce it |
|---|---|---|
| `schema/modules/techreg/*.yaml`, generated DDL, catalog, `openapi.json` | U1, U7 | design block to yaml (idea 4); generated as today |
| `schema/settings/access-words.yaml` (+7 words) and `tests/.../test_access_words` count | U1 | yes (idea 14), owner-approved block |
| module-roles snapshot, `test_module_role_seams` | U1 | derived pin (idea 2) |
| `proposable_exclusions.toml` rows, `test_api_proposals` command-count sum, `AGENT_MAY_NOT` | U1, U2 | rows yes; agent-command count stays a signed printed diff |
| `test_modules_offline` count (+1 type) | U1 | derived pin |
| `tl_core/modules.py` `IN_TREE_SURFACES` or module-owned hook refs (RT-1 D26) | U1 | closed-directory hooks (idea 7) |
| `ConfidentialSource` in the module, `test_hidden_sql_size` headroom line | U1 | no: confidentiality stays hand-written and reviewed |
| `SUBJECT_LINKS` | none (decision 2.5) | n/a |
| route subject provider registration (`route` module) | U3 | no: core interface |
| awp progress source registration (`register()` in `spec()`) | U4 | no |
| numbering patterns in the standards edition | U2 | no |
| `tl_testkit` webhook `scenario.py` rows, `cards.py` `POLICY_EVENT_TYPES` (a `feed_policy: none` event) | U1, U2 | scenario rows derived from the catalog (idea 7) |
| twin walk counts (`_FULL["api"]`), `tests/confidentiality` walk file for techreg | U5, U7 | walk matrix rows (idea 6); the hidden world stays hand-written |
| `tl_web` `PAGE_MODULES` (both lists), `walk.py` `NO_RECORD_TEXT`, reads mirror count | U7 | yes (idea 1) |
| CLI `OLD_GROUPS` (+1 `techreg`) | U1 | yes |
| `ScanCardProvider` row for `techreg.Item` (ADR-0030) | U7 | yes |
| `tl report` registration (`reports` hook) | U1 | yes |
| `pyproject.toml` entries, `uv.lock` | U1 | yes (clone, idea 8) |
| seed `registry.py` ORDER and the `techreg` generator section | U1 | no |
| `docs/build-spec/DEFERRED.md` rows | each unit | no |
Kit: the conformance kit (idea 3) would replace the module's `test_module_spec.py` and `test_commands_wiring.py`.
If the generator (idea 1) and derived pins (idea 2) are built first, U7 shrinks to one ticket; the plan does not assume
it.

## 6. Open owner questions (each with a recommended default)
| # | Question | Gate | Default |
|---|---|---|---|
| R1 | Module code name: `techreg` (words `techreg.*`, CLI `tl techreg`) or `register` | new words | `techreg`: "register" is already a verb in commands (`RegisterDocument`), a function name (`register_source`) and a page name (code register, welder register); the user-facing title stays "Technical register" |
| R2 | Tags and items stay separate, an item naming its tag when its type is tagged (1.3) | schema | yes |
| R3 | One record type `techreg.Item` with pack item types, not one record type per item type (no X5a type packages) | schema, core interface | yes |
| R4 | Item class copied down and set by subtree (`SetItemClass`); no `SUBJECT_LINKS` row | confidentiality | yes |
| R5 | Register build waits on ADR-0041 HSQL-S1; waits for option C if the measured source part does not fit | confidentiality, schedule | yes |
| R6 | Register reads open to agents at the lowest class (MCP read tools), unlike RT-1 D27 | access | yes, per the 2026-12-11 Q9 principle and the 2026-12-13 MCP-read answer |
| R7 | The AWP scope item is the budget line and register items its population (1.4) | core interface (awp) | yes |
| R8 | A revision never voids; `VoidItem` is refused when the traveler has a confirmed step (supersede instead) | schema | yes |
| R9 | Repair welds keep the key and show the attempt (`W012 R1`); a cut-out that replaces the weld is `SupersedeItem` with a new key (`W012A`) | numbering | yes |
| R10 | NDE percentages change only by a pack version (admin publish); the selection job proposes and a controller accepts | access | yes |
| R11 | The welder is a form answer until the `labour` key and the crew record (RT-2a); no continuity block in REG-1 | schema | yes; P3-Q6 hard or soft continuity stays open |
| R12 | Line milestone words (Installed, Tested, Reinstated) are roll-up counts now; milestone labels later | none | yes |
| R13 | Test packages become a pack item type with a test route (later unit), replacing the M7 state list | schema | yes |
| R14 | The seven access words below | access | approve as listed |
| R15 | No money in the register: credit quantity and earned fraction only; values stay with the Assignment completion rows (ADR-0040 d26) | money | yes |

New access words (all in one table for the owner's system-wide access review):
| Word | Level | Commands | Agent |
|---|---|---|---|
| `techreg.view` | read | every register read, `tl report techreg` | reads at the lowest class (R6) |
| `techreg.item.create` | user | `CreateItem` | proposes |
| `techreg.item.revise` | controller | `ReviseItem`, `SupersedeItem` | proposes |
| `techreg.item.void` | controller | `VoidItem` | never (`excluded:reserved`) |
| `techreg.item.classify` | controller | `SetItemClass` | never (`excluded:reserved`) |
| `techreg.import` | controller | `ApplyRegisterImport`, `PublishDerivedRegisterItems`, the plan view | proposes |
| `techreg.sample.select` | controller | `SelectSample` | proposes (selection job) |
Existing words reused: `route.traveler.create`, `route.step.*`, `assign.*`, `quality.inspection.plan`, `admin` for
`CompensatePublication` and pack publishing through the registry.

## 7. Risks, and what not to build now
| Risk | Mitigation |
|---|---|
| Hidden-record statement cap and hop depth: the source part may not fit; a three-hop record (punch from a weld inspection) reads at the traveler | U1 measures first; ADR-0041 A before U1, C if needed; subject rule 2.5 and a depth test over every record type that can hang on an item |
| Scale: 10^4 to 10^5 items and streams; list reads, roll-ups and the report must stay under 1 s | demo section of about 2,000 welds; rollup projection; speed budget as the unit gate; no per-row step reads (RT-1 D24) |
| Route coupling: register U3 changes the route module (subject provider) while RT-2a changes it too | U3 after RT-2a's route pieces merge, or a declared file split; the orchestrator names the order |
| Pack format freeze: a wrong section shape costs a new ADR | freeze only the sections U1 and U2 use; `samples` and `model_map` frozen in their units |
| Import as an existence oracle | one text for every unavailable key (3.3); the plan needs `techreg.import` |
| Class copied down drifts (a child made later under a restricted parent) | the class is taken from the parent at create and import in the same unit; a walk test makes a child under a restricted parent |
| Duplicate NDE and pressure-test designs survive in old docs | `piping.md` and `pressure-testing.md` carry a pointer to this design |

Not now: the Strict dial and offsite spool-shop work stations; material lots and heat genealogy (`material` key);
welder qualification and continuity (`labour` key, crew record); tool calibration on boltup (`tools` key); certificate
signing (`sign` key, row 9); test packages; electrical and steel packs; the inbound NDE endpoint and party readers
(external accounts); the bulk NDE-report uploader; offline daily log and the phone outbox; field-weld creation by form;
create-from-fragment for items; per-step visibility; fragnet export; a generated manifest layer (unless built first as
the platform work of the module-acceleration study).
