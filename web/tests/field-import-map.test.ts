import { describe, expect, it } from 'vitest';
import { CHECK_BELOW, detectMapping, needsCheck, normLevel, recallMapping, rememberMapping, sourceNameOf } from '../src/issues/importMap';
import { parseIssueCsv, parseIssueJson } from '../src/issues/importParse';
import { FIELD_TEMPLATE, fieldFixture, smallModel } from './field-helpers';

const fx = fieldFixture;
const ctx = { storeys: ['Level 1', 'Level 2'], templates: [FIELD_TEMPLATE] };
const targetOf = (m: ReturnType<typeof detectMapping>, col: string) => m.find((x) => x.column === col)!.target;

describe('field import: column mapping', () => {
  it('detects the columns of the small csv', () => {
    const m = detectMapping(parseIssueCsv(fx('punch-small.csv')), ctx);
    expect(targetOf(m, 'ID')).toBe('externalId');
    expect(targetOf(m, 'Title')).toBe('title');
    expect(targetOf(m, 'Type')).toBe('type');
    expect(targetOf(m, 'Status')).toBe('status');
    expect(targetOf(m, 'Priority')).toBe('priority');
    expect(targetOf(m, 'Tag')).toBe('tag');
    expect(targetOf(m, 'X')).toBe('x');
    expect(targetOf(m, 'Y')).toBe('y');
    expect(targetOf(m, 'Z')).toBe('z');
    expect(targetOf(m, 'Level')).toBe('level');
    expect(targetOf(m, 'Assignee')).toBe('person');
    expect(targetOf(m, 'Due')).toBe('dueDate');
    // a header equal to a template property maps to that set
    expect(targetOf(m, 'Specialty')).toEqual({ pset: 'Field', prop: 'Specialty' });
    // the fixture repeats id 1 on purpose: 9 of 10 distinct is under 95 percent, so the id is shown as "check"
    expect(needsCheck(m.find((x) => x.column === 'ID')!)).toBe(true);
    const clean = detectMapping(parseIssueCsv('ID,Title\n1,Leaking seal\n2,Missing label\n'), ctx);
    expect(clean.find((x) => x.column === 'ID')!.confidence).toBeGreaterThanOrEqual(CHECK_BELOW);
  });
  it('maps json keys: dotted psets, position.x, nothing lost', () => {
    const m = detectMapping(parseIssueJson(fx('punch-small.json')), ctx);
    expect(targetOf(m, 'psets.Field.Specialty')).toEqual({ pset: 'Field', prop: 'Specialty' });
    expect(targetOf(m, 'position.x')).toBe('x');
    expect(targetOf(m, 'position.z')).toBe('z');
    expect(targetOf(m, 'labels')).toBe('labels');
  });
  it('sends an unknown column to a property of the Field set, never drops it', () => {
    const m = detectMapping(parseIssueCsv('ID,Title,Vendor Ref.No\n1,A longer title,X1\n2,Another title,X2\n'), ctx);
    expect(targetOf(m, 'Vendor Ref.No')).toEqual({ pset: 'Field', prop: 'Vendor Ref No' });
  });
  it('rejects a value check: a "tag" column of plain words, a "guid" column that is no guid, a non-numeric "x"', () => {
    const p = parseIssueCsv('Tag,GUID,X,ID\nalpha,abc,north,1\nbeta,def,south,2\ngamma,ghi,east,3\n');
    const m = detectMapping(p, ctx);
    expect(targetOf(m, 'GUID')).not.toBe('globalId');
    expect(targetOf(m, 'X')).not.toBe('x');
    expect(needsCheck(m.find((x) => x.column === 'Tag')!)).toBe(true);
  });
  it('accepts a 22 character GlobalId column and a lat/lon pair in range', () => {
    const rows = Array.from({ length: 5 }, (_, i) => `${i},${'0123456789abcdefghijkA'.slice(0, 21)}${i},${48 + i / 10},${11 + i / 10}`).join('\n');
    const m = detectMapping(parseIssueCsv(`ID,GlobalId,Lat,Lon\n${rows}\n`), ctx);
    expect(targetOf(m, 'GlobalId')).toBe('globalId');
    expect(targetOf(m, 'Lat')).toBe('lat');
    expect(targetOf(m, 'Lon')).toBe('lon');
    const bad = detectMapping(parseIssueCsv('ID,Lat,Lon\n1,95,11\n2,96,12\n'), ctx);
    expect(targetOf(bad, 'Lat')).not.toBe('lat');
  });
  it('an id column needs 95 percent distinct values', () => {
    const m = detectMapping(parseIssueCsv('ID,Title\n1,same thing\n1,same thing\n1,same thing\n2,same thing\n'), ctx);
    expect(needsCheck(m.find((x) => x.column === 'ID')!)).toBe(true);
  });
  it('matches levels by name through normalisation', () => {
    expect(normLevel('Level 02')).toBe('2');
    expect(normLevel('LVL2')).toBe('2');
    expect(normLevel('L 2')).toBe('2');
    expect(normLevel('02')).toBe('2');
    expect(normLevel('Ground floor')).toBe('groundfloor');
    const m = detectMapping(parseIssueCsv(fx('punch-small.csv')), { ...ctx, storeys: smallModel().storeys.map((s) => s.name) });
    expect(targetOf(m, 'Level')).toBe('level');
  });
  it('each singular target is used once, person columns may repeat', () => {
    const m = detectMapping(parseIssueCsv('ID,Title,Name,Owner,Inspector\n1,A long title here,Pump,Ann,Bob\n2,Another long title,Valve,Cy,Di\n'), ctx);
    expect(m.filter((x) => x.target === 'title')).toHaveLength(1);
    expect(m.filter((x) => x.target === 'person')).toHaveLength(2);
  });
});

describe('field import: source name and remembered mapping', () => {
  it('drops extension, date and version', () => {
    expect(sourceNameOf('punch-2026-12-01.csv')).toBe('punch');
    expect(sourceNameOf('C:\\x\\Punch List_v3.json')).toBe('Punch List');
    expect(sourceNameOf('rfi 01.12.2026.csv')).toBe('rfi');
    expect(sourceNameOf('punch_20261201.csv')).toBe('punch');
    expect(sourceNameOf('punch.csv')).toBe('punch');
    expect(sourceNameOf('2026-12-01.csv')).toBe('2026-12-01');
  });
  it('remembers a mapping per source and lays it over the detection', () => {
    const store = new Map<string, string>();
    const storage = { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => { store.set(k, v); } };
    const p = parseIssueCsv(fx('punch-small.csv'));
    const det = detectMapping(p, ctx);
    const edited = det.map((m) => (m.column === 'Priority' ? { ...m, target: 'ignore' as const } : m));
    rememberMapping(storage, 'Punch', edited);
    const back = recallMapping(storage, 'punch', det);
    expect(targetOf(back, 'Priority')).toBe('ignore');
    expect(targetOf(back, 'Tag')).toBe('tag');
    expect(recallMapping(storage, 'other', det)).toEqual(det);
    expect(recallMapping(null, 'punch', det)).toEqual(det);
  });
});
