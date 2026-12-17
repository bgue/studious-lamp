# Tree exporters

Two small exporters that write the tree of an upstream model as an X-ray source tree (`*.tree.json`, format `xray-tree/1`). The viewer shows that tree beside the IFC and links each upstream object to its IFC elements. The format and the linking are in `docs/design/source-tree.md`.

Neither exporter has run against the real tool yet: both were written without Revit or Navisworks at hand. Please report what fails, with the version of the tool.

## Revit: `revit/xray_tree_export.py`

A pyRevit script (it also runs in a Dynamo Python node).

1. Put it in a pyRevit extension as a button: `MyTools.extension/X-ray.tab/Export.panel/Tree.pushbutton/script.py` (rename the file to `script.py`), then reload pyRevit.
2. Open the model and click the button. It asks where to save; the default is beside the `.rvt` with the ending `.tree.json`.
3. Export the IFC as usual. The Revit IFC exporter writes each element id into the IFC `Tag`, and the tree's `key` is that id, so the two link with no other setting.

The switches at the top:

| Switch | Default | Meaning |
|---|---|---|
| `WITH_PROPS` | `False` | The instance parameters with a value go into `props` (several times larger). |
| `WITH_LINKS` | `True` | Each loaded Revit link becomes a root of its own. |

The tree: file, level, category, family, type, instance. Nested shared families, curtain panels and mullions, stair runs and landings, railings on a stair, and the members of groups and assemblies sit under what they belong to. Groups and assemblies are containers: in the IFC they have no geometry of their own.

When the IFC export option "Store the IFC GUID in an element parameter after export" is on, the tree also carries each element's GlobalId (`ifc`), which links exactly.

Revit links exported into one merged IFC can share element ids between files. Export each link to its own IFC, or tell the viewer which IFC file each root links into (`ifcFile` on the root).

`test_mock_revit.py` runs the script against a fake Revit API and checks the tree (`python3 test_mock_revit.py`). It checks the logic, not the Revit API names.

## Navisworks: `navisworks/XrayTreeExport.cs`

A Navisworks add-in that adds "Export X-ray tree" to the Add-Ins tab.

1. Build it on Windows with the .NET SDK:

   ```bash
   dotnet build -c Release -p:NavisworksDir="C:\Program Files\Autodesk\Navisworks Manage 2025"
   ```

2. Copy `bin\Release\net48\XrayTreeExport.dll` into `<Navisworks folder>\Plugins\XrayTreeExport\` (the folder name must be the name of the DLL), then start Navisworks.
3. Open or append the models, then Add-Ins tab, Export X-ray tree.

The tree is the selection tree, one root per appended file. An item's upstream id is the first of these properties that has a value: `Element ID / Value` (Revit sources), `Element / Id`, `IFC / GlobalId`, `Item / GUID`. Change `KeyProps` at the top of the file for other sources. Below an item with an id, children with the same id (the solids of a Revit instance) are left out.

| Switch | Default | Meaning |
|---|---|---|
| `KeyProps` | see above | Where an item's upstream id is. |
| `LinkField` | `Attr.Tag` | The IFC field that holds the id. Empty: the viewer finds it. |
| `WithProps` | `false` | The properties of the tabs in `PropTabs` go into `props`. |
