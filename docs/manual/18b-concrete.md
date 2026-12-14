# 18B. Concrete elements

A quantity surveyor asks for the volume of concrete per storey. The formwork crew asks how many square metres of side form. The
engineer asks which slab carries which column. The rebar detailer asks which bars belong to which slab. A model gives each concrete
element a class and a shape, and nothing else. Every one of those questions starts with the same chore: find the element, say what it is
for, measure it, name it.

## 18B.1 Why concrete is special

### The idea

Most building materials arrive finished. Concrete is made on site, in a mould, around steel. So a concrete element is not just
a shape. It is a shape plus a **role** (what job it does), a **method** (cast in place or precast), a **specification** (strength,
exposure, cover) and an **intent** for its reinforcement. Cost, formwork, pours and bars all hang on those. Without them, a slab
on grade and a suspended slab are the same `IfcSlab`.

The viewer works this out for concrete elements and writes five property sets, `XR_ConcreteGeometry`, `XR_ConcreteElement`,
`XR_ConcreteMethod`, `XR_ConcreteSpec` and `XR_ConcreteReinforcement`. They use the `XR_` namespace and the core fields of 18A.1.

**How this prepares rebar matching.** A later step will match scanned or modelled bars to concrete elements. For that it needs a stable
name for each element (the **mark**), a local frame to say which way is "along the slab", the named faces and the elements that bear on
each other, and a guess of how it is reinforced and how heavily. These sets are exactly that. The matcher itself is not built yet; its
fields (`BarCount`, `MatchedMass`, `RatioCheck` and so on) stay empty.

The review walk (18.2) visits concrete answers that need review when **Show** is set to **Facets** or **Both**. The role, method and
reinforcement type can be confirmed or corrected from their code lists. The measured geometry and the strength and cover suggestions
have no list: confirm them or skip them.

### Try it

Use **FZK-Haus**.

1. Concrete is an experimental tool, off by default. Choose **Concrete** in **More tools** on the tool strip (it has an amber dot), tick **Work out concrete sets**
   and press **Run: all**. Concrete runs after the facets and looks at the whole model at once, because marks and pour groups need every concrete element.
2. Select the ground slab, named **Bodenplatte**. In the Concrete panel read its concrete sets: role `SLAB_ON_GRADE`, mark `SG0-01`.
3. Type `count where ConcreteElement = 'SLAB_ON_GRADE'` in the search bar.
4. Type `sum XR_ConcreteGeometry.Volume by Storey` to total the measured concrete per storey.
5. Type `where XR_ConcreteSpec.NeedsReview = TRUE`. These are elements whose strength, exposure or cover was suggested, not read.


> Picture (concrete-sets): the concrete sets of the Bodenplatte in the Concrete tool, with role, mark, volume and formwork area.

### How it works

**Which elements.** Elements whose material is concrete; footings and piles unless another material is named; and slabs, walls, columns,
beams, stairs and the like that carry a concrete property set. Masonry, steel and timber are not in the family.

**Geometry** is measured, not guessed. For each element the viewer finds a local frame (slab: Z up, X along the longer side; wall: X
along the wall, Y out of the face; beam: X along the axis; column: Z along the axis). In that frame it reads:

- `Volume`, and `FormworkArea`: the faces that are not facing up and not against other concrete or the ground. A volume that could
  only be estimated from the bounding box is marked and flagged for review.
- `TopArea`, `SoffitArea`, `Length`, `Width`, `Thickness`, `SectionShape` (`RECT`, `CIRC`, `T`, `L`, `I`, `IRREGULAR`).
- `Faces`: the named planar faces (`TOP`, `BOTTOM`, `SIDE_X+`, `END_-`, ...), with area, and what each touches (concrete, ground).
- `Supports` and `Carries`: which concrete elements it rests on and which rest on it.

**Role** (`XR_ConcreteElement.Code`) is one of about 35 codes: `PAD_FOOTING`, `RAFT`, `SLAB_ON_GRADE`, `SUSPENDED_SLAB`, `BEAM`,
`TRANSFER_BEAM`, `COLUMN`, `WALL`, `SHEAR_WALL`, `RETAINING_WALL`, `STAIR` and others. It comes from names ("Bodenplatte", "pile cap"),
the predefined type, the class, then geometry: a slab at ground level on the lowest storey is a slab on grade, a slab resting on walls or
columns above ground is suspended. Where a rule is unsure, the model is asked with only the roles allowed for that class: a slab is never
asked whether it is a column.

**Mark** is a stable name. The viewer uses the IFC piece mark or tag if it is there and unique. Otherwise it makes one from the role prefix,
the storey and a number: `SG0-01` (slab on grade, storey 0, first), `S1-03` (suspended slab, storey 1, third). The numbering follows position,
not file order, so the same model always gives the same marks. **Pour groups** (`PG-1-2`) gather touching cast-in-place elements on one storey.

**Method** is `CAST_IN_PLACE`, `PRECAST`, `POST_TENSIONED`, `TILT_UP`, `COMPOSITE_DECK` or `UNKNOWN`, read from IFC data and names; foundations
are cast in place.

**Spec** holds the strength class (EN 206 `C30/37`, or ACI `4000 psi`), the exposure class, cover in millimetres and fire resistance. It reads
the IFC properties first, then the text of material, type and name, then a table. **Exposure is never decided by a rule or a model.** With
nothing in the file it is a suggestion from placement and level (for example `XC4` for outside) and the set needs review. A cover taken from the
table needs review too, until you confirm it.

**Reinforcement intent** is `REINFORCED`, `POST_TENSIONED`, `FIBRE`, `PLAIN` or `UNKNOWN`, a `Scheme` (slabs one-way or two-way, walls single or
double layer, beams and columns with links) and a `RatioEstimate` in kg/m3 with a `MassEstimate`. The ratio is the IFC value if present, otherwise
a table by role (for example 175 for beams, 215 for columns). It is an estimate, not a design.

### Choices and settings

- Role, method and reinforcement type can be set by hand for the selected element. A manual value wins over rules and model.
- The cover table is a file, `classification/concrete-cover.json`. Edit it to match the project specification.
- Queries: `ConcreteElement`, `ConcreteMethod`, `ConcreteSpec` and `ConcreteReinforcement` stand for `XR_<Set>.Code`. `contains` tests text:
  `where XR_ConcreteSpec.ExposureClass contains 'XD'`.
- CSV and JSON exports gain a column for each field. **Include classification facets** in Save IFC writes the concrete sets too (19.3).

### Limits and gotchas

- Face contacts are sampled, so areas carry about 1 % noise.
- A model with closed meshes gives exact volumes. Open meshes give a bounding-box volume, and the element is flagged.
- The rebar matcher itself is downstream (18B.2): the viewer exports ids and reads the mapping back. A concrete tree preset, concrete colouring
  and a quantity summary are planned, not built.
- Strength, cover and fire resistance are never asked of the decision model. If your IFC has none, they are `UNKNOWN` or suggested.

## 18B.2 Element ids and the rebar mapping round trip

### The idea

Rebar is detailed in another program, by people who work from the structural drawings. That program needs to say "this detail belongs to
that element" and the viewer needs to hear it back. Both sides need a name for each concrete element that survives a trip through other
software. A GlobalId is a per-file locator that tools rewrite. So the viewer gives each concrete element a **spatial id**: a hash of the
place the element occupies.

The id, `XR_Identity.Uid`, looks like `XR1-D7J3X33X3Y6TV`. It is made like this:

1. The element's own body is taken in IFC project coordinates, in metres, in 64-bit numbers. The viewer's origin shift and the camera are
   not used, so moving the view or the load order of files changes nothing. No map conversion is applied.
2. Its axis-aligned box is rounded to micrometres, then cut into cells of the **id resolution**, 10 mm by default. The cell grid is offset by
   0.37 mm, so no value that anybody models in millimetres or inches falls on a cell edge.
3. The six cell numbers are hashed (SHA-256, 64 bits, base 32) with the prefix `XR1-`. The class, the role and the GlobalId are not in it.

"Openings subtracted" means this: the mesh is the one the IFC reader tessellated with the openings of `IfcRelVoidsElement` already cut out
of it. The box and the shape key are measured on that cut mesh. Where the reader could not cut an opening, the element keeps its uncut body.
The viewer stores the mesh in 32-bit numbers; that is good to about 1 micrometre at 10 m from the origin shift and never reaches the 0.13 mm
that the cell phase leaves free.

Three rules follow from "the id names a place":

- **It changes when the element moves or grows by a cell.** It does not change when the shape changes inside the same box (a new opening,
  a chamfer). For that, every element also has a **ShapeKey** (`S1-PB00QP5H`), a hash of closed or open, volume, area, centroid and the
  signs of the surface covariances. A changed ShapeKey with the same Uid is **stale (shape)**.
- **Elements that share a box** (a round and a square column, two crossing diagonals) all get `<Uid>-<D>`, where `D` is the first 4
  characters of the ShapeKey. Adding a third element never changes the first two. Only true duplicates (same box and same shape) are numbered
  `-2`, `-3`, in GlobalId order, with `DuplicateOf` set, and the export asks you to confirm them.
- **Only leaf elements with their own body** get an id. An assembly, a stair with flights, or a wall made of parts has none; the manifest
  lists it under `aggregates` with the ids of its parts. A concrete element with no geometry gets no id and is left out of the counts.

Changing **Id resolution (mm)** (Concrete tool, under the switch; 1 to 1000, whole numbers) changes every id, and the viewer
says so. It is saved in the parameters document as `identity.resolution`. An earlier manifest keeps the exact box of every element, so ids
can be re-derived at another resolution without the model.

### Try it

1. Run the Concrete tool with **Work out concrete sets** on. In the same panel find the block **Concrete element ids**.
2. Press **Export for rebar mapping…**. The dialog measures the elements and lists the pre-export checks: elements with no geometry, parents
   without an id, duplicates, open meshes, classes that do not fit the shape (a vertical slab, a thin tall beam, a member or proxy standing in
   for concrete) and slivers. Duplicates and class mismatches need a tick before **Export**. To carry the ids of an earlier export forward,
   pick its `.xray-concrete.json` in the dialog: moved elements get `PreviousUid`.
3. You get `<name>.xray.ifc` (your file plus one block: `XR_Identity` and the concrete sets) and `<name>.xray-concrete.json`, the manifest.
   Give both to the rebar tool. Keep the manifest: it is the authority.
4. When the detailed model comes back, press **Import rebar mapping…** and pick it. A returned IFC is read for `XR_Identity.Uid` and a rebar
   reference (a property named `Reference`, `RebarDetail` or `XR_Rebar.Detail`; change the names in the dialog) or for `IfcReinforcingBar`
   and `IfcReinforcingMesh` aggregated under, nested in or assigned to an element. A CSV needs the columns `Uid`, `DetailRef` and `ExportId`.
   A `Reference` that the element already had when it was exported does not count as a mapping.
5. The **Coverage** panel shows the counts by status, a table by level and role, and the lists. **Select** picks elements in the model,
   **Colour by mapping status** paints them. Mark unmapped elements that need no rebar as **intentionally none**, with a reason.

| Status | Meaning |
| --- | --- |
| Mapped | One rebar detail came back for the id, and the element is as exported. |
| Unmapped | No detail came back, or the element is new since the export. |
| Stale | A detail came back, but the shape (`shape`) or the classification data (`data`) changed since the export, or the element moved (new id, `PreviousUid` set): look again. |
| Conflict | Two different details on one id, an id that belongs to elements of two files, or the bare id of a group of elements that share a box. |
| Orphan | An id that the export never issued, or a mapped element that is gone or moved too far to follow. |
| Intentionally none | Marked by you, with a reason. |

A shape difference against a manifest made by another reader version is shown as **recheck**, not as stale: another tessellation changes
the shape key.

Matching is an exact lookup of the id in the manifest of that export id. A file with a wrong or missing `ExportId` is refused and nothing is
changed. If the tool dropped `XR_Identity`, the element is found by GlobalId and file through the manifest. On a new revision, a moved element
is followed through the manifest's exact boxes within the match tolerance (the resolution): a single close box gives a new id with
`PreviousUid`, none or several give an orphan and an unmapped element. Save IFC has a box **Include element ids** that writes `XR_Identity`
without the export.

### Limits and gotchas

- The box comes from the viewer's tessellation. Another program may tessellate arcs differently, so it must never recompute an id: read it.
- A rotated building has inflated boxes, and two files modelled at their own origins are not aligned: an id is unique per source file.
  A recorded frame is planned for a later scheme (`xr-uid/2`).
- Pours, host groups and drawing members are not exported: the rebar tool groups.
- The mapping is held in this session. The ledger records the export and every import, with counts.

## See also

Chapter 18A (facets and the tree), chapter 8 (queries), 19.3 (saving into the IFC), chapter 20 (carrying decisions into a new version).
