// Implementation of the film operators (filmOps.ts). Recording goes through the `record` service (plugins/record.ts, the code behind the Record
// dialog) with options checked by `sanitizeOptions`; playing goes through the score player the fly-through, the script and the 4D film share.

import type { OpContext, OpImpl, OpOutcome, OpValue } from '../ops/types';
import { fail, ok, plural } from '../ops/opKit';
import { DEFAULT_OPTIONS, fileBase, sanitizeOptions, summarize } from './record/options';
import type { ExportOptions } from './record/options';
import { resolveOutputSize } from './record/size';
import { getScorePlayer, scoreEnd } from './score';
import type { Score } from './score';

type Source = 'flythrough' | 'script';
type FilmParams = { source?: Source; flythrough?: string; script?: string; scriptParams?: Record<string, OpValue> };
const isFail = (x: unknown): x is OpOutcome => typeof x === 'object' && x !== null && 'ok' in x;
const r2 = (n: number): number => Math.round(n * 100) / 100;

/** The score a film source gives, and a name to call the file. */
function scoreOf(ctx: OpContext, p: FilmParams): { score: Score; name: string; text?: string } | OpOutcome {
  if (p.source === 'script') {
    const s = ctx.services.get('script');
    if (!s) return fail('The Script tab is not available.', 'poll_refused');
    let text: string | null;
    if (p.script) {
      text = s.load(p.script);
      if (text === null) return fail(`script: no saved script called "${p.script}". The saved scripts are ${s.list().map((x) => `"${x.name}"`).slice(0, 8).join(', ') || 'none'}.`, 'bad_params');
    } else text = s.text();
    if (!text.trim()) return fail('The script is empty. Give script (a saved name) or put text in the Script tab.', 'bad_params');
    const r = s.compile(text, p.scriptParams ? { params: p.scriptParams as Record<string, string | number | boolean> } : undefined);
    if (!r.score) return fail(`The script does not compile: ${r.errors[0]?.message ?? 'unknown error'}`, 'bad_params');
    return { score: r.score, name: p.script ?? 'script', text };
  }
  const f = ctx.services.get('flythrough');
  if (!f) return fail('Fly-throughs are not available.', 'poll_refused');
  const ft = p.flythrough ? f.store.find(p.flythrough) : f.store.active;
  if (!ft) return fail(p.flythrough ? `flythrough: no fly-through "${p.flythrough}".` : 'There is no fly-through yet.', 'bad_params');
  if (!ft.keyframes.length) return fail(`Fly-through "${ft.name}" has no keyframes; add some first.`, 'bad_params');
  return { score: f.compile(ft.id), name: ft.name };
}

function optionsOf(p: Record<string, unknown>): ExportOptions | string {
  const given: Record<string, unknown> = {};
  for (const k of ['size', 'fps', 'quality', 'format', 'hud', 'name']) if (p[k] !== undefined) given[k] = p[k];
  const o = sanitizeOptions(given);
  for (const k of ['size', 'fps', 'quality', 'format', 'hud'] as const) if (given[k] !== undefined && o[k] !== given[k]) return `${k}: "${String(given[k])}" is not accepted${k === 'size' ? '; use window or WxH such as 1920x1080 (16 to 16384 a side)' : ''}.`;
  return o;
}

export const filmRecord: OpImpl<FilmParams & Partial<Record<'size' | 'fps' | 'quality' | 'format' | 'hud' | 'name', OpValue>> & { dryRun?: boolean }> = {
  async execute(ctx, p) {
    const rec = ctx.services.get('record');
    if (!rec) return fail('The recorder is not available.', 'poll_refused');
    const src = scoreOf(ctx, p);
    if (isFail(src)) return src;
    const o = optionsOf(p);
    if (typeof o === 'string') return fail(o, 'bad_params');
    const duration = Math.max(src.score.duration, scoreEnd(src.score.cues));
    const app = ctx.viewer?.app;
    const win = { width: app?.canvas.clientWidth || 1280, height: app?.canvas.clientHeight || 720 };
    const px = resolveOutputSize(o.size, win);
    const sum = summarize(duration, o, px.width, px.height);
    if (p.dryRun) {
      return ok(`${plural(sum.frames, 'frame')} of ${px.width} x ${px.height}, about ${r2(sum.megabytes)} MB`, { frames: sum.frames, width: px.width, height: px.height }, { recorded: false, duration: r2(duration), frames: sum.frames, width: px.width, height: px.height, fps: o.fps, megabytes: r2(sum.megabytes), format: o.format });
    }
    if (rec.busy) return fail('A recording is already running.', 'busy');
    const name = fileBase(o.name || src.name);
    const res = await rec.run(src.score, { ...DEFAULT_OPTIONS, ...o, name }, { download: true });
    if (res.cancelled) return { ok: false, error: { code: 'cancelled', message: res.message } };
    if (!res.ok) return fail(res.message);
    const f = res.file;
    return ok(res.message, { frames: f?.frames ?? 0, bytes: f?.bytes ?? 0 }, {
      recorded: true, file: f?.name ?? '', bytes: f?.bytes ?? 0, frames: f?.frames ?? 0, width: f?.width ?? px.width, height: f?.height ?? px.height, fps: f?.fps ?? o.fps, duration: r2(duration), megabytes: r2((f?.bytes ?? 0) / 1e6), path: res.path ?? '', message: res.message,
    });
  },
};

function stateOf(ctx: OpContext): { playing: boolean; paused: boolean; time: number; duration: number; recording: boolean } | null {
  const p = getScorePlayer();
  if (!p) return null;
  const fly = ctx.services.get('flythrough')?.state();
  const rec = ctx.services.get('record');
  return { playing: p.playing, paused: p.paused, time: r2(p.time), duration: r2((p as { duration?: number }).duration ?? fly?.duration ?? 0), recording: rec?.busy === true };
}

export const filmState: OpImpl = {
  execute(ctx) {
    const s = stateOf(ctx);
    if (!s) return fail('The film player is not available.', 'poll_refused');
    return ok(s.playing ? (s.paused ? 'Paused' : 'Playing') : 'Stopped', { playing: s.playing, paused: s.paused, time: s.time }, s);
  },
};

export const filmPlay: OpImpl<FilmParams & { from?: number; loop?: boolean }> = {
  execute(ctx, p) {
    const player = getScorePlayer();
    if (!player) return fail('The film player is not available.', 'poll_refused');
    if (player.paused && p.from === undefined && !p.flythrough && !p.script) {
      player.resume();
      return ok('Playing', { playing: true, resumed: true }, { playing: true, resumed: true, source: 'film' });
    }
    if (p.source === 'script') {
      const s = ctx.services.get('script');
      if (!s) return fail('The Script tab is not available.', 'poll_refused');
      const src = scoreOf(ctx, p);
      if (isFail(src)) return src;
      const r = s.run(src.text ?? '', p.scriptParams ? { params: p.scriptParams as Record<string, string | number | boolean> } : undefined);
      return r.ok ? ok('Playing', { playing: true, resumed: false }, { playing: true, resumed: false, source: 'script' }) : fail(r.message);
    }
    const f = ctx.services.get('flythrough');
    if (!f) return fail('Fly-throughs are not available.', 'poll_refused');
    const ft = p.flythrough ? f.store.find(p.flythrough) : f.store.active;
    if (p.flythrough && !ft) return fail(`flythrough: no fly-through "${p.flythrough}".`, 'bad_params');
    const started = f.play({ ...(ft ? { key: ft.id } : {}), ...(p.from !== undefined ? { from: p.from } : {}), ...(p.loop ? { loop: true } : {}) });
    return started ? ok('Playing', { playing: true, resumed: false }, { playing: true, resumed: false, source: 'flythrough' }) : fail('The fly-through has no keyframes.');
  },
};

export const filmPause: OpImpl = {
  execute() {
    const p = getScorePlayer();
    if (!p) return fail('The film player is not available.', 'poll_refused');
    if (!p.playing) return fail('No film is playing.', 'poll_refused');
    p.pause();
    return ok('Paused', { paused: true }, { paused: true, time: r2(p.time) });
  },
};

export const filmStop: OpImpl = {
  execute() {
    const p = getScorePlayer();
    if (!p) return fail('The film player is not available.', 'poll_refused');
    p.stop();
    return ok(undefined, { playing: false }, { playing: false });
  },
};

export const filmSeek: OpImpl<{ time?: number; fraction?: number }> = {
  execute(ctx, p) {
    const player = getScorePlayer();
    if (!player) return fail('The film player is not available.', 'poll_refused');
    if (!player.playing) return fail('No film is playing; start one with film.play first.', 'poll_refused');
    if ((p.time === undefined) === (p.fraction === undefined)) return fail('Give exactly one of time or fraction.', 'bad_params');
    const s = stateOf(ctx);
    const duration = s?.duration ?? 0;
    const t = p.time ?? (p.fraction ?? 0) * duration;
    player.seek(t);
    return ok(`At ${r2(Math.min(t, duration || t))} s`, { time: r2(t) }, { time: r2(Math.min(t, duration || t)), duration });
  },
};
