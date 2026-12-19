// Animation script plugin: the Script tab of the right sidebar (editor, errors, Run / Pause / Stop, examples, saved scripts per
// model, .xrayanim files) and window.__xrayScript for smoke tests. The language is in src/anim/script (pure modules); playback is
// the score player of the fly-through work (src/anim/score.ts getScorePlayer), which is registered separately: without it the
// Run button says so.
//
//   window.__xrayScript = { compile(text), run(text), stop(), list(), save(name, text), load(name), remove(name), examples(), text(),
//                           setText(text), state(), paramPaths(), open() }
//
// Scripts are the person's own text: they stay in localStorage `xray.anim.<model identity>` and in exported files. They are not in
// the params document, share links, saved views, presets or packed pages.

import type { AppPlugin, ViewerApp } from '../app';
import { getScorePlayer, scoreEnd } from '../anim/score';
import { PICTURE_OPS } from '../anim/record/sidecars';
import { getFlythrough } from './flythrough';
import { NO_PLAYER_MESSAGE } from '../anim/script/runner';
import type { Cue, ElementRef, Score } from '../anim/score';
import { compileScript } from '../anim/script/compiler';
import type { CompileOptions, ParamValue, Val } from '../anim/script/compiler';
import { fieldText } from '../anim/hud/fields';
import { formatDiagnosticDetail } from '../anim/script/diagnostics';
import type { ScriptDiagnostic } from '../anim/script/diagnostics';
import { allExamples } from '../anim/script/examples';
import { modelToken } from '../anim/script/prepare';
import { runScript } from '../anim/script/runner';
import type { RunResult } from '../anim/script/runner';
import { ScriptPanel } from '../anim/scriptPanel';
import type { IssueSource } from '../issues/walkMath';
import { objectSourceOf } from '../anim/script/objects';
import { sourceIndexOf } from '../sourcetree/host';
import { nodeSourceOf } from '../sourcetree/nodes';
import { statsOf } from '../model/modelSetApp';
import type { SavedView } from '../views/model';
import type { ScriptPanelState } from '../anim/scriptPanel';
import { cleanName, findScript, loadDoc, removeScript, saveDoc, upsertScript } from '../anim/scriptStore';
import type { ScriptStorage } from '../anim/scriptStore';
import './scriptExt';
import { viewerContext } from '../ops/viewerContext';
import { registerBuiltinOps } from '../ops/builtin';
import { opRegistry } from '../ops/default';
import { listEntries } from '../ops/registry';
import { identityKey, loadedIdentity } from '../markup/scope';
import { modelTable, runQuery } from '../query';
import { defaultSetsFor, isCriteria, loadSets, MemoryStorage } from '../selectionSets';
import type { SelectionSet } from '../selectionSets';
import { showToast } from '../ui/keymapView';
import { collectParams } from '../ui/params';
import { SKIP_KEYS } from '../settings/filmKeys';
import { settingsRegistry } from '../settings/registry';
import { addRightSidebarTab } from './rightSidebar';
import { registerAction } from '../input/actions';
import { openTaskDialog } from '../anim/taskDialog';
import { COLOUR_NAMES, parseScript } from '../anim/script/parser';
import { lastCheckRun, setLastCheckRun } from '../checks/store';
import { reportCsv, reportFileName, reportJson } from '../checks/results';
import type { ReportFormat } from '../checks/results';
import { reportBcf } from '../ops/checkOpsImpl';
import { runTaskOnViewer, taskMaxSteps } from './taskHost';
import type { TaskHostOptions, TaskHostResult } from './taskHost';

export interface ScriptApi {
  /** Compile a script text against the loaded model. `params` gives values for its `param` lines (a name it does not declare is a warning). */
  compile(text: string, opts?: ScriptRunOptions): { score: Score | null; errors: ScriptDiagnostic[]; params: Array<{ name: string; kind: string; default: ParamValue; value: ParamValue }> };
  /** The technical block of a diagnostic (`formatDiagnosticDetail`): the same text the Details disclosure of the Script tab shows. */
  detail(d: ScriptDiagnostic): string;
  /** Compile and play a script text (through the editor when the tab is built). */
  run(text: string, opts?: ScriptRunOptions): RunResult;
  /** Set values in the Parameters form of the Script tab (by parameter name). */
  setParams(values: Record<string, ParamValue>): void;
  stop(): void;
  list(): Array<{ name: string; chars: number }>;
  save(name: string, text: string): boolean;
  load(name: string): string | null;
  remove(name: string): boolean;
  /** The text of a saved script, read from the store without touching the editor. Null for an unknown name. */
  peek(name: string): string | null;
  /** Rename a saved script (the editor shows it under the new name). False for an unknown name or one that is taken. */
  rename(from: string, to: string): boolean;
  examples(): Array<{ id: string; title: string }>;
  /** The text in the editor ('' before the tab is first shown). */
  text(): string;
  setText(text: string): void;
  /** Open the Script tab with a text made by the viewer (the 4D film) under a name, unsaved, and say `status`. False without the tab. */
  openGenerated(text: string, name: string, status: string): boolean;
  state(): ScriptPanelState | null;
  /** The report of the last check run in a file format (the CLI `xray check --report` writes it). Null before any check ran. `base64` for bcf, `text` for csv and json. */
  checkReport(format: ReportFormat, name?: string): Promise<{ file: string; format: ReportFormat; text?: string; base64?: string } | null>;
  /** Run a task script (`script task`) now, as one undo step. `answers` answer `ask`, `answer` and `confirm` in order; `yes` confirms destructive operators. */
  runTask(text: string, opts?: ScriptRunOptions & Pick<TaskHostOptions, 'answers' | 'yes' | 'noDialogs' | 'signal' | 'maxSeconds' | 'fast' | 'onLog'>): Promise<TaskHostResult>;
  /**
   * `xray live`: play a compiled score so that what it does stays (nothing is put back at the end). Without `realtime` the clock jumps to the end at once, so
   * the viewer is in the state the script leaves; with it the script plays at its own speed. The `export picture` cues are left out: the recorder takes those
   * (`__xrayRecord.run(score, {}, { picturesOnly: true })`). Resolves when the score and the operators it started are done; `stop()` ends it early.
   */
  keep(score: Score, opts?: { realtime?: boolean }): Promise<{ ok: boolean; message: string }>;
  /** `xray live`: the operators as the page's runner has them. `run` runs one like `run id(...)` in a script (an export operator like `export`); the result is plain data. */
  ops: {
    list(text?: string): Array<{ id: string; label: string; group: string; effect: string; needs: string[] }>;
    run(id: string, params?: Record<string, unknown>): Promise<{ ok: boolean; summary?: string; value?: unknown; error?: { code: string; message: string } }>;
  };
  /** The settings paths the compiler checks `set` statements against. */
  paramPaths(): string[];
  open(): void;
}

export interface ScriptRunOptions {
  params?: Record<string, ParamValue>;
  /** Extra libraries for `use "Name"` (name -> script text), tried after the saved scripts. */
  libraries?: Record<string, string>;
  /** Names the script starts with (the `xray live` session's names). */
  vars?: ReadonlyMap<string, Val>;
}

declare global {
  interface Window {
    __xrayScript?: ScriptApi;
  }
}

const MAX_PATHS = 4000;

/** The leaf paths of a params document (numbers, booleans, strings and number lists). */
export function flattenPaths(doc: unknown): string[] {
  const out: string[] = [];
  const walk = (v: unknown, path: string, depth: number): void => {
    if (out.length >= MAX_PATHS || depth > 6) return;
    if (v !== null && typeof v === 'object' && !Array.isArray(v)) {
      for (const [k, x] of Object.entries(v as Record<string, unknown>)) {
        if (depth === 0 && SKIP_KEYS.has(k)) continue;
        walk(x, path ? `${path}.${k}` : k, depth + 1);
      }
    } else if (path && (typeof v === 'number' || typeof v === 'boolean' || typeof v === 'string' || Array.isArray(v))) out.push(path);
  };
  walk(doc, '', 0);
  return out;
}

function storage(): ScriptStorage {
  try {
    const s = window.localStorage;
    s.getItem('xray.probe');
    return s;
  } catch {
    return new MemoryStorage();
  }
}

let onModelHook: (() => void) | null = null;

export const animScriptPlugin: AppPlugin = {
  name: 'animScript',

  install(app: ViewerApp) {
    const store = storage();
    let panel: ScriptPanel | null = null;
    let tab: ReturnType<typeof addRightSidebarTab> | null = null;
    let pathCache: { at: number; paths: string[] } | null = null;

    const modelKey = (): string => identityKey(loadedIdentity(app));

    const paramPaths = (): string[] => {
      const now = Date.now();
      if (pathCache && now - pathCache.at < 3000) return pathCache.paths;
      let paths: string[] = [];
      try {
        if (app.loaded) paths = flattenPaths(collectParams(app as never));
      } catch {
        paths = [];
      }
      pathCache = { at: now, paths };
      return paths;
    };

    const sets = (): SelectionSet[] => {
      const model = app.controller.model;
      let stored: SelectionSet[] | null = null;
      try {
        stored = loadSets(store, app.modelName);
      } catch {
        stored = null;
      }
      return stored && stored.length > 0 ? stored : defaultSetsFor(model as never, app.modelName);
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
      if ('schedule' in ref) return null; // the elements of a running 4D schedule are known only while it plays
      if ('allExcept' in ref) {
        const inner = resolve(ref.allExcept);
        if (!inner) return null;
        const out = new Set(inner);
        return model.elements.map((e) => e.globalId).filter((g) => g && !out.has(g));
      }
      if ('ghosts' in ref) return []; // deleted elements are not in the model
      const s = sets().find((x) => x.name === ref.set);
      if (!s) return [];
      if (isCriteria(s)) {
        const r = runQuery(model, s.query);
        if (!r.error) return gidsOf(r.ids);
      }
      return s.globalIds.filter((g) => model.byGlobalId.has(g));
    };

    /** One fact of an element for `the name of it` and `property "..." of it`: the query engine's columns (core columns and property keys). */
    const elementField = (gid: string, field: string): string | number | boolean | null => {
      const model = app.controller.model;
      const id = model.byGlobalId.get(gid);
      const rec = id === undefined ? undefined : model.elements[id];
      if (!rec) return null;
      if (field === 'type') {
        const t = fieldText({ ifcClass: rec.ifcClass, globalId: rec.globalId, props: rec.props }, 'type');
        return t === '' ? null : t;
      }
      const table = modelTable(model);
      const acc = table.accessor(field);
      return acc ? acc(id!) : null;
    };

    /** No value was found for a property: can the viewer tell whether the file has one? Unknown when the element has no source file or the full property index is not there (off, failed, building). */
    const propertyUnknown = (gid: string, field: string): boolean => {
      const model = app.controller.model;
      const id = model.byGlobalId.get(gid);
      if (id === undefined || !model.elements[id]) return false;
      return !modelTable(model).propertyKnown(id, field);
    };

    /** The issues of the open model, for the issue statements (window.__xrayField, installed by the field issues plugin). */
    const issueSource = (): IssueSource | null => {
      try {
        return window.__xrayField?.walk.issueSource() ?? null;
      } catch {
        return null;
      }
    };

    /** The objects of the open model for the script: storeys, types, files, systems, saved views and the relations of an element. */
    const objectSource = (): ReturnType<typeof objectSourceOf> | null => {
      if (!app.loaded) return null;
      return objectSourceOf(app.controller.model, {
        modelName: app.modelName,
        files: () => {
          try {
            return statsOf(app).map((f) => ({ name: f.name, schema: f.schema }));
          } catch {
            return [];
          }
        },
        nodes: () => {
          const idx = sourceIndexOf(app.controller.model);
          return idx && !idx.empty ? nodeSourceOf(idx, app.controller.model) : null;
        },
        table: modelTable(app.controller.model),
        viewHides: (name) => {
          try {
            const v = (app.services.get('views')?.get(name) ?? null) as SavedView | null;
            return v ? v.hides : null;
          } catch {
            return null;
          }
        },
      });
    };

    const compileOptions = (): CompileOptions => {
      const w = window as unknown as {
        __xrayPresets?: { list(): Array<{ id: string; name: string }> };
        __xrayViews?: { list(): Array<{ name: string }> };
      };
      let presets: Array<{ id: string; name: string }> | null = null;
      let views: string[] | null = null;
      try {
        presets = w.__xrayPresets?.list().map((p) => ({ id: p.id, name: p.name })) ?? null;
      } catch {
        presets = null;
      }
      try {
        views = w.__xrayViews?.list().map((v) => v.name) ?? null;
      } catch {
        views = null;
      }
      const loaded = !!app.loaded;
      registerBuiltinOps(opRegistry);
      return {
        ops: opRegistry,
        resolve,
        elementField: loaded ? elementField : undefined,
        ...(loaded ? { propertyUnknown } : {}),
        fieldNames: loaded ? () => modelTable(app.controller.model).columns().map((c) => c.name) : undefined,
        library: (name) => findScript(loadDoc(store, modelKey()), name)?.text ?? null,
        libraryNames: () => loadDoc(store, modelKey()).scripts.map((x) => x.name),
        setNames: () => (loaded ? sets().map((s) => s.name) : null),
        objects: loaded ? objectSource() : null,
        paramPaths: loaded ? paramPaths() : null,
        settings: settingsRegistry,
        issues: loaded ? issueSource() : null,
        presets,
        views,
        ...(taskMaxSteps(app) ? { taskMaxSteps: taskMaxSteps(app)! } : {}),
      };
    };

    /** Compile options with the caller's parameters and extra libraries. */
    const withRun = (opts?: ScriptRunOptions): CompileOptions => {
      const base = compileOptions();
      const extra = opts?.libraries;
      const lib = base.library;
      return {
        ...base,
        ...(opts?.params ? { params: opts.params } : {}),
        ...(opts?.vars ? { vars: opts.vars } : {}),
        ...(extra
          ? {
              library: (n: string) => lib?.(n) ?? extra[n] ?? Object.entries(extra).find(([k]) => k.toLowerCase() === n.trim().toLowerCase())?.[1] ?? null,
              libraryNames: () => [...(base.libraryNames?.() ?? []), ...Object.keys(extra)],
            }
          : {}),
      };
    };

    /** Tint elements red (the look of the `tint` statement), as one undo step; `on` false takes the tint off. */
    const tintElements = async (gids: string[], on: boolean): Promise<void> => {
      const player = getScorePlayer();
      if (!player || gids.length === 0) return;
      const play = (colour: string | null): Promise<void> => new Promise<void>((resolve) => {
        const cue = { kind: 'tint', at: 0, dur: 0, ease: 'inOut', elements: { globalIds: gids }, colour } as Cue;
        const score: Score = { schema: 'xray-score/1' as Score['schema'], duration: 0.05, cues: [cue], source: { kind: 'script', name: 'checks' } };
        if (!player.play(score, { restore: false, onEnd: () => resolve() })) resolve();
      });
      const group = (window as unknown as { __xrayUndo?: { group(): { end(l: string, c?: { undo(): void | Promise<void>; redo?(): void | Promise<void> }): boolean } | null } }).__xrayUndo?.group() ?? null;
      await play(on ? COLOUR_NAMES['red']! : null);
      group?.end(on ? 'Tint failed elements' : 'Take the tint off', { undo: () => play(on ? null : COLOUR_NAMES['red']!), redo: () => play(on ? COLOUR_NAMES['red']! : null) });
    };

    const ensurePanel = (pane: HTMLElement, ctx: { onVisible(cb: (v: boolean) => void): () => void; setBadge(t: string): void; visible(): boolean }): (() => void) => {
      const p = new ScriptPanel({
        compileOptions,
        prepareHost: () => {
          if (!app.loaded) return null;
          const c = viewerContext(app, 'script');
          return { model: c.model, services: c.services, io: c.io, params: {}, signal: c.signal, progress: (d, t, w) => c.progress(d, t, w ?? ''), modelKey: `${modelKey()}#${modelToken({ model: c.model })}` };
        },
        player: () => getScorePlayer(),
        selectElements: (gids) => { viewerContext(app, 'script').selection.set(gids); },
        tintElements: (gids, on) => tintElements(gids, on),
        modelKey,
        storage: store,
        setBadge: (t) => ctx.setBadge(t),
        toast: (t, ms) => showToast(t, ms),
        runTask: (text, r) => runTaskOnViewer(app, text, { ...withRun({ params: r.params }), name: cleanName(panel?.nameText() ?? '') || undefined }, { signal: r.signal, onProgress: r.onProgress, onLog: r.onLog, ...(r.onWait ? { onWait: r.onWait } : {}) }),
        record: (text, name, params) => {
          const rec = window.__xrayRecord;
          const r = compileScript(text, { ...compileOptions(), name, ...(params && Object.keys(params).length ? { params } : {}) });
          if (!rec || !r.score) return;
          void rec.dialog(`Script "${name}"`, r.score, name);
        },
      });
      panel = p;
      const off = p.mount(pane);
      const unsub = ctx.onVisible((v) => p.setVisible(v));
      p.setVisible(ctx.visible());
      return () => {
        unsub();
        off();
        panel = null;
      };
    };

    tab = addRightSidebarTab({
      id: 'script',
      label: 'Script',
      order: 40,
      width: 420,
      title: 'Write an animation script and play it',
      helpKey: 'Right sidebar/Script tab',
      mount: (pane, ctx) => ensurePanel(pane, ctx),
    });

    const api: ScriptApi = {
      detail: (d) => formatDiagnosticDetail(d),
      compile: (text, opts) => {
        const r = compileScript(text, withRun(opts));
        return { score: r.score, errors: r.errors, params: r.params };
      },
      run: (text, opts) => {
        if (panel) {
          panel.setText(text);
          if (opts?.params) panel.setParams(opts.params);
          return panel.run();
        }
        return runScript(text, withRun(opts), getScorePlayer());
      },
      ops: {
        list: (text) => {
          registerBuiltinOps(opRegistry);
          return listEntries(opRegistry, text ? { text } : {}).map((e) => ({ id: e.id, label: e.label, group: e.group, effect: e.effect, needs: [...e.needs] }));
        },
        run: async (id, params = {}) => {
          registerBuiltinOps(opRegistry);
          const op = opRegistry.get(id);
          if (!op) return { ok: false, error: { code: 'unknown', message: `no operator "${id}"; .ops lists them` } };
          const r = await opRegistry.run(id, params as never, viewerContext(app, 'script'), op.effect === 'export' ? { scriptExport: true } : {});
          if (!r.ok) return { ok: false, error: { code: r.error.code, message: r.error.message } };
          let value: unknown = null;
          try {
            value = JSON.parse(JSON.stringify(r.value ?? null));
          } catch {
            value = String(r.value);
          }
          return { ok: true, ...(r.summary ? { summary: r.summary } : {}), value };
        },
      },
      keep: async (score, opts = {}) => {
        const fly = getFlythrough();
        if (!fly) return { ok: false, message: NO_PLAYER_MESSAGE };
        const cues = score.cues.filter((c) => !(c.kind === 'op' && c.export === true && PICTURE_OPS.includes(c.op)));
        if (cues.length === 0) return { ok: true, message: 'Nothing to play.' };
        const player = fly.player;
        if (player.playing) player.stop();
        const kept: Score = { ...score, cues, loop: false };
        let ended: () => void = () => undefined;
        const done = new Promise<void>((res) => (ended = res));
        if (!player.play(kept, { restore: false, onEnd: () => ended() })) return { ok: false, message: 'The player did not start (it may be busy).' };
        if (!opts.realtime) player.advance(Math.max(kept.duration, scoreEnd(cues)) + 1);
        await done;
        await fly.host.idle();
        return { ok: true, message: 'done' };
      },
      setParams: (values) => panel?.setParams(values),
      stop: () => {
        if (panel) panel.stop();
        else getScorePlayer()?.stop();
      },
      list: () => (panel ? panel.list() : loadDoc(store, modelKey()).scripts.map((s) => ({ name: s.name, chars: s.text.length }))),
      save: (name, text) => {
        const n = cleanName(name);
        if (!n) return false;
        if (panel) {
          panel.setText(text, n);
          panel.save(n);
          return true;
        }
        const key = modelKey();
        return saveDoc(store, key, upsertScript(loadDoc(store, key), n, text));
      },
      load: (name) => {
        if (panel) return panel.load(name) ? panel.text : null;
        return findScript(loadDoc(store, modelKey()), name)?.text ?? null;
      },
      remove: (name) => {
        if (panel) return panel.remove(name);
        const key = modelKey();
        const doc = loadDoc(store, key);
        if (!findScript(doc, name)) return false;
        return saveDoc(store, key, removeScript(doc, name));
      },
      peek: (name) => findScript(loadDoc(store, modelKey()), name)?.text ?? null,
      rename: (from, to) => {
        const n = cleanName(to);
        const doc = loadDoc(store, modelKey());
        const src = findScript(doc, from);
        if (!src || !n || (findScript(doc, n) && n.toLowerCase() !== src.name.toLowerCase())) return false;
        if (panel) {
          panel.setText(src.text, n);
          panel.save(n);
          if (n.toLowerCase() !== src.name.toLowerCase()) panel.remove(src.name);
          return true;
        }
        return saveDoc(store, modelKey(), upsertScript(removeScript(doc, src.name), n, src.text));
      },
      examples: () => allExamples().map((e) => ({ id: e.id, title: e.title })),
      text: () => panel?.text ?? '',
      setText: (text) => panel?.setText(text),
      openGenerated: (text, name, status) => {
        tab?.show();
        if (!panel) return false;
        panel.loadGenerated(text, name, status);
        return true;
      },
      state: () => panel?.state() ?? null,
      checkReport: async (format, name) => {
        const run = lastCheckRun();
        if (!run) return null;
        const file = reportFileName(name ?? 'check-report', format);
        if (format === 'csv') return { file, format, text: reportCsv(run) };
        if (format === 'json') return { file, format, text: reportJson(run) };
        const b = (await reportBcf(run)).bytes;
        let bin = '';
        for (let i = 0; i < b.length; i += 0x8000) bin += String.fromCharCode(...b.subarray(i, i + 0x8000));
        return { file, format, base64: btoa(bin) };
      },
      runTask: (text, o) => {
        const { params, libraries, vars, ...host } = o ?? {};
        return runTaskOnViewer(app, text, withRun({ ...(params ? { params } : {}), ...(libraries ? { libraries } : {}), ...(vars ? { vars } : {}) }), host);
      },
      paramPaths: () => paramPaths(),
      open: () => tab?.show(),
    };
    app.services.provide('script', api);
    registerAction({
      id: 'script.runTask',
      label: 'Run task…',
      group: 'Script',
      keys: [],
      description: 'Pick a saved task script and run it now.',
      enabled: (a) => !!a.loaded,
      run: () => {
        const tasks = loadDoc(store, modelKey()).scripts.filter((x) => parseScript(x.text).program.task);
        if (tasks.length === 0) { showToast('No saved task scripts. A task starts with the line: script task', 3500); return; }
        void openTaskDialog({ kind: 'answer', title: 'Run task', text: 'Which saved task?', buttons: tasks.slice(0, 12).map((x) => x.name) }).then((r) => {
          const t = r && tasks.find((x) => x.name === r.button);
          if (!t) return;
          tab?.show();
          if (panel) { panel.setText(t.text, t.name); panel.run(); return; }
          void api.runTask(t.text).then((res) => showToast(res.message, 4000));
        });
      },
    });
    onModelHook = () => {
      pathCache = null;
      panel?.refreshModel();
    };
  },

  onModel() {
    setLastCheckRun(null);
    onModelHook?.();
  },
};
