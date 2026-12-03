import { describe, expect, it } from 'vitest';
import { anchoredElements, applyFilter, filterQuery, groupIssues } from '../src/issues/fieldFilter';
import { issueTable } from '../src/issues/issueTable';
import { model, topic } from './field-helpers-a';

const GA = 'A00000000000000000000A';
const GB = 'B00000000000000000000B';
const mk = (type: string, status: string, area: string | null, lvl: { n: string; e?: number } | null, guid?: string) =>
  topic({ topicType: type, topicStatus: status, ...(guid ? { pin: { position: [0, 0, 0], elementGuid: guid } } : {}) }, {
    ...(lvl ? { level: { name: lvl.n, ...(lvl.e !== undefined ? { elevation: lvl.e } : {}), source: 'z' as const } } : {}),
    ...(area ? { psets: { Field: { Area: area, Specialty: area === 'North' ? 'Electrical' : 'Civil' } } } : {}),
  });
const T = [
  mk('RFI', 'Open', 'North', { n: 'Level 02', e: 2.7 }, GB),
  mk('Punch', 'Open', 'Pit', { n: 'Erdgeschoss', e: 0 }, GA),
  mk('Punch', 'Closed', 'North', { n: 'Erdgeschoss', e: 0 }, GA),
  mk('Punch', 'Open', null, { n: 'Roof access' }),
  mk('Punch', 'Open', null, null),
];

describe('filterQuery', () => {
  it('compiles picks, text and query', () => {
    expect(filterQuery({ pick: {} })).toBe('');
    expect(filterQuery({ pick: { type: ['Punch'] } })).toBe("type = 'Punch'");
    expect(filterQuery({ pick: { type: ['Punch', 'RFI'], Specialty: ['Electrical'] } })).toBe("type IN ('Punch', 'RFI') AND Specialty = 'Electrical'");
    expect(filterQuery({ pick: { 'Field.Area': ["O'Neil"] } })).toBe(`"Field.Area" = 'O''Neil'`);
    expect(filterQuery({ pick: { type: [] }, query: 'a = 1 OR b = 2' })).toBe('a = 1 OR b = 2');
    expect(filterQuery({ pick: { type: ['x'] }, query: 'a = 1 OR b = 2' })).toBe("type = 'x' AND (a = 1 OR b = 2)");
    expect(filterQuery({ pick: {}, text: '50%_x' })).toContain("LIKE '%50\\%\\_x%'");
  });
});

describe('applyFilter', () => {
  const table = issueTable(T, model());
  it('no filter matches all; picks, text and query narrow', () => {
    expect(applyFilter(table, { pick: {} }).rows).toEqual([0, 1, 2, 3, 4]);
    expect(applyFilter(table, '').guids).toHaveLength(5);
    expect(applyFilter(table, { pick: { Specialty: ['Electrical'], Area: ['North', 'Pit'] } }).rows).toEqual([0, 2]);
    expect(applyFilter(table, { pick: { type: ['Punch'], status: ['Open'] } }).rows).toEqual([1, 3, 4]);
    expect(applyFilter(table, { pick: {}, text: 'topic' }).rows).toHaveLength(5);
    expect(applyFilter(table, { pick: {}, text: 'zzz' }).rows).toEqual([]);
    expect(applyFilter(table, { pick: { type: ['Punch'] }, query: "element.class = 'IfcWall'" }).rows).toEqual([1, 2]);
    expect(applyFilter(table, "Specialty = 'Electrical'").guids).toEqual([T[0]!.guid, T[2]!.guid]);
  });
  it('reports a syntax error and unknown columns instead of throwing', () => {
    const bad = applyFilter(table, 'type = = 1');
    expect(bad.error).not.toBeNull();
    expect(bad.rows).toEqual([]);
    expect(applyFilter(table, "Nope = 'x'").unknown).toEqual(['Nope']);
  });
});

describe('groupIssues', () => {
  it('by type and status, with counts in guids', () => {
    const g = groupIssues(T, 'type');
    expect(g.map((x) => [x.label, x.guids.length])).toEqual([['Punch', 4], ['RFI', 1]]);
    expect(groupIssues(T, 'status').map((x) => x.label)).toEqual(['Closed', 'Open']);
  });
  it('by level: elevation order, text-only levels next, No level last', () => {
    expect(groupIssues(T, 'level').map((x) => x.label)).toEqual(['Erdgeschoss', 'Level 02', 'Roof access', 'No level']);
    expect(groupIssues(T, 'level')[0]!.guids).toEqual([T[1]!.guid, T[2]!.guid]);
  });
  it('by a property: values then None last; none and empty', () => {
    expect(groupIssues(T, { column: 'Area' }).map((x) => x.label)).toEqual(['North', 'Pit', 'None']);
    expect(groupIssues(T, 'none')).toEqual([{ key: 'all', label: 'All', guids: T.map((t) => t.guid) }]);
    expect(groupIssues([], 'none')).toEqual([]);
    expect(groupIssues(T, { column: 'unknown' }).map((x) => x.label)).toEqual(['None']);
    const keys = groupIssues(T, 'level').map((x) => x.key);
    expect(new Set(keys).size).toBe(keys.length);
  });
});

describe('anchoredElements', () => {
  it('unique ids in order, unknown and missing pins skipped', () => {
    const m = model();
    expect(anchoredElements(T, m)).toEqual([1, 0]);
    expect(anchoredElements([topic({ pin: { position: [0, 0, 0], elementGuid: `${GA}~3` } }), topic({ pin: { position: [0, 0, 0], elementGuid: 'ZZZ' } })], m)).toEqual([0]);
    expect(anchoredElements([], m)).toEqual([]);
  });
});
