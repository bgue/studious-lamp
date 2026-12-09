// The viewer side of the agent bridge: builds the AgentDeps of the dispatcher from the running ViewerApp (model, query, script
// compiler, score player, canvas) and the chip. Scripts run through runScript with the real player, never through
// window.__xrayScript.run (it overwrites the user's editor draft), and are never stored.

import type { ViewerApp } from '../app';
import { getScorePlayer } from '../anim/score';
import type { ElementRef, PlayOptions, ScorePlayerApi } from '../anim/score';
import { compileScript } from '../anim/script/compiler';
import type { ScriptDiagnostic } from '../anim/script/diagnostics';
import type { CompileOptions } from '../anim/script/compiler';
import { runScript } from '../anim/script/runner';
import { lexLine } from '../anim/script/lexer';
import { runTaskOnViewer } from '../plugins/taskHost';
import { buildQuery, parseScript } from '../anim/script/parser';
import { fieldText } from '../anim/hud/fields';
import { statsOf } from '../model/modelSetApp';
import { modelSetIdOf } from '../ledger/recorder';
import { modelSetOf } from '../ledger/host';
import { modelTable, runQuery } from '../query';
import { registerBuiltinOps } from '../ops/builtin';
import { opRegistry } from '../ops/default';
import { scrub } from '../ledger/privacy';
import { listEntries } from '../ops/registry';
import { viewerContext } from '../ops/viewerContext';
import { AGENT_SCRIPT_LIMITS } from '../mcp/protocol';
import type { ModelInfoResult, ScriptCheckResult, ScriptDiag } from '../mcp/protocol';
import { getAgentIssues } from './issuesPort';

/** A diagnostic as the bridge returns it: line, severity and the message with its hint, plus column, code and the technical trace. */
const scriptDiag = (d: ScriptDiagnostic): ScriptDiag => ({ line: d.line, col: d.col, severity: d.severity, message: d.hint ? `${d.message} ${d.hint}` : d.message, ...(d.code ? { code: d.code } : {}), ...(d.trace ? { trace: d.trace } : {}) });
import type { AgentDeps, Params, StartRunResult } from './dispatcher';

const tokens = new WeakMap<object, number>();
let nextToken = 1;

export interface HostUi {
  showSay(text: string): void;
  hideSay(): void;
  screenshotsAllowed(): boolean;
  destructiveAllowed(): boolean;
  onChange(): void;
}

/** The model set id of the open model (sha256 of the sorted file hashes), or null when it has no source files (a sample). */
export function currentModelSetId(app: ViewerApp): string | null {
  try {
    const entries = modelSetOf(app);
    return entries.length > 0 ? modelSetIdOf(entries) : null;
  } catch {
    return null;
  }
}

export function currentModelNames(app: ViewerApp): string[] {
  if (!app.loaded) return [];
  const names = statsOf(app).map((s) => s.name);
  return names.length > 0 ? names : [app.modelName];
}

export function createDeps(app: ViewerApp, ui: HostUi): AgentDeps {
  const modelKey = (): string | null => {
    const l = app.loaded;
    if (!l) return null;
    let t = tokens.get(l);
    if (t === undefined) {
      t = nextToken++;
      tokens.set(l, t);
    }
    return String(t);
  };

  const gidsOf = (ids: Iterable<number>): string[] => {
    const els = app.controller.model.elements;
    const out: string[] = [];
    for (const id of ids) {
      const g = els[id]?.globalId;
      if (g) out.push(g);
    }
    return out;
  };

  const resolve = (ref: ElementRef): string[] | null => {
    if (!app.loaded) return null;
    const model = app.controller.model;
    if ('globalIds' in ref) return ref.globalIds.filter((g) => model.byGlobalId.has(g));
    if ('all' in ref) return model.elements.map((e) => e.globalId).filter(Boolean);
    if ('selection' in ref) return gidsOf(app.selection);
    if ('query' in ref) {
      const r = runQuery(model, ref.query);
      return r.error ? null : gidsOf(r.ids);
    }
    return null; // stored sets and a running 4D schedule are for the player to resolve
  };

  const elementField = (gid: string, field: string): string | number | boolean | null => {
    const model = app.controller.model;
    const id = model.byGlobalId.get(gid);
    const rec = id === undefined ? undefined : model.elements[id];
    if (!rec) return null;
    if (field === 'type') {
      const t = fieldText({ ifcClass: rec.ifcClass, globalId: rec.globalId, props: rec.props }, 'type');
      return t === '' ? null : t;
    }
    const acc = modelTable(model).accessor(field);
    return acc ? acc(id!) : null;
  };

  const compileOptions = (params: Params | undefined): CompileOptions => {
    const w = window as unknown as {
      __xrayPresets?: { list(): Array<{ id: string; name: string }> };
      __xrayViews?: { list(): Array<{ name: string }> };
      __xrayScript?: { paramPaths(): string[] };
    };
    const safe = <T>(f: () => T | undefined, d: T | null): T | null => {
      try {
        return f() ?? d;
      } catch {
        return d;
      }
    };
    const loaded = !!app.loaded;
    registerBuiltinOps(opRegistry);
    return {
      ops: opRegistry,
      resolve,
      elementField: loaded ? elementField : undefined,
      paramPaths: loaded ? safe(() => w.__xrayScript?.paramPaths(), null) : null,
      presets: safe(() => w.__xrayPresets?.list().map((p) => ({ id: p.id, name: p.name })), null),
      views: safe(() => w.__xrayViews?.list().map((v) => v.name), null),
      limits: { ...AGENT_SCRIPT_LIMITS },
      ...(params && Object.keys(params).length ? { params } : {}),
    };
  };

  let runOpts: PlayOptions | null = null;

  return {
    modelKey,

    modelInfo(): ModelInfoResult {
      if (!app.loaded) return { modelSetId: null, models: [] };
      const model = app.controller.model;
      const names = currentModelNames(app);
      const groups = new Map<string, { elements: number; storeys: Set<string>; classes: Record<string, number> }>();
      for (const n of names) groups.set(n, { elements: 0, storeys: new Set(), classes: {} });
      const single = names.length === 1;
      for (const e of model.elements) {
        const g = groups.get(single ? names[0]! : e.file ?? '');
        if (!g) continue;
        g.elements++;
        g.classes[e.ifcClass] = (g.classes[e.ifcClass] ?? 0) + 1;
        const s = e.storey === null ? undefined : model.storeys.find((x) => x.id === e.storey)?.name;
        if (s) g.storeys.add(s);
      }
      return { modelSetId: currentModelSetId(app), models: names.map((name) => { const g = groups.get(name)!; return { name, elements: g.elements, storeys: [...g.storeys], classes: g.classes }; }) };
    },

    query(criteria) {
      const r = runQuery(app.controller.model, agentCriteria(criteria));
      if (r.error) return { error: r.error.message };
      return { ids: gidsOf(r.ids) };
    },

    check(text, params): ScriptCheckResult {
      const { score, errors } = compileScript(text, compileOptions(params));
      const diags: ScriptDiag[] = errors.map(scriptDiag);
      // A wait makes no cue, so the compiler's own duration limit does not see it: the agent limit is checked on the score.
      if (score && score.duration > AGENT_SCRIPT_LIMITS.maxDuration) diags.push({ line: 1, severity: 'error', message: `The script runs longer than ${AGENT_SCRIPT_LIMITS.maxDuration} seconds.` });
      const ok = score !== null && !diags.some((d) => d.severity === 'error');
      return { ok, errors: diags, duration: score ? score.duration : null, cues: score ? score.cues.length : 0 };
    },

    playerBusy: () => getScorePlayer()?.playing === true,

    isTask: (text) => parseScript(text).program.task === true,
    runTask: async (text, params, o) => {
      const r = await runTaskOnViewer(app, text, compileOptions(params), { answers: o.answers, yes: o.confirmDestructive, noDialogs: true, exportsNeedYes: true, signal: o.signal, onProgress: (p) => o.onLine(p.line) });
      return { ok: r.ok, message: r.message, log: r.log, ops: r.ops, notUndone: r.notUndone, ...(r.line ? { line: r.line } : {}) };
    },

    startRun(text, params, leave, hooks): StartRunResult {
      const player = getScorePlayer();
      if (!player) return { ok: false, error: { code: 'internal', message: 'The score player is not available in this build.' } };
      // runScript starts the player with default options; this wrapper adds the restore choice (leave true keeps the end state).
      const wrapped: ScorePlayerApi = {
        play: (score, o) => {
          runOpts = { ...o, restore: !leave };
          return player.play(score, runOpts);
        },
        stop: () => player.stop(),
        pause: () => player.pause(),
        resume: () => player.resume(),
        seek: (t) => player.seek(t),
        get playing() { return player.playing; },
        get paused() { return player.paused; },
        get time() { return player.time; },
      };
      const res = runScript(text, compileOptions(params), wrapped, { onLine: (line) => hooks.onLine(line), onEnd: hooks.onEnd });
      if (!res.ok || !res.score) {
        runOpts = null;
        const first = res.errors.find((e) => e.severity === 'error');
        if (first) return { ok: false, error: { code: 'compile_error', message: `Line ${first.line}: ${first.message}`, diagnostics: res.errors.map(scriptDiag) } };
        if (/busy/.test(res.message)) return { ok: false, error: { code: 'busy', message: res.message } };
        return { ok: false, error: { code: 'internal', message: res.message } };
      }
      return { ok: true, duration: res.score.duration };
    },

    runTime: () => getScorePlayer()?.time ?? 0,

    stopPlayer(restore) {
      const player = getScorePlayer();
      if (!player) return;
      // The player reads `restore` from the options object it was given when it stops, so this keeps the view as it is.
      if (!restore && runOpts) runOpts.restore = false;
      player.stop();
    },

    showSay: (t) => ui.showSay(t),
    hideSay: () => ui.hideSay(),
    sleep: (ms) => new Promise((r) => setTimeout(r, ms)),
    now: () => Date.now(),

    async screenshot(width) {
      const r = app.renderer;
      r.markDirty();
      r.render();
      const src = app.canvas;
      const w = src.width;
      const h = src.height;
      if (!w || !h) return null;
      const s = Math.min(1, width / w);
      let url: string;
      let ow = w;
      let oh = h;
      if (s < 1) {
        const oc = document.createElement('canvas');
        ow = Math.max(1, Math.round(w * s));
        oh = Math.max(1, Math.round(h * s));
        oc.width = ow;
        oc.height = oh;
        const g = oc.getContext('2d');
        if (!g) return null;
        g.drawImage(src, 0, 0, ow, oh);
        url = oc.toDataURL('image/png');
      } else url = src.toDataURL('image/png');
      const i = url.indexOf(',');
      return i < 0 ? null : { data: url.slice(i + 1), width: ow, height: oh };
    },

    screenshotsAllowed: () => ui.screenshotsAllowed(),
    issues: () => getAgentIssues(),

    opList: (filter) => {
      registerBuiltinOps(opRegistry);
      return listEntries(opRegistry, { surface: 'mcp', ...filter, ctx: viewerContext(app, 'agent') });
    },
    opEffect: (id) => {
      registerBuiltinOps(opRegistry);
      const op = opRegistry.get(id);
      return op && op.surfaces.includes('mcp') ? op.effect : undefined;
    },
    async opRun(id, params, confirmed) {
      registerBuiltinOps(opRegistry);
      const op = opRegistry.get(id);
      if (!op || !op.surfaces.includes('mcp')) return { ok: false, error: { code: 'unknown_op', message: `No operator "${id}" is offered to agents.` } };
      const r = await opRegistry.run(id, params, viewerContext(app, 'agent'), { confirmed });
      if (!r.ok) return r;
      // the same scrubbing as the ledger: no key-like fields, data URLs or pictures in what the agent reads back
      return { ...r, value: scrub(r.value), ...(r.summary ? { summary: scrub(r.summary) } : {}) };
    },
    destructiveAllowed: () => ui.destructiveAllowed(),
    onChange: () => ui.onChange(),
  };
}

/**
 * The query text of the agent's criteria. The tool takes criteria as written after `select where` in a script (protocol.ts), where a
 * bare word is a value (`class = IfcBeam`); the raw query language would read it as a column. Text the script lexer refuses (single
 * quotes, which only the raw language uses) is passed through as raw query text.
 */
export function agentCriteria(criteria: string): string {
  const toks = lexLine(criteria, 1);
  if (toks instanceof Error || toks.length === 0) return criteria;
  return buildQuery(toks).text;
}
