import { describe, expect, it } from 'vitest';
import { MAX_IDS, TagAccumulator, modelTagSource, normaliseTag, rankCandidates, scanTags, suggest } from '../src/issues/tagIndex';
import type { TagCandidate } from '../src/issues/fieldTypes';
import { pumpModel, sceneOf, smallModel } from './field-helpers';

// CI allowance on the laptop numbers of design 4.4
const X = 5;
const heap = (): { heapUsed: number } => (globalThis as unknown as { process: { memoryUsage(): { heapUsed: number } } }).process.memoryUsage();
const noYield = async (): Promise<void> => {};

describe('field tag index: normal forms', () => {
  it('exact, loose and zeros', () => {
    expect(normaliseTag('  p-101   a ')).toBe('P-101 A');
    expect(normaliseTag('p-101 a', 'loose')).toBe('P101A');
    expect(normaliseTag('P/101_A.', 'loose')).toBe('P101A');
    expect(normaliseTag('P-0101A', 'zeros')).toBe('P101A');
    expect(normaliseTag('P-000', 'zeros')).toBe('P0');
    expect(normaliseTag('A-10-007', 'zeros')).toBe('A10007'); // separators go first, so this is one digit run
  });
});

describe('field tag index: tiers', () => {
  const model = smallModel();
  const src = modelTagSource(model);
  const tags = ['P-101A', 'P 101B', 'p-0103', 'V-201', 'P-102', 'P-104B', 'M-77', 'NOPE-1'];

  it('exact and loose by default; zeros and token only when asked', async () => {
    const s = await scanTags(tags, src, { yielder: noYield });
    const tag = s.candidates.find((c) => c.property === 'Attr.Tag')!;
    // P-101A, V-201, P-102 (two elements) and P-0103 (the element holds that very text) are exact; "P 101B" is loose to P-101B
    expect(tag.byTier.exact).toBe(4);
    expect(tag.byTier.loose).toBe(1);
    expect(tag.byTier.zeros).toBe(0);
    expect(tag.oneToOne).toBe(4);
    expect(tag.ambiguous).toBe(1);
    expect(s.hits.get('P-0103')!.get('Attr.Tag')).toEqual([6]);
    expect(s.hits.get('P-104B')).toBeUndefined();
    expect(s.distinctTags).toBe(8);
  });
  it('zeros: P-0103 matches the tag P-103 only with the tier on (they may be two pumps)', async () => {
    const off = await scanTags(['P-103'], src, { yielder: noYield });
    expect(off.hits.size).toBe(0);
    const on = await scanTags(['P-103'], src, { tiers: ['exact', 'loose', 'zeros'], yielder: noYield });
    expect(on.hits.get('P-103')!.get('Attr.Tag')).toEqual([6]);
    expect(on.tierOf('P-103', 'Attr.Tag')).toBe('zeros');
  });
  it('token: a tag inside a longer value, up to six pieces', async () => {
    const on = await scanTags(['P-104B'], src, { tiers: ['exact', 'loose', 'token'], yielder: noYield });
    expect(on.hits.get('P-104B')!.get('name')).toEqual([7]);
    expect(on.tierOf('P-104B', 'name')).toBe('token');
    const acc = new TagAccumulator(['X-9'], ['exact', 'token']);
    const got: number[] = [];
    acc.lookup('a b c d e f X-9', (t) => got.push(t));
    expect(got).toEqual([]); // the seventh piece is not read
    acc.lookup('a, X-9; b', (t) => got.push(t));
    expect(got).toEqual([0]);
  });
  it('the best tier wins for a value; an element that matches two tags makes neither one-to-one', async () => {
    const m = sceneOf([{ name: 'a', at: [0, 0, 0], props: { 'Attr.Tag': 'P-1' } }]);
    const exact = await scanTags(['P-1', 'p 1'], modelTagSource(m), { yielder: noYield });
    expect(exact.tierOf('P-1', 'Attr.Tag')).toBe('exact');
    expect(exact.tierOf('P 1', 'Attr.Tag')).toBeUndefined(); // the value was taken whole by the exact tier
    const m2 = sceneOf([{ name: 'a', at: [0, 0, 0], props: { 'Attr.Tag': 'P1' } }]);
    const loose = await scanTags(['P-1', 'p 1'], modelTagSource(m2), { yielder: noYield });
    expect(loose.tierOf('P-1', 'Attr.Tag')).toBe('loose');
    expect(loose.tierOf('P 1', 'Attr.Tag')).toBe('loose');
    expect(loose.candidates.find((c) => c.property === 'Attr.Tag')!.oneToOne).toBe(0);
  });
  it('integers are values, reals and booleans are not', async () => {
    const m = sceneOf([{ name: 'a', at: [0, 0, 0], props: { A: 101, B: 101.5, C: true } }]);
    const s = await scanTags(['101', '101.5', 'TRUE'], modelTagSource(m), { yielder: noYield });
    expect([...s.hits.keys()]).toEqual(['101']);
  });
});

describe('field tag index: ambiguity and ranking', () => {
  it('counts a tag on two elements as ambiguous and keeps both ids', async () => {
    const s = await scanTags(['P-102'], modelTagSource(smallModel()), { yielder: noYield });
    expect(s.hits.get('P-102')!.get('Attr.Tag')).toEqual([3, 4]);
    const c = s.candidates[0]!;
    expect(c.ambiguous).toBe(1);
    expect(c.oneToOne).toBe(0);
    expect(s.suggested).toEqual([]);
  });
  it('keeps at most 8 ids and still counts', async () => {
    const m = sceneOf(Array.from({ length: 30 }, (_, i) => ({ name: `e${i}`, at: [i, 0, 0] as [number, number, number], props: { 'Attr.Tag': 'DUP-1' } })));
    const s = await scanTags(['DUP-1'], modelTagSource(m), { yielder: noYield });
    expect(s.hits.get('DUP-1')!.get('Attr.Tag')).toHaveLength(MAX_IDS);
    expect(s.candidates[0]!.ambiguous).toBe(1);
  });
  it('suggests the best property when coverage >= 0.5 and its score is twice the next', async () => {
    const m = pumpModel(40, 2);
    const s = await scanTags(Array.from({ length: 40 }, (_, i) => `P-${i}`), modelTagSource(m), { yielder: noYield });
    expect(s.candidates[0]!.property).toBe('Pset_Mark.Mark');
    expect(s.candidates[0]!.coverage).toBe(1);
    expect(s.suggested).toEqual(['Pset_Mark.Mark']);
    expect(s.candidates[0]!.examples).toHaveLength(3);
    expect(s.candidates[0]!.examples[0]!.element).toMatch(/^Pump /);
  });
  const cand = (property: string, oneToOne: number, ambiguous: number, distinct: number): TagCandidate => ({ property, oneToOne, ambiguous, byTier: { exact: oneToOne, loose: 0, zeros: 0, token: 0 }, coverage: oneToOne / distinct, examples: [] });
  it('suggests nothing when two properties are close or coverage is low', () => {
    expect(suggest([cand('A', 80, 0, 100), cand('B', 70, 0, 100)])).toEqual([]);
    expect(suggest([cand('A', 80, 0, 100), cand('B', 30, 0, 100)])).toEqual(['A']);
    expect(suggest([cand('A', 40, 0, 100)])).toEqual([]);
    expect(suggest([])).toEqual([]);
    expect(rankCandidates([cand('B', 10, 0, 100), cand('A', 10, 4, 100), cand('C', 50, 0, 100)]).map((c) => c.property)).toEqual(['C', 'B', 'A']);
  });
  it('scans nothing for an import without tags', async () => {
    const s = await scanTags([], modelTagSource(smallModel()), { yielder: noYield });
    expect(s.candidates).toEqual([]);
    expect(s.distinctTags).toBe(0);
  });
  it('stops after the slice in hand when cancelled', async () => {
    const m = pumpModel(100, 2);
    const signal = { cancelled: false };
    const s = await scanTags(['P-1'], modelTagSource(m), { slice: 10, signal, yielder: async () => { signal.cancelled = true; } });
    expect(s.hits.get('P-1')).toBeDefined();
    expect(s.candidates.length).toBeGreaterThan(0);
    const all = await scanTags(['P-55'], modelTagSource(m), { slice: 10, signal, yielder: noYield });
    expect(all.hits.get('P-55')).toBeUndefined();
  });
});

describe('field tag index: budgets (synthetic data, laptop numbers x 5)', () => {
  const tagsFor = (n: number): string[] => Array.from({ length: n }, (_, i) => `P-${i}`);
  /** Best of three runs: the budget is about the algorithm, a noisy neighbour should not fail it. */
  async function best(n: number, tags: string[], slice: number): Promise<{ ms: number; maxSlice: number; scan: Awaited<ReturnType<typeof scanTags>> }> {
    const m = pumpModel(n);
    const src = modelTagSource(m);
    let out: { ms: number; maxSlice: number; scan: Awaited<ReturnType<typeof scanTags>> } | null = null;
    for (let k = 0; k < 3; k++) {
      const t0 = performance.now();
      const scan = await scanTags(tags, src, { slice, yielder: noYield });
      const ms = performance.now() - t0;
      if (!out || ms < out.ms) out = { ms, maxSlice: scan.maxSliceMs, scan };
    }
    return out!;
  }

  it('5,000 elements x 26 values, 5,000 tags: 40 ms', async () => {
    const r = await best(5000, tagsFor(5000), 5000);
    console.log(`[budget] 5k elements: ${r.ms.toFixed(1)} ms`);
    expect(r.scan.candidates[0]!.property).toBe('Pset_Mark.Mark');
    expect(r.scan.candidates[0]!.oneToOne).toBe(5000);
    expect(r.ms).toBeLessThan(40 * X);
  });
  it('50,000 elements x 26 values, 5,000 tags: 300 ms, no slice over 40 ms', async () => {
    const r = await best(50000, tagsFor(5000), 5000);
    console.log(`[budget] 50k elements: ${r.ms.toFixed(1)} ms, longest slice ${r.maxSlice.toFixed(1)} ms`);
    expect(r.scan.candidates[0]!.oneToOne).toBe(5000);
    expect(r.ms).toBeLessThan(300 * X);
    expect(r.maxSlice).toBeLessThan(40 * X);
  });
  it('memory: the key map holds at most 3 x rows entries; hits at most 8 ids per tag and property', async () => {
    const tags = tagsFor(20000);
    const acc = new TagAccumulator(tags, ['exact', 'loose', 'zeros']);
    expect(acc.keyCount).toBeLessThanOrEqual(3 * 20000);
    const before = heap().heapUsed;
    const again = new TagAccumulator(tags, ['exact', 'loose', 'zeros']);
    const grown = (heap().heapUsed - before) / 1048576;
    console.log(`[budget] key maps for 20,000 tags: about ${grown.toFixed(1)} MB`);
    expect(again.keyCount).toBeLessThanOrEqual(60000);
    expect(grown).toBeLessThan(10 * 3); // heap numbers are noisy: 3x the 10 MB of the design
    const s = await scanTags(tagsFor(2000), modelTagSource(pumpModel(2000, 2)), { yielder: noYield });
    for (const byProp of s.hits.values()) for (const ids of byProp.values()) expect(ids.length).toBeLessThanOrEqual(MAX_IDS);
  });
});
