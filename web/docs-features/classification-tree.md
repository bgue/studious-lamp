# Classification tree

The **Model** tab of the left sidebar has a switch: **Model tree** (the IFC storeys, as before) and **By classification**. The second
view groups the same elements by what the classifier found out about them, whatever the file's own structure.

1. Classify with the facets on (Classification tab, **Facets: all** or **Classify**).
2. Click **By classification**. One row reads **Group by** and a button with the path, for example **Phase > Trade > IFC class**.
   Click it (or press Enter, Space or Down on it) to open the panel:
   - **Presets** (chips): **Construction** (Phase, Trade, IFC class), **Ownership** (Discipline, Sub-discipline, IFC class),
     **Envelope** (Placement, Material, IFC class), **Standard (UniFormat II)** (A, A10, A1010). Arrow keys move between chips and pick.
   - **Levels**: 1 to 4 rows. Move a row with the arrow buttons, Alt+Up / Alt+Down or by dragging the handle; remove it with the cross or
     Delete (the last level stays); **+ Add level** offers the fields not used yet. When the levels match no preset, no chip is lit.
   - **Mapping...** and **Reset** appear while a UniFormat level is in use.
   Changes apply at once. Escape or a click outside closes the panel and Escape returns focus to the button. At 600 px or narrower the
   panel is a bottom sheet with larger targets. The choice is kept in the browser (`xray.classtree.v1`).
   Before anything is classified the tree says "Nothing classified yet." with a link, **Open Classification**.
3. Each row shows a count, an amber share that needs review, the eye and **+set**. Elements with no value sit under **Not classified**.
4. In the Classification tab, **Colour by** paints the model by a facet and lists a legend. Click a legend row to isolate it.
   **Confidence shading** washes out the elements that need review.

**Save as set.** Every row is a query such as `XR_Trade.Code = 'CONC' and XR_Phase.Code = 'FRAME'`. **+set** (hover a row) opens the
criteria-set editor with it.

The keys are those of the model tree: arrows, Right and Left, Home and End, type-ahead, Enter, `*`, Ctrl+Space ([keyboard.md](keyboard.md#model-tree-keys)).

The UniFormat mapping is `public/classification/uniformat2.json` (rules from Phase, Placement, class, Trade and Discipline to a code);
**Mapping...** loads your own file. Details: [classify.md](classify.md#classification-tree-and-colours).
