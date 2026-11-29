# Concrete export for rebar mapping

Status: built 2026-11-29 for sections 0 and 9 (ids, export, import, coverage; web/src/identity/, manual 18B.2); the rest stays background. Decided 2026-11-29; the exact id rules (rounding, phase, discriminator, ShapeKey, manifest, import matching) are in
`concrete-v2.md`, which rules over section 0 where they differ. Sections 0 and 9 rule over the review notes below. Related:
`docs/design/concrete-classification.md`, `docs/design/activity-ledger.md`, `docs/design/classification-offline.md`.

## 0. Decisions

- **Mapping happens downstream**, in the specialised rebar tool. The viewer does not build drawing members (section 3 is
  background for that tool, not work for us); it exports concrete elements with a unique id, a sidecar manifest, and reads the
  mapping back for coverage.
- **The id is spatial**: `XR_Identity.Uid` is a hash of the element's axis-aligned bounding box in IFC project coordinates
  (metres, before the viewer's origin shift and before any map conversion), rounded to a **configurable resolution** (default
  1 cm; setting `identity.resolution`, later the `identity` section of `xray-config/2`). Hash input:
  `xr-uid/1|<resolution in mm>|x0|y0|z0|x1|y1|z1` (integers in resolution units); id: sha-256 truncated to 64 bits, Crockford
  base32, prefixed `XR1-`. Spatial only: class and role are not in the hash.
- **Namespace**: one set for all elements (concrete first, everything later): `XR_Identity` with `Uid`, `Scheme`
  (`xr-uid/1 bbox <res> mm`), `Bbox` (the rounded box, readable), `PreviousUid` (set when the revision matcher finds a moved
  element), `DuplicateOf`; elements sharing a rounded box are told apart by their ShapeKey (`<Uid>-<4 ShapeKey characters>`), and
  only true duplicates get `-2`, `-3` (by GlobalId) and are flagged; see `concrete-v2.md`.
- Ids made with different resolutions never match; a changed resolution changes every id, and the viewer says so.
- Import matches exactly by (source file hash, Uid), then by the manifest's exact box within a tolerance; no neighbour-cell
  hashes. `ShapeKey` decides "stale".

## 1. The job

Export an IFC in which every concrete element has a unique, stable id, so that a person can hand-map rebar details off the
structural drawings in another tool. Model and drawings do not match one to one: a drawing beam is several model segments, a model
slab is several drawing panels, columns are split per storey but scheduled as stacks, some drawing elements are missing.

> Sections 2–6 are review notes from before the decision. Where they say `XR_ConcreteIdentity.ElementId`, read
> `XR_Identity.Uid` (section 0). The Uid is spatial: it names a place at the chosen resolution, so it **changes when the element
> moves or resizes** and does not change when the shape changes inside the same box. No id here "never changes". The exact
> scheme, the shape key that drives "stale", and matching through the manifest are in `docs/design/concrete-v2.md`.

## 2. Ids (review notes; superseded by section 0)

- **Our own id per concrete element**: `XR_Identity.Uid` (section 0). It is stable while the element's box stays in the same
  cells. On a new revision a moved element gets a new Uid with `PreviousUid` pointing back; the rebar mapping hangs off the Uid,
  never off the GlobalId.
- **GlobalId stays untouched**, a per-file locator: the key in our store is (source file, GlobalId), as for review decisions.
  Duplicate GlobalIds across federated files are recorded, not "fixed".
- **Split and merge**: the parts have new boxes, so new Uids; `PreviousUid` records the parent where the matcher finds it.
  Mappings inherited this way go to "review again".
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
- `XR_Identity` (section 0) for the id; beside it (only what the standard lacks, set name open): MemberId, Mark, Role, Location (suggested from grids and
  levels, e.g. `L3 / B / 2–5`), LevelConvention (supports / sits on), TopLevel, SectionSize (b × D or thickness), Direction (start
  grid → end grid, reference face), PourId (deferred with pours), IsPlaceholder, SourceFile, SourceGlobalId, ExportId.
- No derived quantities, no viewer state, no custom set with a `Pset_` prefix.

## 5. The sidecar manifest (the authority)

Other tools drop or rewrite custom property sets on re-export, so every export also writes `<name>.xray-concrete.json`
(`xray-concrete-export/1`): export id and time, source file hashes, classification scheme version, ledger head hash, and per
element: Uid, GlobalId, source file, the exact box, shape key, signature, mark, location (fields: `concrete-v2.md` 2.6). The export and the later import are
ledger events.

## 6. Coming back: coverage

Read back only the pairs (Uid → rebar detail reference), from the returned IFC or a CSV, stamped with the export
id they were mapped against. Each element gets one status with a reason: mapped, unmapped, stale (its shape key or signature changed since the
export), conflict (two details), orphan (a Uid not in that export's manifest), intentionally none. Reports in this order: unmapped by level and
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

## 9. First version

Build: the spatial `XR_Identity` (xr-uid/1 as in `concrete-v2.md`) on concrete elements, `PreviousUid` through the revision
matcher, location names from grids and levels, the export (IFC + sidecar manifest), pre-export checks, the import of id → detail
pairs, coverage reports 1–3 (unmapped, stale, orphans), ledger events. No drawing members: the downstream tool groups. Defer: slab panels by bay, automatic split/merge inheritance (flag instead), plausibility checks,
drawing sheet and revision references per mapping, BCF issues, multi-user merges.
