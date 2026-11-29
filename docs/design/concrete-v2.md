# Concrete identity and export, v2: critique and design

Status: built 2026-11-29 (web/src/identity/, tests/identity/; manual 18B.2). Reviews `concrete-export.md` (section 0 decided), `concrete-classification.md` and
manual 18B. Acceptance tests: `concrete-acceptance.md`. Constraints kept: rebar mapping is downstream; the id is a hash of a
spatial aspect at a configurable resolution; it extends to all elements; it lives in `XR_`; pour planning is 4D-side and deferred.

## 1. Critique, ranked

1. **A spatial id names a place, not an element** (highest: it is a wrong promise, not a bug). Section 0 makes the id a box
   hash, but sections 2–6 still promise an `ElementId` that "never changes", with lineage. A box hash changes when the element
   moves or grows by one cell, and does *not* change when the shape changes inside the same box (a new opening, a chamfer, a
   mirrored stair flight). So "stale" cannot come from the id. Fix the text; add a `ShapeKey` that drives "stale".
2. **The box is not reproducible outside the viewer.** It comes from web-ifc's tessellation. Another kernel (IfcOpenShell/OCCT)
   tessellates arcs differently: a 300 mm radius column with 16 segments, rotated off axis, is up to 5.8 mm short of the true
   circle, more than half a 10 mm cell. Openings may or may not be subtracted. Float32 has 8 mm steps at 100 km from the origin
   and 31 mm at 500 km (map coordinates). A downstream tool must never be asked to recompute the id: the manifest is the authority.
3. **Rounding flutter.** The rule is unspecified ("rounded"). Models sit on whole millimetres, mostly multiples of 5 and 10.
   Round-half puts cell edges on x5 mm values, floor puts them on x0 mm: either way thousands of coordinates sit exactly on an edge
   and 1e-12 of placement arithmetic decides the cell. "Accept the neighbouring cells" means 3^6 = 729 hashes per element and
   makes distinct neighbours collide.
4. **Ordinal duplicate suffixes** `-2`, `-3` shift when an element is added or removed, silently re-pointing mappings. The same
   fault is in `XR_ConcreteElement.Mark` (`S1-03` is numbered by position) and `PG-<storey>-<n>`. An aggregate and its only
   part share a box and count as a false duplicate.
5. **No frame.** "IFC project coordinates" is per file. Federated files with different placements give the same place two ids,
   and two files modelled at their own origin give different places one id. In a rotated building the axis-aligned box inflates
   (a 10 m × 0.3 m beam at 30° has an 8.8 m × 5.3 m box) and crossing diagonals share one box.
6. **Section 9 still builds members** (beam runs, column stacks) that section 0 moves downstream; `PourId` and `HostGroup` are
   exported although pours are deferred. Not edited here; needs a decision.

## 2. xr-uid/1: changes before it ships

### 2.1 Quantisation (one rule, used everywhere)

- Input: the element's own body geometry, openings subtracted, local vertices transformed by the full placement chain in
  **float64**, lengths converted to metres with the file's unit factor (foot = 0.3048 exactly). Never the shifted float32
  render buffers. No map conversion, no origin shift.
- `um(v) = floor(v × 1e6 + 0.5)`: integer micrometres.
- `cell(v) = floorDiv(um(v) − 370, R × 1000)`: `R` is `identity.resolution`, a whole number of mm from 1 to 1000, default 10;
  `floorDiv` rounds toward −∞. The **phase is 370 µm**, fixed by the scheme. Cell edges are at `k·R + 0.37 mm`, at least
  0.13 mm from any multiple of 0.5 mm and never on an imperial fraction (`k × 25.4 / 2^n` mm is never `m + 0.37`).
- Min and max use the same function. No half-rounding anywhere.

### 2.2 Hash

`xr-uid/1|R|x0|y0|z0|x1|y1|z1`: ASCII, decimal cells, `-` for negatives, no `+`, no leading zeros, no `-0`; min corner then
max. SHA-256; the first 8 bytes as a big-endian unsigned integer; 13 Crockford base32 characters, most significant first;
prefix `XR1-`. Class, role, GlobalId and file are not in the hash. Example: box (0, 0, 0)–(0.3, 0.3, 3.0) m at 10 mm gives
`xr-uid/1|10|-1|-1|-1|29|29|299` and `XR1-D7J3X33X3Y6TV`.

### 2.3 ShapeKey

`xr-shape/1|R|closed|V|A|cx|cy|cz|mmm`, hashed as above, first 5 bytes, 8 characters, prefix `S1-`.

- `closed`: 1 if the mesh is a closed surface, else 0. `V`: volume in litres, `floor(m³ × 1000 + 0.5)`; 0 when not closed.
  `A`: surface area in units of 0.01 m², same rounding.
- `cx cy cz`: the area-weighted surface centroid minus the exact box minimum, through `cell()`.
- `mmm`: the signs (`-`, `0`, `+`) of the surface covariances Cxy, Cxz, Cyz about the centroid; `0` when
  `|Cij| < 0.001 × sqrt(Cii × Cjj)`. This separates mirrored and crossing elements that share box, volume, area and centroid.
- Tessellation-dependent, so comparable only between exports with the same `kernel`; with a different kernel "stale" becomes
  "recheck". The column above: `xr-shape/1|10|1|270|378|14|14|149|000`, `S1-PB00QP5H`.

### 2.4 Duplicates and leaves

- Only **leaf elements with own body geometry** get a Uid: not aggregate parents (`IfcElementAssembly`, a stair with flights, a
  wall with parts), not openings, spaces or virtual elements. The manifest lists parents under `aggregates` with child Uids.
- One leaf in a cell box: the bare Uid. Two or more: **every** member gets `<Uid>-<D>`, `D` = the first 4 characters of its
  ShapeKey body (`XR1-D7J3X33X3Y6TV-PB00`); the bare Uid is not issued. Adding a third member does not change the first two.
- Same box and same ShapeKey is a true duplicate (a model defect): `<Uid>-<D>-2`, `-3` in ascending GlobalId order,
  `DuplicateOf` set to the first, and a pre-export warning. This is the only ordinal left, and it is flagged.
- Two different cell boxes with one Uid (a 64-bit collision, about 3e-10 at 100k elements) stop the export.

### 2.5 Property set `XR_Identity` (all elements later; concrete first)

`Uid` (IfcIdentifier), `Scheme` (`xr-uid/1 bbox 10 mm`), `Bbox` (the six cells, readable), `ShapeKey`, `PreviousUid`,
`DuplicateOf`, `ExportId`. It is an identity set, not a facet: `Scheme` stands for `SchemeVersion` and the facet core
fields (`Code`, `Confidence`, `NeedsReview`) are absent; the facets design should say so. No personal data. `Mark` stays a label. `PourId` and `HostGroup` are not exported in this round.

### 2.6 Manifest `<name>.xray-concrete.json` (`xray-concrete-export/1`)

- Head: `format`, `exportId`, `exportedAt`, `classificationScheme`, `ledgerHead`.
- `identity`: `scheme`, `resolutionMm`, `phaseUm` (370), `frame` (`ifc-project`), `shapeScheme`, `kernel` (name and version).
- `sources[]`: `file` (base name only), `sha256`, `schema`, `unitToMetre`.
- `elements[]`: `uid`, `baseUid`, `source` (index), `globalId`, `ifcClass`, `cells` (6 integers), `boxUm` (6 integers, the exact
  box), `shapeKey`, `signature`, `mark`, `role`, `duplicateOf`, `previousUid`.
- `aggregates[]`: `globalId`, `source`, `children` (Uids).

The key is **(source file hash, Uid)**. `boxUm` lets any tool re-derive the Uid at another resolution without the model, so a
changed resolution yields a migration table, not a lost mapping.

### 2.7 Matching: through the manifest, never by neighbour hashes

- **Import** (returned IFC or CSV `Uid,DetailRef,ExportId`): exact string lookup of Uid in the manifest of that `ExportId`. If
  the tool dropped `XR_Identity`: GlobalId + source → manifest → Uid. A bare Uid that is now a duplicate group: `conflict`.
- **New revision**: same Uid → carried; ShapeKey or signature differs → `stale` (reason `shape` or `data`). No same Uid: the one
  manifest entry whose `boxUm` is within `identity.matchTolerance` (default `R`) on all six coordinates → new Uid,
  `PreviousUid` set, mapping carried as "review again". None or several → `orphan` plus `unmapped`. This also absorbs the
  rare flutter left on computed coordinates (rotated or curved elements; roughly 1 in 1,000 per re-export with 1 µm noise).

## 3. Edge cases

| Case | xr-uid/1 behaviour |
| --- | --- |
| Rotated building | boxes inflate; ids stay unique and deterministic; less meaningful to read. Frame fix in /2. |
| Curved, tessellated | box and ShapeKey are the viewer kernel's; `kernel` recorded; others read ids, never recompute. |
| Coordinate on a cell edge | impossible for modelled mm and inch values (phase); computed values go through tolerance matching. |
| Federated, different placement or units | units normalised; placement not: Uid is unique per source file only. |
| Duplicates | shape discriminator; true duplicates ordinal by GlobalId and flagged. |
| Mirrored, crossing diagonals | same Uid base, different `mmm` or centroid, so different `D`. |
| Openings | subtracted before the box; a new opening inside the box changes ShapeKey, not Uid: `stale`. |
| Same box, changed shape | Uid kept, ShapeKey differs: `stale (shape)`. |
| No or open geometry | no geometry: no Uid, listed in the pre-export check; open mesh: `closed` = 0. |

## 4. What waits for xr-uid/2

- A recorded **frame** in the hash input: a named origin and rotation (grid-aligned, or a federation frame from
  `IfcMapConversion`), so rotated buildings get tight boxes and federated files share ids. Prefix `XR2-`.
- An oriented box or section-plus-axis aspect for linear elements; Uids for aggregates; analytic bounds for arcs so the box is
  kernel-independent; non-concrete elements at scale; stable marks and pour ids (with the 4D side).

## 5. What must never change

- The meaning of a published scheme string. `xr-uid/1` is forever: `um`, `cell`, phase 370 µm, the hash input, SHA-256, 64 bits,
  Crockford, `XR1-`. The same for `xr-shape/1`. Any change is a new scheme with a new prefix.
- The golden vectors of `concrete-acceptance.md`; they are the scheme.
- A Uid is never reused for another meaning, never edited by hand, never contains class, name or person.
- Old manifests stay readable; `XR_Identity` property names are only added to.
