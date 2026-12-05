import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { P1_PROVIDERS, chooseForRole, compute, computeSteps, detectProfile, registerFileProviders } from '../src/partition/compute';
import type { FileSchemeProviders } from '../src/partition/compute';
import { createLocator, locate } from '../src/partition/locate';
import { issuePath, locationLabel, pathText } from '../src/partition/path';
import { parseStored, safeTagPattern, serializeStored, toStored } from '../src/partition/store';
import { DEFAULT_PARTITION_PARAMS as P, PARTITION_SCHEMA } from '../src/partition/types';
import type { PartitionInput, PartitionScheme, StoredPartitions } from '../src/partition/types';
import { makePlantItems, rng, toInput } from './partition-synth';
import type { Item } from './partition-synth';

// the core tests run without file schemes unless a test passes its own providers; the real P1 readers are tested on the fixtures
beforeAll(() => registerFileProviders({}));
afterAll(() => registerFileProviders(P1_PROVIDERS));

/** A stub file scheme: cells by a function of the element index. */
function stub(kind: PartitionScheme['kind'], id: string, input: PartitionInput, names: string[], pick: (i: number) => number, elevations?: number[]): PartitionScheme {
  const cellOf = Int32Array.from({ length: input.globalIds.length }, (_x, i) => pick(i));
  return {
    id, kind, role: kind === 'storey' ? 'part' : kind === 'facility' ? 'unit' : 'cell', origin: 'file', label: id, exclusive: true, inPath: false, coverage: 0, cellOf,
    cells: names.map((n, k) => ({ key: `g${k}`, name: n, naming: 'file' as const, count: 0, ...(elevations ? { elevation: elevations[k]! } : {}) })),
  };
}
const providers = (f: (input: PartitionInput) => PartitionScheme[]): FileSchemeProviders => ({ spatial: (input) => ({ schemes: f(input), skipped: [] }) });

const plant = (elements = 3000, o = {}) => toInput(makePlantItems({ elements, cols: 2, rows: 2, rack: true, ...o }));
const keysByGid = (res: ReturnType<typeof compute>, input: PartitionInput, scheme: string): Map<string, string> => {
  const s = res.set.schemes.find((x) => x.id === scheme)!;
  return new Map(input.globalIds.map((g, i) => [g, s.cellOf[i]! >= 0 ? s.cells[s.cellOf[i]!]!.key : '-'] as const));
};

describe('compute', () => {
  it('derives tag prefix (suggested, not in the path), unit clusters and deck bands for a plant', () => {
    const input = plant();
    const res = compute(input, P);
    expect(res.set.profile).toBe('plant');
    const ids = res.set.schemes.map((s) => s.id);
    expect(ids).toEqual(['tagPrefix', 'xyCluster', 'elevationBand']);
    const tag = res.set.schemes[0]!;
    expect(tag.inPath).toBe(false); // not confirmed
    expect(res.extras.tagSuggestion?.id).toBe('seg0');
    expect(res.extras.tagSuggestion!.score).toBeGreaterThan(0.5);
    const xy = res.set.schemes[1]!;
    const band = res.set.schemes[2]!;
    expect(xy.inPath).toBe(true);
    expect(band.inPath).toBe(true);
    expect(xy.cells.filter((c) => !c.retired).length).toBe(4 + 1); // four units and Interconnecting (the rack)
    expect(xy.cells.some((c) => c.key === 'interconnecting')).toBe(true);
    expect(xy.cells.find((c) => c.naming === 'tag')).toBeDefined(); // named by the tag prefix of its members
    expect(res.extras.clusterCounts).toEqual({ half: 4, at: 4, twice: 4 });
    expect(band.cells.some((c) => c.parent?.scheme === 'xyCluster')).toBe(true);
    expect(res.report.perScheme.map((s) => s.id)).toEqual(ids);
  });

  it('a confirmed tag pattern puts the tag prefix in the path as the unit', () => {
    const input = plant();
    const s = compute(input, P).extras.tagSuggestion!;
    const res = compute(input, { ...P, tagPattern: s.pattern });
    const tag = res.set.schemes.find((x) => x.id === 'tagPrefix')!;
    expect(tag.inPath).toBe(true);
    expect(res.set.schemes.find((x) => x.id === 'xyCluster')!.inPath).toBe(false);
    expect(res.set.tagRule).toBe(s.pattern);
    expect(res.stored.params.tagPattern).toBe(s.pattern);
  });

  it('file schemes: a file unit scheme with 80 % coverage switches the derived unit schemes off', () => {
    const input = plant();
    const full = providers((i) => [stub('facility', 'facility', i, ['A', 'B'], (k) => k % 2)]);
    const res = compute(input, P, { providers: full });
    expect(res.set.schemes.map((s) => s.id)).toEqual(['facility', 'elevationBand']);
    expect(res.set.schemes[0]!.inPath).toBe(true);
    expect(res.set.schemes[0]!.coverage).toBe(1);
    expect(res.set.schemes[0]!.cells.map((c) => c.count)).toEqual([Math.ceil(input.globalIds.length / 2), Math.floor(input.globalIds.length / 2)]);
    const partial = providers((i) => [stub('facility', 'facility', i, ['A'], (k) => (k < i.globalIds.length * 0.3 ? 0 : -1))]);
    const res2 = compute(input, P, { providers: partial });
    expect(res2.set.schemes.map((s) => s.id)).toContain('xyCluster');
    expect(res2.set.schemes.find((s) => s.id === 'xyCluster')!.inPath).toBe(true); // better coverage than the 30 % file scheme
  });

  it('params.on turns a fallback on over a strong file scheme, and the kind takes the path in its role', () => {
    const input = plant();
    const strong = providers((i) => [stub('facility', 'facility', i, ['A', 'B'], (k) => k % 2), stub('storey', 'storey', i, ['L1', 'L2'], (k) => k % 2, [0, 6])]);
    const base = compute(input, P, { providers: strong });
    expect(base.set.schemes.map((x) => x.id)).toEqual(['facility', 'storey']);
    const on = compute(input, { ...P, on: ['xyCluster', 'elevationBand'] }, { providers: strong });
    expect(on.set.schemes.map((x) => x.id)).toEqual(expect.arrayContaining(['facility', 'storey', 'xyCluster', 'elevationBand']));
    expect(on.set.schemes.filter((x) => x.inPath).map((x) => x.id).sort()).toEqual(['elevationBand', 'xyCluster']);
    expect(on.stored.params.on).toEqual(['xyCluster', 'elevationBand']);
    // an unconfirmed tag suggestion is used when the tag prefix is turned on
    const tagOn = compute(input, { ...P, on: ['tagPrefix'] }, { providers: strong });
    expect(tagOn.set.schemes.find((x) => x.id === 'tagPrefix')?.inPath).toBe(true);
    expect(tagOn.set.schemes.some((x) => x.id === 'xyCluster')).toBe(false);
    // off wins over on
    expect(compute(input, { ...P, on: ['xyCluster'], off: ['xyCluster'] }, { providers: strong }).set.schemes.some((x) => x.id === 'xyCluster')).toBe(false);
  });

  it('a storey scheme covering 80 % keeps the elevation bands out; a weak one does not', () => {
    const input = plant();
    const strong = providers((i) => [stub('storey', 'storey', i, ['L1', 'L2'], (k) => k % 2, [0, 6])]);
    expect(compute(input, P, { providers: strong }).set.schemes.map((s) => s.id)).not.toContain('elevationBand');
    const weak = providers((i) => [stub('storey', 'storey', i, ['L1'], (k) => (k % 5 === 0 ? 0 : -1), [0])]);
    const r = compute(input, P, { providers: weak });
    expect(r.set.schemes.find((s) => s.id === 'elevationBand')!.inPath).toBe(true);
  });

  it('off kinds are skipped with a reason; empty models give an empty set', () => {
    const r = compute(plant(), { ...P, off: ['xyCluster', 'elevationBand', 'tagPrefix'] });
    expect(r.set.schemes).toEqual([]);
    expect(r.set.skipped.map((s) => s.reason)).toEqual(['turned off', 'turned off', 'turned off']);
    const e = compute(toInput([]), P);
    expect(e.set.schemes).toEqual([]);
    expect(e.set.profile).toBe('plant');
  });

  it('detects building, linear and plant profiles; the user can set it', () => {
    const items: Item[] = [];
    for (let k = 0; k < 20; k++) items.push({ gid: `g${k}`, cls: 'IfcWall', box: [k, 0, 0, k + 1, 1, 3] });
    const input = toInput(items);
    const spatial = { nodes: [{ guid: 's1', ifcClass: 'IfcBuildingStorey', name: 'L1', parent: -1 }, { guid: 's2', ifcClass: 'IfcBuildingStorey', name: 'L2', parent: -1 }], containers: new Map(items.map((it, k) => [it.gid, { node: k % 2, how: 'contained' as const }])), grids: [], alignments: [], groups: [] };
    expect(detectProfile({ ...input, spatial }, P)).toBe('building');
    expect(detectProfile(input, P)).toBe('plant');
    const long = toInput([{ gid: 'a', cls: 'IfcBeam', box: [0, 0, 0, 10, 10, 1] }, { gid: 'b', cls: 'IfcBeam', box: [990, 0, 0, 1000, 10, 1] }]);
    const al = { guid: 'al', name: 'A', startStation: 0, points: [0, 5, 0, 1000, 5, 0] };
    expect(detectProfile({ ...long, spatial: { nodes: [], containers: new Map(), grids: [], groups: [], alignments: [al] } }, P)).toBe('linear');
    expect(detectProfile(long, P)).toBe('plant');
    expect(detectProfile(long, { ...P, profile: 'building' })).toBe('building');
  });

  it('a plant is recognised by what it holds, whatever the file says of buildings and storeys', () => {
    const box = (k: number): Item['box'] => [k * 3, 0, 0, k * 3 + 1, 1, 2];
    const mk = (spec: Array<[string, number]>): PartitionInput => { const items: Item[] = []; for (const [cls, n] of spec) for (let k = 0; k < n; k++) items.push({ gid: `${cls}${k}`, cls, box: box(items.length) }); return toInput(items); };
    const storeys = [{ id: 0, name: 'Grade', elevation: 0 }, { id: 1, name: 'Deck', elevation: 4 }];
    const inStoreys = (i: PartitionInput): PartitionInput => ({ ...i, storeys, storeyOf: new Int32Array(i.globalIds.length).fill(0) });
    // pumps, vessels and pipes in storeys of a file with one building: still a plant; with a control room's walls in it
    const plantInBuilding = inStoreys(mk([['IfcPump', 6], ['IfcTank', 7], ['IfcPipeSegment', 60], ['IfcPipeFitting', 60], ['IfcValve', 10], ['IfcColumn', 40], ['IfcWall', 9], ['IfcDoor', 3], ['IfcWindow', 5]]));
    expect(detectProfile(plantInBuilding, P)).toBe('plant');
    // a hospital wing with pipes and ducts: a building (pipes are not a fifth of it, there is no equipment)
    const building = inStoreys(mk([['IfcWall', 60], ['IfcSlab', 20], ['IfcDoor', 30], ['IfcWindow', 30], ['IfcPipeSegment', 40], ['IfcDuctSegment', 60], ['IfcBeam', 40]]));
    expect(detectProfile(building, P)).toBe('building');
    // a shell with its services, and a single storey: a building
    expect(detectProfile(inStoreys(mk([['IfcWall', 4], ['IfcSlab', 3], ['IfcFurniture', 1]])), P)).toBe('building');
    // pipes only (a sewer, a plumbing run), no storey: the profile of the rest
    expect(detectProfile(mk([['IfcPipeSegment', 24], ['IfcDistributionChamberElement', 2]]), P)).toBe('plant');
    // the user's choice wins
    expect(detectProfile(plantInBuilding, { ...P, profile: 'building' })).toBe('building');
  });

  it('chooseForRole: strong file scheme by profile rank, else best coverage', () => {
    const input = plant(200);
    const a = stub('gridBay', 'gridBay:1', input, ['x'], () => 0);
    const b = stub('space', 'space', input, ['y'], () => 0);
    a.coverage = 1; b.coverage = 1;
    expect(chooseForRole([a, b], 'cell', 'plant')!.id).toBe('gridBay:1');
    expect(chooseForRole([a, b], 'cell', 'building')!.id).toBe('space');
    a.coverage = 0.5; b.coverage = 0.6;
    expect(chooseForRole([a, b], 'cell', 'plant')!.id).toBe('space');
    expect(chooseForRole([], 'cell', 'plant')).toBeNull();
  });

  it('slices: yields several times on 20,000 elements and gives the same result as compute', () => {
    const input = toInput(makePlantItems({ elements: 20000, cols: 2, rows: 2, rack: true }));
    const g = computeSteps(input, P);
    let yields = 0;
    for (;;) { const r = g.next(); if (r.done) { expect(r.value.set.hash).toBe(compute(input, P).set.hash); break; } yields++; }
    expect(yields).toBeGreaterThan(8);
  });
});

describe('determinism and stability', () => {
  it('shuffled input order gives the same keys and the same hash', () => {
    const items = makePlantItems({ elements: 3000, cols: 2, rows: 2, rack: true });
    const a = toInput(items);
    const r = rng(11);
    const shuffled = [...items].sort(() => r() - 0.5);
    const b = toInput(shuffled);
    const ra = compute(a, P);
    const rb = compute(b, P);
    for (const id of ['tagPrefix', 'xyCluster', 'elevationBand']) {
      const ma = keysByGid(ra, a, id);
      const mb = keysByGid(rb, b, id);
      expect([...ma.entries()].sort()).toEqual([...mb.entries()].sort());
    }
    expect(ra.set.hash).toBe(rb.set.hash);
    expect(compute(a, P).set.hash).toBe(ra.set.hash);
    expect(ra.set.hash).toMatch(/^[0-9a-f]{64}$/);
  });

  it('remove 10 %, add 10 %, split one cluster: keys follow section 4.7', () => {
    const items = makePlantItems({ elements: 3000, cols: 2, rows: 2, rack: true });
    const input = toInput(items);
    const first = compute(input, P);
    const before = keysByGid(first, input, 'xyCluster');
    const bandBefore = keysByGid(first, input, 'elevationBand');
    const r = rng(21);
    const kept = items.filter((it) => it.cls === 'IfcSlab' || r() > 0.1);
    const added: Item[] = [];
    for (let k = 0; k < 300; k++) { const x = 1 + r() * 46; const y = 1 + r() * 46; added.push({ gid: `NEW${k}`.padEnd(22, 'x'), cls: 'IfcPump', box: [x + (k % 2) * 100, y, 0, x + 1 + (k % 2) * 100, y + 1, 1] }); }
    const next = toInput([...kept, ...added]);
    const second = compute(next, P, { prior: first.stored });
    const after = keysByGid(second, next, 'xyCluster');
    let same = 0; let both = 0;
    for (const [g, k] of before) { const a = after.get(g); if (a === undefined) continue; both++; if (a === k) same++; }
    expect(same).toBe(both);
    const bandAfter = keysByGid(second, next, 'elevationBand');
    for (const [g, k] of bandBefore) { const a = bandAfter.get(g); if (a !== undefined) expect(a).toBe(k); }
    const rep = second.report.perScheme.find((s) => s.id === 'xyCluster')!;
    expect(rep.added).toBe(0);
    expect(rep.retired).toBe(0);

    // split: the part of unit 0 that is right of x = 30 moves 40 m away; the larger part keeps its key
    const moved = items.map((it) => (it.box[0] >= 30 && it.box[0] < 50 && it.box[1] < 50 && it.cls !== 'IfcSlab' ? { ...it, box: [it.box[0] + 40, it.box[1], it.box[2], it.box[3] + 40, it.box[4], it.box[5]] as Item['box'] } : it));
    const si = toInput(moved);
    const third = compute(si, P, { prior: first.stored });
    const xyS = third.set.schemes.find((s) => s.id === 'xyCluster')!;
    const firstXy = first.set.schemes.find((s) => s.id === 'xyCluster')!;
    expect(xyS.cells.filter((c) => !c.retired).length).toBeGreaterThan(firstXy.cells.filter((c) => !c.retired).length);
    const nextNo = first.nextNumber.xyCluster!;
    const newKeys = xyS.cells.filter((c) => !c.retired && /^\d+$/.test(c.key) && Number(c.key) >= nextNo);
    expect(newKeys.length).toBeGreaterThan(0);
    expect(third.nextNumber.xyCluster).toBeGreaterThan(nextNo);
  });

  it('manual overrides are applied after every run and survive in the stored file', () => {
    const input = plant();
    const first = compute(input, P);
    const xy = first.set.schemes.find((s) => s.id === 'xyCluster')!;
    const victim = input.globalIds[0]!;
    const other = xy.cells.find((c) => c.key !== xy.cells[xy.cellOf[0]!]!.key && c.key !== 'interconnecting')!;
    const prior: StoredPartitions = { ...first.stored, overrides: { [victim]: { xyCluster: other.key } } };
    const second = compute(input, P, { prior });
    const s2 = second.set.schemes.find((s) => s.id === 'xyCluster')!;
    expect(s2.cells[s2.cellOf[0]!]!.key).toBe(other.key);
    expect(second.stored.overrides).toEqual({ [victim]: { xyCluster: other.key } });
    const loc = createLocator(second.set, input, { overrides: prior.overrides });
    expect(loc.entries({ globalId: victim }).find((e) => e.scheme === 'xyCluster')!.how).toBe('manual');
  });
});

describe('locate and path', () => {
  const input = plant();
  const res = compute(input, P);
  const loc = createLocator(res.set, input);
  const xy = res.set.schemes.find((s) => s.id === 'xyCluster')!;

  it('an element gets unit and part from its cells, in role order', () => {
    const e = loc.entries({ globalId: input.globalIds[5]! });
    expect(e.map((x) => x.kind)).toEqual(['xyCluster', 'elevationBand']);
    expect(e.every((x) => x.how === 'geometry')).toBe(true);
    expect(loc.path({ globalId: input.globalIds[5]! }).text).toContain(' › EL ');
  });
  it('a point gets the band by z and the cluster by the nearest bounds within the gap', () => {
    const unit0 = xy.cells.find((c) => c.box && c.box[0] < 5 && c.box[1] < 5)!;
    const e = loc.entries({ point: [20, 20, 8.1] });
    expect(e[0]!.key).toBe(unit0.key);
    expect(e[0]!.how).toBe('point');
    expect(e[1]!.name).toBe('EL +8.0');
    // 4 m outside the unit is within the gap of 6 m; 60 m outside is not
    expect(loc.entries({ point: [-4, 20, 8] }).some((x) => x.kind === 'xyCluster')).toBe(true);
    expect(loc.entries({ point: [-60, 20, 8] }).some((x) => x.kind === 'xyCluster')).toBe(false);
    // below the lowest deck gives the lowest, as the level rule says
    expect(loc.entries({ point: [20, 20, -5] })[1]!.name).toMatch(/^EL /);
  });
  it('the tag gives the unit for an issue with no anchor, only when the tag prefix is in the path', () => {
    const sug = res.extras.tagSuggestion!;
    const conf = compute(input, { ...P, tagPattern: sug.pattern });
    const l = createLocator(conf.set, input);
    const e = l.entries({ tag: '20-P-101' });
    expect(e).toEqual([expect.objectContaining({ kind: 'tagPrefix', key: '20', how: 'tag' })]);
    expect(loc.entries({ tag: '20-P-101' })).toEqual([]);
    expect(locate(conf.set, input, { tag: '20-P-101' }).text).toBe('20');
  });
  it('unknown ids and empty queries give an empty path', () => {
    expect(loc.entries({ globalId: 'nope' })).toEqual([]);
    expect(loc.entries({}).length).toBe(0);
    expect(loc.indexOf(input.globalIds[3]!)).toBe(3);
  });
  it('path text: level is the part entry, one entry per role, facets never', () => {
    const e = loc.entries({ globalId: input.globalIds[5]! });
    const p = issuePath('Level 2', { entries: e });
    expect(p.entries.map((x) => x.kind)).toEqual(['xyCluster', 'storey']);
    expect(p.text).toBe(`${e[0]!.name} › Level 2`);
    expect(issuePath(undefined, { entries: e }).text).toBe(pathText(e));
    expect(issuePath('L1', undefined).text).toBe('L1');
    const facet = { scheme: 'zone', kind: 'zone' as const, name: 'Z', how: 'file' as const };
    expect(issuePath(undefined, { entries: [facet, ...e, { ...e[0]! }] }).entries.length).toBe(2);
    expect(locationLabel(issuePath('L1', undefined))).toBe('Location=L1');
    expect(locationLabel(issuePath(undefined, undefined))).toBeNull();
  });
});

describe('stored partitions', () => {
  const input = plant();
  const res = compute(input, P);

  it('round trips through JSON and recomputes the same keys', () => {
    const text = serializeStored(res.stored);
    expect(text.length).toBeLessThan(60_000);
    const back = parseStored(text);
    expect(back.problems).toEqual([]);
    expect(back.value!.schema).toBe(PARTITION_SCHEMA);
    expect(back.value!.schemes.map((s) => s.id)).toEqual(res.stored.schemes.map((s) => s.id));
    const again = compute(input, P, { prior: back.value });
    expect(again.set.hash).toBe(res.set.hash);
    expect(again.report.perScheme.every((s) => s.added === 0 && s.retired === 0)).toBe(true);
  });
  it('stores derived cells and user renames only, with no per-element arrays', () => {
    const s = res.stored.schemes[0]! as unknown as Record<string, unknown>;
    expect('cellOf' in s).toBe(false);
    const fileScheme: PartitionScheme = { ...stub('storey', 'storey', input, ['A', 'B'], () => 0, [0, 3]), coverage: 1 };
    fileScheme.cells[1] = { ...fileScheme.cells[1]!, name: 'Mine', naming: 'user' };
    const st = toStored({ ...res.set, schemes: [fileScheme] }, {});
    expect(st.schemes[0]!.cells.map((c) => c.name)).toEqual(['Mine']);
  });
  it('is tolerant: bad JSON, other schema, broken schemes and cells, odd params', () => {
    expect(parseStored('{nope').value).toBeNull();
    expect(parseStored('[]').value).toBeNull();
    expect(parseStored({ schema: 'xray-partitions/9', modelSetId: 'x' }).problems[0]).toMatch(/unknown partitions schema/);
    expect(parseStored({ schema: PARTITION_SCHEMA }).value).toBeNull();
    const r = parseStored({
      schema: PARTITION_SCHEMA, modelSetId: 'm', profile: 'weird',
      params: { clusterGap: -5, tagPattern: 'x'.repeat(300), off: ['xyCluster', 'bogus'], profile: 'linear' },
      schemes: [{ id: 'xyCluster', kind: 'xyCluster', cells: [{ key: '1', name: 'A', count: 'x', sketch: ['zz'] }, { name: 'no key' }, { key: '1', name: 'dup' }] }, { id: 5 }, 'junk'],
      nextNumber: { xyCluster: 3, bad: -1 }, overrides: { g1: { xyCluster: '1', x: 5 } }, extra: 1,
    });
    expect(r.value!.profile).toBe('plant');
    expect(r.value!.params.clusterGap).toBe(0.5);
    expect(r.value!.params.tagPattern!.length).toBe(200);
    expect(r.value!.params.off).toEqual(['xyCluster']);
    expect(r.value!.params.profile).toBe('linear');
    expect(r.value!.schemes.length).toBe(1);
    expect(r.value!.schemes[0]!.cells).toEqual([{ key: '1', name: 'A', naming: 'auto', count: 0 }]);
    expect(r.value!.nextNumber).toEqual({ xyCluster: 3 });
    expect(r.value!.overrides).toEqual({ g1: { xyCluster: '1' } });
    expect(r.problems.length).toBe(2);
  });
  it('the tag pattern is cut to 200 characters and dropped when it looks like a secret name', () => {
    expect(safeTagPattern('^(?<unit>\\d+)')).toBe('^(?<unit>\\d+)');
    expect(safeTagPattern('^(?<unit>token\\d+)')).toBeNull();
    expect(safeTagPattern('a'.repeat(500))!.length).toBe(200);
    expect(safeTagPattern('')).toBeNull();
  });
  it('caps the stored cells at 2000, smallest bay cells first', () => {
    const many: PartitionScheme = { ...stub('gridBay' as never, 'gridBay:1', input, Array.from({ length: 2500 }, (_x, i) => `c${i}`), () => 0), role: 'cell', coverage: 1 };
    many.cells = many.cells.map((c, i) => ({ ...c, key: `k${i}`, naming: 'user' as const, count: i }));
    const st = toStored({ ...res.set, schemes: [many] }, {});
    expect(st.schemes[0]!.cells.length).toBe(2000);
    expect(st.schemes[0]!.cells[0]!.count).toBe(500);
  });
});
