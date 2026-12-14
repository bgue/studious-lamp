# Exports

One place for every export: the **Export** button at the right of the top bar, or `Shift+E` (action `export.open`).

The menu has five groups. Each row has a label and a one-line description. A row that cannot run now says why.

- **Model**: Save IFC, Save cleaned copy, glb, USDZ.
- **Look**: Export to Blender, Parameters (JSON), Copy share link, Parameters (Python dict), presets, settings.
- **Pictures & film**: picture, many pictures, film, drawings, shots, fly-through.
- **Issues**: field page, BCF, issues PDF, overhead.
- **Data**: sets, quantities, classification, concrete, penetrations, revision, 4D, activity ledger.

A row calls the operator or dialog that already exists. The menu holds no export logic of its own.

## Blender

The Blender dialog has a **Save the IFC as well** box for models opened from an IFC. Download then gives one `.zip` with the script and the IFC. Rule names have namespaces (`view.focus`, `ifc.class`, `ifc.attr.Name`); the old names still work. Objects in Blender carry `xray.gid`, `xray.class`, `xray.role`, `xray.group` and `xray.alpha`.

Collections come in two layers. The role collections `XRAY_Focus`, `XRAY_Context` and `XRAY_Other` (`apply_plan` in `src/export/blender_runtime.py`) hold every styled object once: they never overlap. The settings groups (`apply_groups`) add a second layer, one collection per group (`XRAY_<name>`, with ` group` appended when the name is a role's), and an object is in at most one of them, the first group that lists it. So an object may be in one role collection and one group collection: with the built-in groups `XRAY_Occluders` holds the same objects as `XRAY_Context` when the context is ghosted (the Context group then holds what is left, and is named `XRAY_Context group`). That is the design, not a duplicate link. Checked with Blender 5.3 on five real models: every object in exactly one role collection and at most one group collection.
