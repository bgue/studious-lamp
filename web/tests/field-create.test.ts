// Field issues piece C: quick create, bulk create, titles, element values (section 5), CSV of the filtered list, the state's sets.
import { describe, expect, it } from 'vitest';
import { BULK_LIMIT, bulkEventData, bulkTopics, elementCentreIfc, quickTopic, titleOf } from '../src/issues/fieldCreate';
import type { CreateCtx } from '../src/issues/fieldCreate';
import { BUILTIN_TEMPLATES } from '../src/issues/fieldModel';
import { FieldState, csvCell, issuesCsv } from '../src/issues/fieldState';
import type { FieldTopic } from '../src/issues/fieldTypes';
import { MemoryStorage } from '../src/selectionSets';
import { loadIssueSets } from '../src/issues/fieldStore';
import { model, topic } from './field-helpers-a';

function ctxOf(over: Partial<CreateCtx> = {}, existing: FieldTopic[] = []): CreateCtx {
  let n = 0;
  return {
    model: () => model(),
    topics: () => existing,
    author: () => '',
    now: () => new Date('2026-12-02T08:00:00Z'),
    newGuid: () => `g-${++n}`,
    nextPinNumber: () => 10,
    templates: () => [...BUILTIN_TEMPLATES],
    ...over,
  };
}

describe('titleOf', () => {
  it('fills the variables and drops a dangling separator', () => {
    expect(titleOf('{type}: {tag}', { type: 'Punch', tag: 'P-101' })).toBe('Punch: P-101');
    expect(titleOf('{type}: {tag}', { type: 'Punch', tag: '' })).toBe('Punch');
    expect(titleOf('{class} {name} @ {level}', { class: 'IfcPump', name: 'E1', level: 'Level 02' })).toBe('IfcPump E1 @ Level 02');
    expect(titleOf('', { type: 'RFI', tag: 'X' })).toBe('RFI: X');
  });
});

describe('quickTopic', () => {
  it('anchors on an element: pin at the bounds centre in the IFC frame, local zero, level from the element', () => {
    const m = model();
    expect(elementCentreIfc(m, m.elements[1]!)).toEqual([0.5, -0.5, 0.5]);
    const t = quickTopic(ctxOf(), { type: 'Punch', title: 'Fix it', elementGuid: 'B00000000000000000000B', psets: { Field: { Area: 'North', Crew: '' } } });
    expect(t.topicType).toBe('Punch');
    expect(t.creationAuthor).toBe('unknown');
    expect(t.pinNumber).toBe(10);
    expect(t.viewpoints).toEqual([]);
    expect(t.pin).toEqual({ position: [0.5, -0.5, 0.5], elementGuid: 'B00000000000000000000B', local: [0, 0, 0] });
    expect(t.field?.level?.name).toBe('Level 02');
    expect(t.field?.level?.source).toBe('element');
    expect(t.field?.psets).toEqual({ Field: { Area: 'North' } }); // empty values dropped
    expect(t.field?.anchor?.how).toBe('manual');
  });
  it('takes Specialty from the element (fromElement) unless given', () => {
    const t = quickTopic(ctxOf(), { type: 'Punch', title: 'a', elementGuid: 'A00000000000000000000A' });
    expect(t.field?.psets?.['Field']?.['Specialty']).toBe('Electrical');
    const u = quickTopic(ctxOf(), { type: 'Punch', title: 'a', elementGuid: 'A00000000000000000000A', psets: { Field: { Specialty: 'Plumbing' } } });
    expect(u.field?.psets?.['Field']?.['Specialty']).toBe('Plumbing');
  });
  it('a point without an element derives the level from z; a given level wins and stays manual', () => {
    const t = quickTopic(ctxOf(), { type: 'RFI', title: 'p', position: [1, 1, 3.1] });
    expect(t.pin).toEqual({ position: [1, 1, 3.1] });
    expect(t.field?.level).toMatchObject({ name: 'Level 02', source: 'z' });
    const m = quickTopic(ctxOf(), { type: 'RFI', title: 'p', position: [1, 1, 3.1], level: { name: 'Erdgeschoss', source: 'manual' } });
    expect(m.field?.level?.source).toBe('manual');
  });
  it('no pin gives no level and anchor how none', () => {
    const t = quickTopic(ctxOf(), { type: 'RFI', title: 'n' });
    expect(t.pin).toBeUndefined();
    expect(t.field?.anchor?.how).toBe('none');
    expect(t.field?.level).toBeUndefined();
  });
});

describe('bulkTopics', () => {
  const guids = ['A00000000000000000000A', 'B00000000000000000000B', 'C00000000000000000000C'];
  it('one issue per element with the title template, increasing pin numbers and no viewpoint', () => {
    const r = bulkTopics(ctxOf(), { type: 'Inspection', titleTemplate: '{type}: {name} ({class})', elementGuids: guids, skipAnchored: true, psets: { Field: { Area: 'Pit' } } });
    expect(r.topics.map((t) => t.title)).toEqual(['Inspection: E0 (IfcWall)', 'Inspection: E1 (IfcPump)', 'Inspection: E2 (IfcSlab)']);
    expect(r.topics.map((t) => t.pinNumber)).toEqual([10, 11, 12]);
    expect(r.topics.every((t) => t.viewpoints.length === 0 && t.pin?.elementGuid)).toBe(true);
    expect(r.topics[0]!.field?.psets?.['Field']).toEqual({ Specialty: 'Electrical', Area: 'Pit' });
    expect(r.topics[2]!.field?.level).toBeDefined(); // no storey: from z
    expect(new Set(r.topics.map((t) => t.guid)).size).toBe(3);
  });
  it('skips elements that already have an open issue of the same type, not a closed one or another type', () => {
    const open = topic({ topicType: 'Punch', topicStatus: 'Open', pin: { position: [0, 0, 0], elementGuid: guids[0]! } });
    const closed = topic({ topicType: 'Punch', topicStatus: 'Closed', pin: { position: [0, 0, 0], elementGuid: guids[1]! } });
    const other = topic({ topicType: 'RFI', topicStatus: 'Open', pin: { position: [0, 0, 0], elementGuid: guids[2]! } });
    const r = bulkTopics(ctxOf({}, [open, closed, other]), { type: 'Punch', titleTemplate: '{type}', elementGuids: guids, skipAnchored: true });
    expect(r.skipped).toBe(1);
    expect(r.topics.length).toBe(2);
    expect(bulkTopics(ctxOf({}, [open]), { type: 'Punch', titleTemplate: '{type}', elementGuids: guids, skipAnchored: false }).topics.length).toBe(3);
  });
  it('counts unknown guids and duplicates, and stops at the limit', () => {
    const r = bulkTopics(ctxOf(), { type: 'Punch', titleTemplate: '{type}', elementGuids: [guids[0]!, guids[0]!, 'NOPE'], skipAnchored: false });
    expect(r.topics.length).toBe(1);
    expect(r.missing).toBe(1);
    const base = model();
    const many = Array.from({ length: BULK_LIMIT + 5 }, (_, i) => ({ ...base.elements[0]!, id: i, globalId: `G${i}` }));
    const big = { ...base, elements: many, byGlobalId: new Map(many.map((e) => [e.globalId, e.id])) };
    const r2 = bulkTopics(ctxOf({ model: () => big as never }), { type: 'Punch', titleTemplate: '{type}', elementGuids: many.map((e) => e.globalId), skipAnchored: false });
    expect(r2.topics.length).toBe(BULK_LIMIT);
    expect(r2.truncated).toBe(5);
  });
  it('the ledger data holds counts, the type and property names, no titles or values', () => {
    const r = bulkTopics(ctxOf(), { type: 'Punch', titleTemplate: 'SECRET {name}', elementGuids: guids, skipAnchored: true, psets: { Field: { Crew: 'Rosalind' } } });
    const d = bulkEventData('Punch', r, { Field: { Crew: 'Rosalind' } });
    expect(d).toEqual({ type: 'Punch', created: 3, skipped: 0, truncated: 0, properties: ['Field.Crew'] });
    expect(JSON.stringify(d)).not.toMatch(/SECRET|Rosalind/);
  });
});

describe('CSV of the list', () => {
  const t1 = topic({ title: '=SUM(A1)', pinNumber: 1, pin: { position: [1, 2, 3] } }, { level: { name: 'L1', source: 'manual' }, psets: { Field: { Specialty: 'Electrical, HV', Crew: 'North' } } });
  const t2 = topic({ title: 'plain "quoted"', pinNumber: 2 }, { psets: { Field: { Specialty: 'HVAC' }, Hidden: { Secret: 'x' } } });
  it('has the core columns and property columns, quotes, neutralises formulas and leaves private properties out', () => {
    const tpls = [{ name: 'Field', props: [{ name: 'Specialty', kind: 'choice' as const }, { name: 'Crew', kind: 'person' as const }] }, { name: 'Hidden', props: [{ name: 'Secret', kind: 'text' as const, private: true }] }];
    const csv = issuesCsv([t1, t2], tpls);
    const lines = csv.trimEnd().split('\r\n');
    expect(lines[0]).toBe('number,title,type,status,priority,level,due,created,source,externalId,tag,placed,x,y,z,Field.Specialty');
    expect(lines[1]).toContain("'=SUM(A1)");
    expect(lines[1]).toContain('"Electrical, HV"');
    expect(lines[1]).toContain(',1,2,3,');
    expect(lines[2]).toContain('"plain ""quoted"""');
    expect(csv).not.toMatch(/North|Secret/); // person and private props excluded
  });
  it('csvCell', () => {
    expect(csvCell(-3)).toBe('-3');
    expect(csvCell('-3')).toBe('-3');
    expect(csvCell('@x')).toBe("'@x");
    expect(csvCell('a;b')).toBe('"a;b"');
    expect(csvCell(null)).toBe('');
  });
});

describe('FieldState: filter, legend, sets', () => {
  function build(): { st: FieldState; storage: MemoryStorage; topics: FieldTopic[]; bump: () => void } {
    const topics = [
      topic({ topicType: 'Punch' }, { psets: { Field: { Specialty: 'Electrical', Area: 'North' } }, level: { name: 'L1', elevation: 0, source: 'manual' } }),
      topic({ topicType: 'Punch' }, { psets: { Field: { Specialty: 'Electrical', Area: 'Pit' } }, level: { name: 'L2', elevation: 3, source: 'manual' } }),
      topic({ topicType: 'RFI' }, { psets: { Field: { Specialty: 'HVAC', Area: 'North' } } }),
    ];
    const storage = new MemoryStorage();
    let rev = 0;
    const st = new FieldState({ host: { model: () => null, topics: () => topics, templates: () => [...BUILTIN_TEMPLATES], select: () => undefined }, rev: () => rev, storage, modelName: () => 'm1' });
    return { st, storage, topics, bump: () => { rev++; st.invalidate(); } };
  }
  it('filters by Specialty and Area, hides by legend, and answers the list predicate', () => {
    const { st, topics } = build();
    st.setPick('Field.Specialty', ['Electrical']);
    st.setPick('Field.Area', ['North', 'Pit']);
    expect(st.compute().query).toMatch(/Specialty.* = 'Electrical' AND .*Area.* IN \('North', 'Pit'\)/);
    expect(st.compute().filtered.length).toBe(2);
    expect(st.isVisible(topics[0]!)).toBe(true);
    expect(st.isVisible(topics[2]!)).toBe(false);
    st.setColour({ column: 'Field.Area' });
    expect(st.compute().style.legend.map((l) => l.label).sort()).toEqual(['North', 'Pit']);
    st.toggleHidden('Pit');
    expect(st.compute().visible.size).toBe(1);
    st.clearFilter();
    expect(st.compute().visible.size).toBe(3);
    expect(st.active()).toBe(false);
  });
  it('saves an issue set, persists it under its own key, re-evaluates when issues change and removes it', async () => {
    const { st, storage, topics, bump } = build();
    expect(st.saveSet('x')).toBeNull(); // no filter
    st.setPick('Field.Specialty', ['Electrical']);
    const s = st.saveSet('Electrical');
    expect(s?.guids.length).toBe(2);
    expect(loadIssueSets(storage, 'm1')?.map((x) => x.name)).toEqual(['Electrical']);
    expect(storage.getItem('xray.sets.m1')).toBeNull(); // apart from the element sets
    topics.push(topic({}, { psets: { Field: { Specialty: 'Electrical' } } }));
    bump();
    await new Promise((r) => setTimeout(r, 300));
    expect(st.sets[0]!.guids.length).toBe(3);
    expect(loadIssueSets(storage, 'm1')![0]!.guids.length).toBe(3);
    st.clearFilter();
    expect(st.applySet(0)).toBe(true);
    expect(st.filter.query).toContain('Specialty');
    expect(st.removeSet(0)).toBe(true);
    expect(st.sets.length).toBe(0);
    st.dispose();
  });
});
