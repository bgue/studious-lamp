// @vitest-environment node
// Batch mode of the headless core against the viewer's service: the same model, the same rules, the same values.
import { describe, expect, it } from 'vitest';
import { classifyModel, defaultSchema } from '../src/classify/core';
import { ClassifyService } from '../src/classify/service';
import { sidecarModel } from './classify-helpers';

class MemoryStorage {
  private m = new Map<string, string>();
  getItem(k: string): string | null { return this.m.get(k) ?? null; }
  setItem(k: string, v: string): void { this.m.set(k, v); }
  removeItem(k: string): void { this.m.delete(k); }
}

describe('classifyModel (batch) matches the viewer service, rules only', () => {
  it('gives the same discipline, facet and concrete values for FZK-Haus', async () => {
    const model = sidecarModel('fzk-haus');
    const batch = await classifyModel(model, { schema: defaultSchema() });
    const svc = new ClassifyService({ storage: new MemoryStorage() as never, keyStorages: { session: null, local: null } });
    svc.setModel(sidecarModel('fzk-haus'), 'fzk-haus');
    svc.patch({ provider: 'off' });
    svc.setConcreteEnabled(true); // the service default is off (experimental); the batch core always works the concrete sets out
    const results = await svc.classify('all');
    expect(batch.results.length).toBe(results.length);
    const byId = new Map(results.map((r) => [r.id, r]));
    for (const r of batch.results) expect(JSON.parse(JSON.stringify(r))).toEqual(JSON.parse(JSON.stringify(byId.get(r.id))));
    const f = svc.facetResults();
    expect(batch.facets.size).toBe(f.size);
    for (const [gid, set] of batch.facets) expect(JSON.parse(JSON.stringify(set))).toEqual(JSON.parse(JSON.stringify(f.get(gid))));
    const c = svc.concreteResults();
    expect(batch.concrete.size).toBe(c.size);
    for (const [gid, set] of batch.concrete) expect(JSON.parse(JSON.stringify(set))).toEqual(JSON.parse(JSON.stringify(c.get(gid))));
    expect(batch.stats.calls).toBe(0);
  });

  it('classifies a filtered set, and a facet subset', async () => {
    const model = sidecarModel('fzk-haus');
    const some = model.elements.slice(0, 5).map((e) => e.globalId);
    const b = await classifyModel(model, { schema: defaultSchema(), only: some, facets: ['discipline', 'Trade'] });
    expect(b.results.map((r) => r.id).sort()).toEqual([...some].sort());
    for (const set of b.facets.values()) expect(Object.keys(set)).toEqual(['Trade']);
    expect(b.concrete.size).toBe(0);
  });

  it('stops at --max-calls with a provider and reports aborted', async () => {
    const { createMockProvider } = await import('../src/classify/core');
    const model = sidecarModel('fzk-haus');
    const mock = createMockProvider();
    const b = await classifyModel(model, { schema: defaultSchema(), provider: mock, maxCalls: 1, facets: ['discipline'] });
    expect(b.stats.aborted).toBe(true);
    expect(mock.log.length).toBe(1);
  });
});
