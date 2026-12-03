import { describe, expect, it } from 'vitest';
import { NONE_COLOUR, OTHER_COLOUR, PALETTE, colourLabel, pinStyle } from '../src/issues/fieldStyle';
import { topic } from './field-helpers-a';

describe('pinStyle', () => {
  it('palette is 8 distinct hex colours', () => {
    expect(PALETTE).toHaveLength(8);
    expect(new Set(PALETTE).size).toBe(8);
    for (const c of PALETTE) expect(c).toMatch(/^#[0-9A-F]{6}$/);
  });
  const many = (n: number) => Array.from({ length: n }, (_, i) => Array.from({ length: n - i }, () => topic({ topicType: `T${String(i).padStart(2, '0')}` }))).flat();

  it('colours by type: most frequent first, stable, legend counts', () => {
    const ts = [topic({ topicType: 'A' }), topic({ topicType: 'B' }), topic({ topicType: 'B' }), topic({ topicType: 'C' })];
    const s = pinStyle(ts, 'type');
    expect(s.legend.map((l) => [l.label, l.count, l.colour, l.hidden])).toEqual([['B', 2, PALETTE[0], false], ['A', 1, PALETTE[1], false], ['C', 1, PALETTE[2], false]]);
    expect(s.colours.get(ts[1]!.guid)).toBe(PALETTE[0]);
    expect(s.colours.size).toBe(4);
    expect(pinStyle(ts, 'type').legend).toEqual(s.legend);
  });
  it('top 8 get colours, the rest Other, missing None', () => {
    const ts = many(10);
    const s = pinStyle(ts, 'type');
    expect(s.legend).toHaveLength(9);
    expect(s.legend[8]).toEqual({ label: 'Other', colour: OTHER_COLOUR, count: 2 + 1, hidden: false });
    const none = topic({}, undefined);
    const s2 = pinStyle([...ts, none], { column: 'Area' });
    expect(s2.legend).toEqual([{ label: 'None', colour: NONE_COLOUR, count: ts.length + 1, hidden: false }]);
    expect(s2.colours.get(none.guid)).toBe(NONE_COLOUR);
  });
  it('hidden legend entries drop their guids; a filtered list drops the rest', () => {
    const a = topic({ topicType: 'A' }); const b = topic({ topicType: 'B' }); const c = topic({ topicType: 'B' });
    const s = pinStyle([a, b, c], 'type', new Set(['B']));
    expect([...s.colours.keys()]).toEqual([a.guid]);
    expect(s.legend.find((l) => l.label === 'B')!.hidden).toBe(true);
    expect(pinStyle([a], 'type').colours.has(b.guid)).toBe(false);
    const ts = many(10);
    expect(pinStyle(ts, 'type', new Set(['Other'])).colours.size).toBe(ts.length - 3);
  });
  it('by level and by property', () => {
    const a = topic({}, { level: { name: 'L1', source: 'z' }, psets: { Field: { Area: 'N' } } });
    const b = topic({}, { level: { name: 'L1', source: 'z' }, psets: { Field: { Area: 'S' } } });
    expect(pinStyle([a, b], 'level').legend).toEqual([{ label: 'L1', colour: PALETTE[0], count: 2, hidden: false }]);
    expect(pinStyle([a, b], { column: 'Field.Area' }).legend.map((l) => l.label)).toEqual(['N', 'S']);
    expect(pinStyle([], 'type')).toEqual({ colours: new Map(), legend: [] });
  });
});

describe('colourLabel', () => {
  it('shows the property, not the raw key', () => {
    expect(colourLabel({ column: 'Field.Area' })).toBe('Area');
    expect(colourLabel({ column: 'Field.Area' }, ['Field.Area', 'Other.Specialty'])).toBe('Area');
    expect(colourLabel({ column: 'Field.Area' }, ['Field.Area', 'Site.Area'])).toBe('Field.Area');
    expect(colourLabel('status')).toBe('Status');
  });
});
