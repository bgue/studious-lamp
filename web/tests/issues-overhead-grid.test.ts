// Grid areas of the overhead view (src/issues/overheadGrid.ts): `grid=A-C/1-4` names the area between grid lines; a turned grid
// turns the area; the CLI on the Linear-Bridge pier grid.
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterAll, describe, expect, it, vi } from 'vitest';
import { gridArea, inQuad, rectHitsQuad } from '../src/issues/overheadGrid';
import type { GridRecord } from '../src/partition/types';
import { modelIfc } from './ifcsave-helpers';
// @ts-expect-error plain .mjs without types
import { run } from '../tools/xray.mjs';

/** A grid: lettered axes at x = 0, 10, 20, 30 (A-D), numbered at y = 0, 8, 16 (1-3), turned by `deg` about the origin. */
function grid(name: string, deg = 0): GridRecord {
  const c = Math.cos((deg * Math.PI) / 180), s = Math.sin((deg * Math.PI) / 180);
  const t = (x: number, y: number): [number, number] => [x * c - y * s, x * s + y * c];
  return {
    guid: name, name,
    u: ['A', 'B', 'C', 'D'].map((tag, i) => ({ tag, a: t(i * 10, -2), b: t(i * 10, 18) })),
    v: ['1', '2', '3'].map((tag, i) => ({ tag, a: t(-2, i * 8), b: t(32, i * 8) })),
  };
}
const sorted = (q: Array<[number, number]>): string => q.map((p) => p.map((n) => Math.round(n * 1000) / 1000).join(',')).sort().join(' ');

describe('grid areas', () => {
  it('A-C/1-2 is the rectangle where the lines cross; order and case do not matter; one pair runs the whole length', () => {
    const g = [grid('Main')];
    const a = gridArea(g, 'A-C/1-2');
    expect(sorted(a.quad)).toBe('0,0 0,8 20,0 20,8');
    expect(a.label).toBe('grid A–C / 1–2');
    expect(a.slug).toBe('grid-A-C-1-2');
    expect(sorted(gridArea(g, '2-1/c-a').quad)).toBe(sorted(a.quad));
    expect(sorted(gridArea(g, 'B–D').quad)).toBe('10,0 10,16 30,0 30,16');
    expect(sorted(gridArea(g, '1-2').quad)).toBe('0,0 0,8 30,0 30,8');
    expect(sorted(gridArea(g, 'Main:A-B/2-3').quad)).toBe('0,16 0,8 10,16 10,8');
  });

  it('a turned grid gives a turned area; pins and element rectangles are tested against it', () => {
    const a = gridArea([grid('Turned', 30)], 'A-B/1-2');
    const q = a.quad;
    const c = Math.cos(Math.PI / 6), s = Math.sin(Math.PI / 6);
    const at = (x: number, y: number): [number, number] => [x * c - y * s, x * s + y * c];
    expect(inQuad(q, ...at(5, 4))).toBe(true);
    expect(inQuad(q, ...at(11, 4))).toBe(false);
    expect(inQuad(q, ...at(10.2, 4))).toBe(true); // on the axis, within 0.3 m
    expect(inQuad(q, ...at(5, -1))).toBe(false);
    const p = at(5, 4);
    expect(rectHitsQuad([p[0] - 0.5, p[1] - 0.5, p[0] + 0.5, p[1] + 0.5], q)).toBe(true);
    const far = at(25, 12);
    expect(rectHitsQuad([far[0] - 0.5, far[1] - 0.5, far[0] + 0.5, far[1] + 0.5], q)).toBe(false);
    // a column on axis B (straddling it) is in the area
    const b = at(10, 4);
    expect(rectHitsQuad([b[0] - 0.2, b[1] - 0.2, b[0] + 0.2, b[1] + 0.2], q)).toBe(true);
  });

  it('says plainly what is wrong', () => {
    const g = [grid('Main')];
    expect(() => gridArea([], 'A-B')).toThrow(/no grid lines/);
    expect(() => gridArea(g, 'A')).toThrow(/one axis; give two/);
    expect(() => gridArea(g, 'A-A')).toThrow(/one axis/);
    expect(() => gridArea(g, 'A-X')).toThrow(/no grid has the axes A-X.*"Main": A B C D \/ 1 2 3/);
    expect(() => gridArea(g, 'A-B/C-D')).toThrow(/different directions/);
    expect(() => gridArea(g, 'Other:A-B')).toThrow(/no grid is called "Other"/);
    expect(() => gridArea([grid('One'), grid('Two')], 'A-B')).toThrow(/more than one grid.*such as One:A-B/);
    expect(gridArea([grid('One'), grid('Two')], 'two:A-B').label).toBe('grid Two A–B');
    expect(() => gridArea(g, 'A-B/1-2/3')).toThrow(/between grid lines/);
    expect(() => gridArea([{ ...grid('Main'), curved: true }], 'A-B')).toThrow(/curved/);
  });
});

vi.setConfig({ testTimeout: 300000 });
const dir = mkdtempSync(join(tmpdir(), 'xray-grid-'));
afterAll(() => rmSync(dir, { recursive: true, force: true }));

async function cli(argv: string[]): Promise<{ code: number; json: any }> {
  let out = '';
  const code = (await run(argv, { out: (s: string) => (out += `${s}\n`), err: () => undefined })) as number;
  let json: unknown = null;
  try { json = JSON.parse(out); } catch { /* text */ }
  return { code, json };
}

describe('grid areas on the command line (Linear-Bridge, pier grid A-G / 1-3)', () => {
  const model = modelIfc('Linear-Bridge.ifc');
  const list = join(__dirname, '../public/samples/bridge-inspection.csv');
  it('narrows the map, by one pair and by two; a job takes grid; grid with bbox is refused', async () => {
    const all = await cli(['run', 'issues.overhead', '--issues', list, '--json', '--out', join(dir, 'all.svg'), model]);
    const band = await cli(['run', 'issues.overhead', '--param', 'grid=B-D', '--issues', list, '--json', '--out', join(dir, 'band.svg'), model]);
    const cell = await cli(['run', 'issues.overhead', '--param', 'grid=Pier grid:B-D/1-2', '--issues', list, '--json', '--out', join(dir, 'cell.svg'), model]);
    expect([all.code, band.code, cell.code]).toEqual([0, 0, 0]);
    expect(band.json.value.issues).toBeLessThan(all.json.value.issues);
    expect(cell.json.value.issues).toBeLessThanOrEqual(band.json.value.issues);
    expect(cell.json.value.issues).toBeGreaterThan(0);
    expect(cell.json.value.shapes).toBeLessThan(all.json.value.shapes);
    expect(cell.json.summary).toContain('grid B–D / 1–2');
    expect(cell.json.value.file).toBe('Linear-Bridge-issues-model-grid-B-D-1-2.svg');
    const both = await cli(['run', 'issues.overhead', '--param', 'grid=B-D', '--param', 'bbox=0,0,10,10', '--issues', list, '--json', model]);
    expect(both.code).toBe(1);
    expect(both.json.error.message).toMatch(/not both/);
    const bad = await cli(['run', 'issues.overhead', '--param', 'grid=B-Z', '--issues', list, '--json', model]);
    expect(bad.code).toBe(1);
    expect(bad.json.error.message).toMatch(/A B C D E F G \/ 1 2 3/);
  });
});
