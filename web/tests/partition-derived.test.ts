import { describe, expect, it } from 'vitest';
import { bandName, elevationBands, findPeaks, isDeckCandidate } from '../src/partition/elevationBands';
import { assignKeys, compareKeys, fnvTable, jaccardEstimate, memberHashOf, sketchOf } from '../src/partition/stableKeys';
import { applyTagRule, inferTagPrefix, sameSplit, tagOf, tokensOf } from '../src/partition/tagPrefix';
import { DEFAULT_PARTITION_PARAMS as P } from '../src/partition/types';
import type { PartitionParams } from '../src/partition/types';
import { INTERCONNECTING_KEY, SITE_KEY, xyClustersSteps } from '../src/partition/xyClusters';
import { runSync } from '../src/partition/tagPrefix';
import { gidOf, rng, toInput } from './partition-synth';
import type { Item } from './partition-synth';

const xy = (input: ReturnType<typeof toInput>, p: Partial<PartitionParams> = {}) => runSync(xyClustersSteps(input, { ...P, ...p }));

/** A block of compact seed columns on a 2 m pitch. */
function block(r: () => number, x0: number, y0: number, w: number, h: number, extra: Partial<Item> = {}): Item[] {
  const out: Item[] = [];
  for (let x = x0; x < x0 + w; x += 2) for (let y = y0; y < y0 + h; y += 2) out.push({ gid: gidOf(r), cls: 'IfcColumn', box: [x, y, 0, x + 0.5, y + 0.5, 6], ...extra });
  return out;
}

describe('tag prefix', () => {
  const r = rng(3);
  const units = [[0, 0], [100, 0], [0, 100]] as const;
  function tagged(fmt: (u: number, k: number) => string): ReturnType<typeof toInput> {
    const items: Item[] = [];
    units.forEach(([x, y], u) => {
      block(r, x, y, 20, 20).forEach((it, k) => items.push({ ...it, tag: fmt(u, k) }));
    });
    return toInput(items);
  }
  it('reads tags and name-like tags', () => {
    const i = toInput([{ gid: 'a', cls: 'X', tag: ' 20-P-101 ', box: [0, 0, 0, 1, 1, 1] }, { gid: 'b', cls: 'X', name: 'P-2001A', box: [0, 0, 0, 1, 1, 1] }, { gid: 'c', cls: 'X', name: 'Pump house', box: [0, 0, 0, 1, 1, 1] }]);
    expect([0, 1, 2].map((k) => tagOf(i, k))).toEqual(['20-P-101', 'P-2001A', undefined]);
    expect(tokensOf('P-2001A')).toEqual(['P', '2001', 'A']);
    expect(tokensOf('1HLA10AP001')).toEqual(['1', 'HLA', '10', 'AP', '001']);
  });
  it('infers the unit segment of 20-P-101', () => {
    const input = tagged((u, k) => `${(u + 2) * 10}-${'PVCB'[k % 4]}-${100 + k}`);
    const t = inferTagPrefix(input, P);
    expect(t.suggestion?.id).toBe('seg0');
    expect(t.suggestion!.cells.map((c) => c.value).sort()).toEqual(['20', '30', '40']);
    expect(t.suggestion!.cells[0]!.examples.length).toBe(3);
    expect(t.unit!.confirmed).toBe(false);
    // the suggested pattern gives the same units when the user confirms it
    const confirmed = inferTagPrefix(input, { ...P, tagPattern: t.suggestion!.pattern });
    expect(confirmed.unit!.confirmed).toBe(true);
    for (let i = 0; i < input.globalIds.length; i++) expect(confirmed.unit!.names[confirmed.unit!.assign[i]!]).toBe(t.unit!.names[t.unit!.assign[i]!]);
  });
  it('infers the first digits of P-2001A, not the class letter', () => {
    const input = tagged((u, k) => `P-${(u + 2) * 10}${String(k % 90 + 10)}${'AB'[k % 2]}`);
    const t = inferTagPrefix(input, P);
    expect(t.suggestion?.id).toBe('num2');
    expect(t.suggestion!.cells.map((c) => c.value).sort()).toEqual(['20', '30', '40']);
    expect(applyTagRule(t.suggestion!.pattern, 'P-3015B').unit).toBe('30');
    expect(applyTagRule(t.suggestion!.pattern, 'P-2001A').unit).toBe('20');
  });
  it('finds the unit number in the equipment tags of a plant with seventy tag families (P-101A is unit 1)', () => {
    const rr = rng(11);
    const items: Item[] = [];
    // equipment in three units: pumps, exchangers and drums; unit 1, 2 and 3
    units.forEach(([x, y], u) => {
      for (let k = 0; k < 12; k++) items.push({ gid: gidOf(rr), cls: 'IfcPump', tag: `${'PEV'[k % 3]}-${u + 1}${String(k + 1).padStart(2, '0')}${'AB'[k % 2]}`, box: [x + k * 2, y, 0, x + k * 2 + 1, y + 1, 1] });
    });
    // what else carries a tag: 70 families of site and support tags spread over the whole site, line numbers, insulation, paving serials
    for (let f = 0; f < 70; f++) for (let k = 0; k < 6; k++) items.push({ gid: gidOf(rr), cls: 'IfcMember', tag: `${String.fromCharCode(65 + (f % 26))}${String.fromCharCode(65 + Math.floor(f / 26))}-${k + 1}`, box: [rr() * 130, rr() * 130, 0, 0.5 + rr() * 130, 0.5 + rr() * 130, 1] });
    for (let k = 0; k < 120; k++) items.push({ gid: gidOf(rr), cls: 'IfcPipeSegment', tag: `${[80, 100, 150][k % 3]}-PR-${1100 + (k % 40)}-A1A/S${k}`, box: [rr() * 130, rr() * 130, 0, 0.5 + rr() * 130, 0.5 + rr() * 130, 1] });
    for (let k = 0; k < 60; k++) items.push({ gid: gidOf(rr), cls: 'IfcSlab', tag: `PAV-0${k % 9 + 1}-${k}`, box: [rr() * 130, rr() * 130, 0, 5 + rr() * 130, 5 + rr() * 130, 0.2] });
    const input = toInput(items);
    const t = inferTagPrefix(input, P);
    expect(t.skipped).toBeNull();
    expect(t.suggestion?.id).toBe('eqnum');
    expect(t.suggestion!.cells.map((c) => c.value).sort()).toEqual(['1', '2', '3']);
    expect(t.suggestion!.cells.map((c) => c.count)).toEqual([12, 12, 12]);
    expect(applyTagRule(t.suggestion!.pattern, 'P-101A').unit).toBe('1');
    expect(applyTagRule(t.suggestion!.pattern, 'LIC-4001').unit).toBe('4');
    expect(applyTagRule(t.suggestion!.pattern, 'E-201/S1').unit).toBe('2');
    for (const no of ['150-PR-1101-A1A/S1', 'INS-150-PR-1101-A1A/E1', 'PAV-01-07', 'PS-001', 'CT-A-1']) expect(applyTagRule(t.suggestion!.pattern, no).unit, no).toBeUndefined();
    // the groups are the equipment of each unit, and the other tags have no unit
    const unitOf = (i: number) => (t.unit!.assign[i]! >= 0 ? t.unit!.names[t.unit!.assign[i]!] : undefined);
    expect([0, 12, 24].map(unitOf)).toEqual(['1', '2', '3']);
    expect(unitOf(40)).toBeUndefined();
    // without enough equipment tags there is no such candidate
    const few = toInput(items.slice(0, 5).concat(items.slice(36)));
    expect(inferTagPrefix(few, P).suggestion?.id).not.toBe('eqnum');
  });
  it('merges candidates that split almost the same way and prefers the shorter segment (unit 10 against 100)', () => {
    // seg1 reads 100, 200, 300 (and 10, 20, 30 for 3 % of the tags), num2 reads 10, 20, 30: one split, two spellings
    const input = tagged((u, k) => (k % 33 === 0 ? `P-${(u + 1) * 10}-${k}` : `P-${(u + 1) * 100}-${k}`));
    const t = inferTagPrefix(input, P);
    expect(t.skipped).toBeNull();
    expect(t.suggestion?.id).toBe('num2');
    expect(t.suggestion!.cells.map((c) => c.value).sort()).toEqual(['10', '20', '30']);
    expect(applyTagRule(t.suggestion!.pattern, 'P-300-4').unit).toBe('30');
  });
  it('sameSplit is true for relabelled splits and false for a refinement', () => {
    const a = Int32Array.from([0, 0, 1, 1, 2, 2]);
    expect(sameSplit(a, Int32Array.from([5, 5, 3, 3, 9, 9]))).toBe(true);
    expect(sameSplit(a, Int32Array.from([0, 1, 2, 3, 4, 5]))).toBe(false);
    expect(sameSplit(a, Int32Array.from([-1, -1, -1, -1, -1, -1]))).toBe(false);
  });
  it('handles KKS-like codes (plant digit, then system letters)', () => {
    const input = tagged((u, k) => `${u + 1}${['HLA', 'HLB', 'MAA', 'LCA'][k % 4]}${10 + (k % 40)}AP${String(k).padStart(3, '0')}`);
    const t = inferTagPrefix(input, P);
    expect(t.suggestion?.pattern).toContain('?<unit>');
    expect(t.suggestion!.cells.map((c) => c.value).sort()).toEqual(['1', '2', '3']);
  });
  it('skips when no part of the tags separates the site, and when under 20 % are tagged', () => {
    const rr = rng(9);
    const items = block(rr, 0, 0, 60, 60).map((it, k) => ({ ...it, tag: `${['A', 'B', 'C'][Math.floor(rr() * 3)]}-${['X', 'Y'][k % 2]}-${Math.floor(rr() * 900)}` }));
    expect(inferTagPrefix(toInput(items), P).skipped).toBe('no part of the tags separates the site');
    const few = items.map((it, k) => (k % 10 === 0 ? it : { ...it, tag: undefined }));
    expect(inferTagPrefix(toInput(few), P).skipped).toMatch(/fewer than 20/);
  });
  it('applies a configured pattern with unit and area groups; a bad pattern is skipped', () => {
    const input = tagged((u, k) => `U${u + 1}-A${k % 3}-${k}`);
    const t = inferTagPrefix(input, { ...P, tagPattern: '^U(?<unit>\\d)-A(?<area>\\d)' });
    expect(t.unit!.names).toEqual(['1', '2', '3']);
    expect(t.area!.names).toEqual(['0', '1', '2']);
    expect(inferTagPrefix(input, { ...P, tagPattern: '(' }).skipped).toMatch(/not a valid/);
    expect(inferTagPrefix(input, { ...P, tagPattern: '^Z(?<unit>\\d)' }).skipped).toMatch(/matches no tag/);
  });
});

describe('elevation bands', () => {
  const slabs = (r: () => number, ox: number, levels: number[], per = 12): Item[] => {
    const out: Item[] = [];
    for (const z of levels) for (let k = 0; k < per; k++) out.push({ gid: gidOf(r), cls: 'IfcSlab', box: [ox + k * 4, 0, z - 0.2, ox + k * 4 + 4, 4, z] });
    return out;
  };
  it('finds peaks, merges near ones, names them', () => {
    const r = findPeaks([4, 4.02, 4.5, 8, 8.01], [20, 20, 6, 30, 30], 1);
    expect(r.peaks.map((p) => Math.round(p.z))).toEqual([4, 8]);
    expect(findPeaks([4, 4.6], [20, 30], 1).peaks.length).toBe(1);
    expect(findPeaks([4, 4.6], [20, 30], 0.3).peaks.length).toBe(2);
    expect(bandName(12)).toBe('EL +12.0');
    expect(bandName(-1.25)).toBe('EL -1.3');
  });
  it('uses the highest deck at or below the lowest point plus 0.3 m', () => {
    const rr = rng(1);
    const items = [...slabs(rr, 0, [4, 8, 12]), { gid: 'low', cls: 'IfcPump', box: [1, 1, -1, 2, 2, 1] }, { gid: 'mid', cls: 'IfcPump', box: [1, 1, 4.2, 2, 2, 6] }, { gid: 'edge', cls: 'IfcPump', box: [1, 1, 7.8, 2, 2, 9] }, { gid: 'hi', cls: 'IfcPump', box: [1, 1, 12, 2, 2, 14] }] as Item[];
    const input = toInput(items);
    const res = elevationBands(input, P, null);
    expect(res.skipped).toBeNull();
    const name = (g: string) => res.drafts[res.assign[input.globalIds.indexOf(g)]!]!.name;
    expect(name('low')).toBe('EL +4.0');
    expect(name('mid')).toBe('EL +4.0');
    expect(name('edge')).toBe('EL +8.0');
    expect(name('hi')).toBe('EL +12.0');
    expect(isDeckCandidate(input, 0)).toBe(true);
    expect(isDeckCandidate(input, input.globalIds.indexOf('mid'))).toBe(false);
  });
  it('makes bands per unit when the unit has 30 candidates, whole-model bands otherwise', () => {
    const rr = rng(2);
    const a = slabs(rr, 0, [4, 8, 12]); // 36 candidates
    const b = slabs(rr, 200, [5, 9, 13]); // 36 candidates at other levels
    const c = slabs(rr, 400, [4, 8], 5); // 10 candidates: whole-model bands
    const items = [...a, ...b, ...c];
    const input = toInput(items);
    const cellOf = new Int32Array(items.length);
    items.forEach((_x, i) => { cellOf[i] = i < 36 ? 0 : i < 72 ? 1 : 2; });
    const res = elevationBands(input, P, { schemeId: 'xyCluster', cellOf, keys: ['1', '2', '3'] });
    expect(res.skipped).toBeNull();
    const own = res.drafts.filter((d) => d.parent);
    expect(own.filter((d) => d.parent!.key === '1').map((d) => d.name)).toEqual(['EL +4.0', 'EL +8.0', 'EL +12.0']);
    expect(own.filter((d) => d.parent!.key === '2').map((d) => d.name)).toEqual(['EL +5.0', 'EL +9.0', 'EL +13.0']);
    // unit 3 uses whole-model bands (no parent), and its slabs fall on the whole-model decks
    const first = (i: number) => res.drafts[res.assign[i]!]!;
    expect(first(72).parent).toBeUndefined();
  });
  it('skips with a reason', () => {
    expect(elevationBands(toInput([{ gid: 'x', cls: 'IfcPump', box: [0, 0, 0, 1, 1, 1] }]), P, null).skipped).toMatch(/no deck candidates/);
  });
});

describe('xy clusters', () => {
  it('two units joined by a pipe rack give two clusters plus Interconnecting', () => {
    const r = rng(5);
    const items: Item[] = [...block(r, 0, 0, 30, 30), ...block(r, 70, 0, 30, 30)];
    const nUnit = items.length / 2;
    const rack: Item[] = [];
    for (let k = 0; k < 6; k++) rack.push({ gid: gidOf(r), cls: 'IfcPipeSegment', box: [-5, 10 + k, 6, 105, 10.3 + k, 6.3] });
    rack.push({ gid: gidOf(r), cls: 'IfcCableCarrierSegment', box: [-5, 20, 7, 105, 20.4, 7.2] });
    const inA: Item = { gid: gidOf(r), cls: 'IfcPipeSegment', box: [5, 5, 1, 15, 5.3, 1.3] };
    const input = toInput([...items, ...rack, inA]);
    const res = xy(input);
    expect(res.skipped).toBeNull();
    const names = res.drafts.map((d) => d.fixedKey ?? 'cluster');
    expect(names.filter((x) => x === 'cluster').length).toBe(2);
    expect(names).toContain(INTERCONNECTING_KEY);
    const inter = res.drafts.find((d) => d.fixedKey === INTERCONNECTING_KEY)!;
    expect(inter.members.length).toBe(rack.length);
    // the short pipe in unit A belongs to A, and the clusters hold their own columns
    const draftOf = (i: number) => res.assign[i]!;
    expect(draftOf(items.length + rack.length)).toBe(draftOf(0));
    expect(draftOf(0)).not.toBe(draftOf(nUnit));
    expect(res.counts).toEqual({ half: 2, at: 2, twice: 2 });
    expect(res.confidence).toBe(1);
  });
  it('does not merge units that a rack touches: long elements are never seeds', () => {
    const r = rng(6);
    const items: Item[] = [...block(r, 0, 0, 30, 30), ...block(r, 40, 0, 30, 30)]; // 10 m apart
    // a 70 m tray touching both units and a paving slab under everything
    items.push({ gid: gidOf(r), cls: 'IfcCableCarrierSegment', box: [0, 14, 5, 70, 14.5, 5.3] });
    items.push({ gid: gidOf(r), cls: 'IfcSlab', name: 'Paving', box: [-10, -10, -0.3, 80, 40, 0] });
    const res = xy(toInput(items));
    expect(res.skipped).toBeNull();
    expect(res.drafts.filter((d) => !d.fixedKey).length).toBe(2);
  });
  it('a plant connected at every gap is skipped with the reason and the counts', () => {
    const r = rng(7);
    const res = xy(toInput([...block(r, 0, 0, 30, 30), ...block(r, 30, 0, 30, 30)])); // the blocks are as close as the columns inside them
    expect(res.skipped).toMatch(/connected/);
    expect(res.skipped).toMatch(/down to/);
    expect(res.counts!.at).toBe(1);
  });
  it('a plant packed tighter than the gap is split at a lower gap, and the counts are those of the gap used', () => {
    const r = rng(7);
    const items = [...block(r, 0, 0, 30, 30), ...block(r, 33, 0, 30, 30)]; // 4.5 m apart: one cluster at 6 m
    const res = xy(toInput(items));
    expect(res.skipped).toBeNull();
    expect(res.counts!.at).toBe(2);
    expect(res.drafts.filter((d) => !d.fixedKey).length).toBe(2);
    expect(xy(toInput(items), { clusterGap: 2 }).skipped).toBeNull();
  });
  /** Two units of pumps, drums and a column on 3 m pitch, 8 m apart, a steel pipe rack 2 m from both, and the connectors a plant has around them. */
  function plantLike(): { items: Item[]; rack: number[]; ring: number[]; fence: number[]; spans: number[]; pumpsAt: number[][] } {
    const r = rng(21);
    const items: Item[] = [];
    const pumpsAt: number[][] = [[], []];
    [0, 28].forEach((x0, u) => {
      for (let a = 0; a < 5; a++) for (let b = 0; b < 3; b++) {
        pumpsAt[u]!.push(items.length);
        items.push({ gid: gidOf(r), cls: a % 2 ? 'IfcTank' : 'IfcPump', name: a % 2 ? `Vessel V-${u + 1}0${a}` : `Pump P-${u + 1}0${a}${b}`, tag: a % 2 ? `V-${u + 1}0${a}` : `P-${u + 1}0${a}${b}`, box: [x0 + a * 4, b * 4, 0, x0 + a * 4 + 1.5, b * 4 + 1.5, 2] });
      }
    });
    const rack: number[] = [];
    for (let k = 0; k <= 10; k++) { // columns on footings every 6 m, beams between them, y 14 to 14.4 (2 m north of the units)
      rack.push(items.length); items.push({ gid: gidOf(r), cls: 'IfcColumn', name: 'Rack column', box: [-5 + k * 6, 14, 0, -4.6 + k * 6, 14.4, 6] });
      rack.push(items.length); items.push({ gid: gidOf(r), cls: 'IfcFooting', name: 'Footing', box: [-5.3 + k * 6, 13.7, -0.5, -4.3 + k * 6, 14.7, 0] });
      if (k < 10) { rack.push(items.length); items.push({ gid: gidOf(r), cls: 'IfcBeam', name: 'Rack beam', box: [-4.6 + k * 6, 14, 5.5, -5 + (k + 1) * 6, 14.4, 6]  }); }
    }
    const spans: number[] = [];
    for (let k = 0; k < 6; k++) { spans.push(items.length); items.push({ gid: gidOf(r), cls: 'IfcPipeSegment', name: `Line ${k}`, box: [-5, 14.5 + k * 0.2, 6.2, 55, 14.6 + k * 0.2, 6.4] }); } // 60 m, over both units
    const ring: number[] = [];
    for (let k = 0; k < 20; k++) { ring.push(items.length); items.push({ gid: gidOf(r), cls: 'IfcPipeSegment', name: `Fire water ring main ${k}`, box: [-20 + k * 6, 40, -1, -14 + k * 6, 40.3, -0.7] }); } // 120 m, 25 m north
    const fence: number[] = [];
    for (let k = 0; k < 30; k++) { fence.push(items.length); items.push({ gid: gidOf(r), cls: 'IfcBuildingElementProxy', name: `Fence post ${k}`, box: [-20 + k * 4, 50, 0, -19.9 + k * 4, 50.1, 2] }); }
    return { items, rack, ring, fence, spans, pumpsAt };
  }
  it('clusters on anchors only: a rack of steel, a ring main and a fence do not join the units', () => {
    const { items, rack, ring, fence, spans, pumpsAt } = plantLike();
    const res = xy(toInput(items));
    expect(res.skipped).toBeNull();
    const cluster = (i: number) => res.drafts[res.assign[i]!]!;
    const units = res.drafts.filter((d) => !d.fixedKey);
    expect(units.length).toBe(2);
    expect(cluster(pumpsAt[0]![0]!)).not.toBe(cluster(pumpsAt[1]![0]!));
    for (const k of [0, 1]) expect(new Set(pumpsAt[k]!.map((i) => res.assign[i])).size).toBe(1);
    // the rack, and the 60 m lines on it, are Interconnecting
    for (const i of [...rack, ...spans]) expect(cluster(i).fixedKey, `item ${i}`).toBe(INTERCONNECTING_KEY);
    // far from every anchor: the site
    for (const i of [...ring, ...fence]) expect(cluster(i).fixedKey, `item ${i}`).toBe(SITE_KEY);
  });
  it('names the units for what they hold, and numbers two of a kind by their first tag', () => {
    const { items } = plantLike();
    const res = xy(toInput(items));
    const names = res.drafts.filter((d) => !d.fixedKey).map((d) => d.name).sort();
    expect(names).toEqual(['Pump area (P-1000)', 'Pump area (P-2000)']);
  });
  it('a small stray cluster joins the nearest big one within 3 gaps, else becomes Other', () => {
    const r = rng(8);
    const base = [...block(r, 0, 0, 30, 30), ...block(r, 100, 0, 30, 30)];
    const near = block(r, 40, 0, 2, 2).slice(0, 2); // 2 seeds, 10 m from A: joins A (within 18 m)
    const far = block(r, 60, 60, 2, 2).slice(0, 2); // 2 seeds far from both: Other
    const input = toInput([...base, ...near, ...far]);
    const res = xy(input);
    const n = base.length;
    expect(res.assign[n]).toBe(res.assign[0]);
    expect(res.drafts[res.assign[n + near.length]!]!.fixedKey).toBe('other');
  });
  it('names a cluster by the shared tag prefix, then by grid crossing, then Area N', () => {
    const r = rng(10);
    const items = [...block(r, 0, 0, 30, 30, {}), ...block(r, 100, 0, 30, 30, {})];
    const input = toInput(items);
    const tagged = new Uint8Array(items.length).fill(1);
    const assign = Int32Array.from(items, (_x, i) => (i < items.length / 2 ? 0 : 1));
    const named = runSync(xyClustersSteps(input, P, { tagged, tagUnit: { assign, names: ['20', '30'] } }));
    expect(named.drafts.map((d) => d.name).sort()).toEqual(['20', '30']);
    expect(named.drafts.every((d) => d.naming === 'tag')).toBe(true);
    const withGrid = { ...input, spatial: { nodes: [], containers: new Map(), alignments: [], groups: [], grids: [{ guid: 'g', name: 'G', u: [{ tag: 'A', a: [0, 0] as [number, number], b: [0, 50] as [number, number] }, { tag: 'B', a: [100, 0] as [number, number], b: [100, 50] as [number, number] }], v: [{ tag: '1', a: [0, 0] as [number, number], b: [200, 0] as [number, number] }, { tag: '2', a: [0, 50] as [number, number], b: [200, 50] as [number, number] }] }] } };
    const g = xy(withGrid);
    expect(g.drafts.map((d) => d.name).sort()).toEqual(['near A / 1', 'near B / 1']);
    expect(xy(input).drafts.every((d) => d.name === '')).toBe(true); // filled with `Area <key>` by compute
  });
});

describe('stable keys', () => {
  const gids = Array.from({ length: 400 }, (_x, i) => `G${String(i).padStart(4, '0')}`);
  const fnv = fnvTable(gids);
  const range = (a: number, b: number) => Array.from({ length: b - a }, (_x, i) => a + i);
  const draft = (m: number[], extra = {}) => ({ name: 'n', naming: 'auto' as const, members: m, ...extra });
  const first = assignKeys(gids, fnv, [draft(range(0, 100)), draft(range(100, 250)), draft(range(250, 400))], undefined, 1);
  const stored = { id: 's', kind: 'xyCluster' as const, role: 'unit' as const, origin: 'derived' as const, label: 'Unit', exclusive: true, inPath: false, coverage: 1, cells: first.cells };

  it('numbers by size first and counts up', () => {
    expect(first.cells.map((c) => [c.key, c.count])).toEqual([['1', 150], ['2', 150], ['3', 100]]);
    expect(first.next).toBe(4);
    expect(compareKeys('2', '10')).toBeLessThan(0);
  });
  // sizes 100, 150, 150: key 1 = 100..250 (smaller first GlobalId), key 2 = 250..400, key 3 = 0..100
  it('keeps the key when the members are unchanged (hash) and when 10 % changed (sketch)', () => {
    const same = assignKeys(gids, fnv, [draft(range(250, 400)), draft(range(0, 100))], stored, first.next);
    expect(same.cells.filter((c) => !c.retired).map((c) => [c.key, c.count])).toEqual([['2', 150], ['3', 100]]);
    expect(same.cells.find((c) => c.retired)!.key).toBe('1');
    expect(same.matched).toBe(2);
    expect(same.retired).toBe(1);
    // 10 % removed from cell 3, 10 other elements added to it
    const changed = assignKeys(gids, fnv, [draft([...range(10, 100), ...range(380, 390)]), draft(range(100, 250)), draft(range(250, 380))], stored, first.next);
    expect(changed.matched).toBe(3);
    expect(changed.added).toBe(0);
    expect(changed.retired).toBe(0);
    expect(changed.cells.map((c) => c.key)).toEqual(['1', '2', '3']);
  });
  it('on a split the larger part keeps the key and the smaller takes a new number', () => {
    const split = assignKeys(gids, fnv, [draft(range(100, 190)), draft(range(190, 250))], stored, first.next);
    expect(split.cells.filter((c) => !c.retired).map((c) => [c.key, c.count])).toEqual([['1', 90], ['4', 60]]);
    expect(split.next).toBe(5);
    expect(split.cells.filter((c) => c.retired).map((c) => c.key)).toEqual(['2', '3']);
  });
  it('never reuses a number and keeps a user name; retired cells return when their members do', () => {
    const named = { ...stored, cells: stored.cells.map((c) => (c.key === '1' ? { ...c, name: 'Compressors', naming: 'user' as const } : c)) };
    const a = assignKeys(gids, fnv, [draft(range(100, 250), { name: 'auto name' })], named, first.next);
    const one = a.cells.find((c) => c.key === '1')!;
    expect(one.name).toBe('Compressors');
    expect(one.naming).toBe('user');
    expect(a.cells.filter((c) => c.retired).map((c) => c.key)).toEqual(['2', '3']);
    const b = assignKeys(gids, fnv, [draft(range(100, 250)), draft(range(250, 400))], { ...named, cells: a.cells }, a.next);
    expect(b.cells.filter((c) => !c.retired).map((c) => c.key)).toEqual(['1', '2']);
    const c = assignKeys(gids, fnv, [draft(range(300, 330))], { ...named, cells: a.cells }, a.next);
    expect(c.cells.find((x) => x.count === 30)!.key).toBe('4');
  });
  it('matches elevation bands by level within 0.3 m under the same parent', () => {
    const bands = assignKeys(gids, fnv, [draft(range(0, 50), { elevation: 4, parent: { scheme: 'u', key: '1' } }), draft(range(50, 100), { elevation: 8, parent: { scheme: 'u', key: '1' } })], undefined, 1, { levelMatch: true });
    const st = { ...stored, id: 'b', kind: 'elevationBand' as const, cells: bands.cells };
    const moved = assignKeys(gids, fnv, [draft(range(200, 260), { elevation: 4.2, parent: { scheme: 'u', key: '1' } }), draft(range(260, 300), { elevation: 8.1, parent: { scheme: 'u', key: '2' } })], st, bands.next, { levelMatch: true });
    const k = (e: number) => moved.cells.find((c) => c.elevation === e)!.key;
    expect(k(4.2)).toBe('1'); // same parent, level within 0.3 m, no member in common
    expect(k(8.1)).not.toBe('2'); // another parent: not matched by level
  });
  it('estimates overlap and hashes members', () => {
    const a = sketchOf(fnv, range(0, 200));
    const b = sketchOf(fnv, range(100, 300));
    expect(a.length).toBe(16);
    expect(jaccardEstimate(a, a)).toBe(1);
    expect(jaccardEstimate(a, sketchOf(fnv, range(300, 400)))).toBe(0);
    expect(jaccardEstimate(a, b)).toBeGreaterThan(0);
    expect(memberHashOf(gids, [3, 1, 2])).toBe(memberHashOf(gids, [1, 2, 3]));
    expect(memberHashOf(gids, [1, 2])).toMatch(/^[0-9a-f]{16}$/);
  });
});
