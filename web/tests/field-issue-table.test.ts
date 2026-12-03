import { describe, expect, it } from 'vitest';
import { filterRows } from '../src/query';
import { ISSUE_COLUMNS, issueTable } from '../src/issues/issueTable';
import { model, topic } from './field-helpers-a';

const GA = 'A00000000000000000000A';
const GB = 'B00000000000000000000B';
function topics() {
  return [
    topic({ topicType: 'RFI', topicStatus: 'Open', priority: 'High', pinNumber: 1, pin: { position: [1, 2, 3], elementGuid: GA }, dueDate: '2026-12-10' },
      { level: { name: 'Erdgeschoss', elevation: 0, source: 'element' }, source: 'punch', externalId: 'P-1', anchor: { how: 'tag', tag: 'W-1' }, psets: { Field: { Specialty: 'Electrical', Area: 'North' }, Plant: { Specialty: 'x', Line: 'L1' } } }),
    topic({ topicType: 'Punch', topicStatus: 'Closed', labels: ['a', 'b'], pin: { position: [4, 5, 6], elementGuid: `${GB}~2` } },
      { level: { name: 'Level 02', elevation: 2.7, source: 'z' }, anchor: { how: 'tag', candidates: ['x', 'y'] }, psets: { Field: { Area: 'Pit', Crew: 'C4' } } }),
    topic({ topicType: 'Punch', topicStatus: 'Open' }),
  ];
}

describe('issue table', () => {
  const m = model();
  const t = issueTable(topics(), m);
  const q = (text: string): number[] => filterRows(text, t);

  it('core columns', () => {
    expect(t.size).toBe(3);
    expect(q("type = 'punch'")).toEqual([1, 2]);
    expect(q("status = 'Open' AND priority = 'High'")).toEqual([0]);
    expect(q('number = 1')).toEqual([0]);
    expect(q("level = 'Level 02'")).toEqual([1]);
    expect(q('levelElevation >= 2')).toEqual([1]);
    expect(q("due < '2026-12-31'")).toEqual([0]);
    expect(q("labels LIKE '%b'")).toEqual([1]);
    expect(q("source = 'punch' AND externalId = 'P-1' AND tag = 'W-1'")).toEqual([0]);
    expect(q('open = TRUE')).toEqual([0, 2]);
    expect(q('ambiguous = TRUE')).toEqual([1]);
    expect(q("placed = 'tag'")).toEqual([0, 1]);
    expect(q("placed = 'none'")).toEqual([2]);
    expect(q('x = 4 AND y = 5 AND z = 6')).toEqual([1]);
    expect(q('title IS NOT NULL')).toEqual([0, 1, 2]);
    expect(q("guid = '" + t.topics[2]!.guid + "'")).toEqual([2]);
    expect(q("storey = 'Level 02'")).toEqual([1]);
  });

  it('manual placement when a pin exists without an anchor', () => {
    const tt = issueTable([topic({ pin: { position: [0, 0, 0] } })]);
    expect(filterRows("placed = 'manual'", tt)).toEqual([0]);
  });

  it('property columns, qualified and bare when unique', () => {
    expect(q("Field.Specialty = 'Electrical'")).toEqual([0]);
    expect(q('"field.area" IN (\'North\', \'Pit\')')).toEqual([0, 1]);
    expect(q("Area = 'Pit'")).toEqual([1]);
    expect(q("Crew = 'C4'")).toEqual([1]);
    expect(q("Line = 'L1'")).toEqual([0]);
    // Specialty exists in two sets: the bare name is ambiguous, so it reads as an unknown column
    expect(t.accessor('Specialty')).toBeNull();
    expect(q("Plant.Specialty = 'x'")).toEqual([0]);
    expect(t.accessor('Nothing')).toBeNull();
  });

  it('element.<column> follows the anchor element (also a ~n suffixed guid)', () => {
    expect(q("element.class = 'IfcWall'")).toEqual([0]);
    expect(q("element.class = 'IfcPump'")).toEqual([1]);
    expect(q("element.storey = 'Level 02'")).toEqual([1]);
    expect(q("element.XR_Trade.Code = 'Electrical'")).toEqual([0]);
    expect(issueTable(topics(), null).accessor('element.class')).toBeNull();
  });

  it('columns() lists core, pset and element columns with counts', () => {
    const cols = t.columns();
    expect(cols.filter((c) => c.source === 'core').map((c) => c.name)).toEqual(ISSUE_COLUMNS.map(([n]) => n));
    expect(cols.find((c) => c.name === 'Field.Area')).toEqual({ name: 'Field.Area', source: 'pset', count: 2 });
    expect(cols.find((c) => c.name === 'element.class')).toMatchObject({ source: 'element', count: 2 });
    expect(cols.find((c) => c.name === 'type')!.count).toBe(3);
  });

  it('values() counts, most frequent first', () => {
    expect(t.values('type')).toEqual([{ value: 'Punch', count: 2 }, { value: 'RFI', count: 1 }]);
    expect(t.values('Area', 1)).toHaveLength(1);
    expect(t.values('nothing')).toEqual([]);
  });

  it('empty table', () => {
    const e = issueTable([]);
    expect(e.size).toBe(0);
    expect(e.columns().length).toBe(ISSUE_COLUMNS.length);
    expect(filterRows("type = 'x'", e)).toEqual([]);
  });
});
