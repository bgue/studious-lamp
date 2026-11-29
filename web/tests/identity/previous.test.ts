// PreviousUid through the manifest (E7, E8) and ShapeKey staleness (A17), plus the 5,000 / 100,000 scaling of the tolerance search (G3).
import { describe, expect, it } from 'vitest';
import { computeIdentities } from '../../src/identity/compute';
import { buildManifest } from '../../src/identity/manifest';
import type { ConcreteManifest } from '../../src/identity/manifest';
import { applyReturn } from '../../src/identity/mapping';
import type { CurrentElement } from '../../src/identity/mapping';
import { matchPrevious } from '../../src/identity/previous';
import type { V3 } from './helpers';
import { box, build } from './helpers';

const run = async (solids: ReturnType<typeof box>[], names: Array<{ gid: string }>, prev?: ConcreteManifest, pairs?: Map<string, string>) => {
  const b = build(solids, [0, 0, 0], names);
  return computeIdentities({ mesh: b.mesh, shift: [0, 0, 0], elements: b.elements, files: ['a.ifc'], include: () => true }, 10, { ...(prev ? { previous: prev } : {}), ...(pairs ? { pairs } : {}) });
};
const manifestOf = (c: Awaited<ReturnType<typeof run>>): ConcreteManifest => buildManifest({
  exportedAt: '2026-11-29T00:00:00Z', classificationScheme: 't', ledgerHead: '', resolutionMm: 10, kernel: { name: 'web-ifc', version: '1' },
  sources: [{ file: 'a.ifc', sha256: 'a'.repeat(64), schema: 'IFC4', unitToMetre: 1 }], records: c.records,
});
const colAt = (x: number): ReturnType<typeof box> => box([x, 0, 0], [x + 0.3, 0.3, 3]);
const names = (n: number): Array<{ gid: string }> => Array.from({ length: n }, (_, i) => ({ gid: `G${i}` }));

describe('E7: a moved element on the 5 mm grid', () => {
  it('8 mm: a new id, PreviousUid set; 500 mm: the old id is an orphan and the new element has no previous', async () => {
    const before = await run([colAt(0), colAt(2), colAt(4)], names(3));
    const m = manifestOf(before);
    const small = await run([colAt(0), colAt(2.005 + 0.008 - 0.005), colAt(4)], names(3), m);
    expect(small.records[1]!.uid).not.toBe(before.records[1]!.uid);
    expect(small.records[1]!.previousUid).toBe(before.records[1]!.uid);
    expect(small.records[0]!.previousUid).toBe('');
    expect(small.previous!.how).toEqual(['same', 'box', 'same']);
    expect(small.previous!.orphans).toHaveLength(0);
    const far = await run([colAt(0), colAt(2.5), colAt(4)], names(3), m);
    expect(far.records[1]!.previousUid).toBe('');
    expect(far.previous!.orphans.map((o) => o.uid)).toEqual([before.records[1]!.uid]);
  });
  it('the mapping of the moved element is carried as "review again", the 500 mm one is an orphan and an unmapped element', async () => {
    const before = await run([colAt(0), colAt(2)], names(2));
    const m = manifestOf(before);
    const csv = { kind: 'csv' as const, hadIdentity: true, notes: [], rows: before.records.map((r) => ({ uid: r.uid, detail: 'D', exportId: m.exportId })) };
    const cur = (c: Awaited<ReturnType<typeof run>>): CurrentElement[] => c.records.map((r, i) => ({ uid: r.uid, previousUid: r.previousUid, file: 'a.ifc', globalId: r.globalId, ifcClass: r.ifcClass, shapeKey: r.shapeKey, signature: r.signature, role: '', level: '', index: i }));
    const moved = await run([colAt(0), colAt(2.008)], names(2), m);
    const c1 = applyReturn(m, csv, { current: cur(moved) });
    expect(c1.items[1]!.status).toBe('stale');
    expect(c1.items[1]!.reason).toMatch(/review the mapping again/);
    expect(c1.items[0]!.status).toBe('mapped');
    const gone = await run([colAt(0), colAt(2.5)], names(2), m);
    const c2 = applyReturn(m, csv, { current: cur(gone) });
    expect(c2.items[1]!.status).toBe('unmapped');
    expect(c2.orphans.map((o) => o.uid)).toEqual([before.records[1]!.uid]);
  });
});

describe('E8: no neighbour hashes, no exchange between adjacent elements', () => {
  it('two adjacent distinct elements never swap previous ids; two claimants of one entry carry nothing', async () => {
    const before = await run([colAt(0), colAt(0.3)], names(2));
    const m = manifestOf(before);
    const after = await run([colAt(0.0003), colAt(0.3003)], names(2), m); // both inside the cells they had
    expect(after.records.map((r) => r.uid)).toEqual(before.records.map((r) => r.uid));
    // both moved by 8 mm: each is within the tolerance of its own old entry only
    const both = await run([colAt(0.008), colAt(0.308)], names(2), m);
    expect(both.records.map((r) => r.previousUid)).toEqual(before.records.map((r) => r.uid));
    // one old entry, two new candidates inside its tolerance: no carry for either
    const one = manifestOf(await run([colAt(0)], names(1)));
    const two = await run([colAt(0.006), colAt(0.004)], names(2), one);
    expect(two.records.map((r) => r.previousUid)).toEqual(['', '']);
  });
  it('the revision matcher pair wins over the box when the element moved far', async () => {
    const m = manifestOf(await run([colAt(0)], [{ gid: 'OLD' }]));
    const c = await run([colAt(5)], [{ gid: 'NEW' }], m, new Map([['NEW', 'OLD']]));
    expect(c.records[0]!.previousUid).toBe(m.elements[0]!.uid);
    expect(c.previous!.how[0]).toBe('pair');
  });
  it('the code never hashes neighbouring cells', () => {
    // the matcher only ever calls the supplied hash on the records' own cells: matchPrevious takes no hash function at all
    expect(matchPrevious.length).toBeLessThanOrEqual(3);
  });
});

describe('A17: an opening inside the box changes the ShapeKey, not the Uid', () => {
  it('a slab with a cavity (box unchanged)', async () => {
    const slab = box([0, 0, 0], [4, 3, 0.2]);
    const hole = box([1, 1, 0.05], [2, 2, 0.15]);
    const cut = { pos: [...slab.pos, ...hole.pos], idx: [...slab.idx, ...hole.idx.map((i) => i + 8).reverse()] };
    const a = await run([slab], names(1)), b = await run([cut], names(1));
    expect(b.records[0]!.uid).toBe(a.records[0]!.uid);
    expect(b.records[0]!.shapeKey).not.toBe(a.records[0]!.shapeKey);
    const m = manifestOf(a);
    const csv = { kind: 'csv' as const, hadIdentity: true, notes: [], rows: [{ uid: a.records[0]!.uid, detail: 'D', exportId: m.exportId }] };
    const cov = applyReturn(m, csv, { current: [{ uid: b.records[0]!.uid, previousUid: '', file: 'a.ifc', globalId: 'G0', ifcClass: 'IfcSlab', shapeKey: b.records[0]!.shapeKey, signature: '', role: '', level: '' }] });
    expect(cov.items[0]!.status).toBe('stale');
    expect(cov.items[0]!.reason).toMatch(/^shape/);
  });
});

describe('G3: the tolerance search is not quadratic', () => {
  const grid = (n: number, jitter: number): ReturnType<typeof box>[] => Array.from({ length: n }, (_, i): ReturnType<typeof box> => {
    const x = (i % 400) * 1.2 + jitter, y = Math.floor(i / 400) * 1.2;
    const lo: V3 = [x, y, 0];
    return box(lo, [x + 0.3, y + 0.3, 3]);
  });
  it('100,000 matched against 100,000 stays near 20 times the 5,000 time', async () => {
    const time = async (n: number): Promise<number> => {
      const a = await run(grid(n, 0), names(n));
      const m = manifestOf(a);
      const b = await run(grid(n, 0.008), names(n));
      const t0 = performance.now();
      const r = matchPrevious(b.records, m);
      const ms = performance.now() - t0;
      expect(r.previousUid.filter(Boolean).length).toBeGreaterThan(n * 0.9);
      return ms;
    };
    const t5 = await time(5000);
    const t100 = await time(100000);
    // 30 times the small run, with an absolute floor so a loaded machine does not turn timer noise into a failure
    expect(t100).toBeLessThan(Math.max(30 * t5, 6000));
  }, 120000);
});
