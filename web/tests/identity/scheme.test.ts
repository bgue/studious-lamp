// Acceptance A1 to A4, A11, A12: the scheme itself. The golden vectors are the scheme (concrete-v2.md section 5).
import { spawnSync } from 'node:child_process';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import { cell, cellOfUm, floorDiv, parseResolution, schemeText, shapeKeyOf, shapeHashInput, uidHashInput, uidOfBoxUm, uidOfCells, um, validResolution } from '../../src/identity/scheme';

const here = dirname(fileURLToPath(import.meta.url));
const box = (lo: number[], hi: number[], r: number): string => uidOfBoxUm(r, [...lo, ...hi].map(um));

describe('scalar vectors (A1)', () => {
  const rows: Array<[number, number]> = [
    [0, -1], [0.000369, -1], [0.00037, 0], [0.005, 0], [0.01, 0], [0.01037, 1], [0.125, 12],
    [2.9999999, 299], [3.0, 299], [3.0000001, 299], [-0.005, -1], [-0.01, -2], [0.3048, 30], [500000.115, 50000011],
  ];
  it.each(rows)('cell(%s) = %i at 10 mm', (v, c) => expect(cell(v, 10)).toBe(c));
  it('floors toward minus infinity and is exact for large values', () => {
    expect(floorDiv(-1, 10000)).toBe(-1);
    expect(floorDiv(-10000, 10000)).toBe(-1);
    expect(floorDiv(-10001, 10000)).toBe(-2);
    expect(floorDiv(4_200_000_005_000 - 370, 10000)).toBe(420000000);
    expect(cellOfUm(370, 10)).toBe(0);
    expect(cellOfUm(369, 10)).toBe(-1);
  });
  it('rounds half up, never to even', () => {
    expect(um(0.0000005)).toBe(1);
    expect(um(-0.0000005)).toBe(0);
    expect(um(1.2345675)).toBe(1234568);
  });
});

describe('uid vectors (A2)', () => {
  it('the hash input has no plus, no leading zero, no negative zero', () => {
    expect(uidHashInput(10, [-1, -1, -1, 29, 29, 299])).toBe('xr-uid/1|10|-1|-1|-1|29|29|299');
    expect(uidHashInput(10, [-0, 0, 5, 0, 0, 0])).toBe('xr-uid/1|10|0|0|5|0|0|0');
  });
  const rows: Array<[string, number[], number[], number, string]> = [
    ['column', [0, 0, 0], [0.3, 0.3, 3], 10, 'XR1-D7J3X33X3Y6TV'],
    ['column at 5 mm', [0, 0, 0], [0.3, 0.3, 3], 5, 'XR1-3M7VSTFT46M3P'],
    ['column at 50 mm', [0, 0, 0], [0.3, 0.3, 3], 50, 'XR1-D9WYK2AXEXXQ5'],
    ['negative', [-0.15, -0.15, -0.5], [0.15, 0.15, 0], 10, 'XR1-8CMZKMT8QPG99'],
    ['moved 3 m', [3, 0, 0], [3.3, 0.3, 3], 10, 'XR1-0Z02NQ8KC6N2V'],
    ['moved 3 m with 0.1 um noise', [2.9999999, 0, 0], [3.3000001, 0.3, 3], 10, 'XR1-0Z02NQ8KC6N2V'],
    ['far from the origin', [500000.115, 4200000.005, 12.5], [500000.415, 4200006.005, 12.75], 10, 'XR1-40H14KS3ESZ7S'],
  ];
  it.each(rows)('%s', (_n, lo, hi, r, uid) => expect(box(lo, hi, r)).toBe(uid));
  it('the cells of the table', () => {
    expect(uidOfCells(10, [-1, -1, -1, 29, 29, 299])).toBe('XR1-D7J3X33X3Y6TV');
    expect(uidOfCells(10, [50000011, 420000000, 1249, 50000041, 420000600, 1274])).toBe('XR1-40H14KS3ESZ7S');
  });
});

describe('shape key vectors (A3)', () => {
  const f = { closed: true, volume: 0.27, area: 3.78, centroid: [0.15, 0.15, 1.5] as const };
  it('the column', () => {
    expect(shapeHashInput(10, { ...f, signs: '000' })).toBe('xr-shape/1|10|1|270|378|14|14|149|000');
    expect(shapeKeyOf(10, { ...f, signs: '000' })).toBe('S1-PB00QP5H');
    expect(shapeKeyOf(10, { ...f, signs: '0+0' })).toBe('S1-PE47W577');
    expect(shapeKeyOf(10, { ...f, signs: '0-0' })).toBe('S1-JB5Y7BGQ');
  });
  it('an open mesh has closed 0 and volume 0', () => {
    expect(shapeHashInput(10, { ...f, closed: false, signs: '000' })).toBe('xr-shape/1|10|0|0|378|14|14|149|000');
  });
});

describe('the independent Python check (A4)', () => {
  it('uid_vectors.py agrees with the viewer', () => {
    const r = spawnSync('python3', ['-I', resolve(here, 'uid_vectors.py')], { encoding: 'utf8' }) as { error?: unknown; stdout: string; status: number | null };
    if (r.error) return; // no python on this machine: the TypeScript vectors above still hold
    expect(r.stdout).toContain('all vectors match');
    expect(r.status).toBe(0);
  });
});

describe('resolution (A11, A12)', () => {
  it('accepts 1 to 1000 whole millimetres only', () => {
    for (const ok of [1, 5, 10, 1000, '10', ' 25 ']) expect(() => parseResolution(ok)).not.toThrow();
    for (const bad of [0, 0.5, 1001, -5, 'abc', '', NaN, '1e1x', null]) expect(() => parseResolution(bad)).toThrow(/whole number of millimetres/);
    expect(validResolution(1)).toBe(true);
    expect(validResolution(1.5)).toBe(false);
  });
  it('the scheme text names the resolution', () => {
    expect(schemeText(10)).toBe('xr-uid/1 bbox 10 mm');
    expect(schemeText(5)).toBe('xr-uid/1 bbox 5 mm');
  });
  it('every id changes with the resolution, and re-derives from boxUm alone', () => {
    const b = [0, 0, 0, 0.3, 0.3, 3].map(um);
    expect(uidOfBoxUm(5, b)).not.toBe(uidOfBoxUm(10, b));
    expect(uidOfBoxUm(5, b)).toBe('XR1-3M7VSTFT46M3P');
  });
});
