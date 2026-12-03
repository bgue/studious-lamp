// J2: the partition operators (partition.compute, partition.locate, partition.rename) on Process-Plant, with the op.run record, the first-use
// compute in slices, and a rename that survives a re-run. Headless context, no viewer.
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { beforeAll, describe, expect, it } from 'vitest';
import { privacyProblems } from '../src/ledger/privacy';
import { createHeadlessContext } from '../src/ops/headlessContext';
import type { HeadlessContext } from '../src/ops/headlessContext';
import { registerBuiltinOps } from '../src/ops/builtin';
import { createRegistry } from '../src/ops/registry';
import type { OpContext, OpRunRecord } from '../src/ops/types';
import { createPartitionRuntime } from '../src/partition/runtime';
import { modelIfc, wasmPath } from './ifcsave-helpers';

const records: OpRunRecord[] = [];
const reg = createRegistry({ ledger: (r) => records.push(r) });
registerBuiltinOps(reg);
let hc: HeadlessContext;
let ctx: OpContext;

beforeAll(async () => {
  const bytes = new Uint8Array(readFileSync(modelIfc('Process-Plant.ifc')));
  hc = await createHeadlessContext({ files: [{ name: 'Process-Plant.ifc', bytes }], wasmPath, io: { read: async () => { throw new Error('no'); }, write: async () => undefined } });
  ctx = hc.ctx;
}, 120000);

describe('partition operators', () => {
  it('are registered with the right effects, surfaces and a ledger run for the data changers', () => {
    expect(reg.get('partition.compute')).toMatchObject({ effect: 'write', ledger: 'run', replay: 'rerun' });
    expect(reg.get('partition.rename')).toMatchObject({ effect: 'write', ledger: 'run' });
    expect(reg.get('partition.locate')).toMatchObject({ effect: 'read', ledger: 'never' });
    expect(reg.get('partition.locate')!.surfaces).toContain('script');
    expect(reg.get('issues.import')).toMatchObject({ effect: 'write', ledger: 'domain' });
  });

  it('nothing is computed until the first use', () => {
    expect(ctx.partitions!.current()).toBeNull();
  });

  it('partition.locate computes on first use and gives the path of an element', async () => {
    const scene = ctx.model!.scene;
    const gid = scene.elements.find((e) => e.props?.['Attr.Tag'])!.globalId;
    const r = await reg.run('partition.locate', { globalId: gid }, ctx);
    expect(r.ok).toBe(true);
    if (!r.ok) return;
    expect(ctx.partitions!.current()).not.toBeNull();
    expect((r.value as { text: string }).text).toMatch(/\S/);
    expect(r.facts).toMatchObject({ entries: expect.any(Number) });
    // no record for a read
    expect(records.filter((x) => x.op === 'partition.locate')).toHaveLength(0);
  });

  it('partition.locate by point and by tag; bad parameters are refused with a reason', async () => {
    const byPoint = await reg.run('partition.locate', { point: [0, 0, 0] }, ctx);
    expect(byPoint.ok).toBe(true);
    expect((await reg.run('partition.locate', {}, ctx))).toMatchObject({ ok: false, error: { code: 'bad_params' } });
    expect((await reg.run('partition.locate', { point: [1, 2] }, ctx))).toMatchObject({ ok: false, error: { code: 'bad_params' } });
    expect((await reg.run('partition.locate', { globalId: 'nope' }, ctx))).toMatchObject({ ok: false, error: { code: 'bad_params' } });
    expect((await reg.run('partition.locate', { tag: 'P-101' }, ctx)).ok).toBe(true);
  });

  it('partition.compute reports schemes, records op.run with scrubbed params and clean facts', async () => {
    const r = await reg.run('partition.compute', { clusterGap: 9, tagPattern: '^(?<unit>[A-Z]+)' }, ctx);
    expect(r.ok).toBe(true);
    if (!r.ok) return;
    const v = r.value as { schemes: Array<{ id: string; inPath: boolean; coverage: number }>; hash: string };
    expect(v.schemes.map((s) => s.id)).toContain('storey');
    expect(v.schemes.find((s) => s.id === 'storey')!.inPath).toBe(true);
    const rec = records.find((x) => x.op === 'partition.compute')!;
    expect(rec).toBeDefined();
    expect(rec.params).toMatchObject({ clusterGap: 9 });
    expect(rec.params['tagPattern']).toBe('^(?<unit>[A-Z]+)');
    expect(await reg.run('partition.compute', { tagPattern: 'x'.repeat(201) }, ctx)).toMatchObject({ ok: false, error: { code: 'bad_params' } }); // schema: 200 characters
    expect(rec.facts).toMatchObject({ schemes: expect.any(Number), cells: expect.any(Number) });
    expect(rec.digest).toMatch(/^[0-9a-f]{64}$/);
    expect(privacyProblems(JSON.stringify(rec))).toEqual([]);
  });

  it('partition.compute with the same parameters twice gives the same hash (deterministic)', async () => {
    const a = await reg.run('partition.compute', { clusterGap: 6 }, ctx);
    const b = await reg.run('partition.compute', { clusterGap: 6 }, ctx);
    expect(a.ok && b.ok && (a.value as { hash: string }).hash === (b.value as { hash: string }).hash).toBe(true);
  });

  it('partition.compute rejects values outside the schema', async () => {
    expect(await reg.run('partition.compute', { clusterGap: 0 }, ctx)).toMatchObject({ ok: false, error: { code: 'bad_params' } });
    expect(await reg.run('partition.compute', { off: ['nope'] }, ctx)).toMatchObject({ ok: false, error: { code: 'bad_params' } });
  });

  it('partition.rename names a cell; the name is not in the record; it survives a re-run', async () => {
    const set = ctx.partitions!.current()!;
    const storey = set.schemes.find((s) => s.id === 'storey')!;
    const cell = storey.cells[0]!;
    const r = await reg.run('partition.rename', { scheme: 'storey', cell: cell.key, name: 'Ground deck' }, ctx);
    expect(r.ok).toBe(true);
    expect(ctx.partitions!.current()!.schemes.find((s) => s.id === 'storey')!.cells.find((c) => c.key === cell.key)).toMatchObject({ name: 'Ground deck', naming: 'user' });
    const rec = records.filter((x) => x.op === 'partition.rename').at(-1)!;
    expect(JSON.stringify(rec)).not.toContain('Ground deck');
    expect(rec.params).toMatchObject({ scheme: 'storey', cell: cell.key });
    await reg.run('partition.compute', { clusterGap: 7 }, ctx);
    expect(ctx.partitions!.current()!.schemes.find((s) => s.id === 'storey')!.cells.find((c) => c.key === cell.key)!.name).toBe('Ground deck');
    const unknown = await reg.run('partition.rename', { scheme: 'storey', cell: 'no-such-cell', name: 'X' }, ctx);
    expect(unknown).toMatchObject({ ok: false, error: { code: 'bad_params' } });
  });
});

describe('the runtime computes in slices', () => {
  it('yields to the host between slices and keeps every slice short', async () => {
    const scene = ctx.model!.scene;
    let yields = 0;
    const rt = createPartitionRuntime({ scene, modelSetId: 'slices', storage: null, sliceMs: 0, yielder: async () => { yields++; } });
    expect(rt.current()).toBeNull();
    const run = await rt.compute();
    expect(yields).toBeGreaterThan(3);
    expect(run.slices).toBeGreaterThan(3);
    expect(run.maxSliceMs).toBeLessThan(200);
    expect(rt.locator()).not.toBeNull();
  });

  it('calls in a row are serialised and ensure() computes once', async () => {
    const scene = ctx.model!.scene;
    const rt = createPartitionRuntime({ scene, modelSetId: 'once', storage: null, yielder: async () => undefined });
    const [a, b] = await Promise.all([rt.ensure(), rt.ensure()]);
    expect(a).toBe(b);
  });

  it('keeps the stored result and the user names in storage between sessions', async () => {
    const scene = ctx.model!.scene;
    const mem = new Map<string, string>();
    const storage = { getItem: (k: string) => mem.get(k) ?? null, setItem: (k: string, v: string) => void mem.set(k, v) };
    const first = createPartitionRuntime({ scene, modelSetId: 'persist', storage, yielder: async () => undefined });
    const set = await first.ensure();
    const cell = set.schemes.find((s) => s.id === 'storey')!.cells[0]!;
    expect(first.rename('storey', cell.key, '  Main   floor ')).toBe(true);
    expect(first.rename('storey', cell.key, '   ')).toBe(false);
    expect([...mem.keys()]).toEqual(['xray.partitions.persist']);
    const second = createPartitionRuntime({ scene, modelSetId: 'persist', storage, yielder: async () => undefined });
    const again = await second.ensure();
    expect(again.schemes.find((s) => s.id === 'storey')!.cells.find((c) => c.key === cell.key)!.name).toBe('Main floor');
  });
});
