// Export the selection tree of the open Navisworks document as an X-ray source tree (*.tree.json, format xray-tree/1).
//
// One root per appended model (file); the items below as the selection tree shows them. An item with an upstream id gets it as `key`
// (the first property of KeyProps with a value); an item without one is a container. Below an item with an id, children with the same
// id (the solids of a Revit instance) are left out; children with an id of their own (a nested family) are kept. Format and linking:
// docs/design/source-tree.md.
//
// Untested so far: it was written without Navisworks at hand. Report what fails, with the Navisworks version.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using System.Windows.Forms;
using Autodesk.Navisworks.Api;
using Autodesk.Navisworks.Api.Plugins;
using NwApp = Autodesk.Navisworks.Api.Application;

namespace XrayTreeExport
{
    [Plugin("XrayTreeExport", "XRAY", DisplayName = "Export X-ray tree", ToolTip = "Write the selection tree as an X-ray source tree (.tree.json)")]
    [AddInPlugin(AddInLocation.AddIn)]
    public class ExportPlugin : AddInPlugin
    {
        // ---- switches ------------------------------------------------------------------------------------------------
        /// <summary>Where the upstream id of an item is: (property tab, property), the first with a value wins.</summary>
        public static readonly string[][] KeyProps =
        {
            new[] { "Element ID", "Value" },   // Revit sources
            new[] { "Element", "Id" },
            new[] { "IFC", "GlobalId" },       // IFC sources: their own GlobalId is the id
            new[] { "Item", "GUID" },
        };
        /// <summary>Where an IFC source keeps the GlobalId of an item (goes into `ifc`, which wins over `key` in the viewer).</summary>
        public static readonly string[][] IfcProps = { new[] { "IFC", "GlobalId" }, new[] { "IFC", "GLOBALID" } };
        /// <summary>The field of the IFC that holds `key`. Revit writes the element id into Tag. Empty: the viewer finds it.</summary>
        public const string LinkField = "Attr.Tag";
        /// <summary>True: the properties of the tabs in PropTabs go into `props` (the file gets several times larger).</summary>
        public const bool WithProps = false;
        public static readonly string[] PropTabs = { "Element", "Identity Data", "Constraints", "Dimensions" };
        // ----------------------------------------------------------------------------------------------------------------

        public override int Execute(params string[] parameters)
        {
            Document doc = NwApp.ActiveDocument;
            if (doc == null || doc.Models.Count == 0)
            {
                MessageBox.Show("Open or append a model first.", "Export X-ray tree");
                return 0;
            }
            string path = parameters != null && parameters.Length > 0 ? parameters[0] : AskPath(doc);
            if (path == null) return 0;
            var tree = new TreeBuilder();
            foreach (Model model in doc.Models) tree.AddModel(model);
            File.WriteAllText(path, tree.ToJson(), new UTF8Encoding(false));
            MessageBox.Show(string.Format(CultureInfo.InvariantCulture, "Wrote {0} nodes ({1} with an id) to {2}", tree.Count, tree.Keyed, path), "Export X-ray tree");
            return 0;
        }

        static string AskPath(Document doc)
        {
            string baseName = string.IsNullOrEmpty(doc.FileName) ? "model" : Path.GetFileNameWithoutExtension(doc.FileName);
            using (var dlg = new SaveFileDialog { Filter = "X-ray tree (*.tree.json)|*.tree.json", FileName = baseName + ".tree.json" })
            {
                if (dlg.ShowDialog() != DialogResult.OK) return null;
                string p = dlg.FileName;
                if (!p.EndsWith(".tree.json", StringComparison.OrdinalIgnoreCase))
                    p = (p.EndsWith(".json", StringComparison.OrdinalIgnoreCase) ? p.Substring(0, p.Length - 5) : p) + ".tree.json";
                return p;
            }
        }
    }

    /// <summary>The nodes of the tree, written as JSON by hand (no extra library in the Navisworks folder).</summary>
    class TreeBuilder
    {
        readonly StringBuilder nodes = new StringBuilder();
        readonly HashSet<string> ids = new HashSet<string>();
        public int Count;
        public int Keyed;

        public void AddModel(Model model)
        {
            string file = Path.GetFileName(string.IsNullOrEmpty(model.SourceFileName) ? model.FileName : model.SourceFileName);
            if (string.IsNullOrEmpty(file)) file = "model";
            string root = Unique("file:" + file);
            Emit(root, null, file, "file", null, null, null);
            // an explicit stack: selection trees can be deep, and recursion would risk the stack of the Navisworks UI thread
            var stack = new Stack<Frame>();
            PushChildren(stack, model.RootItem, root, null, file + "|");
            while (stack.Count > 0)
            {
                Frame f = stack.Pop();
                string key = Read(f.Item, ExportPlugin.KeyProps);
                if (key != null && key == f.ParentKey) continue; // a solid of its parent's element: the same IFC element
                string id = Unique(key != null ? file + "|" + key : f.Path);
                string name = f.Item.DisplayName;
                if (string.IsNullOrEmpty(name)) name = f.Item.ClassDisplayName ?? "";
                Emit(id, f.Parent, name, f.Item.ClassDisplayName, key, key != null ? Read(f.Item, ExportPlugin.IfcProps) : null, ExportPlugin.WithProps ? Props(f.Item) : null);
                PushChildren(stack, f.Item, id, key ?? f.ParentKey, f.Path + ".");
            }
        }

        /// <summary>Push the children last to first, so they pop (and are written) in the order of the selection tree.</summary>
        static void PushChildren(Stack<Frame> stack, ModelItem item, string parent, string parentKey, string pathPrefix)
        {
            var kids = new List<ModelItem>();
            foreach (ModelItem child in item.Children) kids.Add(child);
            for (int k = kids.Count - 1; k >= 0; k--)
                stack.Push(new Frame(kids[k], parent, parentKey, pathPrefix + k.ToString(CultureInfo.InvariantCulture)));
        }

        struct Frame
        {
            public readonly ModelItem Item;
            public readonly string Parent;
            public readonly string ParentKey;
            public readonly string Path;
            public Frame(ModelItem item, string parent, string parentKey, string path) { Item = item; Parent = parent; ParentKey = parentKey; Path = path; }
        }

        string Unique(string id)
        {
            string u = id;
            for (int n = 2; !ids.Add(u); n++) u = id + "#" + n.ToString(CultureInfo.InvariantCulture);
            return u;
        }

        static string Read(ModelItem item, string[][] where)
        {
            foreach (string[] w in where)
            {
                DataProperty p = item.PropertyCategories.FindPropertyByDisplayName(w[0], w[1]);
                string s = p == null ? null : Text(p.Value);
                if (!string.IsNullOrEmpty(s)) return s;
            }
            return null;
        }

        static string Text(VariantData v)
        {
            if (v == null) return null;
            if (v.IsInt32) return v.ToInt32().ToString(CultureInfo.InvariantCulture);
            if (v.IsDouble) return v.ToDouble().ToString("R", CultureInfo.InvariantCulture);
            if (v.IsBoolean) return v.ToBoolean() ? "true" : "false";
            if (v.IsDisplayString) return v.ToDisplayString();
            if (v.IsIdentifierString) return v.ToIdentifierString();
            string s = v.ToString();
            // VariantData.ToString() reads "DisplayString:..." and the like: keep what follows the type
            int colon = s.IndexOf(':');
            return colon > 0 ? s.Substring(colon + 1) : s;
        }

        static Dictionary<string, string> Props(ModelItem item)
        {
            var out_ = new Dictionary<string, string>();
            foreach (PropertyCategory cat in item.PropertyCategories)
            {
                if (Array.IndexOf(ExportPlugin.PropTabs, cat.DisplayName) < 0) continue;
                foreach (DataProperty dp in cat.Properties)
                {
                    string s = Text(dp.Value);
                    if (!string.IsNullOrEmpty(s)) out_[cat.DisplayName + "." + dp.DisplayName] = s;
                }
            }
            return out_.Count > 0 ? out_ : null;
        }

        void Emit(string id, string parent, string name, string kind, string key, string ifc, Dictionary<string, string> props)
        {
            if (Count++ > 0) nodes.Append(",\n");
            nodes.Append("{\"id\":").Append(Q(id));
            if (parent != null) nodes.Append(",\"parent\":").Append(Q(parent));
            nodes.Append(",\"name\":").Append(Q(name));
            if (!string.IsNullOrEmpty(kind)) nodes.Append(",\"kind\":").Append(Q(kind));
            if (key != null) { nodes.Append(",\"key\":").Append(Q(key)); Keyed++; }
            if (ifc != null) nodes.Append(",\"ifc\":").Append(Q(ifc));
            if (props != null)
            {
                nodes.Append(",\"props\":{");
                bool first = true;
                foreach (var kv in props)
                {
                    if (!first) nodes.Append(',');
                    first = false;
                    nodes.Append(Q(kv.Key)).Append(':').Append(Q(kv.Value));
                }
                nodes.Append('}');
            }
            nodes.Append('}');
        }

        public string ToJson()
        {
            const string version = "Navisworks";
            var sb = new StringBuilder();
            sb.Append("{\"format\":\"xray-tree/1\",\"source\":{\"tool\":").Append(Q(version))
              .Append(",\"exported\":").Append(Q(DateTime.UtcNow.ToString("yyyy-MM-dd'T'HH:mm:ss'Z'", CultureInfo.InvariantCulture))).Append('}');
            if (!string.IsNullOrEmpty(ExportPlugin.LinkField)) sb.Append(",\"link\":{\"field\":").Append(Q(ExportPlugin.LinkField)).Append('}');
            sb.Append(",\"nodes\":[\n").Append(nodes).Append("\n]}\n");
            return sb.ToString();
        }

        static string Q(string s)
        {
            var sb = new StringBuilder("\"");
            foreach (char c in s ?? "")
            {
                switch (c)
                {
                    case '"': sb.Append("\\\""); break;
                    case '\\': sb.Append("\\\\"); break;
                    case '\n': sb.Append("\\n"); break;
                    case '\r': sb.Append("\\r"); break;
                    case '\t': sb.Append("\\t"); break;
                    default:
                        if (c < 0x20) sb.Append("\\u").Append(((int)c).ToString("x4", CultureInfo.InvariantCulture));
                        else sb.Append(c);
                        break;
                }
            }
            return sb.Append('"').ToString();
        }
    }
}
