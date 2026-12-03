// J2: IssueField.location: cleaning, the BCF side file round trip and the mirror label, refresh rules (manual and import entries stay),
// filling on create / bulk / import from the locator, and the issue columns (unit, part, cell, location) for filter, group and colour.
import { describe, expect, it } from 'vitest';
import { emptyProject } from '../src/bcf/model';
import { parseBcf } from '../src/bcf/parse';
import { writeBcf } from '../src/bcf/write';
import { bulkTopics, quickTopic } from '../src/issues/fieldCreate';
import { applyLocations, cleanLocation, locationOfTopic, refreshedLocation, topicPath } from '../src/issues/fieldLocation';
import type { IssueLocator } from '../src/issues/fieldLocation';
import { applyFilter, groupIssues } from '../src/issues/fieldFilter';
import { cloneField, cleanField, isEmptyField, mirrorLabels } from '../src/issues/fieldModel';
import { issueTable } from '../src/issues/issueTable';
import { pinStyle } from '../src/issues/fieldStyle';
import { planImport } from '../src/issues/importPlan';
import type { FieldTopic, IssueField } from '../src/issues/fieldTypes';
import type { LocateQuery, LocationEntry, LocationPath } from '../src/partition/types';
import { buildPath } from '../src/partition/path';
import { ctxOf, fakeHost, optionsFor, parseCsv, smallModel } from './field-helpers';
import { topic } from './field-helpers-a';

const unit = (name: string, how: LocationEntry['how'] = 'tag'): LocationEntry => ({ scheme: 'tagPrefix', kind: 'tagPrefix', key: name, name, how });
const bay = (name: string, how: LocationEntry['how'] = 'geometry'): LocationEntry => ({ scheme: 'gridBay', kind: 'gridBay', key: name, name, how });
const deck = (name: string): LocationEntry => ({ scheme: 'elevationBand', kind: 'elevationBand', key: '1', name, how: 'geometry' });
const storey = (name: string): LocationEntry => ({ scheme: 'storey', kind: 'storey', key: 'S', name, how: 'file' });

/** A fake locator: the unit from the tag text or the element, the storey from the level, a bay from the x of the point. */
function locator(hash = 'h1', names: Record<string, string> = {}): IssueLocator & { calls: LocateQuery[] } {
  const calls: LocateQuery[] = [];
  return {
    hash, calls,
    path(q: LocateQuery): LocationPath {
      calls.push(q);
      const e: LocationEntry[] = [];
      const tag = q.tag ?? (q.globalId ? 'P-1' : undefined);
      if (tag) e.push(unit(tag.split('-')[0]!));
      if (q.point) { e.push(storey('Level 1')); e.push(bay(q.point[0]! < 25 ? 'A–B / 1–2' : 'B–C / 1–2')); }
      return buildPath(e);
    },
    nameOf: (s, k) => names[`${s}:${k}`],
  };
}

describe('IssueField.location', () => {
  it('is cleaned: unknown kinds and hows dropped, at most three entries, text cut', () => {
    expect(cleanLocation(undefined)).toBeUndefined();
    expect(cleanLocation({ entries: [] })).toBeUndefined();
    const l = cleanLocation({ hash: 'abc', entries: [unit('P'), { scheme: 'x', kind: 'nope', name: 'n', how: 'file' }, { ...bay('b'), how: 'weird' }, bay('A / 1'), deck('EL +3.0'), storey('S4')] })!;
    expect(l.entries.map((e) => e.name)).toEqual(['P', 'A / 1', 'EL +3.0']);
    expect(l.hash).toBe('abc');
  });

  it('is copied by cloneField, counts for isEmptyField and survives cleanField', () => {
    const f: IssueField = { location: { entries: [unit('P')], hash: 'h' } };
    const c = cloneField(f);
    expect(c).toEqual(f);
    expect(c.location!.entries[0]).not.toBe(f.location!.entries[0]);
    expect(isEmptyField(f)).toBe(false);
    expect(cleanField(JSON.parse(JSON.stringify(f)))).toEqual(f);
  });

  it('mirrors one Location= label with level and location in role order', () => {
    const f: IssueField = { level: { name: 'Level 02', source: 'z' }, location: { entries: [unit('20'), bay('C–D / 3–4')] } };
    expect(mirrorLabels(f, [])).toEqual(['Level=Level 02', 'Location=20 › Level 02 › C–D / 3–4']);
    expect(mirrorLabels({ level: { name: 'L', source: 'z' } }, [])).toEqual(['Level=L']);
  });

  it('round trips through the BCF side file (2.1 and 3.0); the label is mirrored once and not kept on the topic', async () => {
    for (const v of ['2.1', '3.0'] as const) {
      const t = topic({ title: 'Seal', pin: { position: [1, 2, 3] } }, { level: { name: 'Level 02', source: 'z' }, location: { hash: 'hh', entries: [unit('20'), deck('EL +12.0'), bay('C–D / 3–4', 'manual')] } });
      const p = { ...emptyProject(v), topics: [t] };
      const back = await parseBcf(await writeBcf(p, v));
      expect(back.topics[0]!.field!.location).toEqual(t.field!.location);
      expect(back.topics[0]!.labels).toEqual([]);
      const again = await parseBcf(await writeBcf(back, v));
      expect(again.topics[0]!.field!.location).toEqual(t.field!.location);
    }
  });

  it('level stays the storey authority: the displayed path puts the level where the part goes', () => {
    const t = topic({}, { level: { name: 'Level 02', source: 'manual' }, location: { entries: [unit('20'), deck('EL +12.0'), bay('C–D / 3–4')] } });
    expect(topicPath(t).text).toBe('20 › Level 02 › C–D / 3–4');
    expect(topicPath(topic({}, { location: { entries: [unit('20'), deck('EL +12.0')] } })).text).toBe('20 › EL +12.0');
    expect(topicPath(topic()).text).toBe('');
  });
});

describe('locating issues', () => {
  it('uses the anchor element, the pin point and the tag text, and leaves the storey to the level', () => {
    const loc = locator();
    const t = topic({ pin: { position: [10, 2, 3], elementGuid: 'G1~2' } }, { anchor: { how: 'tag', tag: 'P-101A' } });
    const l = locationOfTopic(t, loc)!;
    expect(loc.calls[0]).toEqual({ globalId: 'G1', point: [10, 2, 3], tag: 'P-101A' });
    expect(l.entries.map((e) => e.name)).toEqual(['P', 'A–B / 1–2']); // no storey entry
    expect(l.hash).toBe('h1');
    expect(locationOfTopic(topic(), locator())).toBeUndefined();
  });

  it('refreshes when the hash differs, keeps manual and import entries, and syncs renamed cells', () => {
    const t = topic({ pin: { position: [10, 2, 3] } }, { location: { hash: 'old', entries: [unit('X', 'manual'), bay('stale', 'geometry')] } });
    const r = refreshedLocation(t, locator('h2'))!;
    expect(r.hash).toBe('h2');
    expect(r.entries.map((e) => `${e.name}:${e.how}`)).toEqual(['X:manual', 'A–B / 1–2:geometry']);
    // same hash: untouched, except a rename
    const cur = { location: { hash: 'h2', entries: [bay('A–B / 1–2')] } };
    const same = topic({}, cur);
    expect(refreshedLocation(same, locator('h2'))).toBe(same.field!.location);
    const renamed = refreshedLocation(same, locator('h2', { 'gridBay:A–B / 1–2': 'Bay one' }))!;
    expect(renamed.entries[0]!.name).toBe('Bay one');
  });

  it('applyLocations sets, refreshes and removes in place and reports the changed topics', () => {
    const a = topic({ pin: { position: [10, 2, 3] } }, { anchor: { how: 'manual' } });
    const b = topic({}, { level: { name: 'L1', source: 'manual' } });
    const stale = topic({}, { location: { hash: 'old', entries: [unit('Q')] } });
    const changed = applyLocations([a, b, stale], locator());
    expect(changed).toEqual([a, stale]);
    expect(a.field!.location!.entries.map((e) => e.name)).toEqual(['A–B / 1–2']);
    expect(b.field!.location).toBeUndefined();
    expect(stale.field!.location).toBeUndefined();
    expect(applyLocations([a], locator())).toEqual([]);
  });
});

describe('filling on create, bulk and import', () => {
  const model = smallModel();
  const host = fakeHost(model);
  const mk = (loc: IssueLocator | null) => ({ ...host, model: () => model, ...(loc ? { locatorNow: () => loc } : { locatorNow: () => null }) });

  it('quick create and bulk create get the location when the partitions exist; not before', () => {
    const q = quickTopic(mk(locator()), { type: 'Punch', title: 'x', elementGuid: model.elements[0]!.globalId });
    expect(q.field!.location!.entries.map((e) => e.name)).toEqual(['P', 'A–B / 1–2']);
    expect(quickTopic(mk(null), { type: 'Punch', title: 'x', elementGuid: model.elements[0]!.globalId }).field?.location).toBeUndefined();
    const b = bulkTopics(mk(locator()), { type: 'Punch', titleTemplate: '{type}: {tag}', elementGuids: model.elements.slice(0, 4).map((e) => e.globalId), skipAnchored: false });
    expect(b.topics).toHaveLength(4);
    expect(b.topics.every((t) => t.field!.location?.hash === 'h1')).toBe(true);
    expect(b.topics[3]!.field!.location!.entries[1]!.name).toBe('B–C / 1–2');
  });

  it('import gives created issues a location by tag, element and point', () => {
    const parsed = parseCsv('ID,Title,Tag,X,Y,Z\n1,Seal,P-101A,,,\n2,Loose,,10,0,1\n');
    const plan = planImport(parsed, optionsFor(parsed, model), null, ctxOf(model, { locator: locator() }));
    expect(plan.create).toHaveLength(2);
    expect(plan.create[0]!.field!.location!.entries.map((e) => e.name)).toContain('P'); // unanchored row: the unit from the tag text
    expect(plan.create[1]!.field!.location!.entries.map((e) => e.name)).toContain('A–B / 1–2');
    const without = planImport(parsed, optionsFor(parsed, model), null, ctxOf(model));
    expect(without.create.every((t) => t.field?.location === undefined)).toBe(true);
  });
});

describe('location columns', () => {
  const topics: FieldTopic[] = [
    topic({ title: 'a' }, { level: { name: 'Level 1', source: 'z', elevation: 0 }, location: { entries: [unit('20'), bay('A–B / 1–2')] } }),
    topic({ title: 'b' }, { level: { name: 'Level 1', source: 'z', elevation: 0 }, location: { entries: [unit('20'), bay('B–C / 1–2')] } }),
    topic({ title: 'c' }, { location: { entries: [unit('30'), deck('EL +12.0')] } }),
    topic({ title: 'd' }),
  ];

  it('unit, part, cell and location answer from the path (the level is the part)', () => {
    const table = issueTable(topics);
    const col = (c: string) => topics.map((_t, r) => table.accessor(c)!(r));
    expect(col('unit')).toEqual(['20', '20', '30', null]);
    expect(col('part')).toEqual(['Level 1', 'Level 1', 'EL +12.0', null]);
    expect(col('cell')).toEqual(['A–B / 1–2', 'B–C / 1–2', null, null]);
    expect(col('location')).toEqual(['20 › Level 1 › A–B / 1–2', '20 › Level 1 › B–C / 1–2', '30 › EL +12.0', null]);
    expect(table.values('unit')).toEqual([{ value: '20', count: 2 }, { value: '30', count: 1 }]);
  });

  it('filter, group and colour use the same columns', () => {
    const table = issueTable(topics);
    expect(applyFilter(table, { pick: { unit: ['20'] } }).rows).toEqual([0, 1]);
    expect(applyFilter(table, "location LIKE '30%'").rows).toEqual([2]);
    const groups = groupIssues(topics, { column: 'unit' });
    expect(groups.map((g) => [g.label, g.guids.length])).toEqual([['20', 2], ['30', 1], ['None', 1]]);
    const style = pinStyle(topics, { column: 'cell' });
    expect(style.legend.map((l) => l.label)).toEqual(['A–B / 1–2', 'B–C / 1–2', 'None']);
  });

  it('facility, zone and system read the anchor element and are empty without partitions', () => {
    const table = issueTable(topics, smallModel());
    expect(table.accessor('zone')!(0)).toBeNull();
    expect(table.columns().some((c) => c.name === 'facility')).toBe(true);
  });
});
