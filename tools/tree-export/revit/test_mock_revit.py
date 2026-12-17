# -*- coding: utf-8 -*-
"""Run xray_tree_export.py against a fake Revit API and check the tree it writes.

This checks the logic and the output shape, not the Revit API names: those only Revit can check. Run: python3 test_mock_revit.py
"""

import builtins
import json
import os
import runpy
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))


# ---- a fake Autodesk.Revit.DB --------------------------------------------------------------------------------------------
class ElementId(object):
    def __init__(self, v):
        self.Value = v

    def __eq__(self, o):
        return isinstance(o, ElementId) and o.Value == self.Value

    def __ne__(self, o):
        return not self.__eq__(o)

    def __hash__(self):
        return hash(self.Value)


ElementId.InvalidElementId = ElementId(-1)


class CategoryType(object):
    Model = 'model'
    Annotation = 'annotation'


class StorageType(object):
    String, Integer, Double, ElementId = range(4)


class BuiltInParameter(object):
    IFC_GUID = 'IFC_GUID'
    FAMILY_LEVEL_PARAM = 'FAMILY_LEVEL_PARAM'


class Category(object):
    def __init__(self, cid, name, kind=CategoryType.Model):
        self.Id, self.Name, self.CategoryType = ElementId(cid), name, kind


class Param(object):
    def __init__(self, name, value):
        self.Definition = types.SimpleNamespace(Name=name)
        self.HasValue = value is not None
        self.StorageType = StorageType.String
        self._v = value

    def AsString(self):
        return self._v

    def AsValueString(self):
        return self._v


class Element(object):
    def __init__(self, doc, eid, name='', cat=None, level=None, type_id=None, view_specific=False, params=None, **kw):
        self.Document, self.Id, self.Name, self.Category = doc, ElementId(eid), name, cat
        self.LevelId = ElementId(level) if level is not None else ElementId.InvalidElementId
        self._type = ElementId(type_id) if type_id is not None else ElementId.InvalidElementId
        self.ViewSpecific = view_specific
        self.params = params or {}
        self.AssemblyInstanceId = ElementId.InvalidElementId
        self.GroupId = ElementId.InvalidElementId
        for k, v in kw.items():
            setattr(self, k, v)
        doc.add(self)

    def GetTypeId(self):
        return self._type

    def get_Parameter(self, bip):
        v = self.params.get(bip)
        return Param(bip, v) if v is not None else None

    @property
    def Parameters(self):
        return [Param(k, v) for k, v in self.params.items() if k != 'IFC_GUID']


class ElementType(Element):
    pass


class FamilyInstance(Element):
    SuperComponent = None
    Symbol = None


class Wall(Element):
    CurtainGrid = None


class Group(Element):
    pass


class AssemblyInstance(Element):
    pass


class RevitLinkInstance(Element):
    def GetLinkDocument(self):
        return self.link_doc


class ImportInstance(Element):
    pass


class Stairs(Element):
    pass


class Railing(Element):
    pass


class FilteredElementCollector(object):
    def __init__(self, doc):
        self.doc = doc

    def WhereElementIsNotElementType(self):
        return [e for e in self.doc.elements.values() if not isinstance(e, ElementType)]

    def OfClass(self, cls):
        return [e for e in self.doc.elements.values() if isinstance(e, cls)]


class Doc(object):
    def __init__(self, path, title):
        self.PathName, self.Title, self.elements = path, title, {}
        self.Application = types.SimpleNamespace(VersionNumber='2025')

    def add(self, e):
        self.elements[e.Id.Value] = e

    def GetElement(self, eid):
        return self.elements.get(eid.Value)


db = types.ModuleType('Autodesk.Revit.DB')
for _n, _v in list(globals().items()):
    if isinstance(_v, type) and _n not in ('Doc',):
        setattr(db, _n, _v)
arch = types.ModuleType('Autodesk.Revit.DB.Architecture')
arch.Stairs, arch.Railing = Stairs, Railing
for name, mod in (('Autodesk', types.ModuleType('Autodesk')), ('Autodesk.Revit', types.ModuleType('Autodesk.Revit')),
                  ('Autodesk.Revit.DB', db), ('Autodesk.Revit.DB.Architecture', arch)):
    sys.modules[name] = mod


# ---- a small model ---------------------------------------------------------------------------------------------------------
def build(tmp):
    walls, doors, groups, notes = Category(-2000011, 'Walls'), Category(-2000023, 'Doors'), Category(-2000095, 'Model Groups'), Category(-2000300, 'Text Notes', CategoryType.Annotation)
    panels, links = Category(-2000170, 'Curtain Panels'), Category(-2001352, 'RVT Links')
    doc = Doc(os.path.join(tmp, 'Clinic.rvt'), 'Clinic')
    Element(doc, 10, 'Level 1')
    ElementType(doc, 50, 'Generic - 200mm', FamilyName='Basic Wall')
    ElementType(doc, 51, 'Storefront', FamilyName='Curtain Wall')
    door_type = ElementType(doc, 52, '0915 x 2134mm', FamilyName='M_Single-Flush')
    Wall(doc, 100, 'Basic Wall', walls, level=10, type_id=50, params={'IFC_GUID': '0AbCdEfGhIjKlMnOpQrStU', 'Mark': 'W1'})
    cw = Wall(doc, 110, 'Curtain Wall', walls, level=10, type_id=51)
    cw.CurtainGrid = types.SimpleNamespace(GetPanelIds=lambda: [ElementId(111), ElementId(112)], GetMullionIds=lambda: [])
    FamilyInstance(doc, 111, 'Panel', panels, level=10)
    FamilyInstance(doc, 112, 'Panel', panels, level=10)
    door = FamilyInstance(doc, 200, 'M_Single-Flush', doors, level=10, type_id=52)
    door.Symbol = types.SimpleNamespace(Family=types.SimpleNamespace(Name='M_Single-Flush'))
    FamilyInstance(doc, 201, 'Handle', doors, level=10, SuperComponent=door)
    Group(doc, 300, 'Toilet group', groups, level=10)
    Wall(doc, 301, 'Basic Wall', walls, level=10, type_id=50, GroupId=ElementId(300))
    Wall(doc, 400, 'Basic Wall', walls, type_id=50)                      # no level
    Element(doc, 500, 'Note', notes, view_specific=True)                 # left out
    Element(doc, 501, 'Section box', walls, view_specific=True)         # left out
    linked = Doc(os.path.join(tmp, 'Structure.rvt'), 'Structure')
    Element(linked, 10, 'Level 1')
    Wall(linked, 100, 'Retaining wall', walls, level=10)                 # the same element id as in the host: another root
    RevitLinkInstance(doc, 900, 'Structure', links, link_doc=linked)
    RevitLinkInstance(doc, 901, 'Structure', links, link_doc=linked)     # the same link twice: one root
    return doc


def main():
    tmp = tempfile.mkdtemp()
    doc = build(tmp)
    builtins.__revit__ = types.SimpleNamespace(ActiveUIDocument=types.SimpleNamespace(Document=doc))
    try:
        runpy.run_path(os.path.join(HERE, 'xray_tree_export.py'), run_name='__main__')
    finally:
        del builtins.__revit__
    out = os.path.join(tmp, 'Clinic.tree.json')
    data = json.load(open(out, encoding='utf-8'))
    nodes = {n['id']: n for n in data['nodes']}
    fails = []

    def check(cond, what):
        print(('PASS ' if cond else 'FAIL ') + what)
        if not cond:
            fails.append(what)

    def path(nid):
        names = []
        while nid:
            n = nodes[nid]
            names.append(n['name'])
            nid = n.get('parent')
        return '/'.join(reversed(names))

    check(data['format'] == 'xray-tree/1' and data['link'] == {'field': 'Attr.Tag'}, 'format and link field')
    check(len(data['nodes']) == len(nodes), 'node ids are unique')
    check(all(n.get('parent') in nodes for n in data['nodes'] if n.get('parent')), 'every parent exists')
    check(path('Clinic.rvt|100') == 'Clinic.rvt/Level 1/Walls/Basic Wall/Generic - 200mm/Basic Wall [100]', 'a wall: file/level/category/family/type/instance')
    check(nodes['Clinic.rvt|100'].get('key') == '100' and nodes['Clinic.rvt|100'].get('ifc') == '0AbCdEfGhIjKlMnOpQrStU', 'key is the element id, ifc the IfcGUID')
    check(nodes['Clinic.rvt|111']['parent'] == 'Clinic.rvt|110' and nodes['Clinic.rvt|112']['parent'] == 'Clinic.rvt|110', 'curtain panels under their wall')
    check(nodes['Clinic.rvt|201']['parent'] == 'Clinic.rvt|200', 'a nested family under its host family')
    check(path('Clinic.rvt|200').startswith('Clinic.rvt/Level 1/Doors/M_Single-Flush/0915 x 2134mm/'), 'a door family from its symbol')
    check(nodes['Clinic.rvt|301']['parent'] == 'Clinic.rvt|300' and 'key' not in nodes['Clinic.rvt|300'] and nodes['Clinic.rvt|300']['kind'] == 'group', 'a group is a container with its members')
    check(path('Clinic.rvt|400').startswith('Clinic.rvt/(No level)/Walls/'), 'no level: (No level)')
    check('Clinic.rvt|500' not in nodes and 'Clinic.rvt|501' not in nodes, 'view-specific and annotation left out')
    check(not any(n.get('key') in ('900', '901') for n in data['nodes']), 'link instances are not elements')
    roots = [n['name'] for n in data['nodes'] if not n.get('parent')]
    check(roots == ['Clinic.rvt', 'Structure.rvt'], 'one root per document, a link loaded twice once: %s' % roots)
    check(nodes['Structure.rvt|100']['key'] == '100' and nodes['Clinic.rvt|100']['key'] == '100', 'the same element id in two files keeps both')
    check('props' not in nodes['Clinic.rvt|100'], 'no props by default')
    # the same model with WITH_PROPS = True
    src = open(os.path.join(HERE, 'xray_tree_export.py'), encoding='utf-8').read().replace('WITH_PROPS = False', 'WITH_PROPS = True', 1)
    with_props = os.path.join(tmp, 'with_props.py')
    open(with_props, 'w', encoding='utf-8').write(src)
    builtins.__revit__ = types.SimpleNamespace(ActiveUIDocument=types.SimpleNamespace(Document=build(tmp)))
    try:
        runpy.run_path(with_props, run_name='__main__')
    finally:
        del builtins.__revit__
    data2 = json.load(open(out, encoding='utf-8'))
    wall = [n for n in data2['nodes'] if n['id'] == 'Clinic.rvt|100'][0]
    check(wall.get('props') == {'Mark': 'W1'}, 'WITH_PROPS: the parameters with a value (IfcGUID stays in ifc): %s' % wall.get('props'))
    print('%d failed' % len(fails))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
