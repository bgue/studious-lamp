// classify.override.set / clear over a fake classify API, and clash.raiseIssues / penetrations.raiseIssues over a fake `window.__xrayClash`.
import { afterEach, describe, expect, it } from 'vitest';
import { BUILTIN_OPS, registerBuiltinOps } from '../src/ops/builtin';
import { GAP_OPS } from '../src/ops/gapOps';
import { createRegistry } from '../src/ops/registry';
import { createServices } from '../src/ops/services';
import type { OpContext, OpOutcome, OpParams } from '../src/ops/types';

const reg = createRegistry();
registerBuiltinOps(reg);
type R = { id: string; source: string; discipline: { code: string }; subDiscipline: { code: string } | null; masterformat: { division: string } | null };

function build(sel: string[] = []) {
  const results = new Map<string, R>([
    ['G1', { id: 'G1', source: 'rules', discipline: { code: 'ARC' }, subDiscipline: null, masterformat: null }],
    ['G2', { id: 'G2', source: 'manual', discipline: { code: 'STR' }, subDiscipline: { code: 'beam' }, masterformat: { division: '03' } }],
  ]);
  const calls: string[] = [];
  const removed: string[][] = [];
  const classify = {
    results: () => [...results.values()],
    override: (id: string, p: { discipline?: string; subDiscipline?: string | null; masterformat?: string | null }) => {
      if (p.discipline === 'XXX') throw new Error('The discipline "XXX" is not in the schema.');
      const r: R = { id, source: 'manual', discipline: { code: p.discipline ?? 'ARC' }, subDiscipline: p.subDiscipline ? { code: p.subDiscipline } : null, masterformat: p.masterformat ? { division: p.masterformat } : null };
      results.set(id, r); calls.push(`override ${id}`); return r;
    },
    removeOverride: (id: string) => { results.delete(id); calls.push(`remove ${id}`); },
    adoptResults: (rs: R[]) => { for (const r of rs) results.set(r.id, r); return rs.length; },
  };
  const raised: Array<[string, unknown]> = [];
  const clash = {
    config: { maxBatch: 200 },
    fresh: 3,
    preview() { return this.fresh < 0 ? null : { fresh: this.fresh, already: 1, resolved: 0 }; },
    async raise(check: string, o?: { limit?: number }) { raised.push([check, o]); return { check, counts: { fresh: this.fresh, already: 1, resolved: 0 }, raised: ['g-a', 'g-b'], failed: [], skipped: 0, flagged: 0, backAgain: 0, closable: 0, cancelled: false }; },
  };
  (globalThis as unknown as { window: unknown }).window = { __xrayClassify: classify, __xrayClash: clash };
  const ctx = {
    host: 'viewer', via: 'palette', model: { modelSetId: 'm', scene: {} as never, files: [], query: () => [] }, selection: { get: () => sel, set: () => undefined },
    issues: { topics: () => [], adopt: () => undefined, remove: (g: string[]) => { removed.push(g); return g.length; } }, partitions: null, services: createServices(),
    io: { read: async () => ({ name: 'x', bytes: new Uint8Array() }), write: async () => undefined }, viewer: { app: { geometry: {} }, say: () => undefined }, signal: new AbortController().signal, progress: () => undefined,
  } as unknown as OpContext;
  return { ctx, results, calls, raised, removed, clash };
}
const run = (id: string, p: OpParams, c: OpContext): Promise<OpOutcome> => reg.run(id, p, c, {});
const val = (o: OpOutcome): Record<string, unknown> => { expect(o.ok, JSON.stringify(o)).toBe(true); return (o as { value: Record<string, unknown> }).value; };
const err = (o: OpOutcome): string => { expect(o.ok).toBe(false); return (o as { error: { message: string } }).error.message; };
afterEach(() => { delete (globalThis as { window?: unknown }).window; });

describe('manifests', () => {
  it('registers four write operators without the script surface', () => {
    expect(GAP_OPS.map((o) => o.id)).toEqual(['classify.override.set', 'classify.override.clear', 'clash.raiseIssues', 'penetrations.raiseIssues']);
    for (const o of GAP_OPS) { expect(o.effect).toBe('write'); expect(o.surfaces).not.toContain('script'); expect(BUILTIN_OPS.find((b) => b.id === o.id)).toBeDefined(); }
  });
});

describe('classify overrides', () => {
  it('sets the elements or the selection and undoes to the earlier results', async () => {
    const t = build(['G1', 'G2']);
    const o = await run('classify.override.set', { discipline: 'MEP' }, t.ctx);
    expect(val(o)).toMatchObject({ set: 2, discipline: 'MEP' });
    expect(t.results.get('G1')!.source).toBe('manual');
    (o as { undo?: () => void }).undo?.();
    expect(t.results.get('G1')).toMatchObject({ source: 'rules', discipline: { code: 'ARC' } });
    expect(t.results.get('G2')).toMatchObject({ source: 'manual', discipline: { code: 'STR' }, subDiscipline: { code: 'beam' } });
  });
  it('refuses a code that is not in the schema and an empty list', async () => {
    const t = build();
    expect(err(await run('classify.override.set', { discipline: 'XXX', elements: ['G1'] }, t.ctx))).toContain('not in the schema');
    expect(err(await run('classify.override.set', { discipline: 'MEP' }, t.ctx))).toContain('elements');
  });
  it('clears only hand-made results and undoes', async () => {
    const t = build();
    const o = await run('classify.override.clear', { elements: ['G1', 'G2'] }, t.ctx);
    expect(val(o)).toMatchObject({ cleared: 1, noOverride: 1 });
    expect(t.results.has('G2')).toBe(false);
    (o as { undo?: () => void }).undo?.();
    expect(t.results.get('G2')).toMatchObject({ source: 'manual', discipline: { code: 'STR' } });
  });
});

describe('raise issues', () => {
  it('raises from the check, counts with dryRun, and undoes by removing the issues', async () => {
    const t = build();
    expect(val(await run('clash.raiseIssues', { dryRun: true }, t.ctx))).toMatchObject({ fresh: 3, already: 1 });
    expect(t.raised).toHaveLength(0);
    const o = await run('penetrations.raiseIssues', { limit: 2 }, t.ctx);
    expect(val(o).raised).toEqual(['g-a', 'g-b']);
    expect(t.raised).toEqual([['penetration', { limit: 2 }]]);
    (o as { undo?: () => void }).undo?.();
    expect(t.removed).toEqual([['g-a', 'g-b']]);
  });
  it('asks for a limit above the batch size and says when the check has not run', async () => {
    const t = build();
    t.clash.fresh = 500;
    expect(err(await run('clash.raiseIssues', { check: 'clearance' }, t.ctx))).toContain('limit');
    t.clash.fresh = -1;
    expect(err(await run('clash.raiseIssues', {}, t.ctx))).toContain('penetrations.run');
  });
});
