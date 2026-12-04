// Issue relations: reference resolution, the query functions (sameLevel, same, distance, planDistance), the parser's call syntax,
// relation read-back, and the top-bar phrase. Design: docs/design/issue-relations.md.
import { describe, expect, it } from 'vitest';
import { QueryError, compile, parseQuery } from '../src/query';
import { applyFilter } from '../src/issues/fieldFilter';
import { issueTable } from '../src/issues/issueTable';
import { parseRelationPhrase } from '../src/issues/relationPhrase';
import { relatedIssues, relationOf, relationQuery, relationView } from '../src/issues/relationQuery';
import { RefError, resolveRef } from '../src/issues/relations';
import type { FieldTopic } from '../src/issues/fieldTypes';
import { ElSpec, sceneOf } from './field-helpers';
import { topic } from './field-helpers-a';

const L1 = { name: 'Level 1', elevation: 0, source: 'manual' as const };
const L2 = { name: 'Level 2', elevation: 3, source: 'manual' as const };
const at = (x: number, y: number, z: number) => ({ position: [x, y, z] as [number, number, number] });

function fixture(): FieldTopic[] {
  return [
    topic({ topicType: 'Inspection', title: 'Boiler check', pinNumber: 1, index: 7, serverAssignedId: 'SRV-9', pin: at(0, 0, 1) }, { level: L1, externalId: 'ABC-123', psets: { Field: { Area: 'North' } } }),
    topic({ topicType: 'Inspection', title: 'Pump check', pinNumber: 2, pin: at(3, 4, 1) }, { level: L1, externalId: 'ABC-124', psets: { Field: { Area: 'North' } } }),
    topic({ topicType: 'Inspection', title: 'Roof check', pinNumber: 3, pin: at(1, 0, 4) }, { level: L2, externalId: 'ABC-125', psets: { Field: { Area: 'South' } } }),
    topic({ topicType: 'RFI', title: 'Door width', pinNumber: 4, pin: at(6, 8, 1) }, { level: L1, externalId: 'RFI-1' }),
    topic({ topicType: 'Inspection', title: 'No pin', pinNumber: 5 }, { level: L1, externalId: 'ABC-126' }),
    topic({ topicType: 'Inspection', title: 'Twin', pinNumber: 6, pin: at(9, 9, 1) }, { level: L2, externalId: 'DUP-1' }),
    topic({ topicType: 'Punch', title: 'Twin other', pinNumber: 7, pin: at(9, 8, 1) }, { level: L2, externalId: 'dup-1' }),
    topic({ topicType: 'Punch', title: 'Levelless', pinNumber: 8, pin: at(2, 2, 1) }),
  ];
}
const model = () => sceneOf([
  { name: 'Pump P-1', at: [1, 1, 1], props: { 'Attr.Tag': 'P-1', 'Pset_Mark.Mark': 'M1' } },
  { name: 'Valve V-9', ifcClass: 'IfcValve', at: [4, 4, 4], storey: 1, props: { 'Attr.Tag': 'V-9' } },
  { name: 'Same name', at: [0, 0, 0] },
  { name: 'Same name', at: [5, 5, 5] },
]);

const tops = fixture();
const table = issueTable(tops, model());
const titles = (q: string): string[] => applyFilter(table, q).rows.map((r) => tops[r]!.title);
const err = (q: string): QueryError => { const r = applyFilter(table, q); expect(r.error).not.toBeNull(); return r.error!; };

describe('resolveRef', () => {
  const m = model();
  const issue = (ref: string) => resolveRef(ref, table, m).issue?.title;
  it('every issue reference kind', () => {
    expect(issue('ABC-123')).toBe('Boiler check');
    expect(issue('abc-124')).toBe('Pump check');
    expect(issue('#3')).toBe('Roof check');
    expect(issue('SRV-9')).toBe('Boiler check');
    expect(issue('7')).toBe('Boiler check'); // BCF index
    expect(issue(tops[1]!.guid)).toBe('Pump check');
    expect(issue('door width')).toBe('Door width'); // exact title, any case
  });
  it('an element by GlobalId, tag or name, with its centre, level and values', () => {
    const byGuid = resolveRef(m.elements[0]!.globalId, table, m);
    expect(byGuid.kind).toBe('element');
    expect(byGuid.position).toEqual([1, 1, 1]);
    expect(byGuid.value('level')).toBe('Level 1');
    expect(byGuid.value('Pset_Mark.Mark')).toBe('M1');
    const byTag = resolveRef('v-9', table, m);
    expect([byTag.tier, byTag.label, byTag.position, byTag.value('level')]).toEqual(['tag', 'Valve V-9 (IfcValve)', [4, 4, 4], 'Level 2']);
    expect(resolveRef('Pump P-1', table, m).tier).toBe('name');
  });
  it('an issue wins over an element; the first tier with a match decides', () => {
    const t2 = issueTable([topic({ title: 'P-1', pinNumber: 1 })], m);
    expect(resolveRef('P-1', t2, m).kind).toBe('issue');
  });
  it('ambiguity is an error listing the candidates', () => {
    try { resolveRef('dup-1', table, m); expect.unreachable(); } catch (e) {
      expect(e).toBeInstanceOf(RefError);
      expect((e as RefError).candidates).toHaveLength(2);
      expect((e as RefError).message).toMatch(/ambiguous \(2 external id match\).*#6 "Twin" \(DUP-1\).*#7 "Twin other" \(dup-1\)/);
    }
    expect(() => resolveRef('Same name', table, m)).toThrow(/ambiguous \(2 element name match\)/);
  });
  it('nothing matches, or the text is empty', () => {
    expect(() => resolveRef('NOPE-1', table, m)).toThrow(/No issue or element matches "NOPE-1"/);
    expect(() => resolveRef('#99', table, m)).toThrow(/No issue or element/);
    expect(() => resolveRef('  ', table, m)).toThrow(/empty/);
    expect(() => resolveRef('P-1', table, null)).toThrow(/No issue/); // no model: no elements
  });
});

describe('query functions', () => {
  it('sameLevel and the type', () => {
    expect(titles("sameLevel('ABC-123')")).toEqual(['Boiler check', 'Pump check', 'Door width', 'No pin']);
    expect(titles("Type = 'Inspection' AND sameLevel('ABC-123')")).toEqual(['Boiler check', 'Pump check', 'No pin']);
    expect(titles("type = 'Inspection' AND SAMELEVEL('#3')")).toEqual(['Roof check', 'Twin']);
    expect(titles("NOT sameLevel('ABC-123') AND level IS NOT NULL")).toEqual(['Roof check', 'Twin', 'Twin other']);
  });
  it('same on a role, a level, a property and an element reference', () => {
    expect(titles("same('ABC-123', 'Field.Area')")).toEqual(['Boiler check', 'Pump check']);
    expect(titles("same('ABC-123', 'area')")).toEqual(['Boiler check', 'Pump check']); // short name, as in a filter
    expect(titles("same('#3', 'level')")).toEqual(['Roof check', 'Twin', 'Twin other']);
    expect(titles("sameLevel('Valve V-9')")).toEqual(['Roof check', 'Twin', 'Twin other']); // the element's storey is Level 2
    expect(titles("same('ABC-123', 'Field.Area') AND Type = 'RFI'")).toEqual([]);
  });
  it('distance in 3D and in plan; an issue without a pin is NULL and never matches', () => {
    expect(titles("distance('ABC-123') <= 5")).toEqual(['Boiler check', 'Pump check', 'Roof check', 'Levelless']);
    expect(titles("Type = 'Inspection' AND distance('ABC-123') <= 5")).toEqual(['Boiler check', 'Pump check', 'Roof check']);
    expect(titles("distance('ABC-123') < 1")).toEqual(['Boiler check']);
    expect(titles("planDistance('ABC-123') < 2")).toEqual(['Boiler check', 'Roof check']); // the roof pin is 3 m higher, 1 m over in plan
    expect(titles("distance('ABC-123') IS NULL")).toEqual(['No pin']);
    expect(titles("NOT distance('ABC-123') < 100")).toEqual([]);
    expect(titles("distance('ABC-123') BETWEEN 4 AND 6")).toEqual(['Pump check']);
    expect(titles("distance('Valve V-9') <= 4")).toEqual(['Pump check']); // from an element centre (4, 4, 4)
  });
  it('the reference issue is its own match with distance 0', () => {
    const v = relationView(relationOf("Type = 'Inspection' AND distance('ABC-123') <= 10")!, table, model());
    expect(v.refGuid).toBe(tops[0]!.guid);
    expect(v.distances.get(tops[0]!.guid)).toBe(0);
    expect(v.distances.get(tops[1]!.guid)).toBe(5);
    expect(v.distances.has(tops[4]!.guid)).toBe(false);
  });
});

describe('same unit, part and cell from the location of the issues', () => {
  const e = (kind: 'tagPrefix' | 'gridBay' | 'space', name: string) => ({ scheme: kind, kind, name, how: 'tag' as const });
  const ts = [
    topic({ title: 'a', pinNumber: 1 }, { level: L1, location: { entries: [e('tagPrefix', 'Unit 20'), e('gridBay', 'C-D / 3-4')] } }),
    topic({ title: 'b', pinNumber: 2 }, { level: L1, location: { entries: [e('tagPrefix', 'Unit 20'), e('gridBay', 'A-B / 1-2')] } }),
    topic({ title: 'c', pinNumber: 3 }, { level: L2, location: { entries: [e('tagPrefix', 'unit 30'), e('gridBay', 'C-D / 3-4')] } }),
    topic({ title: 'd', pinNumber: 4 }),
  ];
  const t = issueTable(ts, null);
  const names = (q: string): string[] => applyFilter(t, q).rows.map((r) => ts[r]!.title);
  it('matches by the cell name, any case; no location never matches', () => {
    expect(names("same('#1', 'unit')")).toEqual(['a', 'b']);
    expect(names("same('#3', 'unit')")).toEqual(['c']);
    expect(names("same('#1', 'cell')")).toEqual(['a', 'c']);
    expect(names("same('#1', 'part')")).toEqual(['a', 'b']);
    expect(names("same('#2', 'part') AND same('#2', 'unit')")).toEqual(['a', 'b']);
  });
});

describe('errors keep their positions', () => {
  it('an unresolvable or ambiguous reference points at the text', () => {
    const e = err("Type = 'RFI' AND sameLevel('NOPE')");
    expect(e.bare).toMatch(/^sameLevel\( \): No issue or element matches "NOPE"/);
    expect(e.pos).toBe("Type = 'RFI' AND sameLevel(".length);
    expect(err("distance('dup-1') < 3").bare).toMatch(/ambiguous/);
  });
  it('wrong calls', () => {
    expect(err("sameLevel()").bare).toMatch(/takes a reference/);
    expect(err("same('ABC-123')").bare).toMatch(/a reference and a key/);
    expect(err('sameLevel(5)').bare).toMatch(/must be text/);
    expect(err("nearby('ABC-123')").bare).toMatch(/Unknown function nearby\( \)/);
    expect(err("distance('Levelless-x')").bare).toMatch(/No issue/);
    expect(err("sameLevel('#8')").bare).toMatch(/has no level/);
    expect(err("distance('#5') < 3").bare).toMatch(/has no pin position/);
  });
  it('the parser keeps its messages: a call that is not closed, a bad argument', () => {
    expect(() => parseQuery("sameLevel('a'")).toThrow(/Expected "," or "\)" in sameLevel\( \), found the end of the query \(at character 14\)/);
    expect(() => parseQuery('same(foo)')).toThrow(/Expected a text or a number in same\( \), found "foo" \(at character 6\)/);
    expect(() => parseQuery("sameLevel('a') AND")).toThrow(/Expected a column name or a value, found the end of the query/);
    expect(() => parseQuery('a = ')).toThrow(/Expected a value after "="/);
    expect(parseQuery("distance('x') <= -1.5").kind).toBe('cmp');
  });
  it('element criteria refuse the functions', () => {
    const m = model();
    expect(() => compile(parseQuery("sameLevel('x')"), { size: 0, accessor: () => null })).toThrow(QueryError);
    expect(() => compile(parseQuery("distance('x') < 3"), { size: 0, accessor: () => null })).toThrow(/works in issue queries only/);
    void m;
  });
});

describe('relationQuery and relationOf', () => {
  it('build and read back', () => {
    const q1 = relationQuery({ ref: 'ABC-123', relation: 'level', types: ['Inspection'] });
    expect(q1).toBe("type = 'Inspection' AND sameLevel('ABC-123')");
    expect(relationQuery({ ref: "O'Neil", relation: 'distance', within: 5, types: ['RFI', 'Punch'] })).toBe("type IN ('RFI', 'Punch') AND distance('O''Neil') <= 5");
    expect(relationQuery({ ref: '#1', relation: 'Field.Area' })).toBe("same('#1', 'Field.Area')");
    expect(relationQuery({ ref: '#1', relation: 'storey' })).toBe("same('#1', 'level')");
    expect(() => relationQuery({ ref: '#1', relation: 'distance' })).toThrow(/greater than 0/);
    expect(relationOf(q1)).toEqual({ fn: 'sameLevel', ref: 'ABC-123' });
    expect(relationOf("RFI = 1 AND planDistance('#4') < 7.5")).toEqual({ fn: 'planDistance', ref: '#4', within: 7.5 });
    expect(relationOf("same('#1', 'unit')")).toEqual({ fn: 'same', ref: '#1', key: 'unit' });
    expect(relationOf("type = 'x'")).toBeNull();
    expect(relationOf("sameLevel('")).toBeNull();
  });
  it('every built query evaluates', () => {
    for (const relation of ['level', 'unit', 'part', 'cell', 'zone', 'system', 'Field.Area']) {
      const r = applyFilter(table, relationQuery({ ref: 'ABC-123', relation }));
      if (['level', 'part', 'Field.Area'].includes(relation)) expect(r.error).toBeNull(); // the level is the part of the path
      else expect(r.error?.bare).toMatch(/has no value for/); // no partitions in this fixture
    }
  });
});

describe('relatedIssues (the operator core)', () => {
  it('rows with the distance, nearest first', () => {
    const r = relatedIssues(table, model(), { ref: 'ABC-123', relation: 'distance', within: 10, types: ['Inspection'] });
    expect(r.reference).toMatchObject({ kind: 'issue', guid: tops[0]!.guid });
    expect(r.rows.map((x) => [x.topic.title, Math.round((x.distance ?? -1) * 10) / 10])).toEqual([['Boiler check', 0], ['Roof check', 3.2], ['Pump check', 5]]);
    expect(relatedIssues(table, model(), { ref: '#2', relation: 'planDistance', within: 6 }).rows.map((x) => x.topic.title)).toEqual(['Pump check', 'Levelless', 'Roof check', 'Boiler check', 'Door width']);
    const lv = relatedIssues(table, model(), { ref: 'ABC-123', relation: 'level', types: ['Inspection'] });
    expect(lv.rows.map((x) => [x.topic.title, x.distance])).toEqual([['Boiler check', null], ['Pump check', null], ['No pin', null]]);
  });
  it('errors carry the message', () => {
    expect(() => relatedIssues(table, model(), { ref: 'dup-1', relation: 'level' })).toThrow(/ambiguous/);
    expect(() => relatedIssues(table, model(), { ref: 'ABC-123', relation: 'distance' })).toThrow(/greater than 0/);
  });
});

describe('the top-bar phrase', () => {
  const p = (t: string) => parseRelationPhrase(t);
  it('same level / unit / part / cell', () => {
    expect(p('inspections same level as ABC-123')?.spec).toEqual({ ref: 'ABC-123', relation: 'level', types: ['Inspection'] });
    expect(p('all inspections on the same level as ABC-123 inspection')).toMatchObject({ spec: { ref: 'ABC-123 inspection', relation: 'level', types: ['Inspection'] }, refAlts: ['ABC-123'] });
    expect(p('Show RFIs and punch items in the same unit as #12')?.spec).toEqual({ ref: '#12', relation: 'unit', types: ['RFI', 'Punch'] });
    expect(p('work orders on the same floor as "Boiler check".')?.spec).toEqual({ ref: 'Boiler check', relation: 'level', types: ['Work order'] });
    expect(p('issues same cell as #3')?.spec.types).toEqual([]);
  });
  it('within N m, in plan', () => {
    expect(p('RFI within 5 m of #12')?.spec).toEqual({ ref: '#12', relation: 'distance', within: 5, types: ['RFI'] });
    expect(p('punches within 2.5 metres in plan of ABC-1')?.spec).toEqual({ ref: 'ABC-1', relation: 'planDistance', within: 2.5, types: ['Punch'] });
    expect(p('inspections within 10m from ABC-123')?.title).toBe('Inspections within 10 m of ABC-123');
  });
  it('anything else is normal search', () => {
    for (const t of ['pump', 'inspection', 'inspections same level', 'within 5 m of #12', 'walls within 5 m of #12', 'inspections within 0 m of #1', 'same level as ABC-123', 'RFI near #12', 'inspections same colour as #1', 'Type = \'RFI\'']) expect(p(t), t).toBeNull();
  });
});
