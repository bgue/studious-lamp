# Concrete export for rebar mapping

Status: proposal, 2026-11-29, from three reviews (IFC modelling, detailing practice, workflow). Not built. Related:
`docs/design/concrete-classification.md`, `docs/design/activity-ledger.md`, `docs/design/classification-offline.md`.

## 1. The job

Export an IFC in which every concrete element has a unique, stable id, so that a person can hand-map rebar details off the
structural drawings in another tool. Model and drawings do not match one to one: a drawing beam is several model segments, a model
slab is several drawing panels, columns are split per storey but scheduled as stacks, some drawing elements are missing.

## 2. Ids (all three reviews agree)

- **Our own persistent id per concrete element**: `XR_ConcreteIdentity.ElementId` (short, sortable: `C-000123`). It never
  changes. On a new revision the revision matcher carries it to the matched element; the rebar mapping hangs off it, never off the
  GlobalId.
- **GlobalId stays untouched**, a per-file locator: the key in our store is (source file, GlobalId), as for review decisions.
  Duplicate GlobalIds across federated files are recorded, not "fixed".
- **Split and merge are lineage, not reuse**: a split retires the parent id and mints children with `SupersedesElementId`; a
  merge mints one id superseding several. Mappings inherited this way go to "review again".
- **The drawing mark is a label, not a key**: `Mark` (type mark as on the drawing, e.g. B12, repeated) and the instance id are
  separate fields; the mark also goes to `IfcElement.Tag` on elements we create.

## 3. Drawing members: the unit of mapping

Rebar is detailed per drawing member, not per model element. The export adds a layer of members over the model elements, without
touching their geometry (the save splices into the original bytes and the signatures must stay valid):

| Drawing member | Built from | IFC |
| --- | --- | --- |
| Beam run (one mark, its spans) | collinear, same-section beam segments along a grid line | `IfcElementAssembly` (USERDEFINED, ObjectType `BeamRun`) aggregating the segments |
| Column stack (one row per lift) | columns at one grid intersection, by storey | `IfcElementAssembly` (`ColumnStack`) |
| Wall panel per lift | walls (and slabs that are really walls) | one to one, or an assembly when split |
| Slab panel or bay | a model slab split by grid bays (a slab can only be decomposed once) | `IfcGroup` + `IfcRelAssignsToGroup` per panel, with `PanelIds` on the slab as a fallback |
| Footing, pile cap | one to one | the element itself |
| Drawing-only member (missing in the model) | added by hand | `IfcBuildingElementProxy` without geometry, `IsPlaceholder` true |

The viewer suggests the groups (runs, stacks, bays) and the person confirms or edits them; groups are ours, with a manual override,
because drawing and model marks often disagree.

## 4. What each element and member carries

- Standard first: `Pset_ConcreteElementGeneral` (ConstructionMethod in IFC4, StrengthClass, ExposureClass, ConcreteCover),
  `Pset_*Common` (Reference, LoadBearing, IsExternal), the IfcMaterial grade.
- `XR_ConcreteIdentity` (only what the standard lacks): ElementId, MemberId, Mark, Role, Location (suggested from grids and
  levels, e.g. `L3 / B / 2–5`), LevelConvention (supports / sits on), TopLevel, SectionSize (b × D or thickness), Direction (start
  grid → end grid, reference face), PourId (optional), SupersedesElementId, IsPlaceholder, SourceFile, SourceGlobalId, ExportId.
- No derived quantities, no viewer state, no custom set with a `Pset_` prefix.

## 5. The sidecar manifest (the authority)

Other tools drop or rewrite custom property sets on re-export, so every export also writes `<name>.xray-concrete.json`
(`xray-concrete-export/1`): export id and time, source file hashes, classification scheme version, ledger head hash, and per
element and member: ElementId, MemberId, GlobalId, source file, signature, mark, location. The export and the later import are
ledger events.

## 6. Coming back: coverage

Read back only the pairs (ElementId or MemberId → rebar detail reference), from the returned IFC or a CSV, stamped with the export
id they were mapped against. Each element gets one status with a reason: mapped, unmapped, stale (its signature changed since the
export), conflict (two details), orphan (unknown or retired id), intentionally none. Reports in this order: unmapped by level and
role; stale; orphans; duplicates; partially mapped members; later, plausibility against the facets (cover, exposure, precast).
A checklist per level and role with counts to tick against schedule rows; isolate by level in a plan view oriented like the GA.

## 7. Pre-export checks

Flag: vertical "slabs" and thin tall "beams" (walls), elements off grid, duplicates and overlaps, slivers, concrete elements in no
member.

## 8. Risks

- **The downstream tool** decides what survives: Revit drops geometry-less elements and often flattens assemblies; Tekla imports as
  reference objects and loses unmapped custom sets; Allplan and Revit filter property sets through mapping tables (XR_ sets need a
  mapping); many viewers hide IfcGroup. Test one real round trip with the actual tool before fixing the format.
- IFC2x3 and IFC4 differ in the reinforcement psets and some entities; appended entities need fresh STEP ids and an owner history.

## 9. First version (proposed)

Build: persistent ids carried across revisions, suggested members (beam runs, column stacks) with manual edit, location names from
grids and levels, the export (IFC + sidecar), pre-export checks, the import of id → detail pairs, coverage reports 1–3 (unmapped,
stale, orphans), ledger events. Defer: slab panels by bay, automatic split/merge inheritance (flag instead), plausibility checks,
drawing sheet and revision references per mapping, BCF issues, multi-user merges.
