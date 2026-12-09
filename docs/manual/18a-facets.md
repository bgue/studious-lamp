# 18A. Facets, the classification tree and colours

A discipline label answers one question: who is this for? A site manager asks other things. Who builds this wall? Is it
inside or outside? Is it load-bearing? When does it go up? Is that door upside down? One label cannot carry all of that, and
a model with 20,000 elements is too big to tag by hand.

## 18A.1 Facets: more questions, one answer each

### The idea

A **facet** is one more question the classifier answers about every element, with its own short list of allowed codes. The
discipline of chapter 18 stays. Six facets sit beside it. Think of a library book: it has one shelf (the discipline), but also an
author, a year and a language. You find it by any of them.

| Facet | Question | Example codes |
| --- | --- | --- |
| **Trade** | Who builds it? | `CONC`, `STEEL`, `TIMBER`, `MASON`, `ROOF`, `GLAZ`, `DOORS`, `MECH`, `ELEC` |
| **Placement** | Where does it sit? Does it carry load? | `EXT` (outside), `INT` (inside), `BOUNDARY` (on the envelope); load-bearing yes or no |
| **Material** | What is it made of? | `CONCRETE`, `STEEL`, `TIMBER`, `MASONRY`, `GLASS` |
| **Phase** | When is it built? | `SUBSTR`, `FRAME`, `ENVELOPE`, `SERVICES`, `FITOUT`, `EXTERNAL` |
| **Orientation** | Which way does it point? | `HORIZONTAL`, `VERTICAL`, `INCLINED`, `ALONG_X`, `ALONG_Y`, `DIAGONAL` |
| **ClassRepair** | What is it really? | `KEEP`, or a suggested class such as `IfcColumn` |

The answers are written back to the elements as properties in a **namespace** called `XR_`. Each facet gets one property set,
`XR_Trade`, `XR_Placement` and so on. The prefix says "made by the viewer", the way `Pset_` says "made by buildingSMART". Every set
has the same core fields, so a query for one facet works for all:

| Field | Meaning |
| --- | --- |
| `Code`, `Label` | the chosen code and its name |
| `Confidence` | 0 to 1; 1 for a measured or manual value |
| `Source` | `rule`, `model`, `geometry`, `ifc` or `manual` |
| `Model` | the provider and model, when the source is `model` |
| `NeedsReview` | true when the answer is weak, close or implausible |
| `SchemeVersion` | `xr-facets/1` |

A facet adds its own fields: `XR_Placement.LoadBearing`, `XR_Orientation.Tilt`, `.Azimuth`, `.Upright`, `.Plausible`,
`XR_ClassRepair.SuggestedClass`, and a free-text `XR_Trade.WorkPackage` that only you fill in.

### Try it

Use **FZK-Haus** (Sample Projects).

1. Open the **Classification** tab. Open **Settings…** and then **Facets**. Every facet has a switch, all on (ClassRepair is labelled **Class repair (suggestions)**).
2. Click **Classify all**. The facets run after the discipline.
3. In the search bar type `count where Trade = 'CONC'`. The house has 15 concrete elements.
4. Type `count where Placement = 'BOUNDARY' and class like 'IfcWall%'`. (The walls of FZK-Haus are `IfcWallStandardCase`, so `class = 'IfcWall'` would find none.) The external walls sit on the envelope. The house has 8 of them.
5. Click a wall. The **Selected element** block shows its facet values with confidence and source. Open the Placement picker, choose
   another code and the source turns to `manual`. A manual value wins over every other source and is kept for this model.
6. Type `where XR_Orientation.Plausible = FALSE`. A wall lying flat or a door upside down would appear here.


> Picture (facets-folder): the Selected element block of the Classification tab with the facet values of one wall.

### How it works

The facets are decided cheapest first, like the discipline (18.1).

- **Rules.** Trade comes from the IFC class, the discipline and the material: an `IfcSlab` of concrete is `CONC`, an `IfcDoor`
  is `DOORS`. Material comes from a keyword table over the material name, type name and element name. Phase comes from Trade,
  Placement, load-bearing and whether the level is below ground.
- **Geometry.** Placement does not trust the label alone. For a wall, door or window the viewer shoots rays outward from both
  faces. Clear on one side and blocked on the other is `BOUNDARY`; blocked on both is `INT`; clear on both is `EXT`. When the
  file says `IsExternal` and the rays disagree with high confidence, the rays win, the source says `geometry` and the element
  needs review. Orientation is measured only: the viewer fits the element's triangles and reads whether it is a line, a plane or
  a lump, and how it is tilted. Elements with a top (doors, windows, stairs) are checked for being upright.
- **The decision model.** Only what the rules leave open goes to the model: one typed question per facet, once per kind of element.
  The answers share the cache and calibration of chapter 18.
- **ClassRepair** looks only at proxies, untyped building elements and elements whose shape contradicts the class. It only
  suggests. The class in the file is never changed.

A facet that is switched off writes nothing, and an empty value is left out. In a query the bare facet name is an alias for its
code: `Trade` is `XR_Trade.Code`. `material` stays the IFC material, so write `XR_Material.Code` for the facet.

### One table

Under the **Selected element** card the Classification tab shows one table for the selected elements. The columns are **Name**, **Code**,
**Label**, **Source** and **Action**, and they line up in every row. A long value is cut off with an ellipsis and shows in full when you
hold the pointer over it. On a phone the Label column is dropped.

The table has two groups:

- **From the model**: what the file itself says. The IFC class, the predefined type, the object type, the material name and each
  classification reference from the file (Uniclass, OmniClass, MasterFormat and so on, with the classification system as the name).
  These are read only, and the source is `file`.
- **Facets (XR_)**: the six facets. Each row has its code, label, the confidence and where the value came from (`rule`, `AI`,
  `geometry`, `file`, `by hand`, `reviewed`) and, in the Action column, a **Set…** picker. A value set by hand also shows **×**, which
  removes it again.

Select several elements and each row shows the common value, or **mixed** in amber when they differ. **Set…** then sets the value on
all of them.

### Choices and settings

- The **Facets** folder: a switch per facet. The manual picker is in the Action column of the table.
- Each facet has its own minimum confidence in the schema (`facets.<Facet>.minConfidence`). A schema file without a `facets`
  section loads with the defaults.
- The CSV and JSON exports gain a column for every `XR_<Facet>.<Field>`.

### Limits and gotchas

- Placement by rays reads the model's geometry. A model with open wall faces or missing roofs gives odd answers; the element is
  then flagged for review.
- ClassRepair is a suggestion. To change a class in the IFC you need another tool.
- The disagreement marker is not built yet.
- The review walk can visit facet answers that need review (chapter 18.2): choose **Facets** or **Both** in its **Show** list. A
  confirmed or corrected facet gets the source `human`, and the choice is in the review log.

## 18A.2 The By classification tree

### The idea

The Model tree shows the file's own order: project, building, storey, class. Nobody on site asks for that order. A planner wants
"everything in the frame phase, by trade". A client wants "everything on the envelope, by material". The **By classification**
tree regroups the same elements by what the classifier found, whatever the file's structure.

### Try it

1. On **FZK-Haus**, classify with the facets on (18A.1).
2. In the **Model** tab of the left sidebar, click **By classification** in the switch **Model tree** | **By classification**.
3. Click **Group by** (one line that shows the current path) and choose the preset **Construction**. The tree reads Phase, then Trade, then IFC class. Each row has a count and, in amber,
   the share that needs review.
4. Choose **Envelope** (Placement, Material, IFC class). Open `BOUNDARY` and, under it, `CONCRETE`: the external walls are there. (The material rows read like `CONCRETE Concrete`: the code and its name.)
5. Hover a row and click **+set**. The set editor opens with a query such as `XR_Trade.Code = 'CONC' and XR_Phase.Code = 'FRAME'`.
   Save it. Because it is a query, the set updates itself when the classification changes (chapter 8).
6. Click the eye on a row to hide or show the group. Elements without a value at a level sit under **Not classified**.

> Picture (class-tree-envelope): the By classification tree with the Envelope preset, counts, an amber review share and the +set button.

### How it works

The tree is computed from the `XR_` properties, so it follows every change you make. It groups by 1 to 4 levels. A click selects the
elements of the row. The keys are those of the model tree (appendix A). The filter box filters this tree too.

| Preset | Levels |
| --- | --- |
| **Construction** | Phase, Trade, IFC class |
| **Ownership** | Discipline, Sub-discipline, IFC class |
| **Envelope** | Placement, Material, IFC class |
| **Standard (UniFormat II)** | level 1, 2, 3 (`A`, `A10`, `A1010`) |

To build your own grouping, change the **Levels** in the same popover: up to 4, moved with the arrows (or `Alt+↑`/`Alt+↓`), removed
with **×**, added with **+ Add level**. When the levels match no preset, no preset chip is lit. The levels you can pick are Phase,
Discipline, Sub-discipline, Trade, Placement, Material, Orientation, Storey, IFC class and UniFormat levels 1 to 3. On a phone the
popover opens as a sheet from the bottom.

**UniFormat II** is a standard breakdown by building system. A file of rules (`classification/uniformat2.json`) maps Phase,
Placement, class, Trade and discipline to a code; the first rule that holds wins. **Mapping...** loads your own file. A UniFormat
row has no property to query, so **+set** saves its elements as a plain set. The choice of mode and grouping is kept in your browser only.

### Limits and gotchas

- On FZK-Haus every element reaches at least UniFormat level 2, and 42 of 82 reach level 3. The 40 timber members stay at `B10`,
  because their class cannot tell roof framing from floor framing.
- Elements the facets did not reach stay under **Not classified**. Run **Classify all** first.

## 18A.3 Colour by facet and Confidence shading

### The idea

A tree tells you counts. A picture tells you where. **Colour by** paints the model by one classification, and **Confidence
shading** washes out the elements nobody has checked, so the doubtful areas show up as pale patches.

### Try it

1. On the classified **FZK-Haus**, open the **Classification** tab, section Colour. In **Colour by** choose **Trade**.
2. The legend lists each trade with its count and review share. Click the row `CONC`: only the concrete is shown. Click it again for all.
3. Choose **Placement**. The envelope and the interior take two colours.
4. Switch on **Confidence shading**. Elements that need review turn paler, over any colour choice. Click **Select needs review**
   (18.1) to act on them.

### How it works

**Colour by** offers Off, Discipline, Source file, Trade, Placement, Material, Phase and Orientation (Source file colours a federated model by the file each element came from). A legend row can isolate its elements, hide them,
or open **+set** with its query. Confidence shading lowers the saturation and raises the lightness of elements whose answer needs review.

### Limits and gotchas

- Colour by paints the page while you work. It is not an issue, a drawing or a script step.

Colour by is not part of a saved view or of the exported settings: choose it again after reopening the viewer.

## 18A.4 When the file disagrees

### The idea

An IFC file can carry its own answers: `IsExternal` and `LoadBearing` in a `Pset_*Common`, an `IfcMaterial`, and the classification
its author added (Uniclass 2015, OmniClass, MasterFormat). They are often right and sometimes wrong. The classifier compares them with
its own sources, marks every disagreement, and lets you choose how the answer is taken.

### Try it

1. Open an IFC that has author classification references or `Pset_*Common` properties, and click **Classify all**.
2. In the Classification tab, section Run, **Answer mode** says **First reliable source** (the default): the answer is what earlier
   versions gave. Where the file's own value differs from the answer, the facet set carries `Conflict`, `AuthorValue` and `AuthorSource`
   (for load-bearing, `LoadBearingConflict` and `LoadBearingAuthorValue`). `XR_Classification` carries `AuthorCode`, `AuthorSystem` and `Conflict`.
3. Click **IFC property conflicts** in the Review row. The table groups the differences by question, the author's value, our value and
   the IFC class, with counts. Click a row to select those elements. **Save CSV** writes GlobalIds and model values only.
4. Switch **Answer mode** to **Consensus of the sources** and classify again. Every source now votes; a strong disagreement is marked
   for review.

### How it works

Each source gives a code and a weight: its own confidence times a fixed trust (the file's own property 0.9, an author reference that
matches a mapping rule exactly 0.8, one that only starts with the rule's code 0.5; rules, geometry and the model report their own).
The support of a code is 1 - (1 - w1)(1 - w2)... over the sources that give it. The code with the most support wins; its confidence is
that support times (1 - the support of the runner-up). A runner-up of 0.5 or more is a conflict, and the element needs review. One
source alone keeps today's confidence. An answer that a person decided is never voted on.

The mapping from the author's codes to ours is the file `classification/author-map.json`. An author code that no rule maps is shown as
text, never votes, and is counted in the report. A classification that our own save wrote is not counted as the author's. Nothing is
requested from any service: only the file and the run's own results are read.

### Limits and gotchas

- The shipped mapping is a starter set at the level of groups. Check it against the published tables before you rely on it.
- Consensus covers placement, load-bearing, material, trade and the main code. It does not cover the concrete facets.
- The vote runs after the classification: a facet that was computed from an answer that consensus then changed (trade from material) is not computed again.
- Write-back into the author's own property sets is not offered: those sets can be shared by many elements and by their types.

## 18A.5 EPD: link elements to an Environmental Product Declaration

### The idea

An **EPD** is an Environmental Product Declaration: a published document that states, for one product, the environmental effect of
making it, such as the global warming potential. It belongs to a product, not to a single element, so the viewer links **elements to EPDs**
the way a bill of materials links parts to a supplier. The viewer keeps a short library of EPDs for the model and works out which EPD
each element has. It does not look anything up: you type or import the entries, and a link opens only when you click it.

### Try it

Use **FZK-Haus** (Sample Projects) and click **Classify all** first, so the Material facet has values.

1. Click a wall that is concrete. Under the table, the **EPD** section says that no EPD is in the library yet.
2. Open **EPD library** and click **Add EPD…**. Fill in **EPD id** `S-P-01234`, a programme operator such as `EPD International (environdec)`, a name,
   the declared unit `m3` and, if you like, the URL, **GWP A1-A3** (kg CO2e per declared unit), **Valid until** and a note. Click **Add EPD**.
3. In the **By material** row, open **Link…** and choose the EPD. Every element whose **Material** facet is `CONCRETE` now has it.
4. Look at the **Linked EPD** row: the Code is the EPD id and the Source column says **material**. Click another concrete element: same EPD, same level.
5. Add a second EPD, then use **Link…** in the **Linked EPD** row to give this one element its own. The Source now says **element**.
6. Set **Colour by** (Settings, Data) to **EPD**. Green is linked, amber is linked to an expired EPD, red is missing.

### How it works

An element gets its EPD from the first of three levels that has one:

1. **Element**: a link on the element itself (a per-element override).
2. **Set**: a named set of elements that share an EPD. Select elements, type a set name, choose the EPD and click **Link selection as a set**.
3. **Material**: the EPD linked to the element's Material facet code. This is the main way: all `CONCRETE` elements share one EPD.

The **Source** column of the **Linked EPD** row says which level the EPD of the selected element comes from. Several elements with
different EPDs show **mixed**.

The fields of an EPD:

| Field | Holds |
| --- | --- |
| `Id` | the EPD id or registration number (the key; required) |
| `Programme` | the programme operator, free text with suggestions: EPD International (environdec), IBU, EC3, OEKOBAUDAT, INIES and others |
| `Name` | the product or EPD name |
| `Url` | a web link to the declaration, `https://` or `http://` only |
| `DeclaredUnit` | `m3`, `m2`, `m`, `kg`, `t` or `pcs` |
| `GwpA1A3` | optional: kg CO2e per declared unit, modules A1 to A3 |
| `ValidUntil` | optional: a date as YYYY-MM-DD |
| `Note` | free text |

Two small checks run on the EPD of the selected element, and the first also on the library:

- **Past its date.** An EPD whose **Valid until** date is before today is flagged as expired (the last day is still valid).
- **Unit.** A missing declared unit is flagged; so is a unit that the element has no quantity for (for example `m3` on an element with no volume
  in its `Qto_` quantities). `pcs` always fits.

**Import and export.** **Export JSON** writes the library and its links; **Export CSV** writes the library only. **Import…** reads a JSON or CSV
file; an entry with an id that is already there is replaced, and rows with problems are reported while the good rows still come in.
The file formats are in appendix C.

**Saving.** With **Include classification facets** ticked, **Save IFC** writes the EPD of each element as the property set `XR_EPD`, and a
saved file is read back on opening: the library and the links return when the viewer holds nothing for that model yet. The classification
JSON export gets an `epd` block.

### Choices and settings

- The library and links are kept in this browser, per model name.
- The operators `classify.epdList` (read), `classify.epdLink` (write) and `classify.epdImport` (write) do the same from the command palette,
  a script or an agent (chapter 36).

### Limits and gotchas

- Nothing is looked up. The viewer never contacts an EPD registry, never checks that a URL works or that an id exists, and does not fill
  in an EPD from its id. The link opens in a new tab when you click it, and only then.
- The unit check looks only for a quantity of the right kind. It does not compute an amount or a total.
- A set holds the elements by GlobalId. If the model changes so that those ids are gone, the set no longer reaches them.
- The `Via` property says which Material code or set the link came from. If you save, change the links and save again, the file holds
  what the second save wrote, not the first.

## See also

Chapter 18 (the discipline, review and code lists), 18B (concrete), chapter 8 (queries and sets), 19.3 (saving facets into the IFC), appendix C (the EPD file formats), appendix G (privacy).
