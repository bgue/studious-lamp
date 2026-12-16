// The viewer end of a task script (src/anim/script/task.ts): builds the TaskIo over the live app and runs the task as ONE undo step.
//
//   operators   opRegistry.run with via 'task'; registry ledger hook writes `ledger: 'run'` operators, this host writes the other
//               write operators (so every changing call is in the activity ledger as via 'task')
//   people      src/anim/taskDialog.ts; `answers` (smoke tests, scripts) answer instead; ask without either uses its default
//   films       one film statement at a time through the score player, restore: false
//   undo        before the run: the camera, selection (undo plugin group), the settings, the issues, the saved views are
//               snapshotted; an operator with its own inverse is collected. One Undo restores all of it. Write operators of a store
//               that has no provider are listed as not undoable.

import type { ViewerApp } from '../app';
import { getScorePlayer, scoreEnd } from '../anim/score';
import type { Score } from '../anim/score';
import type { CompileOptions } from '../anim/script/compiler';
import { setLastCheckRun } from '../checks/store';
import { runTask, TASK_LIMITS } from '../anim/script/task';
import type { TaskIo, TaskResult } from '../anim/script/task';
import { openTaskDialog } from '../anim/taskDialog';
import { record } from '../ledger/recorder';
import { buildRecord } from '../ops/record';
import { opRegistry } from '../ops/default';
import { registerBuiltinOps } from '../ops/builtin';
import { viewerContext } from '../ops/viewerContext';
import type { OpParams } from '../ops/types';
import { fullPropsOf, onFullProps, progressText, whenFullPropsDone } from '../fullprops/host';
import { listSettings, setSetting } from '../settings';
import { showToast } from '../ui/keymapView';

export interface TaskHostOptions {
  /** Answers for `ask` (in order) and `answer`/`confirm` (button text, "yes" or "no"); used instead of a dialog. */
  answers?: string[];
  /** Destructive operators are confirmed without asking. */
  yes?: boolean;
  /** `ask` without an answer uses its default instead of opening a dialog, and `confirm` says no. */
  noDialogs?: boolean;
  /** An `export` statement needs `yes` as well (an agent hands out a file only with the user's consent). */
  exportsNeedYes?: boolean;
  signal?: AbortSignal;
  maxSeconds?: number;
  /** Statements the task may run (default: the setting scripts.task.maxSteps). */
  maxSteps?: number;
  /** `xray live`: film statements jump to their end at once and `wait` does not wait. */
  fast?: boolean;
  onProgress?(p: { line: number; what: string; step: number; ops: number }): void;
  onLog?(line: string): void;
  /** The task waits for the full property index: the text to show ("Reading all properties… 40 %"), then null when it is over. */
  onWait?(text: string | null): void;
}

/** Does the script read properties by name (`property "..."`, a `where` criteria, a "Set.Prop" in text, `is unknown`)? Then it waits for the full property index. */
export const readsProperties = (text: string): boolean => /\bproperty\b|\bwhere\b|\bunknown\b|"[^"\n]*\b[A-Za-z_]\w*\.\w[^"\n]*"/i.test(text);

export interface TaskHostResult extends TaskResult {
  /** The run is one step in the undo list. */
  undoable: boolean;
  /** Operators that changed stored data and have no inverse. */
  notUndone: string[];
}

/** Stores whose changes `taskHost` can put back. */
const COVERED = /^(settings|issues|views|shots|selection|camera|mode)\./;

const clone = <T,>(v: T): T => JSON.parse(JSON.stringify(v)) as T;

function snapshotStores(app: ViewerApp): { restore(): void } {
  const settings = new Map(listSettings(app).map((r) => [r.path, clone(r.value)] as const));
  const bcf = app.services?.get('issues')?.controller?.bcf;
  const topics = bcf ? clone([...bcf.currentTopics]) : null;
  const views = app.services?.get('views') as unknown as { list(): Array<{ id: string }>; exportJson(thumbs?: boolean): string; importJson(t: string): unknown; remove(id: string): unknown } | undefined;
  const viewIds = views ? views.list().map((v) => v.id) : null;
  const viewText = views ? views.exportJson(false) : null;
  return {
    restore() {
      for (const r of listSettings(app)) {
        const was = settings.get(r.path);
        if (was !== undefined && JSON.stringify(was) !== JSON.stringify(r.value)) setSetting(app, r.path, was, { persist: true });
      }
      if (bcf && topics) {
        const port = viewerContext(app, 'task').issues;
        if (port) {
          const keep = new Set(topics.map((t) => t.guid));
          port.remove(port.topics().filter((t) => !keep.has(t.guid)).map((t) => t.guid));
          port.adopt(clone(topics));
        }
      }
      if (views && viewIds && viewText !== null) {
        const keep = new Set(viewIds);
        for (const v of views.list()) if (!keep.has(v.id)) views.remove(v.id);
        views.importJson(viewText);
      }
    },
  };
}

/** Run a task on the viewer. Never throws. */
export async function runTaskOnViewer(app: ViewerApp, text: string, opts: CompileOptions, o: TaskHostOptions = {}): Promise<TaskHostResult> {
  registerBuiltinOps(opRegistry);
  const own = new AbortController();
  const signal = o.signal ?? own.signal;
  const answers = [...(o.answers ?? [])];
  const ownUndos: Array<{ label: string; undo: () => void | Promise<void> }> = [];
  const hooks = opRegistry.hooks;
  const prevPush = hooks.pushUndo;
  hooks.pushUndo = (label, undo) => { ownUndos.push({ label, undo }); };
  const group = (window as unknown as { __xrayUndo?: { group(): { end(l: string, c?: { undo(): void | Promise<void>; redo?(): void | Promise<void> }): boolean } | null } }).__xrayUndo?.group() ?? null;
  const stores = snapshotStores(app);
  const notUndone = new Set<string>();
  const player = getScorePlayer();
  let result: TaskResult;

  const nextAnswer = (): string | undefined => answers.shift();
  const io: TaskIo = {
    signal,
    now: () => Date.now(),
    ...(o.noDialogs ? { nobody: true } : {}),
    say: (line) => o.onLog?.(line),
    // the results of the check blocks stay in the page for the Script tab and `report.write` (never stored, never sent)
    publishChecks: (run) => setLastCheckRun(run),
    ...(o.onProgress ? { progress: (p) => o.onProgress!(p) } : {}),
    sleep: (ms, sig) => new Promise<void>((resolve) => {
      if (sig.aborted || o.fast) { resolve(); return; }
      const t = setTimeout(done, ms);
      function done(): void { clearTimeout(t); sig.removeEventListener('abort', done); resolve(); }
      sig.addEventListener('abort', done);
    }),
    async runOp(id, params: OpParams, x) {
      const op = opRegistry.get(id);
      if (x.exported && o.exportsNeedYes && !o.yes) return { ok: false, error: { code: 'confirm_required', message: `${id} hands out a file. Ask the user to turn on "Allow destructive operators" on the agent chip.` } };
      const ctx = viewerContext(app, 'task', signal);
      const r = await opRegistry.run(id, params, ctx, { ...(x.confirmed ? { confirmed: true } : {}), ...(x.exported ? { scriptExport: true } : {}) });
      if (op && r.ok && (op.effect === 'write' || op.effect === 'destructive')) {
        if (op.ledger !== 'run') { try { record({ kind: 'op.run', data: buildRecord(op, { via: 'task', host: 'viewer', params, outcome: r }) as unknown as Record<string, unknown> }); } catch { /* the ledger must not break the task */ } }
        if (op.undo === 'none' && !COVERED.test(id)) notUndone.add(id);
      }
      return r;
    },
    async ask(q, def) {
      const a = nextAnswer();
      if (a !== undefined) return a;
      if (o.noDialogs) return def ?? null;
      const r = await openTaskDialog({ kind: 'ask', title: 'Task question', text: q, input: def ?? '', buttons: ['OK'], signal });
      return r ? r.text : null;
    },
    async answer(text, buttons) {
      const a = nextAnswer();
      if (a !== undefined) return buttons.find((b) => b.toLowerCase() === a.toLowerCase()) ?? a;
      if (o.noDialogs) return null;
      const r = await openTaskDialog({ kind: 'answer', title: 'Task question', text, buttons: buttons.length ? buttons : ['OK'], signal });
      return r ? r.button : null;
    },
    async confirm(text) {
      const a = nextAnswer();
      if (a !== undefined) return /^(y|yes|true|ok)/i.test(a);
      if (o.noDialogs) return null;
      const r = await openTaskDialog({ kind: 'confirm', title: 'Task asks', text, buttons: ['Yes', 'No'], signal });
      return r ? r.button === 'Yes' : null;
    },
    async confirmOp(op, label) {
      if (o.yes) return true;
      const a = answers.length ? nextAnswer() : undefined;
      if (a !== undefined) return /^(y|yes|true|ok)/i.test(a);
      if (o.noDialogs) return false;
      const r = await openTaskDialog({ kind: 'op', title: 'Confirm', text: `The task is about to run "${label}" (${op}). It deletes or overwrites data.`, buttons: ['Run it', 'Skip'], primary: 'Skip', signal });
      return !!r && r.button === 'Run it';
    },
    ...(player ? {
      playLive: (cues, duration, line) => new Promise<void>((resolve) => {
        const score: Score = { schema: 'xray-score/1' as Score['schema'], duration, cues, source: { kind: 'script', name: `task line ${line}` } };
        const stop = (): void => { player.stop(); };
        signal.addEventListener('abort', stop, { once: true });
        const ok = player.play(score, { restore: false, onEnd: () => { signal.removeEventListener('abort', stop); resolve(); } });
        if (!ok) { signal.removeEventListener('abort', stop); resolve(); }
        else if (o.fast) (player as unknown as { advance?(dt: number): void }).advance?.(Math.max(duration, scoreEnd(cues)) + 1);
      }),
    } : {}),
  };

  const seconds = o.maxSeconds ?? numberSetting(app, 'scripts.task.maxSeconds') ?? TASK_LIMITS.maxSeconds;
  try {
    const steps = o.maxSteps ?? numberSetting(app, 'scripts.task.maxSteps') ?? TASK_LIMITS.maxSteps;
    // a script that reads properties waits for the full property index while it is still building (Stop ends the wait)
    const model = app.loaded?.model;
    if (model && fullPropsOf(model).status === 'building' && readsProperties(text)) {
      const show = (): void => o.onWait?.(progressText(model) || null);
      const off = onFullProps((m) => { if (m === model) show(); });
      show();
      try {
        await whenFullPropsDone(model, signal);
      } finally {
        off();
        o.onWait?.(null);
      }
    }
    result = await runTask(text, opts, io, { maxSeconds: seconds, maxSteps: steps });
  } catch (e) {
    result = e instanceof DOMException && e.name === 'AbortError'
      ? { ok: false, stopped: 'user', message: 'The task was stopped while it waited for the properties to be read.', steps: 0, diagnostics: [], log: [], ops: [] }
      : { ok: false, stopped: 'error', message: `The task failed: ${e instanceof Error ? e.message : 'unknown error'}.`, steps: 0, diagnostics: [], log: [], ops: [] };
  } finally {
    hooks.pushUndo = prevPush;
  }
  const ran = result.ops.some((x) => x.ok);
  let undoable = false;
  const label = 'Task';
  if (group) {
    undoable = group.end(label, ran ? {
      undo: async () => { for (const u of [...ownUndos].reverse()) { try { await u.undo(); } catch { /* one inverse failed */ } } stores.restore(); },
    } : undefined);
  }
  if (!group && ownUndos.length) for (const u of ownUndos) prevPush?.(u.label, u.undo);
  if (undoable && notUndone.size) showToast(`The task is one undo step, but ${[...notUndone].join(', ')} cannot be undone.`, 4000);
  return { ...result, undoable, notUndone: [...notUndone] };
}

/** The setting `scripts.task.maxSteps`, or null when it cannot be read. */
export const taskMaxSteps = (app: ViewerApp): number | null => numberSetting(app, 'scripts.task.maxSteps');

function numberSetting(app: ViewerApp, path: string): number | null {
  const r = listSettings(app, path)[0];
  return r && typeof r.value === 'number' ? r.value : null;
}
