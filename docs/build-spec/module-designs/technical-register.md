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
own confidentiality source, and so is the traveler), but its build still waits on the ADR-0041 headroom work
(section 2.6).

## 1. The concept and its relations

### 1.1 What an item is
| Part | Where | Rule |
|---|---|---|
| Identity | `cur_core_record` envelope (id, scope, key, title, status, psets) + `cur_techreg_item` | key unique in the scope (the core rule, `record.yaml` unique `scope, key`); never reused after a void or supersede |
| Type | `item_type` = `<pack discipline>.<type>` (`piping.weld`) | a value, not a record type: item types never need a schema change, a DDL table or a subject row |
| Containment | `parent_id` (one parent; the pack names the allowed parent types per item type) | line > iso > spool > weld; cable > termination; member > connection > bolt group; fixed at create (`ReviseItem` may not change it; a move is a supersede) |
| Other ties | existing link relations only (`references`, `belongs_to` to the scope item, `same_as`, `supersedes`) | no new relation (README §3 "Links") |
| Properties | psets of the pack, bound to `techreg.Item`, required per item type | the pack's required psets are guards on every write door (create, revise, `SetPsetValues`, import; L-P2-MOD2-2) |
| Work done | the item's Traveler (`route.Traveler`, subject = the item) | at most one live traveler per item (RT-1 S6 F4 rule kept) |
| Credit quantity | `credit_qty`, `credit_unit` computed by the pack rule at create and revise | weld: nominal size in inches (inch-dia); cable: length m; member: mass t; default count 1 |
| Class | `class` column, NULL = `internal`; only `internal` or `restricted` | section 2.5 |

Record status (workflow engine, record status only, ADR-0040 d2): `Active`, `Superseded`, `Void`. No other state.
What a person reads as "the state of a weld" (Fit-up done, Visual held, NDE ready) is derived from its traveler steps.

Names (plan check F15): `techreg` is the code name everywhere in code (module, record type, words, CLI group
`tl techreg`, pack section `techreg`, packages `co.acme.techreg.*`); every user-facing text (page titles, CLI help
prose, report headers, feed cards, errors) takes the label from one constant `LABEL = "Technical register"` in
`tl_mod_techreg/names.py`, and a walk test asserts that no rendered page, help text or error message contains the
word `techreg` outside a command or word name.

### 1.2 What a pack is
A pack is one schema package, published and adopted through the registry as today (`co.acme.techreg.piping@1.0.0`).
It may hold these sections, each checked at publish:
- `techreg.item_types`: key, label, parent types, numbering rule (section 3.4), required psets, credit rule, the
  route id that its travelers use by default, the model mapping, whether a tag stands for it (`tag_family`).
- `psets`: property sets bound to `techreg.Item` (the existing pset section).
- `routes`: the Routes of its item types (ADR-0040 d4, the format frozen at RT-1 S1), `applies_to: {record_type:
  techreg.Item, subtype: piping.weld}`.
- `techreg.import_maps`: column maps from a line list, iso list, weld list, cable schedule (section 3).
- `techreg.samples`: sampling rules (the NDE percentage per piping class, the lot and the penalty rule).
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
**population**. The link is named (plan check F4): relation `belongs_to` **from the item to one scope item**, written
by the register only (`link_source` `import` or `by_module techreg`), by `CreateItem` (field `scope_item`) and by the
import (map column `scope_item`, the scope item's key). The scope item already `belongs_to` its IWP, so the item's IWP
is item -> scope item -> IWP (the route module's `_iwp_of` reads one `belongs_to` hop to an IWP today; the register's
subject-registry reader reads two, section 1.5).
A register progress source (the S5 interface, `tl_mod_awp/progress/sources.py`) claims a scope item that has register
members and returns `sum(credit_qty x earned fraction) / sum(credit_qty)` over **Active** members only, numerator and
denominator, with each item's current `credit_qty`; the earned fraction counts **confirmed** steps only (ADR-0040 d20).
A supersede or a revision can therefore lower the percent; that is intended and stated in the report. Rules (F6):
- a scope item takes members of **one item type** (one credit unit); a member link of another type is refused;
- no Active member (zero denominator) returns `None`, so the scope item falls back to the manual rules of credit;
- a scope item is credited by route travelers on itself (RT-1) **or** by register members, never both: `CreateTraveler`
  on a scope item with members, and a member link to a scope item with a traveler, are refused with one neutral text,
  `scope item takes credit another way` (no count or key of members, so a hidden member is not revealed);
- the source counts only links written by the register, so a `belongs_to` link added by the generic `AddLink` command
  is never a member (no bypass); a test proves it.
The IWP percent is an aggregate over members a reader may not all see (F1): owner question R16 (section 6).
No change to the AWP engine.

### 1.5 Relation to Routes, Travelers and Assignments (ADR-0040)
- The Traveler's subject becomes a `techreg.Item` (ADR-0040 d9 already names "a technical item from row 6"). The
  route module today loads only `awp.ScopeItem` subjects (`handlers/create.py`, `load_record(..., (SCOPE_ITEM,))`,
  `subject_values`, `_iwp_of`). The register **consumes** the Route subject registry and `applies_to.subtype` of
  ADR-0051 d1 and d2 (quality piece U0, P2-QUAL, merged first) and declares `techreg.Item` in it: subtype field
  `item_type`, the `when` values (`key`, `credit_qty`, `psets.*`, `samples.*`) and the IWP through the scope item.
  It builds no route interface (ADR-0043 decision 5).
- The subject of any record raised against register work (a traveler, an issue, a punch, an NCR) is the **item
  only**, never a traveler (ADR-0051 d1).
- A traveler is created from the register in bulk (`CreateTravelers` for a selection: an iso, a spool, an IWP),
  as the item's pack route says; it is the route's act word `route.traveler.create`.
- A design revision never rewrites a traveler: the register marks the traveler "reconfiguration due" when a `when`
  input changed, and a person proposes `ReconfigureTraveler` (ADR-0040 d15; built in RT-2a).
- An NDE request to the examination contractor is **one Assignment per traveler** (RT-1 D9: an assignment line names
  one traveler, so an assignment over several welds would govern by one weld's class). A batch of selected welds is
  offered as one Assignment each, grouped in the list by lot. A person assignee now; a party assignee after RT-2b.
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
| `piping.md` `NDESelectionRule`, `NDERequest`, `NDEResult` | a sampling rule in the pack (`techreg.samples`), an Assignment of NDE steps, a step fact with a report file |
| `piping.md` `WelderQualification`, continuity | out of the register: a qualification belongs to the crew and roster design (RT-2a) and the route `labour` key; until then the welder is a form answer |
| `piping.md` `BoltupRecord`, tool calibration | a boltup step fact; the calibration check is the route `tools` key (not built) |
| `piping.md` weld log, daily log, NDE backlog, spool tracker, line list, joint register | register lists filtered by item type, with route-step columns; the fast-entry daily log is a later surface |
| `pressure-testing.md` `TestPackage` and its readiness | a later pack item type `piping.test-package` whose members are lines, with a test route (pre-test hold, test, certificate sign, reinstatement); readiness subject as designed |
| `pressure-testing.md` certificate signing | waits for the route `sign` key and the fine-word grants (roadmap row 9) |
| `systems-completion.md` (row 8) | subsystems take tags and register items as members; an item's route is its ITR; ITRs per tag class stay on tags |
| `materials.md` heat to lot to weld | the route `material` key (lot on the step fact), not built; out of the first increment |

## 2. Data model (schema terms)

### 2.1 Tables (generated DDL, AGENTS.md rule 4)
| Table | One row per | Columns (beyond the envelope) |
|---|---|---|
| `cur_techreg_item` | item | `id`, `scope`, `item_type`, `pack` (package id@version), `key`, `local_no`, `parent_id`, `tag_id`, `revision` (the design revision label, `C`), `source_ref` (document revision or import run), `credit_qty`, `credit_unit`, `class`, `key_status`, `pattern_code`, `origin` (`created`, `import`, `supersede`), `superseded_by`, `reconfig_due` (bool), `last_seq` (this item's own events only) |
| `cur_techreg_sample` | item and examination | `item_id`, `exam` (`rt`, `ut`, `mt`, `pt`, `vt`), `lot`, `reason` (`random`, `penalty`, `full`), `selected_by_event` |
| `cur_route_traveler` (existing, route module) | traveler | gains `class` (NULL = `internal`), section 2.5 |

Indexes: `(scope, item_type, key)`, `(scope, parent_id)`, `(scope, item_type, revision)`. **No stored per-parent
total** (plan check F1): roll-ups, children counts and the line and iso progress are computed in `views.py` from the
item rows and `cur_route_traveler_step` with the hidden filter applied **before** each aggregate, so a restricted iso
under a visible line adds nothing to the line's counts for a reader who cannot read it. No column of a parent is
derived from its children. Steps stay in `cur_route_traveler_step` (RT-1).

### 2.2 Streams and events (catalog under module `techreg`, schema gate)
One stream per item (the record id). Events, with the fact-or-act rule of ADR-0031 d10:
| Event | Kind | Payload (main) |
|---|---|---|
| `Item.Created` | act | `item_type`, `pack`, `key`, `local_no`, `parent_id`, `tag_id`, `scope_item_id`, `revision`, `source_ref`, `values` (pset values), `origin`, **`class`** (the parent's at create, by `child_class(parent)`) |
| `Item.Revised` | act | `revision`, `source_ref`, `changes` as `{field: [before, after]}` (the before values make an import compensable, ADR-0014 §6); `parent_id` is never a changed field |
| `Item.Superseded` | act | `by_item_id`, `reason` (key change, move, cut-out); the new item's `Item.Created` copies the old item's class |
| `Item.Voided` | act | `reason`; refused when the traveler has a confirmed step (owner question R8) |
| `Item.ClassSet` | act | `class`, `reason`, `act_id` (the act that set the subtree); **one event per item** in the unit, so a rebuild recomputes every class from that item's own stream |
| `Item.SampleSelected` | act | `exam`, `lot`, `reason`, `rule` (pack rule id), `trigger` (the reject event id for a penalty) |
| `Item.ReconfigFlagged` | fact (server-written) | the inputs that changed, the traveler id; read by the "reconfiguration due" list |

Class rules (F7): `SetItemClass` raising a subtree writes one `ClassSet` per item; lowering a subtree never lowers a
child that was restricted by its own act (its last `ClassSet` names another `act_id` than the parent's); a unit sets
at most 5,000 items (a larger subtree is refused with a count, and set by parts). Import never writes a class
(it takes `child_class(parent)`). Import runs write the ordinary events with source `import:<run>` and one
correlation id (as the tag import does).

### 2.3 Commands, access words and delegation class
Every write is a module command with its own word (README §3: a controlling act is never a `roles` guard). Slice 1
(P2-REGISTER) is closed to agents like RT-1 (D19, D27; plan check F8): every command carries `delegation:
excluded:reserved` and every read route and the report are `AGENT_MAY_NOT` rows. The column "REG-2" is what the owner
is asked to open later (question R6), with a named MCP and propose-tool unit and its allow line.
| Command | Word | Level | Slice 1 | REG-2 (proposed) | Offline |
|---|---|---|---|---|---|
| `CreateItem` (one item, a field weld `FW`) | `techreg.item.create` | user | excluded:reserved | proposable | none |
| `ApplyRegisterImport` (re-plans under the applier, then writes) | `techreg.import` | controller | excluded:reserved | proposable | none |
| `PublishDerivedRegisterItems` (ADR-0014 path, create only; REG-2) | `techreg.import` | controller | not built | proposable | none |
| `ReviseItem` | `techreg.item.revise` | controller | excluded:reserved | proposable | none |
| `SupersedeItem` | `techreg.item.revise` | controller | excluded:reserved | proposable | none |
| `VoidItem` | `techreg.item.void` | controller | excluded:reserved | excluded:reserved | none |
| `SetItemClass` (`internal` or `restricted` only; item and subtree) | `techreg.item.classify` | controller | excluded:reserved | excluded:reserved | none |
| `SelectSample` | `techreg.sample.select` | controller | excluded:reserved | proposable (selection job) | none |
| `CreateTravelers` (a selection of items) | `route.traveler.create` (existing) | user | as RT-1 | as RT-2a decides | none |
| `tl report techreg` (CLI only, CSV, ADR-0019 d8; no HTTP or MCP route) | `techreg.export` | controller | n/a (read act) | n/a | n/a |

Reads, word `techreg.view` (read): item list (filters item type, parent, IWP, revision, step state), item detail
(fields, psets, parent chain, visible children counts, traveler steps, samples, links), roll-up by parent, ITP view
per item type, reconfiguration-due list, import plan view (needs `techreg.import`). `SetItemClass` refuses
`privileged`: the register has no clearance table, so a privileged item would be unreadable by everyone, admins too
(plan check F2). Offline class of `techreg.Item`: `none`.

### 2.4 Read paths
`tl_mod_techreg/views.py` is the only read layer (RT-1 D3 precedent): API GET routes, the web client, CLI, QR card,
the report and the import plan read through it under the viewer. A list is at most 5 statements per page (RT-1 D24);
the hidden filter runs before `LIMIT`, before counts and before every roll-up aggregate. The speed budget
(`tests/perf/test_budget.py`, under 1 s for lists, roll-ups and the report on the full demo project) is the unit gate
for every read (process-v3 rule 5), with the piping demo section sized at about 2,000 welds.

### 2.5 Confidentiality hops and `SUBJECT_LINKS` rows
Decision: **zero new `SUBJECT_LINKS` rows; two new source parts.** (1) `techreg.Item` is a `ConfidentialSource`
(`cur_techreg_item`, `class`, `null_class internal`), so an item governs itself. (2) `route.Traveler` becomes a
`ConfidentialSource` too (`cur_route_traveler.class`, `null_class internal`): the route projector writes the subject's
class at `Traveler.Created` and follows `Item.ClassSet` events of its subject (it already consumes another module's
events, Constraint events, ADR-0040 d11). A traveler on a scope item stays NULL = internal. So every chain that ends
at a traveler, at any hop, is governed by the item's class.
Why not the plan check's form (a `ChildSource` of the item source with `root_column subject_id`): a child "with no
row, or no root, is hidden" (`ChildSource` docstring), so every traveler on an AWP scope item would be hidden from
everyone; the intent (a chain ending at a traveler is hidden with its item) is kept with an own class column.
| Record | Chain (existing rows) | Hops | Governs |
|---|---|---|---|
| `techreg.Item` | itself (source) | 0 | item |
| `route.Traveler` on an item | traveler -> item | 1 | item (traveler class equal) |
| `quality.Inspection` of a gate | inspection -> traveler -> item | 2 | item |
| `assign.Assignment` (NDE request, one per traveler) | assignment -> traveler -> item | 2 | item |
| `forms.Submission` (step evidence) | submission -> traveler -> item | 2 | item |
| `qr.ScanCode` on an item / on a traveler | code -> item / code -> traveler -> item | 1 / 2 | item |
| `qr.ScanCode` on a gate inspection | code -> inspection -> traveler (stops) | 2 | traveler class = item class |
| `permits.Permit` for register work | permit -> item (the item only, never the traveler) | 1 | item |
| permit gas test, isolation on such a permit | test -> permit -> item | 2 | item |
| requisitions and scaffolds `for_record_id` an item (never a traveler); their work orders and scaffold inspections | as permits | 1 to 2 | item |
| `core.Constraint` on a traveler | constraint -> traveler -> item | 2 | item |
| `quality.PunchItem`, `quality.Issue` | subject the item only (ADR-0051 d1); a punch is raised from the item only: `punch.py:81` `SOURCE_REFUSED` refuses every `SUBJECT_LINKS` type (so an inspection, a traveler) as a source; read 2026-12-19. A failed-answer punch takes the inspection's subject (the traveler) | 1 | item |
There is no three-hop break once the traveler carries the class (the first draft's punch row was wrong:
`SOURCE_REFUSED` already refuses it). Guard: a **depth lint** (a generated test over `SUBJECT_LINKS`, the
`ChildSource` and `ConfidentialSource` declarations) fails when any chain can end, at hop `_HOPS`, at a record type
that is neither a source nor a source's child. U1a adds it; it is the budget-lint check of the module-acceleration
study (idea 5), and the next pack inherits it.

### 2.6 Dependency on ADR-0041 (stated)
The register's build **depends on the ADR-0041 headroom work landing first** (HSQL-S1, option A, at least): the
hidden-record statement is within about 347 bytes of its 20,000-byte cap after RT-1 S8 (unverified base; HSQL-S1
records the real figure first); two new source parts are added (item, traveler; sizes not measured, each the
`_allowed` clause plus a source join, estimated a few hundred bytes); a `SUBJECT_LINKS` row would cost about 900. The
orchestrator can measure P1 now on trunk (the cap test) so option A or C is known before U1a is specced (F16). U1a's
step zero measures the statement with both parts and records the figures; if they do not fit after A, the register
waits for option C.

What can start before HSQL-S1 (F16, F17): the pure `plan_register_import`, the `techreg` section loader and publish
checks, the pack fixtures and import maps, and the unit specs. Only the
two `ConfidentialSource` declarations, the hidden walks and anything that runs the hidden statement over items wait.

## 3. Import, revisions and numbering

### 3.1 One planner, two doors
One pure planner, `plan_register_import(rows, pack, map, existing) -> Plan`, compares a file with the scope's items and
classifies each row `new`, `changed`, `unchanged`, `removed` (in the scope, not in the file, never touched) or
`invalid`, as `tl tag import` does. It is reached by two doors:
1. **Direct** (`tl techreg import FILE --pack P --map M --project P [--apply]`): CSV or XLSX (`tl-extract` readers),
   plan printed; `--apply` (`techreg.import`, controller) writes new and changed rows in one unit, all or nothing,
   source `import:<run>`. This is the revision path. The apply **re-plans under the applier's viewer** in the unit
   and refuses if the plan differs from the one shown (a plan made by another reader, or an agent's, is never applied
   as it stands).
2. **Derived** (ADR-0014): the line list or weld list is a document revision; a `DocumentSchema` of `target_kind`
   `techreg_items` validates it; `PublishDerivedRegisterItems` publishes the **new** rows only (create only, compensable,
   provenance pset and `derived_from` link). A row that exists is `exists` in the preview, never updated. This door
   and its compensation are a REG-2 piece (plan check F14); slice 1 builds the direct door only.

Every plan is made under a viewer: rows, counts (`new`, `changed`, `unchanged`, `removed`) and keys cover the items
that viewer can read only; an unreadable item is never `removed`, `unchanged` or counted (F2). The map's `scope_item`
column names the budget line by its key; an unknown, hidden or wrong-type scope item answers `scope item not found`.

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
| parent key in neither the file nor the scope, **or held by an item the viewer cannot read** | `invalid: parent not found` (one text) |
| parent of a type the item type does not allow | `invalid: parent type not allowed` |
| key held by a voided or superseded item, by an item of another type, by any other record of the scope, **or by an item the viewer cannot read** | `invalid: key not available` (one text for all four, so a hidden item is indistinguishable from a used key; ADR-0016) |
| tag named by a tagged item type does not exist or is hidden | `invalid: tag not found` |
| key breaks the pattern | `new` with `key_status violation` (as tag imports keep violations), shown in the plan |
| `scope_item` column names a missing, hidden or other-item-type scope item | `invalid: scope item not found` |

The same rule holds outside the import (F17): `CreateItem`, `ReviseItem`, `SupersedeItem` and `allocate_key` answer a
key held by a hidden item with the text of any held key. The core unique-key refusal (`DuplicateKeyError`, "(scope,
key) already exists") already tells a tag or document create that a key is taken whatever the record; that is an
existing oracle for every module, and a register item restricted for a reason makes it matter. Owner question R17:
one neutral core text `key not available` for every create, tested from a tag create and a document create naming a
hidden item's key (core change, owner gate).

### 3.4 Numbering rules (per item type, in the pack)
- `external`: the key is a file column, checked against an optional pattern (`line`: `6"-P-200-1045-A1A`).
- `composed`: `{parent.key}-{local}` where `local` is a file column (weld `200-1045-01-W012` under iso `200-1045-01`):
  keys are unique in the scope without a per-iso namespace.
- `allocated`: `{parent.key}-FW{seq:02}` for field-added items, through the core `allocate_key` (numbering
  allocation: builder tier with a human gate, AGENTS.md "Never"); built with `CreateItem` in U1a, so the gate is U1a's.
A key is never reused; a key change is `SupersedeItem` (new item, `supersedes` link), never a rename.

### 3.5 Sample piping pack, file layout
```
schema/fixtures/packages/co.acme.techreg.piping@1.0.0.yaml   # item types, psets, numbering, credit, samples, model map, routes
schema/fixtures/forms/templates/weld-fitup-record.yaml        # form_code weld-fitup-record
schema/fixtures/forms/templates/weld-record.yaml              # welder stamp, WPS, filler batch
schema/fixtures/forms/templates/nde-report-record.yaml        # method, result, report file
schema/fixtures/quality/checklists/weld-visual.yaml           # the visual hold checklist
dev/seed/templates/register-piping-lines.yaml                 # import map: line list
dev/seed/templates/register-piping-welds.yaml                 # import map: weld list (iso, weld no, size, schedule, type, class, scope_item)
dev/seed/legacy/p200-line-list.csv                            # sample line list of the P200 demo project
dev/seed/legacy/p200-weld-list.xlsx                           # sample weld list, rev C, and a rev D copy for the revision clause
```
The package, in outline (the route uses only keys RT-1 built: `after`, `gate`, `when`, `evidence`, `inspection`,
`credit`, `quantity`; the dial is `controlled`, the only one publish accepts today, RT-1 D1):
```yaml
package: co.acme.techreg.piping
version: 1.0.0
kind: company
techreg:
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
Two points the format needs: the `subtype` part of `applies_to` (ADR-0040 d4 allows it; turned on by ADR-0051 d2 in
P2-QUAL U0, merged first), and the `samples.*` leaf in `when` (a value the register's subject-registry reader
supplies, U3b).
`on_reject` repair steps are added when RT-2a turns that key on.

### 3.6 Electrical and structural steel, in outline (later packs, no engine change expected)
| Pack | Item types (parent) | Key rule | Credit | Route |
|---|---|---|---|---|
| `co.acme.techreg.electrical` | `elec.cable` (none; `tag_family: cable`), `elec.termination` (cable, two per cable), `elec.loop` (none; references instrument tags) | cable: tag number; termination: `{cable}-{end}` | m, count | `cable-pull` (pull, megger, gland, terminate), `loop-check` |
| `co.acme.techreg.steel` | `steel.member` (none), `steel.connection` (member), `steel.boltgroup` (connection) | piece mark; composed | t, count | `steel-erect` (set, plumb, bolt snug, pretension, inspect); pretension needs the `tools` key |

## 4. Demo script clauses (demo first; demo project P200 North Refinery)
The acceptance test of every unit (process-v3 rule 1). People: `mokafor` admin, `lhartmann` project engineer
(controller grants by the driver), `cbrooks` piping foreman, `hsato` quality inspector, `treyes` the restricted reader
(the speed-budget viewer), an agent token. Each clause on SQLite and Postgres. The unit that turns each clause green is
in the README.
| # | Clause | Expected result |
|---|---|---|
| 1 | publish | `co.acme.techreg.piping@1.0.0` publishes and P200 adopts it; a pack whose item type names an unknown parent type, a route key not built (`labour`), or a pset not in the package is refused with fixed texts |
| 2 | import | `tl techreg import p200-line-list.csv` then `p200-weld-list.xlsx` (rev C): plan prints `new 1 line, 4 isos, 6 spools, 48 welds`, 2 invalid rows (key repeated; parent not found); `--apply` writes them in one unit, each weld linked to the IWP's weld scope item named in the `scope_item` column; `tl techreg list --filter item_type=piping.weld --filter parent_key=200-1045-01` lists 12 (the register's verbs are `list`, `reconfiguration`, `show`, `export`, `create`; DF1, owner review PENDING) |
| 3 | revise | the rev D weld list: plan `changed 3, new 2, removed 1, unchanged 42`; apply; weld `200-1045-01-W012` shows rev D with before/after; its traveler is unchanged and listed under "reconfiguration due" because `pwht_required` changed |
| 4 | travelers | `CreateTravelers` for iso `200-1045-01`: 12 travelers, the visual hold inspections created and linked; a second traveler on a weld is refused; a traveler on the weld scope item (which has register members) is refused with `scope item takes credit another way` |
| 5 | record | `cbrooks` records fit-up and weld on W012 (forms evidence by `form_code`) from the web traveler page and the item's QR card; visual is not ready until `hsato` records and verifies the hold |
| 6 | credit | `lhartmann` confirms fit-up and weld on 4 welds; the weld scope item's earned percent moves by `sum(inch-dia x confirmed weight) / sum(inch-dia)` over Active welds; a recorded but unconfirmed weld moves nothing; the doer cannot confirm own work (ADR-0040 d23); superseding W012 by W012A leaves one of them counted |
| 7 | sample | the selection job proposes RT on 10 % of the lot (welder `J. Lee`, class A1A); `lhartmann` accepts; the selected welds' travelers are flagged; after reconfiguration the NDE step appears only on them, each offered as its own Assignment (needs RT-2a reconfigure; else REG-2) |
| 8 | report | `lhartmann` (holds `techreg.export`) runs `tl report techreg --type piping.weld`: one row per weld (key, iso, rev, size, credit qty, steps confirmed, NDE), formula cells quoted, under 1 s on the full demo project; `cbrooks` is refused with the word text |
| 9 | hidden | `SetItemClass restricted` on iso `200-1045-02`: as `treyes` (internal; given `techreg.export` by the driver, a module grant raises no clearance) the iso, its welds, travelers, inspections, assignments, QR cards (on the item, the traveler and the hold inspection), feed lines, report rows, import-plan rows and counts all answer exactly as missing ids; the line's roll-up counts drop the iso's welds; `CreateItem` with a hidden key answers `key not available`; as `lhartmann` they are visible; an agent token is refused on every register read (slice 1 closed to agents); the IWP percent follows owner answer R16 |
| 10 | ITP and roll-up | the ITP view of `piping.weld` lists the visual hold and the RT step with points and parties; line `6"-P-200-1045-A1A` shows the roll-up `fitup 12/48 confirmed, weld 8/48, visual 4/48` as `lhartmann` |

Clause 9 fixes RT-1's open Q9 for this module: an item carries a real class in a running server, so the hidden clause
runs against the real API, not a patched source.

## 5. Pin list and surface effects
What adding the module moves (RT-1's 54 small shared-file edits, `module-accel.md` section 1; S8 and S9 existed only for
this class; L-P2-MOD2-1, L-P2-MOD3-1). Every unit's gate names the pins its diff moves, `ls`-checked (RT-1 D15, D16).
Unit names are the README's.
| Registration or pin | Moved by | A manifest generator would produce it |
|---|---|---|
| `schema/modules/techreg/*.yaml`, generated DDL, catalog, `openapi.json` | U1a, T-api1 | design block to yaml (idea 4); generated as today |
| `schema/settings/access-words.yaml` (+8 words) and the `test_access_words` count | U1a | yes (idea 14), owner-approved block |
| module-roles snapshot, `test_module_role_seams` | U1a | derived pin (idea 2) |
| `proposable_exclusions.toml` rows (all `excluded:reserved` in slice 1) | U1a, U2, U5, U6 | rows yes |
| `test_api_proposals` agent-command count | U1a, U2, U5, U6 | a printed, signed diff (+N, loop unchanged; RT-1 S8 fix 1), never auto-accepted |
| `AGENT_MAY_NOT` rows (`test_auth_review.py`) for every read route | T-api1 | rows yes; reviewed |
| `test_modules_offline` count (+1 type) | U1a | derived pin |
| `tl_core/modules.py` `IN_TREE_SURFACES` or module-owned hook refs (RT-1 D26) | U1a | closed-directory hooks (idea 7) |
| two `ConfidentialSource` declarations; `test_hidden_sql_size` headroom line; `test_hidden_sql_equal_old.py` `TABLES` rows for both sources | U1a (item), U3b (traveler) | no: hand-written and reviewed |
| depth lint test | U1a | the budget lint (idea 5) |
| `SUBJECT_LINKS` | none (2.5) | n/a |
| `techreg.Item` row in the route subject registry (ADR-0051 d1, built by P2-QUAL U0); `cur_route_traveler.class` | U3b, U3a | the registry row yes; the class column no |
| awp progress source registration (`register()` in `spec()`) | U4 | no |
| numbering patterns in the standards edition | U1a | no |
| `tl_testkit` webhook `scenario.py` rows; event-catalog `feed_policy` rows and `cards.py` `POLICY_EVENT_TYPES` for `feed_policy: none` events | U1a, U2, U5 | scenario rows derived from the catalog (idea 7) |
| `docs/reports/P2-TOOLS/durations-baseline.txt` row `mod-techreg` (RT-1 S8 fix 3) | U1a | yes |
| twin walk counts (`_FULL["api"]`), `test_module_hooks_api` route set, the techreg walk file | T-api1, U5 | walk matrix rows (idea 6); the hidden world stays hand-written |
| `tl_web` `PAGE_MODULES` (both lists), `walk.py` `NO_RECORD_TEXT`, reads mirror count | supervisor stubs, T-web1, T-web2, T-webc | yes (idea 1) |
| CLI `OLD_GROUPS` (+1 `techreg`) | T-cli | yes |
| `ScanCardProvider` row for `techreg.Item` (ADR-0030) | T-qr | yes |
| `tl report` registration (`reports` hook) | T-cli | yes |
| `pyproject.toml` entries, `uv.lock` | U1a | yes (clone, idea 8) |
| seed `registry.py` ORDER and the `techreg` generator section | T-gen | no |
| `docs/build-spec/DEFERRED.md` rows | each unit | no |
| the `LABEL` walk test (no `techreg` in user text) | U1b | no |
Kit: the conformance kit (idea 3) would replace the module's `test_module_spec.py` and `test_commands_wiring.py`.
If the generator (idea 1) and derived pins (idea 2) are built first, the surface tickets shrink to about three; the
plan does not assume it.

## 6. Open owner questions (each with a recommended default)
| # | Question | Gate | Default |
|---|---|---|---|
| R1 | Module code name: `techreg` (words `techreg.*`, CLI `tl techreg`, pack section `techreg`) or `register` | new words | `techreg`: "register" is already a verb in commands (`RegisterDocument`), a function name (`register_source`) and a page name (code register, welder register); every user-facing text says "Technical register" from one `LABEL` constant |
| R2 | Tags and items stay separate, an item naming its tag when its type is tagged (1.3) | schema | yes |
| R3 | One record type `techreg.Item` with pack item types, not one record type per item type (no X5a type packages) | schema, core interface | yes |
| R4 | Item class copied down, one `ClassSet` per item, `internal` or `restricted` only; no `SUBJECT_LINKS` row | confidentiality | yes |
| R5 | Register build waits on ADR-0041 HSQL-S1; waits for option C if the two measured source parts do not fit | confidentiality, schedule | yes |
| R6 | Agents on the register: slice 1 closed (every command `excluded:reserved`, every read `AGENT_MAY_NOT`, as RT-1 D27); REG-2 opens reads at the lowest class and the propose tools of section 2.3 with a named MCP unit and allow line | access | yes (closed now, open in REG-2) |
| R7 | The AWP scope item is the budget line and register items its population, one item type per scope item, Active items only (1.4) | core interface (awp) | yes |
| R8 | A revision never voids; `VoidItem` is refused when the traveler has a confirmed step (supersede instead) | schema | yes |
| R9 | Repair welds keep the key and show the attempt (`W012 R1`); a cut-out that replaces the weld is `SupersedeItem` with a new key (`W012A`) | numbering | yes |
| R10 | NDE percentages change only by a pack version (admin publish); the selection job proposes and a controller accepts | access | yes |
| R11 | The welder is a form answer until the `labour` key and the crew record (RT-2a); no continuity block in REG-1 | schema | yes; P3-Q6 hard or soft continuity stays open |
| R12 | Line milestone words (Installed, Tested, Reinstated) are roll-up counts now; milestone labels later | none | yes |
| R13 | Test packages become a pack item type with a test route (later unit), replacing the M7 state list | schema | yes |
| R14 | The eight access words below | access | approve as listed |
| R15 | No money in the register: credit quantity and earned fraction only; values stay with the Assignment completion rows (ADR-0040 d26) | money | yes |
| R16 (new, F1) | The IWP and scope-item percent is one stored figure over all Active members, including members some readers cannot read. Is that aggregate acceptable? | confidentiality | yes, as an IWP-level figure governed by the IWP's own class: it discloses no key, text or count of hidden members (a walk asserts that every IWP read is otherwise equal with and without the hidden member); the alternative, a per-viewer figure computed on read, makes the stored figure and the weekly PPC differ by reader |
| R17 (new, F17) | The core unique-key refusal tells any create (a tag, a document) that a key is taken, even by a hidden record. Replace it with one neutral text, `key not available`, for every create in every module? | core interface, confidentiality | yes, as a small core piece before U1a, tested from a tag create and a document create naming a hidden item's key |
| R18 (new, F3) | `route.Traveler` gains a `class` column (a second `ConfidentialSource`), written from its subject by the route projector, so a chain that ends at a traveler (a QR code on a hold inspection, a gas test) is hidden with its item | schema (route), confidentiality | yes |
| R19 (new, F10) | `tl report techreg` is a bulk CSV of record text: a controller act under its own word `techreg.export` (ADR-0019 d8), CLI only | access | yes |

New access words (all in one table for the owner's system-wide access review):
| Word | Level | Commands | Agent, slice 1 | Agent, REG-2 (R6) |
|---|---|---|---|---|
| `techreg.view` | read | every register read | `AGENT_MAY_NOT` | reads at the lowest class |
| `techreg.item.create` | user | `CreateItem` | never | proposes |
| `techreg.item.revise` | controller | `ReviseItem`, `SupersedeItem` | never | proposes |
| `techreg.item.void` | controller | `VoidItem` | never | never |
| `techreg.item.classify` | controller | `SetItemClass` | never | never |
| `techreg.import` | controller | `ApplyRegisterImport`, `PublishDerivedRegisterItems` (REG-2), the plan view | never | proposes |
| `techreg.sample.select` | controller | `SelectSample` | never | proposes (selection job) |
| `techreg.export` | controller | `tl report techreg` (CLI) | never | never |
Existing words reused: `route.traveler.create`, `route.step.*`, `assign.*`, `quality.inspection.plan`, `admin` for
`CompensatePublication` and pack publishing through the registry.

## 7. Risks, and what not to build now
| Risk | Mitigation |
|---|---|
| Hidden-record statement cap and hop depth: the two source parts may not fit; a chain may end at a record that is not a source | U1a measures first; ADR-0041 A before U1a, C if needed; the traveler carries the class (2.5); the depth lint fails such a chain |
| Aggregates over hidden members: roll-ups, children counts, report totals, the IWP percent | hidden filter before every aggregate in `views.py`; no stored per-parent totals; the IWP figure per owner answer R16, walked |
| Scale: 10^4 to 10^5 items and streams; list reads, roll-ups and the report must stay under 1 s | demo section of about 2,000 welds; roll-ups computed in at most 5 statements per page; speed budget as the unit gate; no per-row step reads (RT-1 D24) |
| Route coupling: P2-QUAL U0 (subject registry, subtype), RT-2a and register U3a (traveler class) all touch the route module | U0 merges first; U3a is small and merged after U0 and in an order against RT-2a that the orchestrator names; never two of them in one wave on the same files |
| Pack format freeze: a wrong section shape costs a new ADR | freeze only the sections U1b and U2 use; `samples` and `model_map` frozen in their units |
| Import and create as an existence oracle | one text for every unavailable key and parent (3.3); plans and counts cover readable rows only; apply re-plans under the applier; the core key text (R17) |
| Class copied down drifts (a child made later under a restricted parent) | the class is taken from the parent at create and import in the same unit; a walk test makes a child under a restricted parent |
| Duplicate NDE and pressure-test designs survive in old docs | `piping.md` and `pressure-testing.md` carry a pointer to this design |

Not now: the Strict dial and offsite spool-shop work stations; material lots and heat genealogy (`material` key);
welder qualification and continuity (`labour` key, crew record); tool calibration on boltup (`tools` key); certificate
signing (`sign` key, row 9); test packages; electrical and steel packs; the inbound NDE endpoint and party readers
(external accounts); the bulk NDE-report uploader; offline daily log and the phone outbox; field-weld creation by form;
create-from-fragment for items; per-step visibility; fragnet export; the derived import door and its compensation
(REG-2); agent reads and propose tools (REG-2, R6); a generated manifest layer (unless built first as
the platform work of the module-acceleration study).
