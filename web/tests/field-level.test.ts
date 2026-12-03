import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { deriveLevel, levelOfElement, levelOfText, levelOfZ, normaliseLevel } from '../src/issues/fieldLevel';
import { viewerToIfc } from '../src/bcf/model';
import { STOREYS, model } from './field-helpers-a';

describe('level of z', () => {
  it('highest storey whose elevation is at most z + 0.3; below the lowest gives the lowest', () => {
    expect(levelOfZ(STOREYS, 0)!.name).toBe('Erdgeschoss');
    expect(levelOfZ(STOREYS, 2.4)!.name).toBe('Level 02');
    expect(levelOfZ(STOREYS, 2.39)!.name).toBe('Erdgeschoss');
    expect(levelOfZ(STOREYS, 100)!.name).toBe('Dachgeschoss');
    expect(levelOfZ(STOREYS, -50)!.name).toBe('Erdgeschoss');
    expect(levelOfZ([], 1)).toBeNull();
    expect(levelOfZ(STOREYS, NaN)).toBeNull();
    expect(levelOfZ(STOREYS, 3)).toMatchObject({ source: 'z', storeyGuid: 'S0000000000000000000b1', elevation: 2.7 });
  });

  it('fzk-haus: StoreyRecord.elevation is in the IFC project frame, not the viewer frame', () => {
    const j = JSON.parse(readFileSync(decodeURIComponent(new URL('../public/models/fzk-haus.json', import.meta.url).pathname), 'utf8')) as {
      originShift: [number, number, number]; storeys: Array<{ id: number; name: string; elevation: number }>; elements: Array<{ storey: number | null; bounds: number[] }>;
    };
    const shift = j.originShift;
    const ground = j.storeys[0]!;
    expect(ground.elevation).toBe(0);
    expect(shift[2]).toBeGreaterThan(3);
    // viewer-frame bounds of the ground floor sit near y = -shift z (footings a little below), i.e. IFC z near elevation 0
    const minY = Math.min(...j.elements.filter((e) => e.storey === 0).map((e) => e.bounds[1]!));
    expect(Math.abs(minY + shift[2])).toBeLessThan(0.5);
    // so a viewer y must be converted before it is compared with an elevation
    const ifcZ = viewerToIfc([0, minY, 0], shift)[2];
    expect(Math.abs(ifcZ - ground.elevation)).toBeLessThan(0.5);
    expect(levelOfZ(j.storeys as never, ifcZ)!.name).toBe(ground.name);
    expect(levelOfZ(j.storeys as never, 1.5)!.name).toBe(ground.name);
    expect(levelOfZ(j.storeys as never, 2.5)!.name).toBe(j.storeys[1]!.name);
  });
});

describe('level of text', () => {
  it('normalises case, spaces, a leading level/lvl/l and leading zeros', () => {
    expect(normaliseLevel(' LEVEL  02 ')).toBe('2');
    expect(normaliseLevel('lvl-2')).toBe('2');
    expect(normaliseLevel('L2')).toBe('2');
    expect(normaliseLevel('02')).toBe('2');
    expect(normaliseLevel('Lobby')).toBe('lobby');
    expect(normaliseLevel('-1')).toBe('-1');
  });
  it('matches a storey, exact name first; no match gives null', () => {
    expect(levelOfText(STOREYS, 'l2')!.name).toBe('Level 02');
    expect(levelOfText(STOREYS, '2')!.name).toBe('Level 02');
    expect(levelOfText(STOREYS, 'erdgeschoss')!.name).toBe('Erdgeschoss');
    expect(levelOfText(STOREYS, 'Roof')).toBeNull();
    expect(levelOfText(STOREYS, '  ')).toBeNull();
  });
});

describe('deriveLevel order', () => {
  const m = model();
  it('element level', () => {
    expect(levelOfElement(m, 'B00000000000000000000B')).toMatchObject({ name: 'Level 02', source: 'element' });
    expect(levelOfElement(m, 'C00000000000000000000C')).toBeNull();
    expect(levelOfElement(m, 'nope')).toBeNull();
    expect(levelOfElement(m, 0)!.name).toBe('Erdgeschoss');
  });
  it('manual wins, then import, then element, then z', () => {
    const manual = { name: 'Mine', source: 'manual' as const };
    expect(deriveLevel(m, { current: manual, text: 'L2', elementGuid: 'B00000000000000000000B', z: 0 })).toBe(manual);
    expect(deriveLevel(m, { text: 'L2', elementGuid: 'A00000000000000000000A', z: 0 })).toMatchObject({ name: 'Level 02', source: 'import' });
    expect(deriveLevel(m, { elementGuid: 'B00000000000000000000B', z: 0 })).toMatchObject({ name: 'Level 02', source: 'element' });
    expect(deriveLevel(m, { elementGuid: 'C00000000000000000000C', z: 5.5 })).toMatchObject({ name: 'Dachgeschoss', source: 'z' });
    expect(deriveLevel(m, { z: 0.1 })).toMatchObject({ name: 'Erdgeschoss', source: 'z' });
  });
  it('text with no storey keeps the text without a guid; no storeys gives nothing', () => {
    expect(deriveLevel(m, { text: 'Basement 3' })).toEqual({ name: 'Basement 3', source: 'import' });
    expect(deriveLevel({ ...m, storeys: [] }, { z: 1, elementGuid: 'A00000000000000000000A' })).toBeUndefined();
    expect(deriveLevel(null, { z: 1 })).toBeUndefined();
    expect(deriveLevel(m, {})).toBeUndefined();
  });
});
