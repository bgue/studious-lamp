// Ledger replay on FZK-Haus: a ledger is recorded (rules-only classification, decisions, an id export), then replayed in both modes. Re-apply
// and re-derive give all same; a tampered line is a broken chain; a changed configuration is reported with its hash; the report holds nothing
// private. The CLI (tools/xray-replay.mjs) has its own file, tests/xray-replay-cli.test.ts.
import { beforeAll, describe, expect, it, vi } from 'vitest';
import { classifyModel } from '../src/classify/batch';
import { defaultSchema } from '../src/classify/schema';
import { createMockProvider } from '../src/classify/providers/mock';
import { configHash } from '../src/config/canonical';
import { packResult, resultsDigest } from '../src/ledger/digest';
import { nodeModels } from '../src/ledger/nodeModels';
import { createHeadlessReplayHost } from '../src/ledger/headlessHost';
import { readLedger, verifyLedger, writeLedger } from '../src/ledger/jsonl';
import { privacyProblems } from '../src/ledger/privacy';
import { rederiveLedger, replayLedger } from '../src/ledger/replay';
import { CONFIG_KINDS } from '../src/ledger/types';
import { Ledger } from '../src/ledger/recorder';
import { FZK_PATH, NAME, recordFzk, sha256Of, tamper } from './ledger-replay-helpers';
import type { Recorded } from './ledger-replay-helpers';
import { readFileSync } from 'node:fs';
import { wasmPath } from './ifcsave-helpers';

vi.setConfig({ testTimeout: 240000 });
let rec: Recorded;
beforeAll(async () => { rec = await recordFzk(); });

const models = () => nodeModels([{ name: NAME, bytes: new Uint8Array(readFileSync(FZK_PATH)) }], wasmPath, sha256Of);

describe('re-derive with the mock provider', () => {
  async function mockLedger(minConfidence: number): Promise<string> {
    const { header } = readLedger(rec.text);
    const m = await models()[0]!.load();
    const run = await classifyModel(m.model, { schema: defaultSchema(), facets: ['discipline'], provider: createMockProvider(), minConfidence: 0.5 });
    const l = new Ledger({ now: () => new Date(Date.UTC(2026, 10, 30, 11, 0, 0)), config: () => rec.config });
    await l.begin(header!.modelSet);
    l.record({ kind: 'classify.run', data: { provider: 'mock', modelIds: [], rulesMode: 'final', minConfidence, scope: { kind: 'all', elements: run.inputs.length }, digest: resultsDigest(run.results), resultsStored: true, results: run.results.map(packResult) } });
    return (await writeLedger(l.header(), l.events)).text;
  }
  it('reports no differences when the run is repeated as recorded', async () => {
    const r = await rederiveLedger(await mockLedger(0.5), { models: models() });
    expect(r.rederive!.events).toEqual([{ seq: 1, kind: 'classify.run', status: 'same' }]);
  });
  it('lists the elements that differ when the threshold of the run was another', async () => {
    const r = await rederiveLedger(await mockLedger(0.99), { models: models() });
    const e = r.rederive!.events[0]!;
    expect(e.status).toBe('differs');
    expect(e.diff![0]).toMatch(/^\d+ of \d+ elements differ$/);
    expect(e.diff![1]).toMatch(/^\S+: /);
    expect(r.differing).toHaveLength(1);
  });
});

describe('the recorded ledger', () => {
  it('carries the config hash in the header and in every event that depends on settings', async () => {
    const { header, events } = readLedger(rec.text);
    expect(header!.configHash).toBe(configHash(rec.config));
    expect(header!.config).toEqual(rec.config);
    const kinds = events.filter((e) => CONFIG_KINDS.has(e.kind));
    expect(kinds.map((e) => e.kind)).toEqual(['classify.run', 'export.concrete']);
    for (const e of kinds) expect((e.data as { configHash: string }).configHash).toBe(header!.configHash);
    expect(events.find((e) => e.kind === 'review.confirm')!.data).not.toHaveProperty('configHash');
    expect((await verifyLedger(rec.text)).ok).toBe(true);
  });
});

describe('replay of the FZK-Haus ledger', () => {
  it('re-apply: every event applied, the final decisions digest equals the recorded one', async () => {
    const m = await models()[0]!.load();
    const host = createHeadlessReplayHost([{ name: NAME, sha256: rec.sha256, model: m.model }]);
    const r = await replayLedger(rec.text, host, { mode: 'reapply' });
    expect(r.ok).toBe(true);
    expect(r.skipped).toEqual([]);
    expect(r.differing).toEqual([]);
    expect(r.commits).toBe(1);
    expect(r.digest.match).toBe(true);
    expect(r.digest.source).toBe('review.commit');
  });

  it('re-derive: the classification run and the id export are both same', async () => {
    const r = await rederiveLedger(rec.text, { models: models() });
    expect(r.ok).toBe(true);
    expect(r.rederive!.events.map((e) => [e.kind, e.status])).toEqual([['classify.run', 'same'], ['export.concrete', 'same']]);
    expect(r.rederive!.counts).toEqual({ same: 2, differs: 0, cannot: 0, inputs: 5 });
    expect(r.rederive!.config.same).toBe(true);
    expect(r.differing).toEqual([]);
  });

  it('replayLedger delegates to re-derive when it is given the models', async () => {
    const r = await replayLedger(rec.text, createHeadlessReplayHost([]), { mode: 'rederive', derive: { models: models() } });
    expect(r.mode).toBe('rederive');
    expect(r.rederive!.counts.same).toBe(2);
  });

  it('a tampered line is a broken chain, in both modes, and nothing is replayed', async () => {
    const bad = tamper(rec.text, 3, '"provider":"off"', '"provider":"mock"');
    const v = await verifyLedger(bad);
    expect(v.ok).toBe(false);
    expect(v.badLine).toBe(4);
    const a = await rederiveLedger(bad, { models: models() });
    expect(a.ok).toBe(false);
    expect(a.refused).toMatch(/does not verify: line 4/);
    expect(a.rederive).toBeUndefined();
    const m = await models()[0]!.load();
    const b = await replayLedger(bad, createHeadlessReplayHost([{ name: NAME, sha256: rec.sha256, model: m.model }]), { mode: 'reapply' });
    expect(b.refused).toMatch(/line 4/);
    expect(b.applied).toBe(0);
  });

  it('a changed configuration is reported with its hash, and the ids that move are listed', async () => {
    const changed = { ...rec.config, identity: { resolution: 20 } };
    const was = configHash(rec.config), now = configHash(changed);
    const r = await rederiveLedger(rec.text, { models: models(), config: changed });
    expect(r.ok).toBe(true);
    expect(r.rederive!.config).toEqual({ recorded: was, used: now, same: false });
    expect(r.differing[0]).toMatchObject({ kind: 'config' });
    expect(r.differing[0]!.what).toContain(was.slice(0, 12));
    expect(r.differing[0]!.what).toContain(now.slice(0, 12));
    const byKind = Object.fromEntries(r.rederive!.events.map((e) => [e.kind, e]));
    expect(byKind['classify.run']!.status).toBe('same');
    expect(byKind['export.concrete']!.status).toBe('differs');
    expect(byKind['export.concrete']!.configHash).toEqual({ recorded: was, used: now });
    const diff = byKind['export.concrete']!.diff!;
    expect(diff[0]).toBe(`configuration hash ${was.slice(0, 12)} -> ${now.slice(0, 12)}`);
    expect(diff).toContain('identity resolution 10 mm -> 20 mm');
    expect(diff.some((l) => /^\d+ of \d+ element ids differ$/.test(l))).toBe(true);
    expect(diff.length).toBeLessThanOrEqual(9);
  });

  it('says why an event cannot be re-derived: a model-backed provider, facets, saved files', async () => {
    const { header, events } = readLedger(rec.text);
    const run = events.find((e) => e.kind === 'classify.run')!;
    const l = new Ledger({ now: () => new Date(Date.UTC(2026, 10, 30, 10, 0, 0)), config: () => rec.config });
    await l.begin(header!.modelSet);
    l.record({ kind: 'classify.run', data: { ...(run.data as object), provider: 'decision', modelIds: ['some-model'] } });
    l.record({ kind: 'facets.run', data: { facets: ['Trade'], digest: 'x' } });
    l.record({ kind: 'save.ifc', data: { files: 1 } });
    const text = (await writeLedger(l.header(), l.events)).text;
    const r = await rederiveLedger(text, { models: models() });
    const by = Object.fromEntries(r.rederive!.events.map((e) => [e.kind, e]));
    expect(by['classify.run']).toMatchObject({ status: 'cannot' });
    expect(by['classify.run']!.reason).toMatch(/"decision" is model-backed and cannot run under Node/);
    expect(by['facets.run']!.status).toBe('cannot');
    expect(by['save.ifc']!.reason).toMatch(/save pipeline/);
    expect(r.rederive!.counts).toMatchObject({ same: 0, differs: 0, cannot: 3 });
  });

  it('a different model file is refused unless taken as a revision; a missing one cannot be derived on', async () => {
    const other = nodeModels([{ name: NAME, bytes: new Uint8Array([1, 2, 3]) }], wasmPath, sha256Of);
    const r = await rederiveLedger(rec.text, { models: other });
    expect(r.refused).toMatch(/differs? from the file given/);
    const none = await rederiveLedger(rec.text, { models: [] });
    expect(none.ok).toBe(true);
    expect(none.rederive!.events.every((e) => e.status === 'cannot' && /was not given/.test(e.reason!))).toBe(true);
  });

  it('the report holds no key, token or reviewer name', async () => {
    // a ledger written without the recorder's scrub: a reviewer, a note and a key in the events
    const { header, events } = readLedger(rec.text);
    const dirty = events.map((e) => (e.kind === 'review.correct' ? { ...e, data: { ...(e.data as object), reviewer: 'Alice Example', note: 'call Alice', apiKey: 'sk-secret-123' } } : e));
    const text = (await writeLedger(header!, dirty)).text;
    const m = await models()[0]!.load();
    const a = await rederiveLedger(text, { models: models() });
    const b = await replayLedger(text, createHeadlessReplayHost([{ name: NAME, sha256: rec.sha256, model: m.model }]), { mode: 'reapply' });
    for (const r of [a, b]) {
      const json = JSON.stringify(r);
      expect(json).not.toMatch(/Alice|sk-secret|apiKey|reviewer/i);
      expect(privacyProblems(json)).toEqual([]);
    }
  });
});
