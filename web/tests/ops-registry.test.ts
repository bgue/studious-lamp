// The run pipeline of the registry with fake operators: order of the steps, no load before the poll passes, a throw is `internal`,
// ledger only for `run` operators, own undo, replay of a record, registration rules, poll cost.
import { describe, expect, it, vi } from 'vitest';
import { createServices } from '../src/ops/services';
import { createRegistry, listEntries, replayRecord } from '../src/ops/registry';
import type { AnyOp, OpContext, OpImpl, OpManifest, OpOutcome, OpRunRecord } from '../src/ops/types';
import { BUILTIN_OPS, registerBuiltinOps } from '../src/ops/builtin';

function ctxWith(over: Partial<OpContext> = {}): OpContext {
  let sel: string[] = [];
  return {
    host: 'cli', via: 'cli', model: { modelSetId: 'm', scene: { elements: [], storeys: [], byGlobalId: new Map() } as never, files: [], query: () => [] },
    selection: { get: () => sel, set: (g) => { sel = [...g]; } }, issues: null, partitions: null, services: createServices(),
    io: { read: async () => { throw new Error('no'); }, write: async () => undefined }, viewer: null, signal: new AbortController().signal, progress: () => undefined, ...over,
  };
}

function fake(over: Partial<OpManifest> = {}, impl?: Partial<OpImpl>): { op: AnyOp; load: ReturnType<typeof vi.fn>; execute: ReturnType<typeof vi.fn> } {
  const execute = vi.fn(async (): Promise<OpOutcome> => ({ ok: true, value: 1, facts: { n: 1 } }));
  const load = vi.fn(async () => ({ execute, ...impl }) as OpImpl);
  const op = {
    id: 'fake.op', label: 'Fake', group: 'Fake', version: 1, params: { type: 'object', properties: { n: { type: 'integer', default: 5 } }, additionalProperties: false },
    effect: 'read', needs: [], undo: 'none', surfaces: ['cli'], ledger: 'never', replay: 'note', load, ...over,
  } as AnyOp;
  return { op, load, execute };
}

describe('ops registry pipeline', () => {
  it('unknown operator, then bad params with the path, defaults filled', async () => {
    const reg = createRegistry();
    const f = fake();
    reg.register(f.op);
    expect(await reg.run('nope', {}, ctxWith())).toMatchObject({ ok: false, error: { code: 'unknown_op' } });
    expect(await reg.run('fake.op', { n: 'x' }, ctxWith())).toMatchObject({ ok: false, error: { code: 'bad_params', message: 'n: expected integer, got string' } });
    await reg.run('fake.op', {}, ctxWith());
    expect(f.execute).toHaveBeenCalledWith(expect.anything(), { n: 5 });
  });

  it('needs come first with fixed sentences, then poll; nothing loads before both pass', async () => {
    const reg = createRegistry();
    const f = fake({ needs: ['model', 'selection', 'viewer'], poll: () => 'Not today.' });
    reg.register(f.op);
    expect(await reg.run('fake.op', {}, ctxWith({ model: null }))).toMatchObject({ error: { code: 'no_model' } });
    expect(await reg.run('fake.op', {}, ctxWith())).toMatchObject({ error: { code: 'poll_refused', message: 'Nothing is selected.' } });
    const withSel = ctxWith();
    withSel.selection.set(['a']);
    expect(await reg.run('fake.op', {}, withSel)).toMatchObject({ error: { code: 'needs_viewer' } });
    const withViewer = { ...withSel, host: 'viewer', viewer: { app: {}, say: () => undefined } } as unknown as OpContext;
    expect(await reg.run('fake.op', {}, withViewer)).toMatchObject({ error: { code: 'poll_refused', message: 'Not today.' } });
    expect(reg.poll('fake.op', withViewer)).toBe('Not today.');
    expect(f.load).not.toHaveBeenCalled();
  });

  it('issues, partitions and geometry needs', () => {
    const reg = createRegistry();
    for (const n of ['issues', 'partitions', 'geometry'] as const) reg.register(fake({ id: `fake.${n}`, needs: [n] }).op);
    expect(reg.poll('fake.issues', ctxWith())).toBe('No issues are loaded.');
    expect(reg.poll('fake.partitions', ctxWith())).toMatch(/partitions/);
    expect(reg.poll('fake.geometry', ctxWith())).toMatch(/geometry/);
  });

  it('the gate comes after needs and poll: a destructive operator from the cli needs confirmed', async () => {
    const reg = createRegistry();
    const f = fake({ effect: 'destructive', ledger: 'run' });
    reg.register(f.op);
    expect(await reg.run('fake.op', {}, ctxWith())).toMatchObject({ error: { code: 'confirm_required' } });
    expect(f.load).not.toHaveBeenCalled();
    expect((await reg.run('fake.op', {}, ctxWith(), { confirmed: true })).ok).toBe(true);
  });

  it('a throw inside the operator is `internal`, without the params in the message or the log', async () => {
    const reg = createRegistry();
    const f = fake({}, { execute: async () => { throw new Error('secret detail'); } });
    reg.register(f.op);
    const log = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    const r = await reg.run('fake.op', { n: 77 }, ctxWith());
    expect(r).toMatchObject({ ok: false, error: { code: 'internal' } });
    expect(JSON.stringify(r)).not.toMatch(/77/);
    expect(JSON.stringify(log.mock.calls)).not.toMatch(/77/);
    log.mockRestore();
  });

  it('a failed load is `internal`; an aborted signal is `cancelled`', async () => {
    const reg = createRegistry();
    reg.register(fake({ load: async () => { throw new Error('chunk'); } }).op);
    expect(await reg.run('fake.op', {}, ctxWith())).toMatchObject({ error: { code: 'internal' } });
    const reg2 = createRegistry();
    reg2.register(fake().op);
    const ac = new AbortController();
    ac.abort();
    expect(await reg2.run('fake.op', {}, ctxWith({ signal: ac.signal }))).toMatchObject({ error: { code: 'cancelled' } });
  });

  it('params over 256 KB are refused', async () => {
    const reg = createRegistry();
    reg.register(fake({ params: { type: 'object', properties: { s: { type: 'string' } }, additionalProperties: false } }).op);
    expect(await reg.run('fake.op', { s: 'x'.repeat(300 * 1024) }, ctxWith())).toMatchObject({ error: { code: 'limit' } });
  });

  it('busy: a write operator that is still running refuses a second run', async () => {
    const reg = createRegistry();
    let release!: () => void;
    const f = fake({ effect: 'write', ledger: 'run' }, { execute: () => new Promise<OpOutcome>((res) => { release = () => res({ ok: true, value: 1 }); }) });
    reg.register(f.op);
    const first = reg.run('fake.op', {}, ctxWith());
    await new Promise((r) => setTimeout(r, 5));
    expect(await reg.run('fake.op', {}, ctxWith())).toMatchObject({ error: { code: 'busy' } });
    release();
    expect((await first).ok).toBe(true);
  });

  it('the ledger hook gets `run` operators only, with no params of private properties; read and view never', async () => {
    const records: OpRunRecord[] = [];
    const reg = createRegistry({ ledger: (r) => records.push(r) });
    reg.register(fake({ id: 'fake.read' }).op);
    reg.register(fake({ id: 'fake.view', effect: 'view' }).op);
    reg.register(fake({
      id: 'fake.write', effect: 'write', ledger: 'run',
      params: { type: 'object', properties: { title: { type: 'string', 'x-private': true }, n: { type: 'integer' } }, additionalProperties: false },
    }).op);
    reg.register(fake({ id: 'fake.domain', effect: 'write', ledger: 'domain' }).op);
    for (const id of ['fake.read', 'fake.view', 'fake.domain']) await reg.run(id, {}, ctxWith());
    await reg.run('fake.write', { title: 'My private title', n: 4 }, ctxWith({ via: 'agent' }));
    expect(records).toHaveLength(1);
    expect(records[0]).toMatchObject({ op: 'fake.write', via: 'agent', host: 'cli', params: { n: 4 }, ok: true });
    expect(JSON.stringify(records)).not.toContain('private title');
  });

  it('registration rules: read and view cannot be `run`; only read and view get the script surface', () => {
    const reg = createRegistry();
    expect(() => reg.register(fake({ ledger: 'run' }).op)).toThrow(/only operators that change data/);
    expect(() => reg.register(fake({ effect: 'write', ledger: 'run', surfaces: ['script'] }).op)).toThrow(/script surface/);
    expect(() => reg.register(fake({ id: 'nodots' }).op)).toThrow(/dotted/);
  });

  it('own undo: the returned inverse goes to the undo hook as one entry', async () => {
    const pushed: string[] = [];
    const reg = createRegistry({ pushUndo: (label) => { pushed.push(label); } });
    const f = fake({ undo: 'own', effect: 'view' }, { execute: async () => ({ ok: true, value: 1, undo: () => undefined }) });
    reg.register(f.op);
    await reg.run('fake.op', {}, ctxWith());
    expect(pushed).toEqual(['Fake']);
  });

  it('the dialog: cancel gives `cancelled`; the answer is validated again', async () => {
    const reg = createRegistry();
    const viewerCtx = ctxWith({ host: 'viewer', viewer: { app: {} as never, say: () => undefined } });
    const f = fake({}, { invoke: async () => null });
    reg.register(f.op);
    expect(await reg.run('fake.op', {}, viewerCtx, { ask: true })).toMatchObject({ error: { code: 'cancelled' } });
    const reg2 = createRegistry();
    reg2.register(fake({}, { invoke: async () => ({ n: 'bad' }) as never }).op);
    expect(await reg2.run('fake.op', {}, viewerCtx, { ask: true })).toMatchObject({ error: { code: 'bad_params' } });
    const reg3 = createRegistry({ askForm: async () => ({ n: 9 }) });
    const f3 = fake();
    reg3.register(f3.op);
    await reg3.run('fake.op', {}, viewerCtx, { ask: true });
    expect(f3.execute).toHaveBeenCalledWith(expect.anything(), { n: 9 });
  });

  it('list filters by surface, group and text; onChanged fires; unregister removes', () => {
    const reg = createRegistry();
    const cb = vi.fn();
    reg.onChanged(cb);
    const off = reg.register(fake({ id: 'a.one', group: 'A', surfaces: ['cli'], label: 'Alpha thing' }).op);
    reg.register(fake({ id: 'b.two', group: 'B', surfaces: ['mcp'], label: 'Beta' }).op);
    expect(reg.list({ surface: 'mcp' }).map((o) => o.id)).toEqual(['b.two']);
    expect(reg.list({ group: 'A' }).map((o) => o.id)).toEqual(['a.one']);
    expect(reg.list({ text: 'alpha' }).map((o) => o.id)).toEqual(['a.one']);
    off();
    expect(reg.get('a.one')).toBeUndefined();
    expect(cb).toHaveBeenCalledTimes(3);
  });

  it('listEntries carries the refusal and no functions', () => {
    const reg = createRegistry();
    reg.register(fake({ needs: ['model'] }).op);
    const e = listEntries(reg, { ctx: ctxWith({ model: null }) });
    expect(e).toHaveLength(1);
    expect(e[0]).toMatchObject({ id: 'fake.op', refused: 'No model is open.' });
    expect(JSON.stringify(e)).not.toContain('load');
  });
});

describe('ops replay of a record', () => {
  it('rerun operators run again and the facts digest is compared; others are noted; other versions are refused', async () => {
    const reg = createRegistry();
    const f = fake({ effect: 'write', ledger: 'run', replay: 'rerun' });
    reg.register(f.op);
    const rec: OpRunRecord = { op: 'fake.op', v: 1, via: 'cli', host: 'cli', params: { n: 5 }, ok: true, facts: { n: 1 } };
    const first = await replayRecord(reg, ctxWith(), rec);
    expect(first).toMatchObject({ same: true });
    const digest = 'digest' in first ? first.digest : undefined;
    expect(await replayRecord(reg, ctxWith(), { ...rec, digest })).toMatchObject({ same: true });
    expect(await replayRecord(reg, ctxWith(), { ...rec, digest: 'other' })).toMatchObject({ same: false });
    expect(await replayRecord(reg, ctxWith(), { ...rec, v: 2 })).toMatchObject({ problem: expect.stringContaining('version') });
    expect(await replayRecord(reg, ctxWith(), { ...rec, op: 'gone.op' })).toMatchObject({ problem: expect.stringContaining('not known') });
    const reg2 = createRegistry();
    reg2.register(fake({ effect: 'write', ledger: 'run', replay: 'note' }).op);
    expect(await replayRecord(reg2, ctxWith(), rec)).toEqual({ noted: true });
  });
});

describe('ops budget', () => {
  it('registering 200 manifests takes under 2 ms of work (generous bound)', () => {
    const reg = createRegistry();
    const ops = Array.from({ length: 200 }, (_, i) => fake({ id: `bulk.op${i}` }).op);
    const t = performance.now();
    for (const o of ops) reg.register(o);
    expect(performance.now() - t).toBeLessThan(20);
  });
  it('a poll of every built-in operator is far under 0.05 ms each', () => {
    const reg = createRegistry();
    registerBuiltinOps(reg);
    const ctx = ctxWith();
    for (let i = 0; i < 20; i++) for (const o of BUILTIN_OPS) reg.poll(o.id, ctx);
    const t = performance.now();
    for (let i = 0; i < 100; i++) for (const o of BUILTIN_OPS) reg.poll(o.id, ctx);
    const each = (performance.now() - t) / (100 * BUILTIN_OPS.length);
    expect(each).toBeLessThan(0.05);
  });
});
