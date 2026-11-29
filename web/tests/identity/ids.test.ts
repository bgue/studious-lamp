// Acceptance A5 to A18: determinism, phase and boundary cases, origin shift, units, duplicates, the discriminator, collisions.
import { describe, expect, it } from 'vitest';
import { assignIdentities, UidCollisionError } from '../../src/identity/assign';
import type { IdentityInput } from '../../src/identity/assign';
import { computeIdentities } from '../../src/identity/compute';
import { measureAll, measureElement, closedFlagsOf } from '../../src/identity/measure';
import { uidOfBoxUm, um } from '../../src/identity/scheme';
import type { V3 } from './helpers';
import { box, build, mapSolid, prism, sheet } from './helpers';

const uidsOf = async (b: ReturnType<typeof build>, shift: V3 = [0, 0, 0], r = 10): Promise<string[]> => {
  const c = await computeIdentities({ mesh: b.mesh, shift, elements: b.elements, files: ['a.ifc'], include: () => true }, r);
  return c.records.map((x) => x.uid);
};

describe('measure: float64 box in IFC project coordinates', () => {
  it('measures the column of the golden vector', async () => {
    const b = build([box([0, 0, 0], [0.3, 0.3, 3])]);
    const [m] = await measureAll(b.mesh, [0, 0, 0]);
    expect(m!.boxUm).toEqual([0, 0, 0, 300000, 300000, 3000000]);
    expect(m!.facts.closed).toBe(true);
    expect(m!.facts.volume).toBeCloseTo(0.27, 6);
    expect(m!.facts.area).toBeCloseTo(3.78, 6);
    expect(m!.facts.centroid.map((v) => Math.round(v * 1e3) / 1e3)).toEqual([0.15, 0.15, 1.5]);
    expect(m!.facts.signs).toBe('000');
    const c = await computeIdentities({ mesh: b.mesh, shift: [0, 0, 0], elements: b.elements, files: ['a.ifc'], include: () => true }, 10);
    expect(c.records[0]!.uid).toBe('XR1-D7J3X33X3Y6TV');
    expect(c.records[0]!.shapeKey).toBe('S1-PB00QP5H');
    expect(c.records[0]!.cells).toEqual([-1, -1, -1, 29, 29, 299]);
  });
  it('an element without triangles has no measure; an open sheet has closed 0 and still gets an id', async () => {
    const b = build([sheet([0, 0, 0], [1, 0, 2]), box([5, 5, 0], [6, 6, 1])]);
    const ms = await measureAll(b.mesh, [0, 0, 0]);
    expect(ms[0]!.facts.closed).toBe(false);
    expect(ms[0]!.facts.volume).toBe(0);
    expect(measureElement({ ...b.mesh, ranges: [{ start: 0, count: 0 }] }, 0, [0, 0, 0], false)).toBeNull();
    expect(closedFlagsOf(b.mesh)[1]).toBe(1);
    const c = await computeIdentities({ mesh: b.mesh, shift: [0, 0, 0], elements: b.elements, files: ['a.ifc'], include: () => true }, 10);
    expect(c.records).toHaveLength(2);
    expect(c.warnings.filter((w) => w.kind === 'open-mesh')).toHaveLength(1);
  });
  it('the covariance signs tell a mirrored pair apart', async () => {
    // two thin diagonal slabs through the same box, one along +x+y, one along +x-y
    const slab = (s: number): ReturnType<typeof box> => {
      const pts = (z: number): number[] => [0, s > 0 ? 0 : 1, z, 1, s > 0 ? 1 : 0, z, 1.05, s > 0 ? 1 : 0, z, 0.05, s > 0 ? 0 : 1, z];
      return { pos: [...pts(0), ...pts(0.2)], idx: [0, 2, 1, 0, 3, 2, 4, 5, 6, 4, 6, 7, 0, 1, 5, 0, 5, 4, 1, 2, 6, 1, 6, 5, 2, 3, 7, 2, 7, 6, 3, 0, 4, 3, 4, 7] };
    };
    const b = build([slab(1), slab(-1)]);
    const ms = await measureAll(b.mesh, [0, 0, 0]);
    expect(ms[0]!.facts.signs).not.toBe(ms[1]!.facts.signs);
    expect(ms[0]!.boxUm.map((v) => Math.round(v / 1e4))).toEqual(ms[1]!.boxUm.map((v) => Math.round(v / 1e4)));
  });
});

describe('determinism and placement chains (A5, A6)', () => {
  it('computing twice gives identical lists', async () => {
    const b = build([box([0, 0, 0], [0.3, 0.3, 3]), box([1, 0, 0], [1.3, 0.3, 3])]);
    expect(await uidsOf(b)).toEqual(await uidsOf(b));
  });
  it('1,000 boxes on the 5 mm grid through a three-level 90 degree chain equal the nominal ids', async () => {
    const solids = [], nominal: string[] = [];
    let seed = 7;
    const rnd = (n: number): number => { seed = (seed * 1103515245 + 12345) & 0x7fffffff; return seed % n; };
    for (let i = 0; i < 1000; i++) {
      const lo: V3 = [rnd(2000) * 0.005, rnd(2000) * 0.005, rnd(400) * 0.005];
      const d: V3 = [(1 + rnd(120)) * 0.005, (1 + rnd(120)) * 0.005, (1 + rnd(600)) * 0.005];
      const s = box([0, 0, 0], d);
      // three placements: rotate by 90 degrees about z (twice, 4 turns of 90 deg overall is the identity up to noise), then shift
      const rot = (p: V3, a: number): V3 => [p[0] * Math.cos(a) - p[1] * Math.sin(a), p[0] * Math.sin(a) + p[1] * Math.cos(a), p[2]];
      const turns = rnd(4);
      const placed = mapSolid(s, (p) => { let q = rot(p, (Math.PI / 2) * turns); q = rot(q, 0); return [q[0] + lo[0] * 0, q[1], q[2]]; });
      const moved = mapSolid(placed, (p) => [p[0] + lo[0], p[1] + lo[1], p[2] + lo[2]]);
      // nominal: the exact rotated box
      const ext = turns % 2 === 0 ? [d[0], d[1]] : [d[1], d[0]];
      const nx0 = turns === 0 ? 0 : turns === 1 ? -d[1] : turns === 2 ? -d[0] : 0;
      const ny0 = turns === 0 ? 0 : turns === 1 ? 0 : turns === 2 ? -d[1] : -d[0];
      const nb = [lo[0] + nx0, lo[1] + ny0, lo[2], lo[0] + nx0 + ext[0]!, lo[1] + ny0 + ext[1]!, lo[2] + d[2]].map((v) => Math.round(v * 200) / 200).map(um);
      nominal.push(uidOfBoxUm(10, nb));
      solids.push(moved);
    }
    const b = build(solids);
    expect(await uidsOf(b)).toEqual(nominal);
  });
});

describe('far from the origin and the origin shift (A7, A9)', () => {
  const solids = [box([500000.115, 4200000.005, 12.5], [500000.415, 4200006.005, 12.75]), box([500001.115, 4200000.005, 12.5], [500001.415, 4200006.005, 12.75])];
  it('+500 km east and +4,200 km north keep the cells and do not merge elements', async () => {
    const b = build(solids, [500000, 4200000, 0]);
    const u = await uidsOf(b, [500000, 4200000, 0]);
    expect(u[0]).toBe('XR1-40H14KS3ESZ7S');
    expect(new Set(u).size).toBe(2);
  });
  it('any origin shift gives the same ids', async () => {
    const ref = await uidsOf(build(solids, [500000, 4200000, 0]), [500000, 4200000, 0]);
    for (const sh of [[500000.3, 4200000.7, 3], [499990, 4199990, -20], [500001, 4200006, 12.6]] as V3[]) {
      expect(await uidsOf(build(solids, sh), sh)).toEqual(ref);
    }
  });
  it('the load order of federated files changes no id', async () => {
    const a = build([box([0, 0, 0], [0.3, 0.3, 3])], [0, 0, 0], [{ gid: 'A', file: 'a.ifc' }]);
    const bb = build([box([0, 0, 0], [0.3, 0.3, 3])], [0, 0, 0], [{ gid: 'B', file: 'b.ifc' }]);
    const run = async (files: string[], order: Array<typeof a>): Promise<Record<string, string>> => {
      const out: Record<string, string> = {};
      for (const o of order) {
        const c = await computeIdentities({ mesh: o.mesh, shift: [0, 0, 0], elements: o.elements, files, include: () => true }, 10);
        for (const r of c.records) out[`${files[r.source]}|${r.globalId}`] = r.uid;
      }
      return out;
    };
    expect(await run(['a.ifc', 'b.ifc'], [a, bb])).toEqual(await run(['b.ifc', 'a.ifc'], [bb, a]));
  });
});

describe('units (A8)', () => {
  it('a model written in mm, m and feet gives the same ids', async () => {
    // 1 ft = 304.8 mm exactly: a 2 ft x 1 ft x 10 ft column at (3 ft, 6 ft, 0)
    const asMetres = (u: number): ((v: number) => number) => (v) => v * u;
    const make = (toM: (v: number) => number, v: number[]): ReturnType<typeof build> => build([box(v.slice(0, 3).map(toM) as V3, v.slice(3).map(toM) as V3)]);
    const ft = make(asMetres(0.3048), [3, 6, 0, 5, 7, 10]);
    const mm = make(asMetres(0.001), [914.4, 1828.8, 0, 1524, 2133.6, 3048]);
    const m = make(asMetres(1), [0.9144, 1.8288, 0, 1.524, 2.1336, 3.048]);
    const [a, b, c] = [await uidsOf(ft), await uidsOf(mm), await uidsOf(m)];
    expect(a).toEqual(b);
    expect(b).toEqual(c);
  });
});

describe('moves and the resolution (A10, A11)', () => {
  const base = (): V3[][] => [[[0, 0, 0], [0.3, 0.3, 3]], [[2, 0, 0], [2.3, 0.3, 3]], [[4, 0, 0], [4.3, 0.3, 3]]];
  const at = (d: number): ReturnType<typeof build> => build(base().map(([lo, hi], i) => (i === 1 ? box([lo![0]! + d, lo![1]!, lo![2]!], [hi![0]! + d, hi![1]!, hi![2]!]) : box(lo!, hi!))));
  it('20 mm changes one id and no other; 0.2 um changes none', async () => {
    const ref = await uidsOf(at(0));
    const moved = await uidsOf(at(0.02));
    expect(moved[1]).not.toBe(ref[1]);
    expect([moved[0], moved[2]]).toEqual([ref[0], ref[2]]);
    expect(await uidsOf(at(0.0000002))).toEqual(ref);
  });
  it('a different resolution changes every id', async () => {
    const a = await uidsOf(at(0), [0, 0, 0], 10), b = await uidsOf(at(0), [0, 0, 0], 5);
    a.forEach((u, i) => expect(u).not.toBe(b[i]));
  });
});

describe('the discriminator (A13, A14, A16)', () => {
  const inp = (gid: string, s: ReturnType<typeof box>, source = 0): IdentityInput => {
    const b = build([s]);
    const m = measureElement(b.mesh, 0, [0, 0, 0], true)!;
    return { source, globalId: gid, ifcClass: 'IfcColumn', boxUm: m.boxUm, facts: m.facts };
  };
  const square = (): ReturnType<typeof box> => box([0, 0, 0], [0.3, 0.3, 3]);
  const round = (): ReturnType<typeof box> => prism(0.15, 0.15, 0.15, 0, 3, 24);

  it('one element in its box keeps the bare id', () => {
    const r = assignIdentities([inp('A', square())], 10).records[0]!;
    expect(r.uid).toBe(r.baseUid);
    expect(r.uid).toMatch(/^XR1-[0-9A-HJKMNP-TV-Z]{13}$/);
  });
  it('two different columns in one box both carry <Uid>-<D>, and the bare id is absent', () => {
    const { records } = assignIdentities([inp('A', square()), inp('B', round())], 10);
    expect(records[0]!.baseUid).toBe(records[1]!.baseUid);
    for (const r of records) expect(r.uid).toMatch(new RegExp(`^${r.baseUid}-[0-9A-Z]{4}$`));
    expect(records[0]!.uid).not.toBe(records[1]!.uid);
    expect(records.map((r) => r.uid)).not.toContain(records[0]!.baseUid);
  });
  it('adding a third member does not change the first two', () => {
    const two = assignIdentities([inp('A', square()), inp('B', round())], 10).records.map((r) => r.uid);
    // an L-shaped third element in the same box: an open sheet (different shape key)
    const third = inp('C', { pos: [0, 0, 0, 0.3, 0, 0, 0.3, 0.3, 3, 0, 0.3, 3], idx: [0, 1, 2, 0, 2, 3] });
    const three = assignIdentities([inp('A', square()), inp('B', round()), third], 10).records.map((r) => r.uid);
    expect(three.slice(0, 2)).toEqual(two);
    expect(new Set(three).size).toBe(3);
  });
  it('byte-identical copies: -2 on the higher GlobalId, DuplicateOf set, and a warning', () => {
    const { records, warnings } = assignIdentities([inp('ZZZ', square()), inp('AAA', square())], 10);
    const [z, a] = records;
    expect(a!.duplicateOf).toBe('');
    expect(z!.uid).toBe(`${a!.uid}-2`);
    expect(z!.duplicateOf).toBe(a!.uid);
    expect(warnings.some((w) => w.kind === 'duplicate' && w.globalId === 'ZZZ')).toBe(true);
    const three = assignIdentities([inp('C', square()), inp('A', square()), inp('B', square())], 10).records;
    expect(three.find((r) => r.globalId === 'B')!.uid.endsWith('-2')).toBe(true);
    expect(three.find((r) => r.globalId === 'C')!.uid.endsWith('-3')).toBe(true);
  });
  it('the same box in two federated files is not a duplicate', () => {
    const { records, warnings } = assignIdentities([inp('A', square(), 0), inp('B', square(), 1)], 10);
    expect(records[0]!.uid).toBe(records[1]!.uid);
    expect(warnings.filter((w) => w.kind === 'duplicate')).toHaveLength(0);
  });
  it('crossing diagonals with the same box get different discriminators (A16)', async () => {
    const diag = (s: number): ReturnType<typeof box> => {
      const pts = (z: number): number[] => [0, s > 0 ? 0 : 1, z, 1, s > 0 ? 1 : 0, z, 1.05, s > 0 ? 1 : 0, z, 0.05, s > 0 ? 0 : 1, z];
      return { pos: [...pts(0), ...pts(0.2)], idx: [0, 2, 1, 0, 3, 2, 4, 5, 6, 4, 6, 7, 0, 1, 5, 0, 5, 4, 1, 2, 6, 1, 6, 5, 2, 3, 7, 2, 7, 6, 3, 0, 4, 3, 4, 7] };
    };
    const { records } = assignIdentities([inp('A', diag(1)), inp('B', diag(-1))], 10);
    expect(records[0]!.baseUid).toBe(records[1]!.baseUid);
    expect(records[0]!.uid).not.toBe(records[1]!.uid);
  });
});

describe('leaves only (A15) and a forced collision (A18)', () => {
  it('aggregate parents, empty elements and the unfiltered get no id; no false duplicate', async () => {
    const b = build([box([0, 0, 0], [1, 1, 1]), box([0, 0, 0], [1, 1, 1]), box([5, 5, 0], [6, 6, 1])], [0, 0, 0], [{ gid: 'PARENT' }, { gid: 'PART' }, { gid: 'OTHER', cls: 'IfcWall' }]);
    (b.mesh.ranges as Array<{ start: number; count: number }>)[2] = { start: 0, count: 0 };
    const c = await computeIdentities({
      mesh: b.mesh, shift: [0, 0, 0], elements: b.elements, files: ['a.ifc'], include: () => true, aggregateParents: new Map([['a.ifc', new Set(['PARENT'])]]),
    }, 10);
    expect(c.records.map((r) => r.globalId)).toEqual(['PART']);
    expect(c.skipped.map((s) => `${s.globalId}:${s.reason}`)).toEqual(['PARENT:aggregate', 'OTHER:no-geometry']);
    expect(c.warnings.filter((w) => w.kind === 'duplicate')).toHaveLength(0);
    expect(c.records[0]!.uid).toBe(c.records[0]!.baseUid);
  });
  it('two different cell boxes with one Uid stop the export', () => {
    const mk = (g: string, hi: number): IdentityInput => ({ source: 0, globalId: g, ifcClass: 'IfcColumn', boxUm: [0, 0, 0, hi, hi, 1_000_000], facts: { closed: true, volume: 1, area: 6, centroid: [0.5, 0.5, 0.5], signs: '000' } });
    const clash = (): string => 'a'.repeat(64);
    expect(() => assignIdentities([mk('A', 300_000), mk('B', 900_000)], 10, clash)).toThrow(UidCollisionError);
    expect(() => assignIdentities([mk('A', 300_000), mk('B', 900_000)], 10)).not.toThrow();
  });
});

describe('performance and scaling (G3)', () => {
  it('5,000 boxes: measure and assign well inside the limit', async () => {
    const solids = Array.from({ length: 5000 }, (_, i) => box([(i % 100) * 2, Math.floor(i / 100) * 2, 0], [(i % 100) * 2 + 0.3, Math.floor(i / 100) * 2 + 0.3, 3]));
    const b = build(solids);
    const t0 = performance.now();
    const c = await computeIdentities({ mesh: b.mesh, shift: [0, 0, 0], elements: b.elements, files: ['a.ifc'], include: () => true }, 10);
    const ms = performance.now() - t0;
    expect(c.records).toHaveLength(5000);
    expect(new Set(c.records.map((r) => r.uid)).size).toBe(5000);
    expect(ms).toBeLessThan(2000);
  });
});
