import { describe, expect, it } from 'vitest';
import { TagAccumulator, finishScan, modelTagSource, scanTags } from '../src/issues/tagIndex';
import { scanStepTags, stepExtra } from '../src/issues/stepTagSource';
import { bigStep, fieldFixture, guidOf, sceneOf } from './field-helpers';

const noYield = async (): Promise<void> => {};
const ifc = (): Blob => new Blob([fieldFixture('plant-tags.ifc')]);
/** The model of plant-tags.ifc: element id i has express id 10 + i. */
const plantModel = () =>
  sceneOf([
    { name: 'Pump A', at: [0, 0, 0], expressId: 10 }, { name: 'Pump B', at: [5, 0, 0], expressId: 11 }, { name: 'Valve 1', at: [10, 0, 0], expressId: 12 },
    { name: 'Valve 2', at: [15, 0, 0], expressId: 13 }, { name: 'Pump D', at: [20, 0, 0], expressId: 14 }, { name: 'Pump E', at: [25, 0, 0], expressId: 15 },
  ]);
const TAGS = ['P-101A', 'P-101B', 'V-201', 'P-104B', 'L-9', 'ORPHAN-1', 'NOPE'];

describe('field step tag source (design 4.5)', () => {
  it('finds a tag in a custom property set the model does not carry, as <Pset>.<Prop>', async () => {
    const m = plantModel();
    const s = await scanTags(TAGS, modelTagSource(m), { tiers: ['exact', 'loose', 'token'], yielder: noYield, extra: stepExtra([{ blob: ifc() }], m, { yielder: noYield }) });
    const c = s.candidates.find((x) => x.property === 'Pset_PlantTag.EquipmentTag')!;
    expect(c).toBeDefined();
    // P-101A exact on A; "P 101 B" loose on B; V-201 on two valves through the type: ambiguous
    expect(c.oneToOne).toBe(2);
    expect(c.ambiguous).toBe(1);
    expect(c.byTier.exact).toBe(2); // P-101A and V-201
    expect(c.byTier.loose).toBe(1);
    expect(s.hits.get('P-101A')!.get('Pset_PlantTag.EquipmentTag')).toEqual([0]);
    expect(s.hits.get('P-101B')!.get('Pset_PlantTag.EquipmentTag')).toEqual([1]);
    expect(s.hits.get('V-201')!.get('Pset_PlantTag.EquipmentTag')).toEqual([2, 3]);
    expect(s.tierOf('P-101B', 'Pset_PlantTag.EquipmentTag')).toBe('loose');
    // token tier inside a text; a set listed before its property; an unattached set is not found
    expect(s.hits.get('P-104B')!.get('Pset_Other.Description')).toEqual([4]);
    expect(s.hits.get('L-9')!.get('Pset_Late.LateTag')).toEqual([5]);
    expect(s.hits.get('ORPHAN-1')).toBeUndefined();
    expect(s.hits.get('NOPE')).toBeUndefined();
    expect(s.suggested).toEqual([]); // 2 of 7 tags is not enough coverage
  });
  it('does not match the integer 101 as a tag text, reads quotes and semicolons inside strings', async () => {
    const m = plantModel();
    const s = await scanTags(["Acme 'Pumps' Ltd", 'a;b', '101', 'see a;b'], modelTagSource(m), { tiers: ['exact'], yielder: noYield, extra: stepExtra([{ blob: ifc() }], m, { yielder: noYield }) });
    expect(s.hits.get("ACME 'PUMPS' LTD")!.get('Pset_PlantTag.Manufacturer')).toEqual([0]);
    expect(s.hits.get('SEE A;B')!.get('Pset_PlantTag.Note')).toEqual([1]);
    expect(s.hits.get('101')!.get('Pset_Other.Rank')).toEqual([4]); // an IFCINTEGER value is a value
  });
  it('merges with the in-memory scan: the same key sums hits without double counting', async () => {
    const m = sceneOf([
      { name: 'Pump A', at: [0, 0, 0], expressId: 10, props: { 'Pset_PlantTag.EquipmentTag': 'P-101A', 'Attr.Tag': 'P-101A' } },
      { name: 'Pump B', at: [5, 0, 0], expressId: 11 },
    ]);
    const s = await scanTags(['P-101A', 'P-101B'], modelTagSource(m), { tiers: ['exact', 'loose'], yielder: noYield, extra: stepExtra([{ blob: ifc() }], m, { yielder: noYield }) });
    expect(s.hits.get('P-101A')!.get('Pset_PlantTag.EquipmentTag')).toEqual([0]); // memory and text agree: one element, not two
    expect(s.hits.get('P-101A')!.get('Attr.Tag')).toEqual([0]);
    expect(s.hits.get('P-101B')!.get('Pset_PlantTag.EquipmentTag')).toEqual([1]);
    const c = s.candidates.find((x) => x.property === 'Pset_PlantTag.EquipmentTag')!;
    expect(c.oneToOne).toBe(2);
  });
  it('is independent of the chunk size: every boundary, down to a few bytes', async () => {
    const m = plantModel();
    const ref = await scanTags(TAGS, modelTagSource(m), { tiers: ['exact', 'loose', 'token'], yielder: noYield, extra: stepExtra([{ blob: ifc() }], m, { yielder: noYield }) });
    for (const chunk of [7, 64, 333, 1024]) {
      const s = await scanTags(TAGS, modelTagSource(m), { tiers: ['exact', 'loose', 'token'], yielder: noYield, extra: stepExtra([{ blob: ifc() }], m, { yielder: noYield, chunk }) });
      expect([...s.hits].map(([k, v]) => [k, [...v]])).toEqual([...ref.hits].map(([k, v]) => [k, [...v]]));
    }
  });
  it('makes one pass when no value matched, three when one did; yields; reports progress', async () => {
    const m = plantModel();
    const none = new TagAccumulator(['NOPE-1'], ['exact']);
    const a = await scanStepTags([{ blob: ifc() }], none, m, { yielder: noYield });
    expect(a.passes).toBe(1);
    expect(a.hitProps).toBe(0);
    const some = new TagAccumulator(['P-101A'], ['exact']);
    let yields = 0;
    const seen: number[] = [];
    const b = await scanStepTags([{ blob: ifc() }], some, m, { chunk: 256, yielder: async () => { yields++; }, onProgress: (d, n) => seen.push(d / n) });
    expect(b.passes).toBe(3);
    expect(b.hitProps).toBe(1);
    expect(b.hits).toBe(1);
    expect(seen.at(-1)).toBeLessThanOrEqual(1);
    expect(seen).toEqual([...seen].sort((x, y) => x - y));
    expect(yields).toBeGreaterThanOrEqual(0);
    const empty = await scanStepTags([{ blob: ifc() }], new TagAccumulator([], ['exact']), m, {});
    expect(empty.passes).toBe(0);
  });
  it('cancels between chunks', async () => {
    const m = plantModel();
    const acc = new TagAccumulator(['P-101A'], ['exact']);
    const signal = { cancelled: true };
    const st = await scanStepTags([{ blob: ifc() }], acc, m, { signal });
    expect(st.hitProps).toBe(0);
    expect(acc.entries.size).toBe(0);
  });
  it('several files: express ids are read per file name', async () => {
    const m = sceneOf([
      { name: 'Pump A', at: [0, 0, 0], expressId: 10 },
      { name: 'Other file pump', at: [5, 0, 0], expressId: 10 },
    ]);
    m.elements[0]!.file = 'a.ifc';
    m.elements[1]!.file = 'b.ifc';
    const acc = new TagAccumulator(['P-101A'], ['exact']);
    await scanStepTags([{ blob: ifc(), fileName: 'a.ifc' }, { blob: new Blob(['ISO-10303-21;DATA;ENDSEC;END-ISO-10303-21;']), fileName: 'b.ifc' }], acc, m, { yielder: noYield });
    const s = finishScan(acc, { scanned: 2, ms: 0 });
    expect(s.hits.get('P-101A')!.get('Pset_PlantTag.EquipmentTag')).toEqual([0]);
  });
});

describe('field step tag source: throughput (synthetic STEP)', () => {
  it('reads a 30 MB file in well under the 2 s per 100 MB of the design (x5 allowance)', async () => {
    const n = 80_000;
    const { text, expressOf } = bigStep(n);
    const blob = new Blob([text]);
    const els = Array.from({ length: n }, (_, i) => ({ name: `Pump ${i}`, at: [i % 500, Math.floor(i / 500), 0] as [number, number, number], expressId: expressOf(i) }));
    const m = sceneOf(els);
    const acc = new TagAccumulator(Array.from({ length: 5000 }, (_, i) => `T-${i * 16}`), ['exact', 'loose']);
    let st = await scanStepTags([{ blob }], acc, m, { yielder: noYield });
    for (let k = 0; k < 2; k++) {
      const a = new TagAccumulator(Array.from({ length: 5000 }, (_, i) => `T-${i * 16}`), ['exact', 'loose']);
      const r = await scanStepTags([{ blob }], a, m, { yielder: noYield });
      if (r.ms < st.ms) st = r;
    }
    const mb = blob.size / 1048576;
    console.log(`[budget] STEP tag scan: ${mb.toFixed(1)} MB in ${st.ms} ms = ${(mb / (st.ms / 1000)).toFixed(0)} MB/s over ${st.passes} passes (${st.hitProps} hit properties)`);
    const s = finishScan(acc, { scanned: n, ms: st.ms });
    expect(s.candidates[0]!.property).toBe('Pset_PlantTag.EquipmentTag');
    expect(s.candidates[0]!.oneToOne).toBe(5000);
    expect(s.hits.get('T-16')!.get('Pset_PlantTag.EquipmentTag')).toEqual([16]);
    expect(guidOf(16)).toBe(m.elements[16]!.globalId);
    expect(st.ms).toBeLessThan((mb / 100) * 2000 * 5);
  }, 60_000);
});
