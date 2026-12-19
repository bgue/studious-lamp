# Source tree: the upstream model's tree beside the IFC

Status: built, 2026-12-19 (steps 1 to 4; user page `web/docs-features/source-tree.md`). The two exporters in `tools/tree-export/` are still untested here. As built, against this spec:

- **Added by the owner:** search and sets by the upstream id. The `source.*` query columns (`source.key`, `source.id`, `source.name`, `source.kind`, `source.path`, `source.file`, `source.<prop>`), "Save as search set" on a node, and the plain note "needs the source tree: drop its .tree.json" when a query or set uses them with no tree. A set keeps its members while the tree is missing.
- **Header:** per root, "FZK.rvt: linked by Attr.Tag: 75 of 78 found in AC20-FZK-Haus.ifc (found by the viewer)." plus a line for the two leftover groups. The panel does not offer the other candidate fields as buttons (no fix buttons); when nothing matched, a problem line names the fields that came closest and the setting `model.sourceTree.linkField`.
- **`Attr.Tag`** is read from the element record (attributes are kept first within the 24-property cap), so no read of the retained IFC source was needed. If the setting that switches properties off entirely is used, `Attr.Tag` is absent and only `ifc` GlobalIds link.
- **Properties panel:** the Source section is on the element side only (an element shows `source.path`, kind, key, id and the upstream props of its first node). Selecting a node selects elements; it has no properties page of its own. No Models list entry.
- **Duplicate tags:** several IFC elements with one Tag all belong to the one node; the generator collapses duplicate Tags into one instance node.
- **Names in the `source` namespace:** an upstream property named like a fixed column (`name`, `key`...) is `source.prop.<name>`; at most 400 property columns are made.
- **Scripts:** a node's object key is internal; it shows as its path. Check rows of a node: `name` is the path, `globalid` the key, `class` the kind. `the nodes` is also a check head (`for each n in the nodes [where ...]`, with `kind`, `name`, `id`, `key`, `path` as bare names).
- **Worker:** files under 1 MB are read on the main thread.

## Why

An IFC file is an export. The model it came from (Revit, or a Navisworks federation of Revit, ArchiCAD or Tekla files) has its own structure: files, levels, categories, families, types, assemblies, groups, nested families, curtain walls with their panels. The IFC export flattens most of that and adds containers of its own (project, site, building, storey, element assemblies made up for the export). People who work in the upstream tool want to see and select the model the way they know it.

The owner's rule: everything that existed upstream has a unique id, and the containers IFC invents do not. So the tree comes from the upstream tool, and the IFC only gives the geometry and the properties. The invented containers are never shown; they pass through.

## What the viewer has today

| Tree | Where | Source |
|---|---|---|
| Model tree: storey, class, element, and a Systems branch | Model tab | the IFC spatial structure |
| By classification: grouped by facet values | Model tab, the switch | the classifier |

The Model tab already has a switch between the two (`ui/classTreePanel.ts`), both on the same virtualised `TreeView`. A third mode fits there.

How the upstream id reaches the IFC today, from our test files:

| Model | Exporter | IFC `Tag` | Name |
|---|---|---|---|
| dental_clinic | Revit | `367888` (the Revit element id) | `M_Double-Flush:1730 x 2134mm:1730 x 2134mm:367888` |
| ISSUE_068 school | Revit | `1700918` | `...:IDA 7.1 15x21M EI60CS:1700918` |
| S_Office | ARCHICAD | `62569010-B600-4583-B57F-1240596EBD73` (ARCHICAD's GUID) | `D-04` |
| C20 | ARCHICAD | `1D1F256D-1AD5-...` | `Tür-014` |
| Schependomlaan | (not given) | none | `stelkozijn` |

So for Revit and ARCHICAD the link is already in every IFC element, with no change to how the IFC is exported.

## The file: `*.tree.json`

One JSON file. The viewer reads this format only; each upstream tool gets a small exporter that writes it. The name ends in `.tree.json` so a drop knows where it goes, as `.4d.json` does for the 4D tab.

```json
{
  "format": "xray-tree/1",
  "source": { "tool": "Revit 2025", "exported": "2026-12-17T10:02:00Z" },
  "link": { "field": "Attr.Tag" },
  "nodes": [
    { "id": "file:Clinic.rvt", "name": "Clinic.rvt", "kind": "file", "ifcFile": "Clinic.ifc" },
    { "id": "level:311", "parent": "file:Clinic.rvt", "name": "Level 1", "kind": "level" },
    { "id": "cat:Doors@level:311", "parent": "level:311", "name": "Doors", "kind": "category" },
    { "id": "fam:M_Double-Flush@cat:Doors@level:311", "parent": "cat:Doors@level:311", "name": "M_Double-Flush", "kind": "family" },
    { "id": "type:367001@...", "parent": "fam:...", "name": "1730 x 2134mm", "kind": "type" },
    { "id": "367888", "parent": "type:367001@...", "name": "M_Double-Flush [367888]", "kind": "instance", "key": "367888",
      "ifc": "1qc5HjZvrCsga38tqxQ3VC", "props": { "Fire Rating": "EI 30", "Mark": "D-12" } }
  ]
}
```

| Field | Required | Meaning |
|---|---|---|
| `format` | yes | `xray-tree/1`. Another value is refused with the versions this viewer reads. |
| `source` | no | Where the tree came from: shown in the panel header and the Models list. |
| `link.field` | no | The IFC field that holds `key`: `Attr.Tag`, `Attr.Name`, or a property `Pset.Prop`. Left out: the viewer finds it (Linking). |
| `nodes[].id` | yes | Unique in the file. Any text. Containers made up by the exporter get ids of their own (`level:311`). |
| `nodes[].parent` | no | The id of the parent. None: a root. Parents may come after children. A cycle or an unknown parent is an error with the node named. |
| `nodes[].name` | yes | What the tree shows. |
| `nodes[].kind` | no | Free text: `file`, `level`, `category`, `family`, `type`, `instance`, `group`, `assembly`... Shown as a small label, usable in scripts. |
| `nodes[].key` | no | The upstream id as the IFC holds it (the value of `link.field`). Only upstream objects have one. A node without a key is a container: it has no elements of its own and passes through to its children. |
| `nodes[].ifc` | no | The IFC GlobalId when the exporter knows it (Revit stores it after an IFC export when asked). It wins over `key`. |
| `nodes[].ifcFile` | no | On a root: the IFC file of the federation its nodes link into. Left out: found (Linking). |
| `nodes[].props` | no | Upstream properties, text or number. Shown when the node is selected; scripts read them. |

Size: a Revit model of 100,000 elements with the tree and no props is about 15 MB of JSON; the viewer reads it in a worker.

## Linking nodes to elements

For each root (a file), in this order:

1. **Which IFC file.** `ifcFile` when given. Otherwise the open IFC file where the most keys of that root match. A single open file is simply that file.
2. **Which field.** `link.field` when given. Otherwise tried in this order on a sample of up to 2,000 keys, and the first field that matches at least half of them wins:
   - `Attr.Tag` (Revit and ARCHICAD put their id there),
   - the number at the end of the name after the last `:` (Revit names),
   - properties of the full property index whose name has `id`, `guid` or `element` in it,
   - every other text or number property of the index.
3. **Match.** A node with `ifc` is the element with that GlobalId. A node with `key` is every element whose field has that value. One upstream object often gives several IFC elements (a wall split by level, a stair in parts), and they all belong to that node.

The panel header says what it found: `Linked by Attr.Tag: 1,204 of 1,210 upstream objects found in Clinic.ifc`. A setting (`model.sourceTree.linkField`) overrides the field; the panel offers the other candidate fields with their match counts.

Two groups are added at the end of the tree, collapsed, only when not empty:

- **Not in the IFC:** nodes with a key and no element. Often fine (a Revit element that was not exported), sometimes the reason for a check.
- **Only in the IFC:** elements with geometry that no node links. The invented IFC containers have no geometry and never show here.

The model tree and the IFC containers are untouched; the source tree is only another view of the same elements.

## The panel

- **Model tab switch:** `Model tree | By classification | Source tree`. The third button shows only while a tree is loaded.
- **Rows:** name, a small kind label, and the count of elements below. A container's count is the count of everything under it.
- **Click a node:** selects its elements and everything below it, as in the model tree. Double-click flies to them. The right-click menu is the model tree's (hide, isolate, tint, save as set).
- **Select in 3D:** the tree opens to the element's node and scrolls to it. An element linked from several nodes opens the first.
- **Properties panel:** with a node selected, a "Source" section shows its kind, id, key, path and props. With an element selected, the same section shows the node it links to.
- **Search:** the tree's search box finds node names and keys.
- **Hide and show:** the eye on a row hides or shows the elements below it.

## Scripts

| Written | Gives |
|---|---|
| `node "Clinic.rvt/Level 1/Doors"` | a node, by its path (`/` between names) |
| `node "Doors"` | a node, by its name when only one has it; else an error that lists the paths |
| `node key "367888"` | the node with that key |
| `the node of it` | the node an element links to, or empty |
| `the nodes` | all nodes, as a list |

| Fact | Meaning |
|---|---|
| `name`, `kind`, `id`, `key`, `path` | as in the file; `path` with `/` |
| `the parent of n`, `the children of n` | nodes (empty at a root) |
| `the elements of n` | the elements of n and everything below it |
| `property "Fire Rating" of n` | an upstream prop of the node |

A node is an object like a storey or a set (Part 1b, step B), so it works wherever elements are expected: `select node "Level 1"`, `tint (the elements of node "Doors") red`, `repeat for each element in node "Level 2"`.

Check blocks may run over nodes too:

```
script task
check "Every upstream door reached the IFC" for each n in the nodes where kind = "instance" and the name of the parent of the parent of n = "Doors"
  expect the count of the elements of n > 0 else "Not exported"
end check

check "The export kept the fire rating" for each door in class IfcDoor
  where the node of door is not empty
  expect property "Pset_DoorCommon.FireRating" of door = property "Fire Rating" of the node of door else "Upstream says otherwise"
end check
```

A check row of a node has the node's path where an element row has a name, and its key where an element row has a GlobalId.

## Loading

- **Drop or Add** a `*.tree.json` with or after the IFC. It links once the model and its full property index are ready; the header shows progress until then.
- **Command line:** `xray live`, `xray check` and `xray film` take `--tree FILE` (repeatable).
- **One tree per root file:** a second tree for the same root file replaces the first; trees of other files add.
- **Not kept:** like the IFC source and the full property index, the tree is never written into params, share links, saved views, presets, packed pages, field pages or the ledger. Drop it again after a reload. Only the switch position is kept, as a per-viewer convenience in localStorage.

## The exporters

Both write the format above and are in `tools/tree-export/` with a README. Neither has run yet: they need the owner's machine.

### Revit: `revit/xray_tree_export.py`

A pyRevit script (IronPython 2.7 or CPython engine; the Revit API and the Python standard library only).

- **Tree:** file → level → category → family → type → instance, the shape Navisworks shows for a Revit file, so a model looks the same from both tools.
- **Upstream nesting** goes under the instance it belongs to: nested shared families (`SuperComponent`), curtain panels and mullions (the wall's curtain grid), stair runs and landings, railings on a stair, and members of an assembly or a group. An assembly or a group is a container (no key): in IFC it has no geometry of its own, so a key would only put it under "Not in the IFC".
- **Elements:** every model-category element that is not a type and not view-specific.
- **`key`:** the element id as text (what the Revit IFC exporter writes into `Tag`). `ifc`: the element's `IfcGUID` parameter when Revit stored it after an IFC export.
- **`props`** (off by default, a switch at the top of the script): the instance parameters with a value, as display text.
- **Linked models:** each loaded Revit link becomes a root of its own, with its own file name.

### Navisworks: `navisworks/XrayTreeExport.cs`

A Navisworks add-in (C#, .NET Framework 4.8, `Autodesk.Navisworks.Api`). It adds "Export X-ray tree" to the Add-Ins tab.

- **Tree:** the selection tree as it is, one root per appended model (file). Items without an upstream id are containers. Below an item with an id, children with the same id (the solids of a Revit instance) are left out; children with an id of their own (a nested family) are kept.
- **`key`:** read from the item's properties, the first that has a value of a list the README gives: `Element ID / Value` (Revit sources), `Element / Id`, `IFC / GlobalId`, `Item / GUID`. The list is at the top of the file, to change for other sources.
- **`ifc`:** an IFC source's own GlobalId, when the item comes from an IFC file.
- **`props`:** off by default; on, the properties of the categories named at the top of the file.

## Build plan

| Step | What | Lines |
|---|---|---|
| 1 | `src/sourcetree/read.ts`: parse and check the file in a worker (cycles, unknown parents, duplicate ids, sizes); `link.ts`: field detection, matching, the two leftover groups | 450 |
| 2 | The panel: the third mode, rows, select, reveal, hide, search; the Source section of the Properties panel; drop and Add routing; Models list entry | 350 |
| 3 | Scripts: the `node` object, its facts and relations, `the node of`, `the nodes`, checks over nodes | 250 |
| 4 | `--tree` for `xray live`, `check`, `film`; docs; CHANGELOG | 100 |
| | Exporters (written now, tested by the owner) | 450 |

Tests:

- Unit tests on a small tree, plus trees generated from the dental and school IFC files in the Revit shape (file → level → category → family → type → instance) with keys from `Tag`.
- Field detection is checked by giving the generated tree no `link` and expecting `Attr.Tag`.
- Leftovers are checked by dropping a tenth of the nodes and adding nodes without elements.
- A smoke `bench/smoke-source-tree.mjs`: drop the dental IFC and its tree, switch to Source tree, click a family node, check the selection count, select in 3D and check the reveal.

## Decisions (proposed defaults, the owner may change them)

1. **Revit tree shape:** level before category (as Navisworks shows a Revit file), not category first.
2. **Props:** in the format, off by default in both exporters (they make the file many times larger).
3. **Several IFC elements per node:** yes. One element and several nodes: the element shows under each.
4. **Navisworks ids:** the add-in uses the source's own id; it never makes up an id for an item that has geometry and no id (that item is a container in the tree and its geometry shows under "Only in the IFC").
