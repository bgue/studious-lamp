// The tool dispatcher of the agent bridge (docs/design/agent-mcp.md section 4). It checks the arguments, paces the mutating tools
// (a `say` caption, then a short dwell before the write), keeps the state of the runs the agent starts and fails calls with
// the codes of src/mcp/protocol.ts. Everything the viewer owns (model, player, canvas, caption, issues) comes in through
// `AgentDeps`, so a unit test drives it with fakes (tests/agent-dispatcher.test.ts). No DOM, no network.

import { AGENT_SCRIPT_LIMITS, MUTATING_TOOLS, PACING, isToolName } from '../mcp/protocol';
import type {
  BridgeError, ErrorCode, IssueListResult, IssueProposeResult, ModelInfoResult, QueryResult, RunState, ScreenshotResult, ScriptCheckResult, ScriptDiag,
  ScriptRunResult, ScriptStatusResult, ScriptStopResult, ToolName, OpListResult, OpRunResult,
} from '../mcp/protocol';
import type { OpEffect, OpListEntry, OpOutcome, OpParams } from '../ops/types';
import { isBridgeError } from './issuesPort';
import type { AgentIssues } from './issuesPort';

export type Params = Record<string, string | number | boolean>;

export type StartRunResult = { ok: true; duration: number } | { ok: false; error: BridgeError };

export interface AgentDeps {
  /** Identity of the loaded model set (changes when a model is opened or the set is re-federated); null without a model. */
  modelKey(): string | null;
  modelInfo(): ModelInfoResult;
  /** GlobalIds of the elements that match, or an error text. */
  query(criteria: string): { ids: string[] } | { error: string };
  check(text: string, params: Params | undefined): ScriptCheckResult;
  /** True while the score player plays anything (the user's script, a fly-through, the agent's run). */
  playerBusy(): boolean;
  /** Compile and start playing. `hooks.onLine` follows the cue lines, `hooks.onEnd` fires once when playback ends or is stopped. */
  startRun(text: string, params: Params | undefined, leave: boolean, hooks: { onLine(line: number | null): void; onEnd(): void }): StartRunResult;
  /** Seconds into the playing score. */
  runTime(): number;
  /** Stop the agent's own run. `restore` false keeps the view as it is; true restores as the run was started (leave false restores, leave true keeps). */
  stopPlayer(restore: boolean): void;
  showSay(text: string): void;
  hideSay(): void;
  sleep(ms: number): Promise<void>;
  now(): number;
  screenshot(width: number): Promise<{ data: string; width: number; height: number } | null>;
  screenshotsAllowed(): boolean;
  issues(): AgentIssues | null;
  /** The operators offered to agents (surface `mcp`), with why one cannot run now. Absent: no operators. */
  opList?(filter: { text?: string; group?: string }): OpListEntry[];
  /** The effect of an operator, or undefined when there is none of that id. */
  opEffect?(id: string): OpEffect | undefined;
  /** Run an operator with via `agent`. `confirmed` is the chip toggle for export and destructive operators. The result is scrubbed by the host. */
  opRun?(id: string, params: OpParams, confirmed: boolean): Promise<OpOutcome>;
  /** The chip toggle "Allow destructive operators" (off by default, not persisted). */
  destructiveAllowed?(): boolean;
  /** A task script (`script task`): it runs on the viewer one statement after another, not as a score. */
  isTask?(text: string): boolean;
  runTask?(text: string, params: Params | undefined, o: { answers: string[]; confirmDestructive: boolean; signal: AbortSignal; onLine(line: number): void }): Promise<{ ok: boolean; message: string; log: string[]; ops: Array<{ op: string; ok: boolean; line: number; message?: string }>; notUndone: string[]; line?: number }>;
  /** Something the chip shows changed (a run started or ended, a say line). */
  onChange?(): void;
}

interface Run {
  id: string;
  state: RunState;
  line: number | null;
  t: number;
  duration: number;
  leave: boolean;
  modelKey: string | null;
  error?: BridgeError;
  task?: NonNullable<ScriptStatusResult['task']>;
  abort?: AbortController;
}

class Fail extends Error {
  constructor(readonly code: ErrorCode, message: string, readonly diagnostics?: ScriptDiag[]) {
    super(message);
  }
}
const fail = (code: ErrorCode, message: string, diagnostics?: ScriptDiag[]): never => {
  throw new Fail(code, message, diagnostics);
};

const MAX_RUNS = 20;
const MAX_SAY = 200;
const DEFAULT_QUERY_LIMIT = 200;
const MAX_QUERY_LIMIT = 2000;
const MAX_WIDTH = 1280;
const DEFAULT_WIDTH = 1024;
const PRIORITIES = ['Low', 'Normal', 'High', 'Critical'];

const isObj = (x: unknown): x is Record<string, unknown> => typeof x === 'object' && x !== null && !Array.isArray(x);

export class AgentDispatcher {
  private runs = new Map<string, Run>();
  private runCounter = 0;
  private activeId: string | null = null;
  private pending = new Set<() => void>();
  private cancelled = new WeakSet<object>();
  private queue: Promise<unknown> = Promise.resolve();
  private sayToken = 0;
  private sayText = '';
  private lastTookOver = false;

  constructor(private readonly deps: AgentDeps) {}

  // ------------------------------------------------------------------ state for the chip and the smokes

  get say(): string {
    return this.sayText;
  }

  get tookOver(): boolean {
    return this.lastTookOver;
  }

  /** The run that plays now (state running), or null. */
  activeRun(): Run | null {
    const r = this.activeId ? this.runs.get(this.activeId) : undefined;
    return r && r.state === 'running' ? r : null;
  }

  /** The newest run, running or not. */
  lastRun(): Run | null {
    let last: Run | null = null;
    for (const r of this.runs.values()) last = r;
    return last;
  }

  runSnapshot(r: Run | null = this.lastRun()): ScriptStatusResult | null {
    if (!r) return null;
    const live = r.state === 'running';
    return { runId: r.id, state: r.state, line: r.line, t: live ? this.deps.runTime() : r.t, duration: r.duration, ...(r.error ? { error: r.error } : {}), ...(r.task ? { task: r.task } : {}) };
  }

  pendingCount(): number {
    return this.pending.size;
  }

  /** True when a pointer or Stop should end something: an agent run plays or a mutating call waits. */
  busyForTakeOver(): boolean {
    return this.activeRun() !== null || this.pending.size > 0;
  }

  // ------------------------------------------------------------------ entry

  /** Run one tool call. Never throws; errors come back as BridgeError. */
  async call(tool: string, args: unknown): Promise<{ ok: true; result: unknown } | { ok: false; error: BridgeError }> {
    try {
      if (!isToolName(tool)) return fail('bad_args', `Unknown tool "${tool}".`);
      const a = args === undefined || args === null ? {} : args;
      if (!isObj(a)) return fail('bad_args', 'The arguments must be an object.');
      const run = async (): Promise<unknown> => this.route(tool, a);
      let result: unknown;
      if (MUTATING_TOOLS.has(tool) || tool === 'op_run') {
        // one mutating call at a time: two narrations never overlap
        const token = {};
        const mine = this.queue.then(() => (this.cancelled.has(token) ? fail('user_took_over', 'The user took over.') : run()));
        this.queue = mine.catch(() => undefined);
        this.queuedTokens.add(token);
        try {
          result = await mine;
        } finally {
          this.queuedTokens.delete(token);
        }
      } else {
        result = await run();
      }
      return { ok: true, result };
    } catch (e) {
      if (e instanceof Fail) return { ok: false, error: { code: e.code, message: e.message, ...(e.diagnostics ? { diagnostics: e.diagnostics } : {}) } };
      return { ok: false, error: { code: 'internal', message: e instanceof Error ? e.message : String(e) } };
    }
  }

  private queuedTokens = new Set<object>();

  private route(tool: ToolName, a: Record<string, unknown>): Promise<unknown> | unknown {
    switch (tool) {
      case 'model_info': return this.modelInfo();
      case 'query': return this.query(a);
      case 'script_check': return this.scriptCheck(a);
      case 'script_run': return this.scriptRun(a);
      case 'script_status': return this.scriptStatus(a);
      case 'script_stop': return this.scriptStop(a);
      case 'issue_propose': return this.issuePropose(a);
      case 'issue_list': return this.issueList(a);
      case 'screenshot': return this.screenshot(a);
      case 'op_list': return this.opList(a);
      case 'op_run': return this.opRun(a);
    }
  }

  // ------------------------------------------------------------------ take over

  /** The user took over (canvas pointer or wheel, or Stop): end the agent's run without restoring and fail waiting calls. */
  takeOver(): boolean {
    const run = this.activeRun();
    if (!run && this.pending.size === 0 && this.queuedTokens.size === 0) return false;
    for (const t of this.queuedTokens) this.cancelled.add(t);
    for (const rej of [...this.pending]) rej();
    this.pending.clear();
    if (run) {
      run.state = 'took_over';
      run.error = { code: 'user_took_over', message: 'The user took over the view.' };
      run.t = this.deps.runTime();
      try {
        this.deps.stopPlayer(false);
      } catch {
        /* the run is over for us either way */
      }
    }
    this.lastTookOver = true;
    this.sayToken++;
    this.deps.hideSay();
    this.deps.onChange?.();
    return true;
  }

  /** The model changed under a run: it fails with model_changed. */
  onModelChanged(): void {
    const run = this.activeRun();
    if (!run) return;
    run.state = 'failed';
    run.error = { code: 'model_changed', message: 'The model changed while the script played.' };
    run.t = this.deps.runTime();
    this.deps.onChange?.();
  }

  // ------------------------------------------------------------------ pacing

  /** Wait `ms`, or fail with user_took_over when the user takes over meanwhile. */
  private async wait(ms: number): Promise<void> {
    let rej!: () => void;
    const aborted = new Promise<never>((_, r) => {
      rej = () => r(new Fail('user_took_over', 'The user took over.'));
    });
    this.pending.add(rej);
    try {
      await Promise.race([aborted, this.deps.sleep(ms)]);
    } finally {
      this.pending.delete(rej);
    }
  }

  /** Show `say`, wait the dwell, and return a function that keeps the caption up for its minimum time. */
  private async narrate(say: string, key: string | null): Promise<() => void> {
    const text = say.length > MAX_SAY ? `${say.slice(0, MAX_SAY - 1)}…` : say;
    const token = ++this.sayToken;
    this.sayText = text;
    this.lastTookOver = false;
    this.deps.showSay(text);
    this.deps.onChange?.();
    const shownAt = this.deps.now();
    await this.wait(PACING.dwellBeforeWriteMs);
    if (key !== null && this.deps.modelKey() !== key) fail('model_changed', 'The model changed before the effect.');
    return () => {
      const left = Math.max(0, shownAt + PACING.sayMinMs - this.deps.now());
      void this.deps.sleep(left).then(() => {
        if (this.sayToken === token) this.deps.hideSay();
      });
    };
  }

  private requireSay(a: Record<string, unknown>): string {
    const s = a['say'];
    if (typeof s !== 'string' || s.trim() === '') return fail('bad_args', 'say is required: one short line that tells the user what you do.');
    return s.trim();
  }

  private requireModel(): string {
    const k = this.deps.modelKey();
    return k === null ? fail('no_model', 'No model is loaded.') : k;
  }

  // ------------------------------------------------------------------ tools

  private modelInfo(): ModelInfoResult {
    return this.deps.modelInfo();
  }

  private query(a: Record<string, unknown>): QueryResult {
    const c = a['criteria'];
    if (typeof c !== 'string' || c.trim() === '') return fail('bad_args', 'criteria must be a non-empty string.');
    let limit = DEFAULT_QUERY_LIMIT;
    if (a['limit'] !== undefined) {
      const l = a['limit'];
      if (typeof l !== 'number' || !Number.isInteger(l) || l < 1 || l > MAX_QUERY_LIMIT) return fail('bad_args', `limit must be a whole number from 1 to ${MAX_QUERY_LIMIT}.`);
      limit = l;
    }
    this.requireModel();
    const r = this.deps.query(c);
    if ('error' in r) return fail('bad_args', r.error);
    return { count: r.ids.length, globalIds: r.ids.slice(0, limit), truncated: r.ids.length > limit };
  }

  private params(a: Record<string, unknown>): Params | undefined {
    const p = a['params'];
    if (p === undefined) return undefined;
    if (!isObj(p)) return fail('bad_args', 'params must be an object of strings, numbers and booleans.');
    for (const [k, v] of Object.entries(p)) {
      if (typeof v !== 'string' && typeof v !== 'number' && typeof v !== 'boolean') return fail('bad_args', `params.${k} must be a string, a number or a boolean.`);
    }
    return p as Params;
  }

  private text(a: Record<string, unknown>): string {
    const t = a['text'];
    return typeof t === 'string' && t.trim() !== '' ? t : fail('bad_args', 'text must be a non-empty string.');
  }

  private scriptCheck(a: Record<string, unknown>): ScriptCheckResult {
    return this.deps.check(this.text(a), this.params(a));
  }

  private async scriptRun(a: Record<string, unknown>): Promise<ScriptRunResult> {
    const text = this.text(a);
    const say = this.requireSay(a);
    const params = this.params(a);
    if (a['leave'] !== undefined && typeof a['leave'] !== 'boolean') fail('bad_args', 'leave must be true or false.');
    const leave = a['leave'] === true;
    const key = this.requireModel();
    if (this.deps.playerBusy()) fail('busy', 'A script is already playing. Wait for it to end or stop it with script_stop.');
    if (this.deps.isTask?.(text)) return this.taskRun(text, say, params, a['answers'], key);
    const chk = this.deps.check(text, params);
    if (!chk.ok) {
      const first = chk.errors.find((e) => e.severity === 'error');
      const msg = first ? `Line ${first.line}: ${first.message}` : 'The script has errors.';
      return fail(/longer than|more than \d+ steps|limit of/i.test(msg) ? 'limit' : 'compile_error', msg, chk.errors);
    }
    if (chk.duration !== null && chk.duration > AGENT_SCRIPT_LIMITS.maxDuration) fail('limit', `The script is longer than ${AGENT_SCRIPT_LIMITS.maxDuration} seconds.`);
    if (chk.cues > AGENT_SCRIPT_LIMITS.maxCues) fail('limit', `The script has more than ${AGENT_SCRIPT_LIMITS.maxCues} steps.`);
    const done = await this.narrate(say, key);
    if (this.deps.playerBusy()) fail('busy', 'A script started playing while the caption showed.');
    const run: Run = { id: `r${++this.runCounter}`, state: 'running', line: null, t: 0, duration: chk.duration ?? 0, leave, modelKey: key };
    this.runs.set(run.id, run);
    while (this.runs.size > MAX_RUNS) this.runs.delete(this.runs.keys().next().value as string);
    this.activeId = run.id;
    const r = this.deps.startRun(text, params, leave, {
      onLine: (line) => {
        if (run.state === 'running' && line !== null) run.line = line;
      },
      onEnd: () => {
        if (run.state === 'running') {
          run.t = this.deps.runTime();
          if (this.deps.modelKey() !== run.modelKey) {
            run.state = 'failed';
            run.error = { code: 'model_changed', message: 'The model changed while the script played.' };
          } else run.state = run.t >= run.duration - 0.05 ? 'done' : 'stopped';
        }
        this.deps.onChange?.();
      },
    });
    if (!r.ok) {
      this.runs.delete(run.id);
      this.activeId = null;
      return fail(r.error.code, r.error.message, r.error.diagnostics);
    }
    run.duration = r.duration;
    this.deps.onChange?.();
    done();
    return { runId: run.id, duration: r.duration };
  }

  /** A task: one statement after another on the viewer. Destructive operators and exports need "Allow destructive operators" on the agent chip. */
  private async taskRun(text: string, say: string, params: Params | undefined, answersArg: unknown, key: string): Promise<ScriptRunResult> {
    if (!this.deps.runTask) return fail('internal', 'Tasks are not available in this viewer.');
    if (answersArg !== undefined && (!Array.isArray(answersArg) || answersArg.some((x) => typeof x !== 'string'))) fail('bad_args', 'answers must be a list of texts.');
    const answers = (answersArg as string[] | undefined) ?? [];
    const chk = this.deps.check(text, params);
    if (!chk.ok) {
      const first = chk.errors.find((e) => e.severity === 'error');
      return fail('compile_error', first ? `Line ${first.line}: ${first.message}` : 'The script has errors.', chk.errors);
    }
    const done = await this.narrate(say, key);
    const abort = new AbortController();
    const run: Run = { id: `r${++this.runCounter}`, state: 'running', line: null, t: 0, duration: 0, leave: true, modelKey: key, abort };
    this.runs.set(run.id, run);
    while (this.runs.size > MAX_RUNS) this.runs.delete(this.runs.keys().next().value as string);
    this.activeId = run.id;
    this.deps.onChange?.();
    void this.deps.runTask(text, params, { answers, confirmDestructive: this.deps.destructiveAllowed?.() === true, signal: abort.signal, onLine: (line) => { if (run.state === 'running') run.line = line; } }).then((r) => {
      if (run.state === 'running') {
        run.task = { message: r.message, log: r.log.slice(0, 200), ops: r.ops.slice(0, 200), notUndone: r.notUndone };
        if (r.line) run.line = r.line;
        if (this.deps.modelKey() !== run.modelKey) {
          run.state = 'failed';
          run.error = { code: 'model_changed', message: 'The model changed while the task ran.' };
        } else if (r.ok) run.state = 'done';
        else {
          run.state = 'failed';
          run.error = { code: 'internal', message: r.message };
        }
      }
    }, (e: unknown) => {
      if (run.state === 'running') {
        run.state = 'failed';
        run.error = { code: 'internal', message: e instanceof Error ? e.message : 'The task failed.' };
      }
    }).finally(() => {
      if (this.activeId === run.id) this.activeId = null;
      this.deps.onChange?.();
    });
    done();
    return { runId: run.id, duration: 0, task: true };
  }

  private scriptStatus(a: Record<string, unknown>): ScriptStatusResult {
    const id = a['runId'];
    if (typeof id !== 'string' || id === '') return fail('bad_args', 'runId must be a string.');
    const run = this.runs.get(id);
    if (!run) return fail('unknown_run', `No run "${id}".`);
    return this.runSnapshot(run)!;
  }

  private async scriptStop(a: Record<string, unknown>): Promise<ScriptStopResult> {
    const say = this.requireSay(a);
    const id = a['runId'];
    if (id !== undefined && (typeof id !== 'string' || id === '')) fail('bad_args', 'runId must be a string.');
    if (typeof id === 'string' && !this.runs.has(id)) fail('unknown_run', `No run "${id}".`);
    const done = await this.narrate(say, null);
    const run = this.activeRun();
    if (!run || (typeof id === 'string' && id !== run.id)) {
      done();
      return { stopped: false };
    }
    run.state = 'stopped';
    run.t = this.deps.runTime();
    if (run.abort) run.abort.abort();
    else this.deps.stopPlayer(true);
    this.deps.onChange?.();
    done();
    return { stopped: true };
  }

  private async issuePropose(a: Record<string, unknown>): Promise<IssueProposeResult> {
    const title = a['title'];
    if (typeof title !== 'string' || title.trim() === '') fail('bad_args', 'title must be a non-empty string.');
    const say = this.requireSay(a);
    if (a['description'] !== undefined && typeof a['description'] !== 'string') fail('bad_args', 'description must be a string.');
    const g = a['globalIds'];
    if (g !== undefined && (!Array.isArray(g) || g.some((x) => typeof x !== 'string' || x === ''))) fail('bad_args', 'globalIds must be a list of GlobalId strings.');
    if (a['priority'] !== undefined && (typeof a['priority'] !== 'string' || !PRIORITIES.includes(a['priority']))) fail('bad_args', `priority must be one of ${PRIORITIES.join(', ')}.`);
    if (a['type'] !== undefined && typeof a['type'] !== 'string') fail('bad_args', 'type must be a string.');
    const key = this.requireModel();
    const port = this.deps.issues();
    if (!port) return fail('internal', 'issue proposals not available');
    const done = await this.narrate(say, key);
    const r = await port.propose({
      title: title as string,
      say,
      ...(typeof a['description'] === 'string' ? { description: a['description'] } : {}),
      ...(g ? { globalIds: g as string[] } : {}),
      ...(typeof a['priority'] === 'string' ? { priority: a['priority'] as 'Low' | 'Normal' | 'High' | 'Critical' } : {}),
      ...(typeof a['type'] === 'string' ? { type: a['type'] } : {}),
    });
    if (this.deps.modelKey() !== key) fail('model_changed', 'The model changed while the proposal was made.');
    done();
    if (isBridgeError(r)) return fail(r.code, r.message);
    return r;
  }

  private issueList(a: Record<string, unknown>): IssueListResult {
    if (a['includeProposals'] !== undefined && typeof a['includeProposals'] !== 'boolean') fail('bad_args', 'includeProposals must be true or false.');
    const l = a['limit'];
    if (l !== undefined && (typeof l !== 'number' || !Number.isInteger(l) || l < 1)) fail('bad_args', 'limit must be a positive whole number.');
    const port = this.deps.issues();
    if (!port) return fail('internal', 'issue proposals not available');
    return port.list({
      ...(typeof a['includeProposals'] === 'boolean' ? { includeProposals: a['includeProposals'] } : {}),
      ...(typeof l === 'number' ? { limit: l } : {}),
    });
  }

  private async screenshot(a: Record<string, unknown>): Promise<ScreenshotResult> {
    let width = DEFAULT_WIDTH;
    if (a['width'] !== undefined) {
      const w = a['width'];
      if (typeof w !== 'number' || !Number.isInteger(w) || w < 16 || w > MAX_WIDTH) return fail('bad_args', `width must be a whole number from 16 to ${MAX_WIDTH}.`);
      width = w;
    }
    if (a['say'] !== undefined && typeof a['say'] !== 'string') fail('bad_args', 'say must be a string.');
    const key = this.requireModel();
    if (!this.deps.screenshotsAllowed()) return fail('consent_required', 'The user has not allowed screenshots. Ask them to turn on "Allow screenshots" on the agent chip.');
    const say = typeof a['say'] === 'string' && a['say'].trim() !== '' ? a['say'].trim() : null;
    const done = say ? await this.narrate(say, key) : () => undefined;
    if (!this.deps.screenshotsAllowed()) fail('consent_required', 'The user turned screenshots off.');
    const shot = await this.deps.screenshot(width);
    if (this.deps.modelKey() !== key) fail('model_changed', 'The model changed while the screenshot was taken.');
    if (!shot) fail('internal', 'The view could not be captured.');
    done();
    return { mimeType: 'image/png', data: shot!.data, width: shot!.width, height: shot!.height };
  }

  private opList(a: Record<string, unknown>): OpListResult {
    for (const k of ['text', 'group']) if (a[k] !== undefined && typeof a[k] !== 'string') fail('bad_args', `${k} must be a string.`);
    if (!this.deps.opList) return fail('internal', 'operators not available');
    return {
      ops: this.deps.opList({
        ...(typeof a['text'] === 'string' ? { text: a['text'] } : {}),
        ...(typeof a['group'] === 'string' ? { group: a['group'] } : {}),
      }),
    };
  }

  private async opRun(a: Record<string, unknown>): Promise<OpRunResult> {
    const id = a['id'];
    if (typeof id !== 'string' || id.trim() === '') return fail('bad_args', 'id must be the id of an operator (see op_list).');
    const params = a['params'] === undefined ? {} : a['params'];
    if (!isObj(params)) return fail('bad_args', 'params must be an object.');
    if (hasFileRef(params)) return { ok: false, error: { code: 'bad_params', message: 'Files cannot be given over MCP: the user picks them in the viewer.' } };
    if (a['say'] !== undefined && typeof a['say'] !== 'string') fail('bad_args', 'say must be a string.');
    if (!this.deps.opRun || !this.deps.opEffect) return fail('internal', 'operators not available');
    const effect = this.deps.opEffect(id);
    // an unknown id goes to the registry, which answers unknown_op like any other refusal
    const paced = effect !== undefined && effect !== 'read';
    const gated = effect === 'export' || effect === 'destructive';
    const allowed = (): boolean => this.deps.destructiveAllowed?.() === true;
    if (gated && !allowed()) return fail('consent_required', `The operator ${id} is ${effect}. Ask the user to turn on "Allow destructive operators" on the agent chip.`);
    let done = (): void => undefined;
    if (paced) {
      const say = this.requireSay(a);
      done = await this.narrate(say, null);
      if (gated && !allowed()) fail('consent_required', 'The user turned destructive operators off.');
    }
    const out = await this.deps.opRun(id, params as OpParams, gated && allowed());
    done();
    if (!out.ok) return { ok: false, error: out.error };
    return { ok: true, ...(out.summary ? { summary: out.summary } : {}), ...(out.value !== undefined ? { value: out.value as OpRunResult['value'] } : {}) };
  }
}

/** A `{ $file }` reference anywhere in the parameters: files are picked by the user, never named by an agent. */
function hasFileRef(v: unknown, depth = 0): boolean {
  if (depth > 8 || typeof v !== 'object' || v === null) return false;
  if (Array.isArray(v)) return v.some((x) => hasFileRef(x, depth + 1));
  return '$file' in v || Object.values(v).some((x) => hasFileRef(x, depth + 1));
}
