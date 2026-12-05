# Partitions: where an element or an issue is

Status: design, not built. Contract: `web/src/partition/types.ts` (types only). Builds on `field-issues.md` section 3 (level), `views-and-issues.md`, `operators.md` (the compute and locate operators).

## 1. What it is

A model is divided several ways at once: by storey, by unit, by deck level, by grid bay, by chainage. Each way is a **scheme** made of **cells**. An element or an issue gets a **location path** of at most three cells, such as `Unit 20 › EL +12.0 › Bay C–D / 3–4`. Every scheme is also a column for filters, grouping and colour, whether it is in the path or not.

## 2. What the readers keep today (checked)

Checked by reading `model/ifcRaw.ts`, `ifcShared.ts`, `ifcBuild.ts`, `ledger/nodeModels.ts`, `tools/ifc2glb.py`, and by running `extractIfc` (web-ifc 0.0.78) on an IFC4X3 file made with IfcOpenShell: site, IfcBridge, IfcBridgePart, two beams (one contained in the part, one in the bridge), IfcSpace, IfcZone, IfcGrid with four axes, IfcAlignment with a polyline axis.

| Entity | Kept today | Seen in the test | Must be added |
| --- | --- | --- | --- |
| IfcBuildingStorey | name, elevation, GlobalId; element `storey` index | works for IFC2X3 and IFC4 | nothing |
| Storey guessed by height | `ifcBuild.ts` gives an uncontained element the storey at or below its lowest point; the record does not say it was guessed | n/a | `spatial.containers` (below) tells stated from guessed |
| IfcSite, IfcBuilding, IfcBridge, IfcRoad, IfcRailway, facility parts | nothing. No error and no count either: they have no mesh and are not in `stats.noGeometry` | `storeys: []`, both beams `storey: null`, the names "Bridge 1" and "Deck span 2" are gone | `spatial.nodes` with the parent of each |
| IfcRelContainedInSpatialStructure | read into `containerOf`, used only to climb to a storey, then dropped | container known inside the reader | keep it per element; also read IfcRelReferencedInSpatialStructure (not read at all) |
| IfcSpace | skipped class; no record, no bounds | dropped | node only. Bounds need a mesh pass over spaces: later |
| IfcZone | in `SYSTEM_CLASSES`, but its members are spaces, which are never exported, so every zone ends up empty and is dropped | dropped | `spatial.groups` with node members |
| IfcSystem and subtypes | `relations.systems` as `{ name, elements }`; class and GlobalId are lost and two systems with one name merge | n/a | `spatial.groups` with GlobalId and class; `relations.systems` stays as it is |
| IfcGrid, IfcGridAxis | skipped class | `GetLine(axis, flatten)` gives tag and polyline points; web-ifc has the type codes | `spatial.grids`: straight axes as plan segments, through the grid's placement |
| IfcAlignment | not skipped, but no mesh, so dropped silently | `GetAllAlignments` returned one entry with empty `horizontal`, `vertical` and `curve3D` for a polyline axis | `spatial.alignments`: own reading of the Axis representation (IfcPolyline, IfcIndexedPolyCurve with arcs cut at 5 degrees, IfcCompositeCurve of those). `GetAllAlignments` for semantic segments is NOT verified: no sample here has them |
| GLB sidecars (`ifc2glb.py`, packed models) | storeys only | n/a | the same `spatial` block in the sidecar JSON (optional key, `xray-model/1` stays) |
| Headless loader (`nodeModels.ts`) | `extractIfc` + `buildMergedData`, so it gets whatever the reader gets | n/a | pass `spatial` through `createModelSource` |

Cost of the reader work: one new pure module `model/ifcSpatial.ts` (in the style of `ifcSite.ts`), about 60 lines in `ifcRaw.ts` (one `GetLineIDsWithType(IFCSPATIALELEMENT, inherited)`, for IFC2X3 `IFCSPATIALSTRUCTUREELEMENT`, one `GetLine` per node, grids, alignments, groups), merge and index mapping in `ifcBuild.ts`, sidecar read in `loader.ts`, about 80 lines of Python. Load time: under 1 % for building models (tens of nodes); a hospital with 5,000 spaces adds 5,000 `GetLine` calls, about 50 ms. Memory: one map entry per contained element (about 2 MB at 50,000). No new mesh pass.

`SceneModel.spatial?: SpatialData` (types in the contract). `StoreyRecord` and `ElementRecord.storey` do not change.

## 3. Decisions

| Question | Decision | Why |
| --- | --- | --- |
| Storey, facility part, space | One reader structure (the spatial tree), three schemes cut from it by class. Plus `facility` (IfcBuilding, IfcBridge, ...) when the file has two or more: the proposal missed it, and "Compressor House" is the best unit name a plant file can state | One rule for containment; IFC 4.3 needs no special path |
| Path | At most one cell per **role**, in the order unit › part › cell. Roles: unit (facility, tag prefix, XY cluster), part (storey, facility part, elevation band), cell (space, grid bay, chainage). Per role the scheme is chosen by the profile, file-stated before derived, then by coverage | "Several schemes at once" as a path gives eight-part paths and two storeys in one line. All schemes stay active as columns |
| Zone, system | Role `facet`: columns and filters, never in the path. Not exclusive (an element can be in three systems) | A system is a function, not a place |
| Profile | `plant` is read from the content first: pumps, tanks, exchangers, compressors, pipes, fittings and valves are at least a fifth of the elements (or a tenth, with 5 or more items of equipment and five times the walls, doors, windows, roofs and stairs). A plant file has an IfcBuilding and storeys too, for its control room and decks, and they do not make it a building. Then `building`: at least two storeys and 80 % of the elements file-contained in one, or any stated storey (a small shell). `linear`: an alignment, and the model is at least 200 m long and five times longer than wide. `plant`: the rest. The user can set it | Decides the default scheme per role and whether fallbacks run |
| Fallbacks | A derived scheme of a role runs only when no file-stated scheme of that role covers 80 % of the elements; the user can turn any on | No "EL +3.5" next to "Level 2" by default |
| Tag prefix | The segment is inferred and scored by how compact its groups are in plan, then confirmed by the user. A configured pattern overrides (4.4) | One pattern fits `20-P-101`; it does not fit `P-2001A`, KKS or line numbers, and the class letter must not become the unit |
| XY clusters | Union-find on **seed** footprints only; long elements are attached afterwards (4.6) | Single linkage over all footprints makes one cluster of a plant: the pipe rack, cable trays and paving touch everything |
| Elevation bands | Per unit cell when the unit has at least 30 deck candidates, else for the whole model | Deck +12.0 of one structure does not exist in the next |
| Stable numbers | Match by overlap of a bottom-16 sketch of member GlobalIds, not by member hash alone (4.7) | One added pump changes the hash of its cluster. The hash stays as the fast "unchanged" test |
| Level | `IssueField.level` stays, stays the authority for the storey, and is shown as the `part` entry. `IssueField.location` holds the other entries | Two builders write `level` now; nothing migrates; no fact stored twice |
| Frame | IFC project frame, metres, Z up, everywhere in `src/partition` | The frame of storey elevations and pins (`fieldLevel.ts`). Bounds are converted once with `viewerToIfc` |
| When | On first use (issues panel, a filter on a partition column, an operator), not on load. Main thread, in slices of 10,000 elements | 350 ms at 50,000 does not belong in the load path of people who never open it |

## 4. Algorithms

Element position: the centre of its bounds, except where stated. Every algorithm is a pure function of `PartitionInput` and `PartitionParams`, iterates in element index order and breaks ties by GlobalId, so equal inputs give equal outputs.

### 4.1 Spatial tree: facility, storey, facility part, space

Climb from the element's container to the root; the first node of each class family gives the cell. Key: node GlobalId (a storey without one: name and elevation). `how: 'file'`. Elements with a guessed storey keep it in `storey` with lower confidence; they count as covered only for display.

### 4.2 Grid bays

Per grid: U axes sorted by their offset along the normal of the first U axis, the same for V. Axes of one family must be parallel within 1 degree, otherwise the grid is skipped with the reason "axes are not parallel" (radial grids: later). A point's bay is the pair of intervals found by binary search: key `<gridGuid>:C-D:3-4`, name `C–D / 3–4`. Within 0.3 m of an axis the name is `C / 3–4`. Outside the grid by more than one bay width: no cell. Several grids: the one whose extent holds the point; when several do, the smaller.

### 4.3 Chainage

Flatten the alignment to plan and index its segments in a uniform grid of cell size `corridor`. Per element: nearest segment, station = `startStation` + length to the foot point, offset = distance. Offset over `corridor`: no cell. Bin: `chainageBin`, or the smallest of 10, 20, 25, 50, 100, 200, 500, 1000 m giving at most 200 bins. Key: bin start in metres; name `Ch 1+200–1+300`. Several alignments: the nearest. Known limits: an element 300 m long gets the bin of its centre; arcs are chords, so stations are short by at most the sagitta error of a 5 degree chord (0.03 %).

### 4.4 Tag prefix

1. Tag per element: the property confirmed in a field-issue import when one is remembered for the model, else `Attr.Tag`, else the name when it looks like a tag (letters and digits in 2 to 6 separated parts). Under 20 % of elements tagged: skipped.
2. With `tagPattern`: apply it; groups `unit` and `area` give the schemes `tagPrefix` and `tagPrefix:area`. Done.
3. Otherwise split each tag at separators and at letter/digit borders (at most 6 segments). Candidates: segment 0, 1, 2, and the first one or two digits of the first number (`P-2001A` gives `20`).
4. A candidate `eqnum` reads the **unit number of equipment tags**: a letter code of 1 to 4 letters, then a number of 3 or 4 digits that ends the tag or its part, first digit 1 to 9 (`P-101A`, `E-201/S1` and `LIC-4001` give 1, 2 and 4; line numbers, `INS-150-...`, serials `PAV-01-07` give nothing). Only those tags take part: it needs at least 8 of them and 2 % of the tagged elements, and up to 99 values, where the other candidates are counted over all tags. A plant with seventy tag families, too many for the letter code, still has this key. Reject any other candidate with fewer than 2 or more than 60 values, with a value on under 60 % of the tagged elements, or with one value on over 90 %.
5. Score = 1 minus the count-weighted mean of (plan area of the group's bounds / plan area of all). Take the best when it scores at least 0.5 and leads the next by 0.1; else skipped with "no part of the tags separates the site". Confidence is the score.
6. The dialog shows the suggestion with three examples per cell; the scheme enters the path only after the user confirms once (remembered in the stored params as `tagPattern`).

An issue with a tag text and no anchor still gets its unit from the tag.

### 4.5 Elevation bands

Deck candidates: IfcSlab, IfcPlate, IfcRoof, IfcCovering, or a name containing deck, grating, platform or floor; at most 0.6 m thick; at least 2 m2 of bounds footprint. Histogram of top z in 0.05 m bins weighted by footprint, smoothed over ±0.15 m. A peak counts with at least 10 m2 and 2 % of the candidate area. Peaks nearer than `bandMinGap` merge into the heavier. An element belongs to the highest deck at or below its lowest point plus 0.3 m (the rule of `levelOfZ`); below the lowest deck gives the lowest. Key: a number per parent; name `EL +12.0` (project z; the site datum is not added). Confidence: share of the candidate area inside the peaks.

### 4.6 XY clusters

1. Seeds: **anchoring** elements only, with a footprint diagonal of at most `seedMaxLength`: equipment (pump, tank, heat exchanger, compressor, boiler, motor, switchboard, ...), structure and foundations (column, beam, footing, pile), building fabric (wall, roof, stair, door, window) and slabs that are not paving, roads or kerbs by name and cover under 600 m2. Pipes, fittings, valves, cable carriers, instruments, lights, coverings, bolts, roads, kerbs, paving, fences and ring mains never seed, and neither do proxies (when under 10 anchors exist, every compact element that is not a linear connector seeds instead).
2. Inflate each seed footprint by `clusterGap` / 2, hash into a grid of cell size max(`clusterGap`, median seed size), union the seeds whose inflated boxes overlap.
3. When the seeds are one cluster, or one cluster holds over half of them, look for **pipe racks**: chains of column, beam, member, footing and plate that nearly touch (0.5 m) and are at least 3 gaps long and 4 times longer than wide, with at least 6 parts. A rack seeds nothing and goes to `Interconnecting`. If that is still not enough, the gap is lowered (75 %, 50 %, 40 %, 30 %, 25 % of it, never under 1 m) until there are 2 to 12 clusters and the biggest holds at most half of the seeds: a plant is often packed tighter than the default, with units 3 to 6 m apart joined by their foundations. The counts at half and twice the gap used are reported.
4. A cluster with fewer than 5 seeds or under 1 % of the seeds joins the nearest cluster within 3 × `clusterGap`, else the cell `Other`.
5. Every other element looks for the anchors within `clusterGap` / 2 of its footprint (a hash grid): it overlaps two or more clusters by over 25 % each, or reaches the anchors of two owners (clusters or the rack) over a length of `clusterGap` / 2 or more: `Interconnecting`. Else it goes to the owner of the nearest anchor (the rack gives `Interconnecting`). With no anchor in reach it is `Site / utilities`: roads, the fire ring main, fences, far paving.
6. One cluster, or more than 60: skipped with the reason (naming the lowest gap tried). The report gives the cluster counts at half and at twice the gap; equal counts mean a stable result.
7. Name, first that fits: the tag prefix that at least 60 % of the tagged members share; what the cluster holds ("Column area (T-401)" for a tower or a tall slim vessel, "Tank farm" for two or more tanks and not more pumps and exchangers, "Compressor", the walls' own name for a building such as "Control building", "Pump and exchanger area", "Pump area", "Exchanger area", "Vessel area"); `near C / 3` from the nearest grid crossing of the centroid; else `Area N`. Two clusters with one name get the tag of their first equipment in brackets.

### 4.7 Stable keys for derived cells

Per cell: `memberHash` and `sketch` (the 16 smallest FNV-1a values of the member GlobalIds). On a re-run with stored partitions: equal `memberHash` keeps the key at once. Otherwise pair new and stored cells by descending sketch overlap (Jaccard estimate at least 0.5; ties by centroid distance, then key), greedily. An unmatched new cell takes `nextNumber`, which only counts up. An unmatched stored cell is kept as `retired`. On a split the larger part keeps the key. A `user` name always survives. Elevation bands match first by level within 0.3 m under the same parent.

### 4.8 Locate

`locate({ globalId?, point?, tag? })`: the element's cells first; for roles still empty, the point (storey and band by z, bay and chainage by plan position, cluster by the nearest cluster bounds within `clusterGap`), then the tag (4.4). Spaces and facility parts have no bounds, so a bare point never gets them. An override by the user wins over all.

## 5. Budgets

Asserted in `partition-budget.test.ts` on synthetic data (laptop numbers, 5x allowance in CI), single thread.

| Step | 5,000 elements | 50,000 elements |
| --- | --- | --- |
| Input from the model (bounds to IFC frame, tags) | 2 ms | 20 ms |
| Spatial tree schemes, zones, systems | 2 ms | 15 ms |
| Tag prefix (4 candidates) | 8 ms | 80 ms |
| Grid bays | 1 ms | 8 ms |
| Chainage (alignment of up to 5,000 points) | 5 ms | 40 ms |
| Elevation bands | 2 ms | 15 ms |
| XY clusters | 12 ms | 150 ms |
| Hashes, sketches, key matching | 3 ms | 25 ms |
| **All** | **40 ms** | **350 ms**, no slice over 40 ms |
| Memory: one Int32Array per scheme, at most 12 schemes | 0.25 MB | 2.4 MB |
| `locate` of 5,000 issue points | 10 ms | 10 ms |
| Stored file | under 20 KB | under 60 KB (at most 2,000 cells in all; over that the smallest chainage or bay cells are not stored, only computed) |

## 6. Data and storage

- Computed set: `PartitionSet`, in memory per model set. Assignments are never stored; they are recomputed.
- Stored: `StoredPartitions` as `xray-partitions.json`, in the per-model store (IndexedDB, keyed by `modelSetId`, next to the issue store) and at the root of an exported bcfzip, so the receiver sees the same keys and names. It holds params, cells with keys, names, hashes and sketches, `nextNumber`, and manual overrides by GlobalId.
- Issues: `field.location` in `xray-markup.json`; `field.level` unchanged. A reader without this build ignores the block. Mirror label `Location=<path text>` on export, like `Level=`. Entries with `how: 'manual'` or `'import'` are never recomputed; the others are refreshed when `hash` differs from the current set.
- Query language (`query/table.ts`): columns `unit`, `part`, `cell` (the path roles), one column per scheme id (`storey` exists; `facility`, `facilityPart`, `space`, `zone`, `system`, `gridBay`, `chainage`, `elevationBand`, `xyCluster`, `tagPrefix`), and `location` (the path text). Values are computed on first use of a column.
- Field-issue filter, group and colour: the same column names, added at the join after the two field-issue builders have merged.
- Saved IFC: not in this build. Later an `XR_Location` property set through the save pipeline.

## 7. Privacy and ledger

- Cell names come from the model (storey names, tags, grid tags). They are shown and exported as storey names are today.
- Ledger: one event per compute through the operator (`partition.compute`), with the params, per scheme the kind, cell count, coverage and counts of matched, added and retired cells, and the set hash. No cell names, no tags, no GlobalIds. `tagPattern` is user text: cut to 200 characters and dropped when it matches the secret-name rule of `ledger/privacy.ts`. A rename is `partition.rename` with the scheme id and cell key only.
- No person data anywhere in this feature. Nothing is sent anywhere.

## 8. Modules and tests

Pure, in `web/src/partition/`: `spatialTree.ts`, `gridBays.ts`, `chainage.ts`, `tagPrefix.ts`, `elevationBands.ts`, `xyClusters.ts`, `stableKeys.ts`, `compute.ts` (profile, role choice, orchestration, slices), `locate.ts`, `path.ts` (text), `store.ts` (parse and write `StoredPartitions`, tolerant reader). Adapter: `fromModel.ts` (`SceneModel` to `PartitionInput`). Reader: `model/ifcSpatial.ts` (pure).

Tests (`web/tests/partition-*.test.ts`): each algorithm on hand-made boxes; determinism (shuffled input order gives the same keys); stability (remove 10 %, add 10 %, split one cluster: keys kept as 4.7 says); the pipe-rack case (two units joined by a rack give two clusters plus `Interconnecting`); tag formats `20-P-101`, `P-2001A`, KKS; the reader on `models/Linear-Bridge.ifc` (new generator `tools/make_linear_ifc.py`: bridge, parts, grid, alignment with a referent; it also settles the open `GetAllAlignments` question) and on Process-Plant and FZK-Haus; sidecar round trip; budgets.

## 9. Build

Three parallel pieces across this design and `operators.md` (P3 is there), then serial joins.

| Piece | New files | Existing files it edits |
| --- | --- | --- |
| **P1 readers and file-stated schemes** | `model/ifcSpatial.ts`, `partition/spatialTree.ts`, `gridBays.ts`, `chainage.ts`, `fromModel.ts`, `tools/make_linear_ifc.py`, `models/Linear-Bridge.ifc`, their tests | `web/src/types.ts` (one optional field), `model/ifcShared.ts`, `ifcRaw.ts`, `ifcBuild.ts`, `loader.ts`, `ledger/nodeModels.ts`, `classify/ports.ts`, `tools/ifc2glb.py`, `tools/glb_common.py` |
| **P2 derived schemes and the core** | `partition/tagPrefix.ts`, `elevationBands.ts`, `xyClusters.ts`, `stableKeys.ts`, `compute.ts`, `locate.ts`, `path.ts`, `store.ts`, their tests | none (it codes against `PartitionInput`; `compute.ts` imports the three P1 modules by the signatures in section 4 and tests with stubs until the join) |

Join order: P1, P2 and P3 in parallel. **J1** (after P1 + P2): run `compute` on the real fixtures, fix the seams, add the query columns (`query/table.ts`). **J2** (after J1, P3 and the merge of both field-issue builders): operators `partition.compute`, `partition.locate`, `partition.rename`; `IssueField.location` in `issues/fieldTypes.ts`, `fieldLevel.ts` untouched; location in the issue detail, filter, group and colour; the partitions dialog (scheme list with coverage, confirm tag prefix, gap slider with the three counts, rename).

Not in this build: space bounds, radial grids, vertical alignment and offsets, user-drawn zones (`origin: 'user'` is reserved), write-back to IFC.
