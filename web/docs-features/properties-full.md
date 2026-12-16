# All properties

The model keeps 24 properties of each element (the *record*, see [hover-info.md](hover-info.md)). The **full property index** reads
every property and quantity of every element from the IFC file itself, in the background, so the model table, the Properties panel,
`where` and scripts can use all of them.

## What is read

- Property sets through `IfcRelDefinesByProperties` (single, enumerated and list values; a list is joined with `, `) and quantity sets
  (`IfcElementQuantity`: length, area, volume, count, weight, time).
- The type object's property sets through `IfcRelDefinesByType`. The instance wins over the type for the same key; the panel marks a value
  that came from the type.
- Keys are `<SetName>.<PropName>`. Values are not cut, capped or rounded (beyond float). Numbers are in SI units through the file's
  `IfcUnitAssignment` (a quantity of 3999.99 mm is 3.99999 m). Yes/no values are shown as `yes` and `no`. Text is decoded from STEP
  (`\X2\` and `\S\` escapes, doubled quotes).
- Elements are matched by file and STEP number, then by GlobalId. In a federation the `~n` suffix of a clashing GlobalId is ignored.
- Not read: complex, bounded, table and reference properties, and a unit given on a single property or quantity. The decision sets
  (`XR_*`, `Xray_Review`) and `Xray_4D` stay with the record.

## Where it shows

| Place | Before it is ready | When ready |
|---|---|---|
| Properties panel | the 24 properties and a note "Reading all properties… NN %" | every set as a group, the type's values marked |
| Model table, `where`, sets, search | the record's columns | the full keys are columns too |
| Scripts in a task | the read waits for the index (progress shown, Stop cancels the wait) | reads the value |
| Scripts in a film | read what is there; a key the record lacks is *unknown* | reads the value |

## The three states

A property read gives a value, **empty** (the file has no such property, the index is ready) or **unknown** (the viewer cannot know:
the model has no IFC source, the index is off, building or failed, and the key is not in the record). `is unknown` tests the third
state; `is empty` is false for it and it reads as `""`. See [animation-script.md](animation-script.md).

## Setting and limits

- Setting `model.properties.full` (Read all properties, on by default, user scope) takes effect when a model opens.
- The work runs in a worker, never on the page's thread, and there is no fallback that would freeze the page. A failure is a quiet note
  in the status area; the 24-property record keeps working.
- A file over 400 MB is skipped (the peak is about four times the file size). Measured: 10 to 55 MB files take 0.5 to 3 s and about
  4 to 200 MB at the peak; the index kept is 1 to 4 MB.
- The index is not saved: it is not in params, share links, views, presets, packed pages or the ledger. It is read again when a model opens.

Code: `src/fullprops/` (reader, store, worker), `src/plugins/fullProps.ts`, `src/query/table.ts`.
