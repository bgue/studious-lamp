# -*- coding: utf-8 -*-
"""Export the model tree of the open Revit document as an X-ray source tree (*.tree.json, format xray-tree/1).

The tree: file -> level -> category -> family -> type -> instance, the shape Navisworks shows for a Revit file. Nested shared families,
curtain panels and mullions, stair runs and landings, railings on a stair, and the members of assemblies and groups go under what they
belong to. Each instance has `key` = its element id, which the Revit IFC exporter writes into the IFC `Tag`, so the viewer links the two
with no change to the IFC export. Format: docs/design/source-tree.md.

Runs in pyRevit (IronPython 2.7 or the CPython engine) or a Dynamo Python node. Revit API and the Python standard library only.
Untested so far: it was written without Revit at hand. Report what fails, with the Revit version.
"""

import io
import json
import os
import time

from Autodesk.Revit.DB import (
    BuiltInParameter, CategoryType, Element, ElementId, FamilyInstance, FilteredElementCollector, ImportInstance,
    RevitLinkInstance, StorageType, Wall, Group, AssemblyInstance,
)

try:
    from Autodesk.Revit.DB.Architecture import Stairs, Railing
except Exception:  # noqa: BLE001 - very old versions
    Stairs = None
    Railing = None

# ---- switches -------------------------------------------------------------------------------------------------------
WITH_PROPS = False   # True: the instance parameters with a value go into `props` (the file gets several times larger)
WITH_LINKS = True    # True: each loaded Revit link becomes a root of its own
# ----------------------------------------------------------------------------------------------------------------------

NO_LEVEL = '(No level)'
NO_FAMILY = '(No family)'
NO_TYPE = '(No type)'
LEVEL_PARAMS = ('FAMILY_LEVEL_PARAM', 'INSTANCE_REFERENCE_LEVEL_PARAM', 'WALL_BASE_CONSTRAINT', 'SCHEDULE_LEVEL_PARAM',
                'STAIRS_BASE_LEVEL_PARAM', 'ROOF_BASE_LEVEL_PARAM', 'LEVEL_PARAM')


def id_text(eid):
    """The element id as text: ElementId.Value (Revit 2024 and later) or IntegerValue."""
    v = getattr(eid, 'Value', None)
    if v is None:
        v = eid.IntegerValue
    return str(v)


def valid(eid):
    return eid is not None and eid != ElementId.InvalidElementId


def name_of(e):
    if e is None:
        return ''
    try:
        return e.Name or ''
    except Exception:  # noqa: BLE001 - IronPython cannot read Name on some subclasses
        try:
            return Element.Name.__get__(e) or ''
        except Exception:  # noqa: BLE001
            return ''


def level_of(doc, e):
    lid = getattr(e, 'LevelId', None)
    if not valid(lid):
        lid = None
        for pname in LEVEL_PARAMS:
            bip = getattr(BuiltInParameter, pname, None)
            p = e.get_Parameter(bip) if bip is not None else None
            if p is not None and p.HasValue and p.StorageType == StorageType.ElementId and valid(p.AsElementId()):
                lid = p.AsElementId()
                break
    if lid is None:
        return None, NO_LEVEL
    lvl = doc.GetElement(lid)
    return id_text(lid), (name_of(lvl) or NO_LEVEL)


def family_and_type(doc, e):
    tid = e.GetTypeId()
    typ = doc.GetElement(tid) if valid(tid) else None
    fam = ''
    if isinstance(e, FamilyInstance):
        try:
            fam = e.Symbol.Family.Name
        except Exception:  # noqa: BLE001
            fam = ''
    if not fam and typ is not None:
        fam = getattr(typ, 'FamilyName', '') or ''
    return (fam or NO_FAMILY), (id_text(tid) if typ is not None else None), (name_of(typ) or NO_TYPE)


def ifc_guid(e):
    p = e.get_Parameter(BuiltInParameter.IFC_GUID)
    if p is not None and p.HasValue:
        s = p.AsString()
        if s:
            return s
    return None


def props_of(e):
    out = {}
    for p in e.Parameters:
        if not p.HasValue:
            continue
        try:
            name = p.Definition.Name
            st = p.StorageType
            if st == StorageType.String:
                v = p.AsString()
            elif st == StorageType.Integer or st == StorageType.Double:
                v = p.AsValueString()
                if v is None:
                    v = p.AsInteger() if st == StorageType.Integer else p.AsDouble()
            else:
                v = p.AsValueString()
            if v is not None and v != '':
                out[name] = v
        except Exception:  # noqa: BLE001 - one odd parameter does not stop the export
            pass
    return out


def wanted(e):
    """A model element, not a type, not view-specific, not a link or an import."""
    if isinstance(e, (RevitLinkInstance, ImportInstance)):
        return False
    try:
        if e.ViewSpecific:
            return False
    except Exception:  # noqa: BLE001
        pass
    cat = e.Category
    return cat is not None and cat.CategoryType == CategoryType.Model


def nesting(doc, elems):
    """Element id text -> the id text of the element it belongs to (nested family, curtain grid, stair, assembly, group)."""
    out = {}
    for e in elems:
        me = id_text(e.Id)
        if isinstance(e, Wall):
            try:
                grid = e.CurtainGrid
            except Exception:  # noqa: BLE001
                grid = None
            if grid is not None:
                for pid in list(grid.GetPanelIds()) + list(grid.GetMullionIds()):
                    out[id_text(pid)] = me
        if Stairs is not None and isinstance(e, Stairs):
            for getter in ('GetStairsRuns', 'GetStairsLandings', 'GetStairsSupports'):
                fn = getattr(e, getter, None)
                if fn is not None:
                    for cid in fn():
                        out[id_text(cid)] = me
    for e in elems:
        me = id_text(e.Id)
        if me in out:
            continue
        if isinstance(e, FamilyInstance):
            sup = e.SuperComponent
            if sup is not None:
                out[me] = id_text(sup.Id)
                continue
        if Railing is not None and isinstance(e, Railing):
            host = e.HostId if hasattr(e, 'HostId') else None
            if valid(host) and Stairs is not None and isinstance(doc.GetElement(host), Stairs):
                out[me] = id_text(host)
                continue
        aid = getattr(e, 'AssemblyInstanceId', None)
        if valid(aid):
            out[me] = id_text(aid)
            continue
        gid = getattr(e, 'GroupId', None)
        if valid(gid):
            out[me] = id_text(gid)
    return out


def export_doc(doc, label, nodes):
    """Add the nodes of one document under a root named `label`."""
    root = 'file:' + label
    nodes.append({'id': root, 'name': label, 'kind': 'file'})
    elems = [e for e in FilteredElementCollector(doc).WhereElementIsNotElementType() if wanted(e)]
    ids = set(id_text(e.Id) for e in elems)
    nest = nesting(doc, elems)
    made = set()

    def container(nid, parent, name, kind):
        if nid not in made:
            made.add(nid)
            nodes.append({'id': nid, 'parent': parent, 'name': name, 'kind': kind})
        return nid

    for e in elems:
        me = id_text(e.Id)
        container_only = isinstance(e, (Group, AssemblyInstance))
        up = nest.get(me)
        if up is not None and up in ids:
            parent = label + '|' + up
        else:
            lid, lname = level_of(doc, e)
            lvl = container(root + '|level:' + (lid or '-'), root, lname, 'level')
            cat = container(lvl + '|cat:' + id_text(e.Category.Id), lvl, e.Category.Name, 'category')
            fam_name, tid, type_name = family_and_type(doc, e)
            fam = container(cat + '|fam:' + fam_name, cat, fam_name, 'family')
            parent = container(fam + '|type:' + (tid or '-'), fam, type_name, 'type')
        name = name_of(e) or family_and_type(doc, e)[2]
        node = {'id': label + '|' + me, 'parent': parent, 'name': '%s [%s]' % (name, me),
                'kind': 'group' if isinstance(e, Group) else 'assembly' if isinstance(e, AssemblyInstance) else 'instance'}
        if not container_only:
            node['key'] = me
            g = ifc_guid(e)
            if g:
                node['ifc'] = g
        if WITH_PROPS:
            pr = props_of(e)
            if pr:
                node['props'] = pr
        nodes.append(node)
    return len(elems)


def doc_label(doc):
    path = doc.PathName
    return os.path.basename(path) if path else (doc.Title + '.rvt')


def export(doc, path):
    nodes = []
    count = export_doc(doc, doc_label(doc), nodes)
    if WITH_LINKS:
        seen = set([doc_label(doc)])
        for link in FilteredElementCollector(doc).OfClass(RevitLinkInstance):
            ld = link.GetLinkDocument()
            if ld is None:
                continue
            label = doc_label(ld)
            if label in seen:
                continue
            seen.add(label)
            count += export_doc(ld, label, nodes)
    data = {
        'format': 'xray-tree/1',
        'source': {'tool': 'Revit ' + doc.Application.VersionNumber,
                   'exported': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())},
        'link': {'field': 'Attr.Tag'},
        'nodes': nodes,
    }
    text = json.dumps(data, ensure_ascii=False, separators=(',', ':'))
    try:
        text = unicode(text)  # noqa: F821 - IronPython 2.7
    except NameError:
        pass
    with io.open(path, 'w', encoding='utf-8') as f:
        f.write(text)
    return count, len(nodes)


def default_path(doc):
    base = os.path.splitext(doc_label(doc))[0] + '.tree.json'
    folder = os.path.dirname(doc.PathName) if doc.PathName else os.path.join(os.path.expanduser('~'), 'Documents')
    return os.path.join(folder, base)


def main():
    try:
        doc = __revit__.ActiveUIDocument.Document  # noqa: F821 - pyRevit
    except NameError:
        from RevitServices.Persistence import DocumentManager  # Dynamo
        doc = DocumentManager.Instance.CurrentDBDocument
    path = default_path(doc)
    try:
        from pyrevit import forms
        chosen = forms.save_file(file_ext='json', default_name=os.path.basename(path))
        if not chosen:
            return None
        path = chosen if chosen.endswith('.tree.json') else chosen[:-len('.json')] + '.tree.json' if chosen.endswith('.json') else chosen + '.tree.json'
    except ImportError:
        pass
    elems, nodes = export(doc, path)
    print('Wrote %d elements, %d nodes to %s' % (elems, nodes, path))
    return path


OUT = main()
