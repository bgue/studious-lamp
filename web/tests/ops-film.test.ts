// The film operators: record options checked like the Record dialog (sanitizeOptions), dry run, the three score sources, play / pause / stop /
// seek / state over a fake score player.
import { afterEach, describe, expect, it } from 'vitest';
import { FILM_OPS } from '../src/anim/filmOps';
import { setScorePlayer } from '../src/anim/score';
import type { Score } from '../src/anim/score';
import { BUILTIN_OPS, registerBuiltinOps } from '../src/ops/builtin';
import { createRegistry } from '../src/ops/registry';
import { createServices } from '../src/ops/services';
import type { OpContext, OpOutcome, OpParams } from '../src/ops/types';

const reg = createRegistry();
registerBuiltinOps(reg);
const score = (end: number): Score => ({ duration: end, cues: [{ at: 0, dur: end, kind: 'wait' }] }) as unknown as Score;

function build() {
  const runs: Array<{ score: Score; opts: Record<string, unknown>; hooks: unknown }> = [];
  const player = { playing: false, paused: false, time: 0, duration: 12, played: 0, seeks: [] as number[], play() { return true; }, stop() { this.playing = false; this.paused = false; }, pause() { this.paused = true; }, resume() { this.paused = false; }, seek(t: number) { this.seeks.push(t); } };
  setScorePlayer(player as never);
  const flyPlays: unknown[] = [];
  const keyframes = [{ id: 'k' }];
  const flythroughs = [{ id: 'f1', name: 'Tour', keyframes }, { id: 'f2', name: 'Empty', keyframes: [] }];
  const services = createServices();
  services.provide('record', { busy: false, run: async (s: Score, opts: Record<string, unknown>, hooks: unknown) => { runs.push({ score: s, opts, hooks }); return { ok: true, message: 'Recorded', path: 'frames', file: { name: `${String(opts['name'])}.mp4`, bytes: 2_000_000, mime: 'video/mp4', frames: 360, description: '', width: 1920, height: 1080, fps: 30 } }; } } as never);
  services.provide('flythrough', {
    store: { active: flythroughs[0], find: (k: string) => flythroughs.find((f) => f.id === k || f.name === k) ?? null },
    compile: () => score(12), state: () => ({ duration: 12 }), play: (a: unknown) => { flyPlays.push(a); return true; },
  } as never);
  const scripts = new Map([['Walk', 'say "hi"']]);
  services.provide('script', {
    load: (n: string) => scripts.get(n) ?? null, text: () => 'editor text', list: () => [...scripts.keys()].map((name) => ({ name, chars: 1 })),
    compile: (t: string) => (t.includes('bad') ? { score: null, errors: [{ message: 'unknown statement' }] } : { score: score(6), errors: [] }), run: () => ({ ok: true, message: '' }),
  } as never);
  const ctx = {
    host: 'viewer', via: 'palette', model: { modelSetId: 'm', scene: {} as never, files: [], query: () => [] }, selection: { get: () => [], set: () => undefined }, issues: null, partitions: null, services,
    io: { read: async () => ({ name: 'x', bytes: new Uint8Array() }), write: async () => undefined },
    viewer: { app: { canvas: { clientWidth: 1000, clientHeight: 500 } }, say: () => undefined }, signal: new AbortController().signal, progress: () => undefined,
  } as unknown as OpContext;
  return { ctx, runs, player, flyPlays };
}
const run = (id: string, p: OpParams, c: OpContext, via: 'palette' | 'script' = 'palette'): Promise<OpOutcome> => reg.run(id, p, { ...c, via }, via === 'script' && id === 'film.record' ? { scriptExport: true } : undefined);
const val = (o: OpOutcome): Record<string, unknown> => { expect(o.ok, JSON.stringify(o)).toBe(true); return (o as { value: Record<string, unknown> }).value; };
const err = (o: OpOutcome): string => { expect(o.ok).toBe(false); return (o as { error: { message: string } }).error.message; };
afterEach(() => setScorePlayer(null));

describe('manifests', () => {
  it('registers the film operators with the right effects and surfaces', () => {
    expect(FILM_OPS.map((o) => [o.id, o.effect])).toEqual([['film.record', 'export'], ['film.state', 'read'], ['film.play', 'view'], ['film.pause', 'view'], ['film.stop', 'view'], ['film.seek', 'view']]);
    for (const o of FILM_OPS) {
      expect(BUILTIN_OPS.find((b) => b.id === o.id), o.id).toBeDefined();
      expect(o.surfaces, o.id).toContain('script');
      expect(o.result, o.id).toBeDefined();
    }
  });
});

describe('film.record', () => {
  it('records a fly-through with the dialog options and downloads it', async () => {
    const h = build();
    const r = val(await run('film.record', { size: '1280x720', fps: 24, quality: 'high', format: 'webm', hud: false, name: 'My film' }, h.ctx));
    expect(r).toMatchObject({ recorded: true, file: 'My-film.mp4', frames: 360, width: 1920, fps: 30, duration: 12 });
    expect(h.runs[0]!.opts).toMatchObject({ size: '1280x720', fps: 24, quality: 'high', format: 'webm', hud: false, name: 'My-film' });
    expect(h.runs[0]!.hooks).toEqual({ download: true });
  });
  it('uses the dialog defaults and the fly-through name for the file', async () => {
    const h = build();
    await run('film.record', { flythrough: 'Tour' }, h.ctx);
    expect(h.runs[0]!.opts).toMatchObject({ size: '1920x1080', fps: 30, quality: 'medium', format: 'auto', hud: true, name: 'Tour' });
  });
  it('counts the frames and the size with dryRun and records nothing', async () => {
    const h = build();
    const r = val(await run('film.record', { dryRun: true, size: 'window', fps: 10 }, h.ctx));
    expect(r).toMatchObject({ recorded: false, duration: 12, frames: 120, width: 1000, height: 500, fps: 10 });
    expect(h.runs.length).toBe(0);
  });
  it('records a saved script or the editor text, and reports problems', async () => {
    const h = build();
    await run('film.record', { source: 'script', script: 'Walk' }, h.ctx);
    expect(h.runs[0]!.opts['name']).toBe('Walk');
    expect(err(await run('film.record', { source: 'script', script: 'Nope' }, h.ctx))).toContain('no saved script called "Nope"');
    expect(err(await run('film.record', { flythrough: 'Empty' }, h.ctx))).toContain('no keyframes');
    expect(err(await run('film.record', { flythrough: 'Nope' }, h.ctx))).toContain('no fly-through');
    expect(err(await run('film.record', { size: '12x12' }, h.ctx))).toContain('size:');
    expect(err(await run('film.record', { fps: 500 }, h.ctx))).toContain('fps');
  });
  it('is an export operator: a script needs the export statement', async () => {
    const h = build();
    expect(err(await reg.run('film.record', { dryRun: true }, { ...h.ctx, via: 'script' }))).toContain('export statement');
    expect(val(await run('film.record', { dryRun: true }, h.ctx, 'script'))['recorded']).toBe(false);
  });
});

describe('play, pause, stop, seek, state', () => {
  it('drives the player', async () => {
    const h = build();
    expect(val(await run('film.state', {}, h.ctx, 'script'))).toMatchObject({ playing: false, duration: 12 });
    expect(err(await run('film.pause', {}, h.ctx))).toContain('No film is playing');
    expect(err(await run('film.seek', { time: 3 }, h.ctx))).toContain('film.play first');
    expect(val(await run('film.play', { loop: true, from: 2 }, h.ctx))).toMatchObject({ playing: true, source: 'flythrough' });
    expect(h.flyPlays).toEqual([{ key: 'f1', from: 2, loop: true }]);
    h.player.playing = true;
    expect(val(await run('film.pause', {}, h.ctx))['paused']).toBe(true);
    expect(val(await run('film.state', {}, h.ctx))).toMatchObject({ playing: true, paused: true });
    expect(val(await run('film.play', {}, h.ctx))['resumed']).toBe(true);
    expect(h.player.paused).toBe(false);
    expect(val(await run('film.seek', { fraction: 0.5 }, h.ctx))).toMatchObject({ time: 6, duration: 12 });
    expect(val(await run('film.seek', { time: 30 }, h.ctx))).toMatchObject({ time: 12 });
    expect(err(await run('film.seek', {}, h.ctx))).toContain('exactly one');
    await run('film.stop', {}, h.ctx, 'script');
    expect(h.player.playing).toBe(false);
  });
  it('plays a script', async () => {
    const h = build();
    expect(val(await run('film.play', { source: 'script', script: 'Walk' }, h.ctx))['source']).toBe('script');
  });
});
