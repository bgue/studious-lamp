// The 4D schedule operators over a fake `window.__xray4dSchedule`: load, baseline, link with undo, assign with undo, the activity list, the
// configuration files, and play / pause / stop.
import { afterEach, describe, expect, it } from 'vitest';
import { setScorePlayer } from '../src/anim/score';
import { BUILTIN_OPS, registerBuiltinOps } from '../src/ops/builtin';
import { createRegistry } from '../src/ops/registry';
import { createServices } from '../src/ops/services';
import type { OpContext, OpOutcome, OpParams } from '../src/ops/types';
import { FOURD_OPS } from '../src/map4d/fourdOps';

const reg = createRegistry();
registerBuiltinOps(reg);
const day = (s: string): number => Date.parse(s);

function build(sel: string[] = []) {
  const log: string[] = [];
  const written: Array<{ name: string; data: string }> = [];
  let links: Array<Record<string, unknown>> = [{ id: 'a', activity: 'A100', role: 'build', elements: ['G1'], status: 'accepted' }];
  let config: Record<string, unknown> = { v: 1 };
  const api = {
    modelSchedule: { available: false, file: '' },
    load: (_i: unknown, name: string, project?: string) => { log.push(`load ${name} ${project ?? ''}`); return name.endsWith('.xer') ? { ok: true, message: 'Read 3 activities' } : { ok: false, message: 'Not a schedule' }; },
    useModelSchedule: async () => ({ ok: true, message: 'Model schedule' }),
    loadBaseline: (_i: unknown, name: string) => { log.push(`baseline ${name}`); return { ok: true, message: 'Baseline set' }; },
    clearBaseline: () => { log.push('clear'); },
    summary: () => ({ tasks: 3, project: 'P1' }),
    link: () => ({ accepted: 2, proposed: 1, rejected: 0, elements: { linked: 5 }, activities: { linked: 2 } }),
    links: () => ({ links: links.map((l) => ({ ...l })) }),
    restoreLinks: (l: Array<Record<string, unknown>>) => { links = l; },
    assign: (code: string, ids: string[]) => {
      if (code === 'NOPE') return { ok: false as const, error: 'No activity "NOPE" in the schedule.' };
      const previous = links.map((l) => ({ ...l }));
      links = [...links, { id: 'n', activity: code, elements: ids }];
      return { ok: true as const, link: 'n', linked: ids.length, unknown: [], previous };
    },
    plan: () => (log.includes('noplan') ? { error: 'x' } : {}),
    activities: () => [
      { code: 'A100', name: 'Footings', start: day('2026-03-01'), end: day('2026-03-10'), milestone: false, critical: true, elements: 4, percent: 50, trade: 'Concrete' },
      { code: 'A200', name: 'Walls', start: day('2026-03-11'), end: day('2026-03-20'), milestone: false, critical: false, elements: 0 },
    ],
    exportConfig: () => '{"v":1}',
    config: () => config,
    setConfig: (c: Record<string, unknown>) => { config = c; },
    loadConfig: (t: string) => (t.includes('bad') ? { config: null, problems: ['Not JSON'] } : (config = { v: 2 }, { config, problems: ['style.x left out'] })),
    play: async (from?: number) => { log.push(`play ${from ?? ''}`); return { ok: true, message: 'Playing' }; },
    stop: () => { log.push('stop'); },
  };
  (globalThis as unknown as { window: unknown }).window = { __xray4dSchedule: api };
  const files: Record<string, string> = { 'a.xer': 'xer', 'cfg.json': '{}', 'bad.json': 'bad', 'plan.csv': 'x' };
  const ctx = {
    host: 'viewer', via: 'palette', model: { modelSetId: 'm', scene: {} as never, files: [], query: () => [] }, selection: { get: () => sel, set: () => undefined }, issues: null, partitions: null, services: createServices(),
    io: { read: async (r: { $file: string }) => { if (!(r.$file in files)) throw new Error('no such file'); return { name: r.$file, bytes: new TextEncoder().encode(files[r.$file]) }; }, write: async (name: string, data: string) => { written.push({ name, data }); } },
    viewer: { app: {}, say: () => undefined }, signal: new AbortController().signal, progress: () => undefined,
  } as unknown as OpContext;
  return { ctx, log, written, links: () => links };
}
const run = (id: string, p: OpParams, c: OpContext, via: 'palette' | 'script' = 'palette'): Promise<OpOutcome> => reg.run(id, p, { ...c, via }, via === 'script' && id === 'fourd.config.save' ? { scriptExport: true } : {});
const val = (o: OpOutcome): Record<string, unknown> => { expect(o.ok, JSON.stringify(o)).toBe(true); return (o as { value: Record<string, unknown> }).value; };
const err = (o: OpOutcome): string => { expect(o.ok).toBe(false); return (o as { error: { message: string } }).error.message; };
afterEach(() => { setScorePlayer(null); delete (globalThis as { window?: unknown }).window; });

describe('manifests', () => {
  it('registers the 4D operators; only read, view and export have the script surface', () => {
    expect(FOURD_OPS.map((o) => [o.id, o.effect])).toEqual([
      ['fourd.load', 'write'], ['fourd.baseline', 'write'], ['fourd.link', 'write'], ['fourd.assign', 'write'], ['fourd.activities', 'read'],
      ['fourd.config.save', 'export'], ['fourd.config.load', 'write'], ['fourd.play', 'view'], ['fourd.pause', 'view'], ['fourd.stop', 'view'],
    ]);
    for (const o of FOURD_OPS) {
      expect(BUILTIN_OPS.find((b) => b.id === o.id), o.id).toBeDefined();
      expect(o.surfaces.includes('script'), o.id).toBe(o.effect !== 'write');
    }
  });
});

describe('load and baseline', () => {
  it('reads a schedule file and reports the summary', async () => {
    const t = build();
    const v = val(await run('fourd.load', { file: { $file: 'a.xer' }, project: 'P1' }, t.ctx));
    expect(v).toMatchObject({ tasks: 3, project: 'P1', source: 'a.xer' });
    expect(t.log).toContain('load a.xer P1');
  });
  it('refuses a file that is no schedule, a missing file, and the model schedule when there is none', async () => {
    const t = build();
    expect(err(await run('fourd.load', { file: { $file: 'plan.csv' } }, t.ctx))).toContain('Not a schedule');
    expect(err(await run('fourd.load', { file: { $file: 'zzz' } }, t.ctx))).toContain('Could not read');
    expect(err(await run('fourd.load', { fromModel: true }, t.ctx))).toContain('no work schedule');
  });
  it('sets and clears the baseline', async () => {
    const t = build();
    expect(val(await run('fourd.baseline', { file: { $file: 'a.xer' } }, t.ctx)).baseline).toBe('a.xer');
    await run('fourd.baseline', { clear: true }, t.ctx);
    expect(t.log).toEqual(['baseline a.xer', 'clear']);
  });
});

describe('link and assign', () => {
  it('links and undoes to the earlier links', async () => {
    const t = build();
    const out = await run('fourd.link', {}, t.ctx);
    expect(val(out)).toMatchObject({ accepted: 2, proposed: 1, elementsLinked: 5 });
    await run('fourd.assign', { activity: 'A200', elements: ['G9'] }, t.ctx);
    expect(t.links()).toHaveLength(2);
  });
  it('assigns the elements or the selection and undoes it', async () => {
    const t = build(['S1', 'S2']);
    const o = await run('fourd.assign', { activity: 'A200' }, t.ctx);
    expect(val(o)).toMatchObject({ link: 'n', linked: 2 });
    expect(t.links()).toHaveLength(2);
    (o as { undo?: () => void }).undo?.();
    expect(t.links()).toHaveLength(1);
  });
  it('refuses an empty list and an unknown activity', async () => {
    const t = build();
    expect(err(await run('fourd.assign', { activity: 'A200' }, t.ctx))).toContain('elements');
    expect(err(await run('fourd.assign', { activity: 'NOPE', elements: ['G1'] }, t.ctx))).toContain('NOPE');
  });
});

describe('activities', () => {
  it('lists with ISO dates and filters', async () => {
    const t = build();
    const all = val(await run('fourd.activities', {}, t.ctx, 'script'));
    expect(all.total).toBe(2);
    expect((all.activities as Array<Record<string, unknown>>)[0]).toMatchObject({ code: 'A100', start: '2026-03-01', end: '2026-03-10', percent: 50, critical: true });
    expect(val(await run('fourd.activities', { onlyLinked: true }, t.ctx)).total).toBe(1);
    expect(val(await run('fourd.activities', { filter: 'wall' }, t.ctx)).total).toBe(1);
    expect(val(await run('fourd.activities', { limit: 1 }, t.ctx)).activities).toHaveLength(1);
  });
  it('says so when there is no plan', async () => {
    const t = build();
    t.log.push('noplan');
    expect(err(await run('fourd.activities', {}, t.ctx))).toContain('no 4D plan');
  });
});

describe('configuration', () => {
  it('saves a .4d.json through the export path of a script', async () => {
    const t = build();
    const v = val(await run('fourd.config.save', { name: 'site' }, t.ctx, 'script'));
    expect(v.file).toBe('site.4d.json');
    expect(t.written).toEqual([{ name: 'site.4d.json', data: '{"v":1}' }]);
  });
  it('loads a configuration, lists problems, undoes, and refuses a bad file', async () => {
    const t = build();
    const o = await run('fourd.config.load', { file: { $file: 'cfg.json' } }, t.ctx);
    expect(val(o).problems).toEqual(['style.x left out']);
    (o as { undo?: () => void }).undo?.();
    expect((globalThis as unknown as { window: { __xray4dSchedule: { config(): unknown } } }).window.__xray4dSchedule.config()).toEqual({ v: 1 });
    expect(err(await run('fourd.config.load', { file: { $file: 'bad.json' } }, t.ctx))).toContain('not a 4D configuration');
  });
});

describe('film', () => {
  it('plays from a date, pauses, resumes and stops', async () => {
    const t = build();
    const player = { playing: true, paused: false, pause() { this.paused = true; }, resume() { this.paused = false; } };
    setScorePlayer(player as never);
    expect(val(await run('fourd.play', { from: '2026-03-15' }, t.ctx, 'script')).playing).toBe(true);
    expect(t.log).toContain(`play ${day('2026-03-15')}`);
    expect(val(await run('fourd.pause', {}, t.ctx, 'script')).paused).toBe(true);
    await run('fourd.play', {}, t.ctx, 'script');
    expect(player.paused).toBe(false);
    await run('fourd.stop', {}, t.ctx, 'script');
    expect(t.log).toContain('stop');
  });
  it('refuses a bad date and a pause with nothing playing', async () => {
    const t = build();
    expect(err(await run('fourd.play', { from: 'soon' }, t.ctx, 'script'))).toContain('not a date');
    expect(err(await run('fourd.pause', {}, t.ctx, 'script'))).toContain('No film');
  });
});
