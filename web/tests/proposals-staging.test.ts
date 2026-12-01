// Staging: a pending proposal is not in project.topics, so BCF export and exportZip never include it; accept moves it in. The author
// stays the user's configured author or "unknown" and localStorage `xray.bcf.author` is never written. Uses the real BcfController
// (captureProposal, adoptProposal, exportZip) on a stub viewer.
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { PerspectiveCamera, Vector3 } from 'three';
import { BcfController } from '../src/bcf/controller';
import { parseBcf } from '../src/bcf/parse';
import { writeBcf } from '../src/bcf/write';
import { ProposalService, ProposalStore, isError } from '../src/issues/proposals';
import type { ProposalHost } from '../src/issues/proposals';
import { record } from '../src/ledger/recorder';

const GUIDS = ['2XPyKWY018sA1ygZKgQPtU', '3PfS__Y_DBAfq5naM6zD2Z', '0Hq1k9GBj3nQxZ3wWw8dRk'];

function stubApp() {
  const elements = GUIDS.map((g) => ({ globalId: g, bounds: [0, 0, 0, 1, 1, 1], ifcClass: 'IfcWall' }));
  const camera = new PerspectiveCamera(45, 1.5, 0.1, 100);
  camera.position.set(10, 8, 12);
  camera.lookAt(0, 0, 0);
  return {
    loaded: { model: { originShift: [0, 0, 0] } },
    modelName: 'A.ifc',
    selection: [] as number[],
    selectIds(ids: number[]) { this.selection = ids; },
    canvas: { width: 0, height: 0 },
    renderer: { camera, controls: { target: new Vector3(0, 0, 0), update() {} }, state: { alpha: new Float32Array(3).fill(1) }, markDirty() {}, render() {} },
    controller: { model: { elements, byGlobalId: new Map(GUIDS.map((g, i) => [g, i])) }, settings: { overrides: { userHides: new Set<number>() } }, settle() {} },
  };
}

class FakeStorage {
  items = new Map<string, string>();
  writes: string[] = [];
  getItem(k: string) { return this.items.get(k) ?? null; }
  setItem(k: string, v: string) { this.writes.push(k); this.items.set(k, v); }
}

let storage: FakeStorage;
beforeEach(() => {
  storage = new FakeStorage();
  (globalThis as unknown as { window: unknown }).window = { localStorage: storage };
});
afterEach(() => {
  delete (globalThis as unknown as { window?: unknown }).window;
});

function rig() {
  const app = stubApp();
  const bcf = new BcfController(app as never);
  const events: Array<{ kind: string; via?: unknown }> = [];
  const host: ProposalHost = {
    hasModel: () => !!app.loaded,
    hasGlobalId: (g) => bcf.hasGlobalId(g),
    capture: (a) => bcf.captureProposal(a),
    inScope: (t) => bcf.scopeOf(t).visible,
    adopt: (t) => bcf.adoptProposal(t),
    record: (kind, t, what) => { events.push({ kind, via: what['via'] }); void t; },
    topics: () => bcf.currentTopics,
    now: () => Date.now(),
  };
  const store = new ProposalStore();
  const svc = new ProposalService(store, host);
  bcf.stagedTopic = (g) => store.get(g)?.topic;
  return { app, bcf, svc, store, events };
}

describe('staging', () => {
  it('keeps a pending proposal out of project.topics, the BCF writer and exportZip', async () => {
    const { bcf, svc } = rig();
    const r = await svc.propose({ title: 'Pending one', globalIds: [GUIDS[0]!], say: 's' });
    expect(isError(r)).toBe(false);
    expect(bcf.project.topics).toHaveLength(0);
    expect(bcf.topics).toHaveLength(0);
    expect(bcf.currentTopics).toHaveLength(0);
    for (const version of ['2.1', '3.0'] as const) {
      const viaWriter = await parseBcf(await writeBcf(bcf.project, version));
      expect(viaWriter.topics).toHaveLength(0);
      const viaZip = await parseBcf(await bcf.exportZip(version));
      expect(viaZip.topics).toHaveLength(0);
    }
  });

  it('exports only the accepted proposal, with label agent and status Draft, once accepted', async () => {
    const { bcf, svc } = rig();
    const a = await svc.propose({ title: 'Accept me', globalIds: [GUIDS[0]!], priority: 'High', say: 's' });
    await svc.propose({ title: 'Leave me', globalIds: [GUIDS[1]!], say: 's' });
    await svc.propose({ title: 'Drop me', globalIds: [GUIDS[2]!], say: 's' });
    const drop = svc.pending().find((p) => p.topic.title === 'Drop me')!;
    svc.accept((a as { proposalId: string }).proposalId);
    svc.discard(drop.id);
    for (const version of ['2.1', '3.0'] as const) {
      const back = await parseBcf(await bcf.exportZip(version));
      expect(back.topics.map((t) => t.title)).toEqual(['Accept me']);
      expect(back.topics[0]).toMatchObject({ topicStatus: 'Draft', priority: 'High', labels: ['agent'] });
    }
    expect(svc.pending().map((p) => p.topic.title)).toEqual(['Leave me']);
    expect(bcf.topics.map((t) => t.title)).toEqual(['Accept me']);
    expect(bcf.topics[0]!.pinNumber).toBeGreaterThan(0);
  });

  it('applies a staged viewpoint through applyViewpoint (the row click)', async () => {
    const { bcf, svc, app } = rig();
    const a = (await svc.propose({ title: 'View me', globalIds: [GUIDS[1]!], say: 's' })) as { proposalId: string };
    expect(isError(a)).toBe(false);
    const staged = svc.pending()[0]!.topic;
    expect(staged.viewpoints[0]!.data!.selection).toHaveLength(1);
    expect(bcf.stagedTopic!(a.proposalId)).toBe(staged);
    // The viewer stub has no clip or fly support; the lookup must at least find the topic (no "No issue" status).
    try { bcf.applyViewpoint(a.proposalId, staged.viewpoints[0]!.guid); } catch { /* stub viewer */ }
    expect(bcf.status).not.toContain('No issue');
    void app;
  });

  it('saved IFC cannot reach proposals: src/ifcsave imports neither the BCF controller nor the proposals', () => {
    const dir = fileURLToPath(new URL('../src/ifcsave/', import.meta.url));
    const files = (globalThis as unknown as { process: { getBuiltinModule(n: string): { readdirSync(p: string): string[] } } }).process.getBuiltinModule('node:fs').readdirSync(dir).filter((f) => f.endsWith('.ts'));
    expect(files.length).toBeGreaterThan(0);
    for (const f of files) {
      const text = readFileSync(dir + f, 'utf8');
      expect(text, f).not.toMatch(/issues\/proposals|bcf\/controller|plugins\/bcf|plugins\/issues/);
    }
  });
});

describe('author', () => {
  it('uses "unknown" when none is configured, never writes localStorage, and ignores a smuggled author', async () => {
    const { bcf, svc, events } = rig();
    const r = (await svc.propose({ title: 'Who', globalIds: [GUIDS[0]!], author: 'Mallory', creationAuthor: 'Mallory', say: 's' } as never)) as { proposalId: string };
    expect(isError(r)).toBe(false);
    expect(svc.pending()[0]!.topic.creationAuthor).toBe('unknown');
    svc.accept(r.proposalId);
    expect(bcf.topics[0]!.creationAuthor).toBe('unknown');
    expect(bcf.author).toBe('');
    expect(storage.writes).toEqual([]);
    expect(storage.getItem('xray.bcf.author')).toBeNull();
    expect(events.every((e) => e.via === 'agent')).toBe(true);
  });

  it('keeps the configured author and leaves the stored value untouched', async () => {
    storage.items.set('xray.bcf.author', 'Ana');
    const { bcf, svc } = rig();
    expect(bcf.author).toBe('Ana');
    const r = (await svc.propose({ title: 'Who 2', globalIds: [GUIDS[0]!], author: 'Mallory', say: 's' } as never)) as { proposalId: string };
    expect(svc.pending()[0]!.topic.creationAuthor).toBe('Ana');
    svc.accept(r.proposalId);
    svc.discard('nope');
    expect(bcf.author).toBe('Ana');
    expect(storage.items.get('xray.bcf.author')).toBe('Ana');
    expect(storage.writes).toEqual([]);
  });

  it('captureProposal never calls setAuthor', () => {
    const text = readFileSync(fileURLToPath(new URL('../src/bcf/controller.ts', import.meta.url)), 'utf8');
    const i = text.indexOf('captureProposal(');
    const body = text.slice(i, text.indexOf('adoptProposal(', i));
    expect(body).not.toContain('setAuthor');
    expect(record).toBeTypeOf('function');
  });
});
