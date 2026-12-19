# Source tree

An IFC file is an export. The model it came from (Revit, or a Navisworks federation of Revit, ArchiCAD or Tekla files) has a structure of its own: files, levels, categories, families, types, assemblies, groups. The IFC export flattens most of it and adds containers of its own. A **source tree** is that upstream structure as a file, `*.tree.json`. The viewer links it to the open model and shows it as a third tree, so you can see, select, search and script the model the way the upstream tool knows it. The containers that IFC invents never show: everything that existed upstream has an id, and the tree only holds those.

The tree comes from the upstream tool. The exporters are in `tools/tree-export/` (a pyRevit script and a Navisworks add-in); the format is described in `docs/design/source-tree.md`. `node web/tools/xray/treegen.mjs model.ifc out.tree.json` makes a Revit-shaped tree from an IFC file, for tests and demos (`--drop 0.1` leaves out a tenth of the nodes, `--extra 5` adds nodes that have no element, `--props` adds properties).

## Load it

- Drop a `*.tree.json` on the viewer, with the IFC or after it, or use **Add**. A tree dropped alone links to the model that is open.
- It links once the model has its properties; the header says "Waiting for the model properties" until then.
- A second tree for the same root file replaces the first; trees of other files add.
- Command line: `xray live`, `xray check` and `xray film` take `--tree FILE` (repeatable), and `xray live` also takes `.open model.ifc FILE.tree.json`.
- **Not kept.** The tree is never written into the page's parameters, share links, saved views, presets, packed pages, field pages or the ledger. Drop it again after a reload. Only the switch position (Model tree, By classification or Source tree) is remembered, in this browser. A search set made from the tree holds its query text, like any search set.

## How a node finds its elements

For each root (a file of the tree) the viewer picks the IFC file, then the field that holds the upstream id, then matches:

1. The IFC file is the root's `ifcFile`, else the open file where most keys match.
2. The field is the file's `link.field`, else the setting **model.sourceTree.linkField**, else it is found: `Attr.Tag` (Revit and ArchiCAD keep their id there), the number after the last `:` of the name, then properties with `id`, `guid` or `element` in their name, then the others. The first that matches at least half of a sample of up to 2,000 keys wins.
3. A node with an `ifc` GlobalId is that element. A node with a `key` is every element whose field has that value, so a wall split by level belongs to one node.

The header of the panel says what was found, in plain words with the detail alongside, for example:

```
FZK.rvt: linked by Attr.Tag: 75 of 78 found in AC20-FZK-Haus.ifc (found by the viewer).
FZK.tree.json: 5 elements of the IFC are in no node (under "Only in the IFC"); 3 nodes reached no element.
```

When nothing matched, a second line names the fields that came closest, with their counts. Two groups close the tree, collapsed, when they are not empty: **Not in the IFC** (nodes with a key and no element) and **Only in the IFC** (elements with geometry that no node links).

Linking 100,000 nodes takes well under a second after the model is ready. A file over 1 MB is read in a worker.

## The panel

On the Model tab, the switch gets a third button, **Source tree**, while a tree is loaded.

- A row shows the node name, a small kind label (level, category, family, type, instance) and the number of elements below it.
- Click a node: its elements, and everything below it, are selected. Double-click frames them. The eye on a row hides or shows them.
- Select an element in 3D and the tree opens to its node. An element under several nodes opens the first.
- The search box finds node names and upstream ids.
- Right-click a node: **Save as set** saves the elements as they are now (a static set of GlobalIds). **Save as search set** saves a criteria set for the node and everything below it, by its path.
- The properties of an element (hover and the sidebar) show its node: `source.path`, `source.kind`, `source.key`, `source.id` and the upstream properties.

## Search and sets by the upstream id

While a tree is loaded, these columns exist for every element, in the search bar, in criteria sets and in scripts' `where`:

| Column | Holds |
|---|---|
| `source.key` | the upstream id, such as the Revit element id `367888` |
| `source.id` | the node id of the file |
| `source.name` | the node name |
| `source.kind` | `file`, `level`, `category`, `family`, `type`, `instance`... as the file says |
| `source.path` | the names from the root, joined by `/` |
| `source.file` | the name of the root |
| `source.<prop>` | an upstream property; a name with spaces is quoted: `"source.Fire Rating"` |

An element under several nodes gives the values of the first. An element with no node gives empty. Examples:

```
source.key = '367888'
source.key IN ('367888', '367890')
source.path LIKE 'Clinic.rvt/Level 1/Doors/%'
source.kind = 'instance' AND class = 'IfcDoor'
"source.Fire Rating" = 'EI 30'
```

`LIKE` ignores case; `%` is any run, `_` one character, and `\%` and `\_` are the signs themselves. A property whose name is also a fixed column (`source.name`) is `source.prop.name`.

A criteria set made from these is a normal search set: it updates when the model or the tree changes. **With no tree loaded** a search or set that uses `source.*` says so plainly instead of matching nothing: `"source.key" needs the source tree: drop its .tree.json. Until then it reads as empty.` A set keeps the members it had when it was last evaluated, so opening the model without the tree does not empty it. Drop the tree and it evaluates again.

## Scripts

A node is an object like a storey or a set. See [animation-script.md](animation-script.md) (Objects and relations) and [script-checks.md](script-checks.md).

| Written | Gives |
|---|---|
| `node "Clinic.rvt/Level 1/Doors"` | a node, by its path |
| `node "Doors"` | a node, by its name when only one has it; else an error that lists paths |
| `node key "367888"` | the node with that key |
| `the node of it` | the first node an element is linked from, or empty |
| `the nodes` | every node, as a list |

Facts: `name`, `kind`, `id`, `key`, `path`, `file`, `parent`, `children`, `elements` (its own and everything below), and `property "Fire Rating" of n`. A node works wherever elements go: `select node "Level 1"`, `tint (the elements of node "Doors") red`, `repeat for each element in node "Level 2"`.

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

A check row of a node has the node's path where an element row has a name, its key where an element row has a GlobalId, and its kind where an element row has a class. Without a tree each of these is an error that says it needs the source tree.

## Command line

```
node web/tools/xray.mjs check rules.xrayanim model.ifc --tree model.tree.json
node web/tools/xray.mjs live model.ifc --tree model.tree.json
node web/tools/xray.mjs film script.xrayanim model.ifc --tree model.tree.json --out DIR
```

The link counts print on the way. A tree file the viewer cannot read stops the run with the reason (exit 1).

## Limits

- At most 2,000,000 nodes in a file. A cycle, an unknown parent or a duplicate id is an error that names the node.
- A tree that names a field the IFC lacks, or a model whose properties are switched off, links by what is left; the header says so.
- Only `xray-tree/1` is read. Another format is refused with the versions the viewer reads.
