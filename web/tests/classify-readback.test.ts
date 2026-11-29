// Read-back from IFC: a model saved with its XR_Classification and XR_<Facet> sets reopens with those decisions recognised as certified
// (source "file", with the saved time), unless the browser store holds a newer decision. FZK-Haus, the style of ifcsave-facets.test.ts.
import { readFileSync } from 'node:fs';
import { beforeAll, describe, expect, it, vi } from 'vitest';
import { ClassifyService } from '../src/classify';
import type { DecisionEvent, DecisionPersistence, KeyValueStorage, ReviewCommit, ReviewPersistence } from '../src/classify';
import { facetSetProperties } from '../src/classify/facets/write';
import type { FacetResult } from '../src/classify/facets/defs';
import { readFileDecisions, reviewedAtIso } from '../src/classify/decisionReadBack';
import { schemaEditionOf } from '../src/classify/reviewLog';
import { planOf } from '../src/ifcsave/collect';
import { DEFAULT_SAVE_OPTIONS } from '../src/ifcsave/plan';
import type { SaveOptions } from '../src/ifcsave/plan';
import { runSave } from '../src/ifcsave/run';
import { makeSource } from '../src/ifcsave/source';
import { createIfcApi } from '../src/model/ifcRaw';
import { MemoryStorage } from '../src/selectionSets';
import { offFacets } from './classify-helpers';
import { blobOf, bytesOf, modelIfc, SCHEMA, wasmPath } from './ifcsave-helpers';

vi.setConfig({ testTimeout: 180000 });
vi.mock('../src/model/ifcRuntime', () => ({
  IFC_READER_AVAILABLE: true,
  createIfcWorker: () => { throw new Error('no worker in node'); },
  getWasmSource: async () => ({ url: wasmPath }),
  loadRawReader: () => import('../src/model/ifcRaw'),
}));
const { importIfc } = await import('../src/model/ifcImport');

const FZK = modelIfc('AC20-FZK-Haus.ifc');
const NAME = 'AC20-FZK-Haus.ifc';
const OPTS: SaveOptions = { ...DEFAULT_SAVE_OPTIONS, includeFacets: true, toolVersion: 'test' };
const kv = (m: MemoryStorage): KeyValueStorage => m as unknown as KeyValueStorage;

function memoryReview(): ReviewPersistence {
  const saved = new Map<string, ReviewCommit[]>();
  return {
    load: async (fp) => JSON.parse(JSON.stringify(saved.get(fp) ?? [])) as ReviewCommit[],
    save: async (fp, _i, commits) => { saved.set(fp, JSON.parse(JSON.stringify(commits)) as ReviewCommit[]); return { where: 'indexeddb' as const }; },
  };
}
function memoryDecisions(seed: DecisionEvent[] = []): DecisionPersistence & { saved: DecisionEvent[] } {
  const saved: DecisionEvent[] = [...seed];
  return {
    saved,
    loadAll: async () => JSON.parse(JSON.stringify(saved)) as DecisionEvent[],
    append: async (events) => { for (const e of events) if (!saved.some((s) => s.id === e.id)) saved.push(JSON.parse(JSON.stringify(e)) as DecisionEvent); return { where: 'indexeddb' as const }; },
  };
}
const service = (dp = memoryDecisions()) => {
  const svc = new ClassifyService({ storage: kv(new MemoryStorage()), keyStorages: { session: kv(new MemoryStorage()), local: kv(new MemoryStorage()) }, reviewPersistence: memoryReview(), decisionPersistence: dp });
  return { svc, dp };
};

describe('read-back of XR_ decisions (FZK-Haus)', () => {
  let saved: ArrayBuffer;
  let walls: string[];
  let door: string;
  let window: string;
  let commitTime: string;
  let firstDp: ReturnType<typeof memoryDecisions>;
  const reopen = async (): Promise<Awaited<ReturnType<typeof importIfc>>> => importIfc([{ name: NAME, data: saved.slice(0) }], { forceMainThread: true, edges: 'none' });

  beforeAll(async () => {
    await createIfcApi({ url: wasmPath });
    const res = await importIfc([{ name: NAME, data: new Uint8Array(readFileSync(FZK)).buffer as ArrayBuffer }], { forceMainThread: true, edges: 'none' });
    const source = makeSource(res.raws[0]!.fileName, blobOf(FZK), res.raws[0]!.schema, res.raws[0]!.saveInfo);
    const model = res.loaded.model;
    const { svc, dp } = service();
    firstDp = dp;
    svc.setModel(model, NAME);
    offFacets(svc);
    await svc.review.ready;
    await svc.classify('all');
    walls = model.elements.filter((e) => e.ifcClass === 'IfcWallStandardCase').slice(0, 3).map((e) => e.globalId);
    door = model.elements.find((e) => e.ifcClass === 'IfcDoor')!.globalId;
    window = model.elements.find((e) => e.ifcClass === 'IfcWindow')!.globalId;
    const trade = (code: string): FacetResult => ({ facet: 'Trade', code, label: code, confidence: 0.55, source: 'model', model: 'm1', needsReview: true, fields: {}, probabilities: { MECH: 0.55, PLUMB: 0.3, ELEC: 0.15 } });
    svc.facetStore.set(walls[0]!, { Trade: trade('MECH') });
    svc.facetStore.set(walls[1]!, { Trade: trade('MECH') });
    svc.facetStore.set(walls[2]!, { Trade: trade('MECH') }); // left undecided: it must not come back as a decision
    svc.review.setReviewer('Rita');
    svc.review.propose(walls, { action: 'confirm', item: 'walls' });
    svc.review.propose([door], { action: 'correct', codes: { discipline: 'STR', subDiscipline: 'BRC', masterformat: '05' }, item: 'door' });
    svc.review.propose([window], { action: 'confirm', item: 'window', unsure: true });
    svc.review.proposeFacet({ id: 'Trade', family: 'facet' }, walls[0]!, { action: 'confirm', item: 'f1' });
    svc.review.proposeFacet({ id: 'Trade', family: 'facet' }, walls[1]!, { action: 'correct', code: 'PLUMB', item: 'f2' });
    commitTime = svc.review.commit('before saving').time;
    const facets = new Map<string, Record<string, string | number | boolean>>();
    for (const g of walls) facets.set(g, facetSetProperties(svc.facetsOf(g)) as Record<string, string | number | boolean>);
    const [p] = planOf({ model, sources: [source], results: svc.results(), schema: svc.schema, options: OPTS, facets });
    const [out] = await runSave([{ plan: p!, blob: source.blob }], SCHEMA, OPTS);
    const bytes = await bytesOf(new Blob(out!.parts));
    saved = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength) as ArrayBuffer;
  });

  it('the reopened file carries the sets, and the reader finds the human decisions only', async () => {
    const again = await reopen();
    const d = readFileDecisions(again.loaded.model, new ClassifyService({ storage: null, keyStorages: { session: kv(new MemoryStorage()), local: kv(new MemoryStorage()) } }).schema);
    expect([...d.classification.keys()].sort()).toEqual([door, window, ...walls].sort());
    expect(d.classification.get(door)).toMatchObject({ state: { discipline: 'STR', subDiscipline: 'BRC', division: '05', source: 'corrected' }, unsure: false });
    expect(d.classification.get(window)).toMatchObject({ unsure: true, state: { source: 'confirmed', confidence: 0.75 } });
    expect([...d.facets.keys()].sort()).toEqual([`${walls[0]}|Trade`, `${walls[1]}|Trade`].sort());
    expect(d.facets.get(`${walls[1]}|Trade`)!.state).toMatchObject({ code: 'PLUMB', source: 'human' });
    expect(d.classification.get(door)!.time.slice(0, 19)).toBe(commitTime.slice(0, 19)); // the saved time, to the second
  });

  it('opens with those decisions certified, source file: the walk skips them and says how many', async () => {
    const again = await reopen();
    const { svc, dp } = service();
    svc.setModel(again.loaded.model, NAME);
    offFacets(svc);
    await svc.review.ready;
    const r = svc.review;
    expect(r.fileDecisionCount()).toBe(7); // 5 classifications and 2 facets
    expect(r.decision(door)).toBe('corrected');
    expect(svc.store.get(door)).toMatchObject({ source: 'corrected', discipline: { code: 'STR' }, subDiscipline: { code: 'BRC' }, rationale: expect.stringContaining('read from the file') });
    expect(svc.store.get(door)!.confirmedAt!.slice(0, 19)).toBe(commitTime.slice(0, 19));
    expect(svc.store.get(window)).toMatchObject({ source: 'confirmed', unsure: true });
    expect(svc.store.committed.size).toBe(5);
    // a facet run creates the results, and the decision of the file is put over it (here the run is stood in for by setting the result)
    svc.facetStore.set(walls[1]!, { Trade: { facet: 'Trade', code: 'MECH', label: 'MECH', confidence: 0.55, source: 'model', needsReview: true, fields: {} } });
    r.apply();
    expect(svc.facetsOf(walls[1]!).Trade).toMatchObject({ code: 'PLUMB', source: 'human', needsReview: false });
    expect(r.facetEffective().size).toBe(2);
    expect(r.staleCount()).toBe(0);
    expect(dp.saved).toHaveLength(0); // read-back is not copied into the store: the file stays the source
    // a re-run does not change them, and a decision made now sits on top
    await svc.classify('all');
    expect(svc.store.get(door)!.source).toBe('corrected');
  });

  it('a newer decision in this browser wins; an older one does not', async () => {
    const schema = new ClassifyService({ storage: null, keyStorages: { session: kv(new MemoryStorage()), local: kv(new MemoryStorage()) } }).schema;
    const ev = (time: string, disc: string): DecisionEvent => ({
      id: `x${time}`, time, action: 'correct', gid: door, element: '', file: { name: NAME },
      before: { discipline: 'ARC', subDiscipline: null, division: null, source: 'rules', confidence: 1 },
      after: { discipline: disc, subDiscipline: null, division: null, source: 'corrected', confidence: 1 },
      schema: { id: schema.codeList ?? schema.title, version: schemaEditionOf(schema) },
    });
    const run = async (seed: DecisionEvent[]) => {
      const again = await reopen();
      const { svc } = service(memoryDecisions(seed));
      svc.setModel(again.loaded.model, NAME);
      await svc.review.ready;
      return svc;
    };
    const newer = await run([ev('2999-01-01T00:00:00.000Z', 'MEC')]);
    expect(newer.store.get(door)).toMatchObject({ source: 'corrected', discipline: { code: 'MEC' } });
    expect(newer.review.fileDecisionCount()).toBe(6);
    const older = await run([ev('2001-01-01T00:00:00.000Z', 'MEC')]);
    expect(older.store.get(door)).toMatchObject({ discipline: { code: 'STR' } });
    expect(older.review.fileDecisionCount()).toBe(7);
    // everything the first session stored finds the same decisions through the store as well, and the file adds nothing on top
    const both = await run(firstDp.saved);
    expect(both.store.get(door)).toMatchObject({ discipline: { code: 'STR' } });
    expect(both.review.fileDecisionCount()).toBe(0);
    expect(both.review.staleCount()).toBe(0);
  });

  it('the saved time reads as an ISO time (IfcDateTime text or IFC2X3 seconds)', () => {
    expect(reviewedAtIso('2026-03-04T05:06:07')).toBe('2026-03-04T05:06:07.000Z');
    expect(reviewedAtIso(1772600767)).toBe('2026-03-04T05:06:07.000Z');
    expect(reviewedAtIso('nope')).toBe('');
  });
});
