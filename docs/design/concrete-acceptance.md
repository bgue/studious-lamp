# Concrete identity and export: acceptance checklist

Status: 2026-11-29, implemented for the id, export and import scope in web/tests/identity/ and web/bench/smoke-concrete-export.mjs. Not covered: A5 in two browsers, A19, B2 and B3 for an IFC2x3 model (IFC4 FZK-Haus is checked in IfcOpenShell when python3 has it), group C except C2 (flagged), C5 and C6, and G2 in the browser. Tests the design in `concrete-v2.md` (scheme `xr-uid/1`, `xr-shape/1`) and `concrete-export.md` section 0.
Each item: input → expected result. MUST blocks the release; SHOULD is reported. `R` = `identity.resolution` in mm.

## A. Id determinism and stability

Definitions under test: `um(v) = floor(v × 1e6 + 0.5)`; `cell(v) = floorDiv(um(v) − 370, R × 1000)`.

1. MUST. Scalar golden vectors, R = 10 (v in metres → cell):

   | v | cell | v | cell |
   | --- | --- | --- | --- |
   | 0 | −1 | 2.9999999 | 299 |
   | 0.000369 | −1 | 3.0 | 299 |
   | 0.00037 | 0 | 3.0000001 | 299 |
   | 0.005 | 0 | −0.005 | −1 |
   | 0.01 | 0 | −0.01 | −2 |
   | 0.01037 | 1 | 0.3048 | 30 |
   | 0.125 | 12 | 500000.115 | 50000011 |

2. MUST. Uid golden vectors (box min–max in metres → hash input → Uid):

   | Box | R | Hash input | Uid |
   | --- | --- | --- | --- |
   | (0,0,0)–(0.3,0.3,3) | 10 | `xr-uid/1\|10\|-1\|-1\|-1\|29\|29\|299` | `XR1-D7J3X33X3Y6TV` |
   | same | 5 | `xr-uid/1\|5\|-1\|-1\|-1\|59\|59\|599` | `XR1-3M7VSTFT46M3P` |
   | same | 50 | `xr-uid/1\|50\|-1\|-1\|-1\|5\|5\|59` | `XR1-D9WYK2AXEXXQ5` |
   | (−0.15,−0.15,−0.5)–(0.15,0.15,0) | 10 | `xr-uid/1\|10\|-16\|-16\|-51\|14\|14\|-1` | `XR1-8CMZKMT8QPG99` |
   | (3,0,0)–(3.3,0.3,3) | 10 | `xr-uid/1\|10\|299\|-1\|-1\|329\|29\|299` | `XR1-0Z02NQ8KC6N2V` |
   | (2.9999999,0,0)–(3.3000001,0.3,3) | 10 | as the row above | `XR1-0Z02NQ8KC6N2V` |
   | (500000.115,4200000.005,12.5)–(500000.415,4200006.005,12.75) | 10 | `xr-uid/1\|10\|50000011\|420000000\|1249\|50000041\|420000600\|1274` | `XR1-40H14KS3ESZ7S` |

3. MUST. ShapeKey golden vectors: `xr-shape/1|10|1|270|378|14|14|149|000` → `S1-PB00QP5H`; with `mmm` = `0+0` →
   `S1-PE47W577`; `0-0` → `S1-JB5Y7BGQ`.
4. MUST. The vectors pass in the viewer (TypeScript) and in an independent 20-line Python script kept in the test folder.
5. MUST. Same file loaded 10 times, in two browsers and in the batch runner → identical Uid and ShapeKey lists (byte-equal).
6. MUST. A model of 1,000 boxes with every coordinate on a multiple of 5 mm, each placed through a three-level placement chain
   with rotations of 90° → every Uid equals the Uid computed from the nominal coordinates (no flutter).
7. MUST. The same model with the project far from the origin (+500 km east, +4,200 km north) → the same cells minus the offset;
   no two distinct elements merge (proves float64).
8. MUST. The same model written in mm, m and feet → identical Uids.
9. MUST. Change the viewer origin shift, the camera, or the load order of federated files → no Uid changes.
10. MUST. Move one element by 20 mm → its Uid changes, all others do not. Move it by 0.2 µm → no Uid changes.
11. MUST. Change R from 10 to 5 → every Uid changes, `Scheme` reads `xr-uid/1 bbox 5 mm`, the viewer warns before export, and
    the Uids at R = 5 equal those re-derived from the old manifest's `boxUm` alone.
12. MUST. R = 0, 0.5, 1001 or text → rejected with a message; R = 1 and 1000 accepted.
13. MUST. Two different columns in one box (one square, one round) → both carry `<Uid>-<D>`, different `D`; the bare Uid is
    absent. Add a third (L-shaped) → the first two ids are unchanged.
14. MUST. Two byte-identical copies of an element → `<Uid>-<D>-2` on the higher GlobalId, `DuplicateOf` set, pre-export warning.
15. MUST. An `IfcElementAssembly` with one part, a stair with two flights, a wall with an opening and a space filling a room →
    only the leaf elements with body geometry have a Uid; no false duplicate.
16. MUST. Two crossing diagonal members with the same box, and a mirrored pair of stair flights → different `D`.
17. MUST. Add an opening inside a slab (box unchanged) → Uid unchanged, ShapeKey changed.
18. MUST. Force two different cell boxes to one Uid (test hook on the hash) → the export stops with an error.
19. SHOULD. A building rotated 30° against the project axes, re-exported from the authoring tool unchanged → at least 99.5 % of
    Uids identical; the rest are matched by tolerance (E7).

## B. Namespace and IFC validity

1. MUST. No property set written by the export starts with `Pset_`; identity is in `XR_Identity` only, with exactly: `Uid`,
   `Scheme`, `Bbox`, `ShapeKey`, `PreviousUid`, `DuplicateOf`, `ExportId`.
2. MUST. Export FZK-Haus (IFC4) and one IFC2x3 model → both pass schema validation in IfcOpenShell (`ifcopenshell.validate`)
   with no new errors against the source file.
3. MUST. Both exports reopen in the viewer (web-ifc) and in IfcOpenShell; `XR_Identity.Uid` reads back equal to the manifest for
   every element.
4. MUST. IFC2x3 export: every new entity has an owner history (the file's existing one); IFC4: allowed to be empty. New STEP ids
   are above the file's maximum; new GlobalIds are 22 valid characters and unique.
5. MUST. Original bytes are untouched before the appended section; existing signatures still verify.
6. MUST. `Uid` is an `IfcIdentifier` of at most 255 characters; no property has an empty name; booleans are `IfcBoolean`.
7. SHOULD. Exporting the same model twice gives byte-identical IFC and manifest except `exportId` and `exportedAt`.

## C. Classification quality on messy models

1. MUST. A labelled test set of at least 300 concrete elements from 3 models (one with wrong classes, one with empty names,
   one German or French) → role accuracy ≥ 90 % overall, and ≥ 95 % among answers not marked `NeedsReview`.
2. MUST. Walls modelled as vertical `IfcSlab`, beams as `IfcBuildingElementProxy`, columns as `IfcMember` → flagged by the
   pre-export check; the role follows geometry, not the class.
3. MUST. Steel, masonry and timber elements never enter the concrete family (0 of the labelled non-concrete set).
4. MUST. No strength class, cover or fire resistance comes from the model; an exposure class not read from the file always has
   `NeedsReview = TRUE`.
5. MUST. An open mesh → `XR_ConcreteGeometry` flagged as estimated and ShapeKey `closed` = 0; no crash, a Uid is still issued.
6. MUST. An element with no geometry → no Uid, listed in the pre-export check, excluded from coverage totals with a count.

## D. Export and manifest

1. MUST. The manifest validates against its JSON schema and holds `identity` (`scheme`, `resolutionMm`, `phaseUm` = 370,
   `frame` = `ifc-project`, `shapeScheme`, `kernel`), `sources[]` and, per element, `uid`, `baseUid`, `source`, `globalId`,
   `ifcClass`, `cells`, `boxUm`, `shapeKey`, `signature`.
2. MUST. Element count in the manifest = elements with `XR_Identity` in the IFC = concrete leaf elements in the viewer.
3. MUST. For every element, `cell()` of `boxUm` equals `cells`, and the hash of `cells` equals `baseUid`.
4. MUST. (source hash, `uid`) is unique across the manifest, also for two federated files with equal Uids.
5. MUST. `sources[].sha256` matches the loaded files; the export is one ledger event carrying `exportId`.
6. MUST. The export contains no drawing members, no `PourId`, no `HostGroup` (deferred).
7. SHOULD. A model with unresolved pre-export warnings exports only after a confirmation, and the warnings are in the manifest.

## E. Import and coverage

1. MUST. Round trip without change: export, map every element in a CSV (`Uid,DetailRef,ExportId`), import → 100 % `mapped`, 0
   in every other status.
2. MUST. A CSV with half the rows → the other half `unmapped`, listed by level and role.
3. MUST. Unknown Uid → `orphan`; two details on one Uid → `conflict`; a bare Uid that is a duplicate group → `conflict`.
4. MUST. Wrong or missing `ExportId` → the import is refused with the reason; nothing is changed.
5. MUST. A returned IFC whose tool removed `XR_Identity` → matched through GlobalId and source via the manifest, same result as E1.
6. MUST. New revision with an opening added to a mapped slab → `stale (shape)`; with a changed strength class → `stale (data)`.
7. MUST. New revision with one element on the 5 mm grid moved 8 mm (R = 10) → new Uid, `PreviousUid` set, mapping carried as "review again". Moved
   500 mm → old Uid `orphan`, new element `unmapped`.
8. MUST. The import computes no neighbour hashes: matching is exact lookup, then `boxUm` tolerance (code review and a test that
   two adjacent distinct elements never exchange mappings).
9. MUST. A manifest from another `kernel` version → shape staleness is reported as "recheck", not `stale`.

## F. Privacy

1. MUST. The exported IFC's appended section and the manifest contain no user name, reviewer name, e-mail, machine name or
   absolute path (pattern scan; `sources[].file` is a base name).
2. MUST. Export and import make no network request (request log is empty with the model provider configured).
3. MUST. A Uid, ShapeKey and `exportId` are derivable from geometry and time only; none encodes a name or a GlobalId.

## G. Performance (reference laptop, after the model is loaded)

1. MUST. 5,000 concrete elements: Uid and ShapeKey for all in ≤ 2 s; export (IFC + manifest) in ≤ 5 s; import of 5,000 pairs
   and the coverage report in ≤ 1 s.
2. MUST. 100,000 elements: Uid and ShapeKey in ≤ 30 s without blocking the interface for more than 100 ms at a time; export in
   ≤ 60 s; import and coverage in ≤ 5 s; revision matching (exact, then tolerance) in ≤ 10 s.
3. MUST. Duplicate detection and tolerance matching are not quadratic: time for 100,000 elements ≤ 30 × the time for 5,000.
4. SHOULD. The manifest for 100,000 elements is ≤ 60 MB and peak extra memory during export is ≤ 500 MB.
