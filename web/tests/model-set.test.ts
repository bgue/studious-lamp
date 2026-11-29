// Model set: per-source stats, the alignment check, state restore by GlobalId across a re-federation, the shift of views and the
// source-name note of saved views and share links.
import { describe, expect, it } from 'vitest';
import {
  alignmentCheck, alignmentLine, resolveState, setNote, shiftPose, shiftViewFrame, snapshotState, sourceColour, sourceNames, sourceStats, viewerDelta,
} from '../src/model/modelSet';
import type { Box, SourceStat } from '../src/model/modelSet';
import { decodeViewShare, encodeViewShare, sanitizeView } from '../src/views/model';
import type { SavedView } from '../src/views/model';

const el = (id: number, globalId: string, file: string, bounds: Box) => ({ id, globalId, file, bounds });
const box = (x: number, y: number, z: number, s = 5): Box => [x, y, z, x + s, y + s, z + s];
const stat = (name: string, bounds: Box | null, extra: Partial<SourceStat> = {}): SourceStat => ({ name, schema: 'IFC4', elements: 1, bounds, ...extra });

describe('sourceStats', () => {
  it('counts and bounds per file from the element records', () => {
    const els = [el(0, 'a', 'x.ifc', box(0, 0, 0)), el(1, 'b', 'x.ifc', box(10, 0, 0)), el(2, 'c', 'y.ifc', box(50, 0, 0))];
    const s = sourceStats(els, [{ fileName: 'x.ifc', schema: 'IFC4', elements: 9 }, { fileName: 'y.ifc', schema: 'IFC2X3', elements: 1, lengthUnit: 0.001 }]);
    expect(s[0]).toMatchObject({ name: 'x.ifc', elements: 2, bounds: [0, 0, 0, 15, 5, 5], schema: 'IFC4' });
    expect(s[1]).toMatchObject({ name: 'y.ifc', elements: 1, lengthUnit: 0.001 });
  });
  it('a file whose elements were all duplicates has none and no bounds', () => {
    const s = sourceStats([el(0, 'a', 'x.ifc', box(0, 0, 0))], [{ fileName: 'x.ifc', schema: 'IFC4', elements: 1 }, { fileName: 'z.ifc', schema: 'IFC4', elements: 1 }]);
    expect(s[1]).toMatchObject({ elements: 0, bounds: null });
  });
});

describe('alignmentCheck', () => {
  it('stays quiet for one file and for files that overlap', () => {
    expect(alignmentCheck([stat('a.ifc', box(0, 0, 0))])).toEqual([]);
    expect(alignmentCheck([stat('a.ifc', box(0, 0, 0, 40)), stat('b.ifc', box(30, 0, 0, 40))])).toEqual([]);
  });
  it('warns when a file is far away and does not overlap the others', () => {
    const f = alignmentCheck([stat('a.ifc', box(0, 0, 0, 20)), stat('b.ifc', box(0, 0, 20, 20)), stat('far.ifc', box(5000, 0, 0))]);
    expect(f).toHaveLength(1);
    expect(f[0]).toMatchObject({ file: 'far.ifc', kind: 'far' });
    expect(f[0]!.text).toMatch(/^far\.ifc is about 4,9\d\d m from the other files/);
  });
  it('does not warn for a gap under 100 m, or for a distant file whose box still overlaps the union', () => {
    expect(alignmentCheck([stat('a.ifc', box(0, 0, 0, 10)), stat('b.ifc', box(60, 0, 0, 10))])).toEqual([]);
    // c is huge: its box overlaps the union of the others even though its centre is far away
    expect(alignmentCheck([stat('a.ifc', box(0, 0, 0)), stat('c.ifc', [-900, -900, -900, 900, 900, 900])])).toEqual([]);
  });
  it('warns about a different length unit and a different map conversion, naming the file', () => {
    const mc = { eastings: 1, northings: 2, height: 0, xAxisAbscissa: 1, xAxisOrdinate: 0, scale: 1, crs: { epsg: 25832 } };
    const f = alignmentCheck([
      stat('a.ifc', box(0, 0, 0), { lengthUnit: 1, mapConversion: mc }),
      stat('mm.ifc', box(1, 0, 0), { lengthUnit: 0.001, mapConversion: mc }),
      stat('moved.ifc', box(2, 0, 0), { lengthUnit: 1, mapConversion: { ...mc, eastings: 500 } }),
    ]);
    expect(f.filter((x) => x.kind === 'unit').map((x) => x.file)).toEqual(['mm.ifc']);
    expect(f.some((x) => x.kind === 'unit' && x.file === 'mm.ifc' && /millimetres/.test(x.text))).toBe(true);
    expect(f.some((x) => x.kind === 'map' && x.file === 'moved.ifc')).toBe(true);
  });
  it('one plain line names the first file and counts the rest', () => {
    const f = alignmentCheck([stat('a.ifc', box(0, 0, 0), { lengthUnit: 1 }), stat('far.ifc', box(9000, 0, 0), { lengthUnit: 0.001 })]);
    expect(f.map((x) => `${x.file}:${x.kind}`)).toEqual(['far.ifc:far', 'far.ifc:unit']);
    const line = alignmentLine(f);
    expect(line).toMatch(/^far\.ifc is about/);
    expect(line).toContain('Nothing was moved; 1 more alignment note');
    expect(alignmentLine([])).toBe('');
  });
});

describe('state across a re-federation (by GlobalId)', () => {
  const oldEls = [
    { id: 0, globalId: 'A' }, { id: 1, globalId: 'B' }, { id: 2, globalId: 'C' }, { id: 3, globalId: 'D' },
  ];
  const cam = { position: [10, 5, 10] as [number, number, number], target: [0, 1, 0] as [number, number, number], up: [0, 1, 0] as [number, number, number], fov: 45 };
  const snap = snapshotState({ elements: oldEls }, { selection: [1, 3], hides: new Set([0, 2]), pins: new Set([3]) },
    { hiddenSources: ['x.ifc'], camera: cam, originShift: [100, 200, 0], colourBy: 'Source file' });

  it('keeps GlobalIds, not ids', () => {
    expect(snap).toMatchObject({ selection: ['B', 'D'], hides: ['A', 'C'], pins: ['D'], hiddenSources: ['x.ifc'], colourBy: 'Source file' });
  });
  it('finds them again when the ids moved (a file added in front, ids renumbered)', () => {
    const next = [{ id: 0, globalId: 'N1' }, { id: 1, globalId: 'D' }, { id: 2, globalId: 'A' }, { id: 3, globalId: 'C' }, { id: 4, globalId: 'B' }];
    const r = resolveState(snap, { elements: next });
    expect(r).toEqual({ selection: [4, 1], hides: [2, 3], pins: [1], lost: 0 });
  });
  it('counts what a removed file took with it', () => {
    const r = resolveState(snap, { elements: [{ id: 0, globalId: 'B' }, { id: 1, globalId: 'C' }] });
    expect(r.selection).toEqual([0]);
    expect(r.hides).toEqual([1]);
    expect(r.pins).toEqual([]);
    expect(r.lost).toBe(3); // D (selected), A (hidden), D (pinned)
  });
  it('a renamed federation twin (GlobalId~n) is a different element and is not mistaken for the original', () => {
    const s = snapshotState({ elements: [{ id: 0, globalId: 'A~1' }] }, { selection: [0], hides: [], pins: [] }, { hiddenSources: [], camera: null, originShift: [0, 0, 0], colourBy: 'Off' });
    const r = resolveState(s, { elements: [{ id: 0, globalId: 'A' }] });
    expect(r.selection).toEqual([]);
    expect(r.lost).toBe(1);
  });
  it('moves the camera with the origin shift: IFC (x, y, z) shows as (x, z, -y) minus the shift', () => {
    expect(viewerDelta([100, 200, 0], [150, 180, 2])).toEqual([-50, -2, -20]);
    const p = shiftPose(cam, viewerDelta([100, 200, 0], [150, 180, 2]));
    expect(p.position).toEqual([-40, 3, -10]);
    expect(p.target).toEqual([-50, -1, -20]);
    expect(p.up).toEqual([0, 1, 0]);
    expect(p.fov).toBe(45);
    // the same world point keeps the same IFC coordinates: viewer = (X - sx, Z - sz, -(Y - sy))
    const toViewer = (w: [number, number, number], s: [number, number, number]) => [w[0] - s[0], w[2] - s[2], -(w[1] - s[1])];
    const world: [number, number, number] = [130, 260, 7];
    const old = toViewer(world, [100, 200, 0]) as [number, number, number];
    const moved = toViewer(world, [150, 180, 2]);
    const d = viewerDelta([100, 200, 0], [150, 180, 2]);
    expect([old[0] + d[0], old[1] + d[1], old[2] + d[2]]).toEqual(moved);
  });
  it('shifts a saved view, its clip planes included, and leaves a zero shift alone', () => {
    const v = { camera: { position: [1, 2, 3] as [number, number, number], target: [4, 5, 6] as [number, number, number] }, clip: [{ normal: [0, 1, 0] as [number, number, number], point: [0, 10, 0] as [number, number, number] }] };
    const s = shiftViewFrame(v, [10, 0, -1]);
    expect(s.camera).toEqual({ position: [11, 2, 2], target: [14, 5, 5] });
    expect(s.clip![0]!.point).toEqual([10, 10, -1]);
    expect(s.clip![0]!.normal).toEqual([0, 1, 0]);
    expect(shiftViewFrame(v, [0, 0, 0])).toBe(v);
  });
});

describe('source colours', () => {
  it('give each file its own colour and repeat after the palette', () => {
    const c = [0, 1, 2, 3].map((i) => sourceColour(i).join());
    expect(new Set(c).size).toBe(4);
    expect(sourceColour(8)).toEqual(sourceColour(0));
  });
});

describe('the set of file names in views and links', () => {
  it('keeps names only: no paths, capped', () => {
    expect(sourceNames(['C:\\Users\\me\\a.ifc', '/home/me/b.ifc', 'c.ifc'])).toEqual(['a.ifc', 'b.ifc', 'c.ifc']);
    expect(sourceNames(Array.from({ length: 50 }, (_, i) => `f${i}.ifc`))).toHaveLength(32);
  });
  it('says nothing when the sets match or the view recorded none', () => {
    expect(setNote(['a.ifc', 'b.ifc'], ['B.ifc', 'a.ifc'])).toBe('');
    expect(setNote(undefined, ['a.ifc'])).toBe('');
    expect(setNote([], ['a.ifc'])).toBe('');
  });
  it('names what is missing and what is new', () => {
    expect(setNote(['a.ifc', 'b.ifc'], ['a.ifc'])).toBe('Made for a different set of files (not open now: b.ifc)');
    expect(setNote(['a.ifc'], ['a.ifc', 'c.ifc'])).toBe('Made for a different set of files (open now but not when it was made: c.ifc)');
  });
  const view = (extra: Record<string, unknown> = {}): unknown => ({ id: 'v1', name: 'V', camera: { position: [0, 0, 1], target: [0, 0, 0] }, ...extra });
  it('a saved view reads and keeps its sources, cleaned of paths', () => {
    const v = sanitizeView(view({ sources: ['/x/y/a.ifc', 'b.ifc'] })) as SavedView;
    expect(v.sources).toEqual(['a.ifc', 'b.ifc']);
    expect((sanitizeView(view()) as SavedView).sources).toBeUndefined();
  });
  it('a share link carries the file names and nothing else about the files', () => {
    const v = sanitizeView(view({ sources: ['a.ifc', 'b.ifc'] })) as SavedView;
    const enc = encodeViewShare('file:a.ifc +1 more', v, null);
    const back = decodeViewShare(enc);
    expect(back?.view.sources).toEqual(['a.ifc', 'b.ifc']);
    const text = new TextDecoder().decode(Uint8Array.from(atob(enc.replace(/-/g, '+').replace(/_/g, '/')), (c) => c.charCodeAt(0)));
    expect(text).not.toMatch(/[\\/][^"]*\.ifc/); // no path separators next to a file name
  });
});
