// The task runner: a script whose first line is `script task` runs against the live viewer, one statement after another, instead of
// compiling to a film. It is the same language: the lexer, the parser, the expressions, text and chunks, handlers, functions, `param`
// and `use` are the compiler's own (`TaskRunner` extends `Compiler`); what differs is when they happen. A film decides everything
// before it plays; a task decides as it goes, so `if`, `repeat` and handlers see what the operators before them did.
//
//   run <op>(...) [into name]   runs the operator now and waits; `the result` / `the error` hold what it gave back
//   ask / answer / confirm      a question to the person (a dialog), the answer is `it`
//   fly to, wait, select, ...   the film statements that make sense live run now (each is compiled to a cue and played alone)
//   together, schedule, at ...  timeline statements: refused with a pointer to films
//
// Pure apart from the `TaskIo` it is given: no DOM, no registry, no clock of its own (the host passes `now` and `sleep`).

import type { OpOutcome, OpParams } from '../../ops/types';
import { listParams, taskAllows } from '../../ops/taskRule';
import type { Cue } from '../score';
import { scoreEnd } from '../score';
import { ScriptError, didYouMean, formatDiagnostic } from './diagnostics';
import type { ScriptDiagnostic } from './diagnostics';
import { Abort, Compiler, LoopSignal, NODE_BARE, PoisonError, RESERVED, ReturnSignal, TASK_MAX_STEPS, compileProgram, taskCompileLimits } from './compiler';
import type { CompileOptions, LoopPlan, Val } from './compiler';
import { opAlias } from './ext/registry';
import { parseScript } from './parser';
import type { Num, Stmt } from './parser';
import { internalDiagnostic, splitSource } from './trace';
import { summarise, summaryLine } from '../../checks/results';
import type { CheckRow, CheckRun, CheckSeverity, CheckSummary } from '../../checks/results';
import { jsonOfVal, jsonPath, paramOfVal, resultVal } from './values';

/** The limits of a task run. The statements and the wall time are settings (`scripts.task.maxSteps`, `scripts.task.maxSeconds`), passed in by the host. */
export const TASK_LIMITS = { maxSteps: TASK_MAX_STEPS, maxIterations: TASK_MAX_STEPS, maxCallDepth: 64, maxSeconds: 600 } as const;

/** What the host gives a task: operators, the person, the viewer's player, the clock. Every member but `runOp` and `signal` may be absent (headless). */
export interface TaskIo {
  /** Run an operator through the registry as `via: 'task'` (the gate, the ledger and the undo collection are the host's). */
  runOp(id: string, params: OpParams, o: { exported: boolean; confirmed: boolean; line: number }): Promise<OpOutcome>;
  /** The operators the task may name (the registry): their effect, surfaces and parameters. */
  /** `ask`: the text typed, or null when the person cancelled. Absent: `ask` uses its default (an error without one). */
  ask?(question: string, def: string | undefined): Promise<string | null>;
  /** `answer`: the button chosen, or null. Absent: the first button. */
  answer?(text: string, buttons: string[]): Promise<string | null>;
  /** `confirm`: yes, no, or null (cancelled). Absent: no. */
  confirm?(text: string): Promise<boolean | null>;
  /** A destructive operator is about to run: true to go ahead. Absent: it is refused. */
  confirmOp?(op: string, label: string): Promise<boolean>;
  /** Play the cues of one film statement and resolve when they end. Absent: film statements are refused. */
  playLive?(cues: Cue[], duration: number, line: number): Promise<void>;
  /** The check blocks that have ended so far in this run (all their rows): the viewer keeps them for the Script tab and `report.write`. */
  publishChecks?(run: CheckRun): void;
  /** One line of the task's log (`log "text"`, and one for each operator). */
  say(line: string, line_?: number): void;
  /** Called before each statement. */
  progress?(p: { line: number; what: string; step: number; ops: number }): void;
  /** Wait. Rejects (or resolves early) when the signal aborts. */
  sleep(ms: number, signal: AbortSignal): Promise<void>;
  now(): number;
  /** Nobody can answer (an agent over MCP): a null from ask, answer or confirm then means "no answer was given", not "cancelled". */
  nobody?: boolean;
  signal: AbortSignal;
}

export type TaskStopReason = 'finished' | 'user' | 'task' | 'error' | 'steps' | 'time';

export interface TaskResult {
  ok: boolean;
  stopped: TaskStopReason;
  /** One plain sentence. */
  message: string;
  steps: number;
  diagnostics: ScriptDiagnostic[];
  log: string[];
  /** Every operator the task ran, in order. */
  ops: Array<{ op: string; ok: boolean; line: number; message?: string }>;
  /** The line the task stopped on, when it stopped on one. */
  line?: number;
  /** The counts of each `check` block that ran, and every result (absent when no check ran). */
  checks?: CheckSummary[];
  results?: CheckRow[];
  /** The names of the script's own frame when it ended (absent when it did not start). */
  vars?: Map<string, Val>;
}

export interface TaskOptions {
  /** Wall time limit in seconds (default 600). */
  maxSeconds?: number;
  maxSteps?: number;
}

/** A task ends early. Not an error of the script. */
class TaskStop {
  constructor(
    readonly why: Exclude<TaskStopReason, 'finished'>,
    readonly message?: string,
    readonly line?: number,
  ) {}
}

/** An element is done with a check: its result is known (`where` and `expect` throw it, so nothing after them runs for the element). */
class CheckStop {
  constructor(
    readonly kind: 'na' | 'fail' | 'warning' | 'not checked',
    readonly reason: string = '',
    readonly line: number = 0,
  ) {}
}

const plural = (n: number, w: string): string => `${n} ${w}${n === 1 ? '' : 's'}`;

class TaskRunner extends Compiler {
  private stopOnError = true;
  /** The result of the last `run`: the JSON value, or undefined; and the message of a refusal. */
  private lastJson: unknown = undefined;
  /** `the result` as a value of the language: made once, when the operator answers. */
  private lastVal: Val = '';
  private lastError: { code: string; message: string } | null = null;
  private taskSteps = 0;
  private readonly log: string[] = [];
  private readonly opLog: TaskResult['ops'] = [];
  private t0 = 0;
  private lastLine = 1;
  private readonly maxSteps: number;
  private readonly maxMs: number;

  constructor(opts: CompileOptions, text: string, private readonly io: TaskIo, o: TaskOptions) {
    super({ ...opts, limits: { ...opts.limits, ...taskCompileLimits(o.maxSteps) } }, text);
    this.setMode('live');
    this.maxSteps = o.maxSteps ?? TASK_LIMITS.maxSteps;
    this.maxMs = (o.maxSeconds ?? TASK_LIMITS.maxSeconds) * 1000;
  }

  // ---- the names a task adds

  protected override taskName(key: string, at: ScriptSpan): Val {
    if (key === 'the error') return this.lastError?.message ?? '';
    void at;
    return this.lastVal;
  }
  protected override resultField(n: Extract<Num, { k: 'prop' }>): Val {
    const field = n.fieldNode ? String(this.evaluate(n.fieldNode)) : n.field;
    if ((n.of as Extract<Num, { k: 'var' }>).name === 'the error') {
      if (field.toLowerCase() === 'code') return this.lastError?.code ?? '';
      if (field.toLowerCase() === 'message') return this.lastError?.message ?? '';
      throw this.err(`\`the error\` has a \`message\` and a \`code\`, not \`${field}\`.`, n);
    }
    if (this.lastJson === undefined) return '';
    return this.jsonField(this.lastJson, field);
  }

  // ---- running

  async main(program: { body: Stmt[] }): Promise<TaskStop | null> {
    this.t0 = this.io.now();
    try {
      await this.execSeq(program.body);
      return null;
    } catch (e) {
      if (e instanceof TaskStop) return e;
      if (e instanceof LoopSignal || e instanceof ReturnSignal) return null; // `exit repeat` outside a loop is a parse error; a stray signal ends the run quietly
      if (e instanceof Abort) return new TaskStop('error', 'The task stopped.');
      throw e;
    }
  }

  summary(): { steps: number; log: string[]; ops: TaskResult['ops']; diags: ScriptDiagnostic[]; line: number; vars: Map<string, Val>; run: CheckRun } {
    return { steps: this.taskSteps, log: this.log, ops: this.opLog, diags: this.diags, line: this.lastLine, vars: new Map(this.frames[0]), run: this.checkRun() };
  }

  /** What the check blocks found so far. */
  checkRun(): CheckRun {
    return { checks: this.checkSummaries(), results: [...this.checkRuns.values()].flatMap((r) => r.rows) };
  }

  /** A runtime error of a statement: the diagnostic names the line; the task stops. */
  private fatal(e: ScriptError): TaskStop {
    e.phase = 'run';
    this.report(e);
    return new TaskStop('error', e.message, e.line);
  }

  private async execSeq(stmts: readonly Stmt[]): Promise<void> {
    for (const s of stmts) await this.exec(s);
  }

  private async exec(s: Stmt): Promise<void> {
    if (this.io.signal.aborted) throw new TaskStop('user', 'You stopped the task.', s.line);
    if (++this.taskSteps > this.maxSteps) throw new TaskStop('steps', `The task ran more than ${this.maxSteps} statements and was stopped (loops count each pass; setting scripts.task.maxSteps).`, s.line);
    if (this.io.now() - this.t0 > this.maxMs) throw new TaskStop('time', `The task ran longer than ${Math.round(this.maxMs / 1000)} seconds and was stopped (setting scripts.task.maxSeconds).`, s.line);
    this.site = s;
    this.siteKind = s.kind;
    this.lastLine = s.line;
    this.io.progress?.({ line: s.line, what: s.kind === 'run' ? s.op : s.kind, step: this.taskSteps, ops: this.opLog.length });
    try {
      await this.exec1(s);
    } catch (e) {
      if (e instanceof TaskStop || e instanceof LoopSignal || e instanceof ReturnSignal || e instanceof CheckStop) throw e;
      if (e instanceof PoisonError) throw new TaskStop('error', 'An earlier error stopped the task.', s.line);
      if (this.tryDepth > 0 && this.catchable(e)) throw e; // a `try` part: its `catch` takes it
      if (e instanceof ScriptError) throw this.fatal(e);
      if (e instanceof Abort) throw e;
      const d = internalDiagnostic(e, s, 'run', splitSource(this.sourceText));
      this.diags.push(d);
      throw new TaskStop('error', d.message, s.line);
    }
  }

  private async exec1(s: Stmt): Promise<void> {
    switch (s.kind) {
      case 'if': {
        for (const br of s.branches) {
          if (this.bool(br.cond)) {
            await this.execSeq(br.body);
            return;
          }
        }
        if (s.otherwise) await this.execSeq(s.otherwise);
        return;
      }
      case 'while': {
        const word = s.until ? 'until' : 'while';
        for (let n = 0; ; ) {
          if (this.bool(s.cond) === s.until) break;
          if (++n > this.lim.maxIterations) throw this.err(`This \`repeat ${word}\` loop ran ${this.lim.maxIterations} times and was stopped: it does not seem to end.`, s.cond, 'Something inside the loop must change what the condition looks at.');
          if ((await this.iterate1(s.body)) === 'exit') break;
        }
        return;
      }
      case 'repeat': {
        const n = this.num(s.times);
        if (!Number.isInteger(n) || n < 0) throw this.err(`The repeat count must be a whole number of 0 or more (it is ${n}).`, s.times);
        if (n > this.lim.maxIterations) throw this.err(`A loop can run at most ${this.lim.maxIterations} times (this one asks for ${n}).`, s.times, 'Use fewer repeats, or raise the setting scripts.task.maxSteps.');
        return this.loop(this.prepareRepeat(n), s.body);
      }
      case 'repeatWith':
        return this.loop(this.prepareRepeatWith(s), s.body);
      case 'forEachChunk':
        return this.loop(this.prepareChunk(s), s.body);
      case 'forEachVal':
        return this.loop(this.prepareValLoop(s), s.body);
      case 'forEach':
        return this.loop(this.prepareForEach(s), s.body);
      case 'forEachIssue':
        return this.loop(this.prepareForEachIssue(s, 0), s.body);
      case 'forEachIn':
        return this.loop(this.prepareForEachIn(s, 0), s.body);
      case 'call': {
        this.beginCall(s.name, s.args, s, 'on');
        try {
          const def = this.defs.get(s.name.toLowerCase())!;
          await this.execSeq(def.body);
        } catch (e) {
          if (!(e instanceof ReturnSignal)) throw e;
        } finally {
          this.endCall();
        }
        return;
      }
      case 'check':
        return this.checkTask(s);
      case 'where':
      case 'expect':
        return this.checkLineTask(s);
      case 'try':
        return this.tryTask(s);
      case 'throw':
        return this.throwStmt(s);
      case 'return':
        throw new ReturnSignal(s.value ? this.evaluate(s.value) : undefined);
      case 'exitRepeat':
        throw new LoopSignal('exit', 0);
      case 'nextRepeat':
        throw new LoopSignal('next', 0);
      case 'exitHandler':
        throw new ReturnSignal(undefined, 0);
      // names, definitions and parameters: the compiler's own code, nothing to wait for
      case 'put':
      case 'putKey':
      case 'change':
      case 'add':
      case 'global':
      case 'seed':
      case 'def':
      case 'param':
      case 'use':
      case 'useExt':
      case 'error':
        this.stmt1(s, 0);
        return;
      case 'log': {
        const text = this.text(s.text);
        this.say(text);
        return;
      }
      case 'wait': {
        const w = this.secs(s.seconds, 0, 'The wait');
        await this.io.sleep(w * 1000, this.io.signal);
        return;
      }
      case 'run':
        return this.runStatement(s);
      case 'ask':
        return this.askStatement(s);
      case 'answer':
        return this.answerStatement(s);
      case 'confirm':
        return this.confirmStatement(s);
      case 'stopTask':
        throw new TaskStop('task', s.message ? this.text(s.message) : 'The task stopped itself.', s.line);
      case 'onError':
        this.stopOnError = s.stop;
        return;
      case 'issueStatus':
        return this.issueStatusLive(s);
      default:
        return this.film(s);
    }
  }

  // ---- check blocks

  /** The check being run on an element: its severity, for the line that fails. */
  private checkNow: { severity: CheckSeverity } | null = null;

  /** `check "rule" for each door in <elements>`: every element goes through the body; its result is a row. A run-time error is the result `error` of that element only. */
  private async checkTask(s: Extract<Stmt, { kind: 'check' }>): Promise<void> {
    const key = s.rule.toLowerCase();
    if (this.checkRuns.has(key)) throw this.codeErr('check.duplicate', s.ruleSpan, { name: s.rule, line: this.checkRuns.get(key)!.line });
    const word = s.word.toLowerCase();
    if (RESERVED.has(word)) throw this.err(`\`${s.word}\` is a word of the language and cannot be a name.`, s.wordSpan, 'Choose another name, like door or wall.');
    if (s.nodes) return this.checkNodesTask(s);
    const ids = this.idsOf(s.target, 'listed');
    if (ids.length > this.lim.maxIterations) throw this.err(`These elements number ${ids.length}; a check can test at most ${this.lim.maxIterations} (the statements a task may run).`, s.target, 'Narrow the elements with `where`, or raise the setting scripts.task.maxSteps.');
    const rows: CheckRow[] = [];
    this.checkRuns.set(key, { name: s.rule, severity: s.severity, line: s.line, rows });
    const savedCtx = this.ctx;
    const savedIndex = this.own('index');
    const savedWord = this.own(word);
    try {
      for (let i = 0; i < ids.length; i++) {
        const gid = ids[i]!;
        this.ctx = { kind: 'element', gid };
        this.assign('index', i + 1);
        this.assign(word, this.elemObj(gid));
        const row = await this.checkElement(s, gid);
        if (row) rows.push(row);
      }
    } finally {
      this.ctx = savedCtx;
      this.restore('index', savedIndex);
      this.restore(word, savedWord);
      this.io.publishChecks?.(this.checkRun());
    }
    this.say(summaryLine(summarise(s.rule, s.severity, s.line, rows)));
  }

  /** `check "rule" for each n in the nodes [where ...]`: every node of the source trees goes through the body. A row has the path of the node where an element row has a name, its key where an element row has a GlobalId and its kind where an element row has a class. */
  private async checkNodesTask(s: Extract<Stmt, { kind: 'check' }>): Promise<void> {
    const key = s.rule.toLowerCase();
    const word = s.word.toLowerCase();
    if (RESERVED.has(word)) throw this.err(`\`${s.word}\` is a word of the language and cannot be a name.`, s.wordSpan, 'Choose another name, like door or wall.');
    const src = this.sourceNodes(s.target);
    const refs = src.all();
    if (refs.length > this.lim.maxIterations) throw this.err(`The source trees have ${refs.length} nodes; a check can test at most ${this.lim.maxIterations} (the statements a task may run).`, s.target, 'Narrow the nodes with `where`, or raise the setting scripts.task.maxSteps.');
    const rows: CheckRow[] = [];
    this.checkRuns.set(key, { name: s.rule, severity: s.severity, line: s.line, rows });
    const savedCtx = this.ctx;
    const savedIndex = this.own('index');
    const savedWord = this.own(word);
    const bare = NODE_BARE.map((b) => [b, this.own(b)] as const);
    try {
      let i = 0;
      for (const ref of refs) {
        const obj = this.nodeObj(src, ref);
        this.ctx = { kind: 'value', v: obj };
        this.assignNodeBare(src, ref);
        if (s.nodes!.where && !this.bool(s.nodes!.where)) continue;
        this.assign('index', ++i);
        this.assign(word, obj);
        const row = await this.checkElement(s, { globalid: src.key(ref) ?? '', name: src.path(ref), class: src.kind(ref) });
        if (row) rows.push(row);
      }
    } finally {
      this.ctx = savedCtx;
      this.restore('index', savedIndex);
      this.restore(word, savedWord);
      for (const [b, v] of bare) this.restore(b, v);
      this.io.publishChecks?.(this.checkRun());
    }
    this.say(summaryLine(summarise(s.rule, s.severity, s.line, rows)));
  }

  private async checkElement(s: Extract<Stmt, { kind: 'check' }>, who: string | { globalid: string; name: string; class: string }): Promise<CheckRow | null> {
    const text = (f: string): string => {
      if (typeof who !== 'string') return who[f as 'name' | 'class'] ?? '';
      const v = this.opts.elementField?.(who, f);
      return v === null || v === undefined ? '' : String(v);
    };
    const gid = typeof who === 'string' ? who : who.globalid;
    const row = (result: CheckRow['result'], reason: string, line: number): CheckRow => ({ rule: s.rule, globalid: gid, name: text('name'), class: text('class'), result, reason, line });
    this.checkNow = { severity: s.severity };
    this.tryDepth++;
    try {
      await this.execSeq(s.body);
      return row('pass', '', s.line);
    } catch (e) {
      if (e instanceof CheckStop) return e.kind === 'na' ? null : row(e.kind, e.reason, e.line);
      if (e instanceof ScriptError && this.catchable(e)) return row('error', e.message, e.line);
      throw e;
    } finally {
      this.tryDepth--;
      this.checkNow = null;
    }
  }

  /** `where` (not applicable when false) and `expect` (the result when false). An unknown value read by the condition makes the element "not checked". */
  private checkLineTask(s: Extract<Stmt, { kind: 'where' | 'expect' }>): void {
    const cur = this.checkNow;
    if (!cur) throw this.codeErr('check.outside', s, { word: s.kind });
    const reads = this.unknownReads;
    const cond = { empty: false };
    this.checkCond = cond;
    let ok: boolean;
    try {
      ok = this.bool(s.cond);
    } finally {
      this.checkCond = null;
    }
    if (this.unknownReads > reads) throw new CheckStop('not checked', `Cannot tell: ${s.text}`, s.line);
    if (ok) return;
    if (s.kind === 'where') throw new CheckStop('na');
    const reason = s.reason ? this.text(s.reason).trim() || s.text : s.text;
    throw new CheckStop(cur.severity === 'warning' ? 'warning' : 'fail', cond.empty ? `${reason} (no value)` : reason, s.line);
  }

  /** `try` ... `catch`: an error of the `try` part (a refused operator too) runs the `catch` part. Control flow and the limits pass through. */
  private async tryTask(s: Extract<Stmt, { kind: 'try' }>): Promise<void> {
    let caught: ScriptError | null = null;
    this.tryDepth++;
    try {
      await this.execSeq(s.body);
    } catch (e) {
      if (!this.catchable(e)) throw e;
      caught = e;
    } finally {
      this.tryDepth--;
    }
    if (!caught) return;
    this.enterCatch(s, caught);
    try {
      await this.execSeq(s.handler);
    } finally {
      this.caught.pop();
    }
  }

  private say(text: string): void {
    this.log.push(text);
    this.io.say(text, this.lastLine);
  }

  // ---- loops

  private async iterate1(body: readonly Stmt[]): Promise<'next' | 'exit'> {
    try {
      await this.execSeq(body);
      return 'next';
    } catch (e) {
      if (e instanceof LoopSignal) return e.kind === 'exit' ? 'exit' : 'next';
      throw e;
    }
  }

  private async loop(plan: LoopPlan, body: readonly Stmt[]): Promise<void> {
    try {
      for (let i = 0; i < plan.count; i++) {
        plan.bind(i);
        if ((await this.iterate1(body)) === 'exit') break;
      }
    } finally {
      plan.finish();
    }
  }

  // ---- operators

  private async runStatement(s: Extract<Stmt, { kind: 'run' }>): Promise<void> {
    const params: OpParams = {};
    const seen = new Set<string>();
    for (const a of s.args) {
      if (seen.has(a.name)) throw this.err(`The parameter \`${a.name}\` is given twice.`, a.nameSpan, 'Give each parameter once.');
      seen.add(a.name);
      params[a.name] = paramOfVal(this.evaluate(a.value)) as OpParams[string];
    }
    const cat = this.opts.ops;
    if (!cat) throw this.err('The operators are not available here, so `run` cannot work.', s.opSpan);
    const opId = !cat.get(s.op) ? (opAlias(s.op) ?? s.op) : s.op;
    const op = cat.get(opId);
    if (!op) {
      const near = didYouMean(s.op, cat.list().map((o) => o.id));
      throw this.err(`There is no operator "${s.op}".`, s.opSpan, near || 'Operators are listed in the command palette and by the op_list tool.');
    }
    const rule = taskAllows({ id: opId, effect: op.effect as never, surfaces: op.surfaces as never }, !!s.export);
    if (!rule.ok) throw this.err(rule.why!, s.opSpan);
    const checked = this.checkRunParams(s, op.params, listParams(op.params, params) as OpParams);
    let confirmed = false;
    let outcome: OpOutcome;
    if (op.effect === 'destructive') {
      confirmed = this.io.confirmOp ? await this.io.confirmOp(opId, opId) : false;
      outcome = confirmed ? await this.io.runOp(opId, checked.params, { exported: !!s.export, confirmed, line: s.line }) : { ok: false, error: { code: 'confirm_required', message: this.io.confirmOp ? `You did not confirm ${opId}.` : `${opId} is destructive; this run cannot ask you, so it is refused (the command line takes --yes).` } };
    } else outcome = await this.io.runOp(opId, checked.params, { exported: !!s.export, confirmed, line: s.line });
    if (outcome.ok) {
      this.lastJson = outcome.value;
      this.lastVal = resultVal(outcome.value);
      this.lastError = null;
      this.opLog.push({ op: opId, ok: true, line: s.line, ...(outcome.summary ? { message: outcome.summary } : {}) });
      if (outcome.summary) this.say(`${opId}: ${outcome.summary}`);
      if (s.into) {
        const key = s.into.name.toLowerCase();
        if (key === 'it') throw this.err('`it` cannot be a name.', s.into.span);
        this.assign(key, this.lastVal);
      }
      return;
    }
    this.lastJson = undefined;
    this.lastVal = '';
    this.lastError = { code: outcome.error.code, message: outcome.error.message };
    this.opLog.push({ op: opId, ok: false, line: s.line, message: outcome.error.message });
    this.say(`${opId} refused: ${outcome.error.message}`);
    if (s.into) this.assign(s.into.name.toLowerCase(), '');
    if (this.io.signal.aborted) throw new TaskStop('user', 'You stopped the task.', s.line);
    // inside a `try` the refusal is an error whatever `on error` says: the `catch` part takes it
    if (this.stopOnError || this.tryDepth > 0) {
      const e = this.err(`${opId} did not run: ${outcome.error.message}`, s, 'Write `on error continue` before it to go on after a refusal and read `the error`, or put it in `try ... catch ... end try`.').with({ code: 'op.refused', op: opId });
      throw this.tryDepth > 0 ? e : this.fatal(e);
    }
  }

  /** `set status of issue it to "Closed"`: in a task it really changes the issue (the operator issue.update). */
  private async issueStatusLive(s: Extract<Stmt, { kind: 'issueStatus' }>): Promise<void> {
    const ref = this.issueOf(s.issue);
    const status = s.complete ? 'Closed' : this.text(s.status!);
    const synthetic: Extract<Stmt, { kind: 'run' }> = { kind: 'run', op: 'issue.update', opSpan: s, args: [{ name: 'id', nameSpan: s, value: { k: 'str', v: ref.guid, ...s } }, { name: 'fields', nameSpan: s, value: { k: 'str', v: `status: ${status}`, ...s } }], line: s.line, col: s.col, end: s.end };
    await this.runStatement(synthetic);
  }

  // ---- the person

  private async askStatement(s: Extract<Stmt, { kind: 'ask' }>): Promise<void> {
    const q = this.text(s.question);
    const def = s.default ? this.text(s.default) : undefined;
    let v: string | null;
    if (this.io.ask) v = await this.io.ask(q, def);
    else if (def !== undefined) v = def;
    else throw this.err(`This run cannot ask "${q}": nobody is there to answer and the question has no \`default\`.`, s, 'Add a default: ask "Level?" default "Level 1". On the command line, --answer gives the answers.');
    if (v === null && this.io.nobody) throw this.err(`This run cannot ask "${q}": nobody is there to answer, no answer was given and the question has no \`default\`.`, s, 'Give the answer in the call, or add a default: ask "Level?" default "Level 1".');
    if (v === null) throw new TaskStop('user', 'You cancelled the question, so the task stopped.', s.line);
    this.ctx = { kind: 'value', v };
    this.say(`${q} -> ${v}`);
  }

  private async answerStatement(s: Extract<Stmt, { kind: 'answer' }>): Promise<void> {
    const text = this.text(s.text);
    const buttons = s.buttons.length ? s.buttons.map((b) => this.text(b)) : ['OK'];
    let v: string | null;
    if (this.io.answer) v = await this.io.answer(text, buttons);
    else if (s.buttons.length) v = buttons[0]!;
    else v = buttons[0]!;
    if (v === null && this.io.nobody) throw this.err(`This run cannot ask "${text}": nobody is there to answer and no answer was given.`, s, 'Give the answers in the call.');
    if (v === null) throw new TaskStop('user', 'You closed the question, so the task stopped.', s.line);
    this.ctx = { kind: 'value', v };
    this.say(`${text} -> ${v}`);
  }

  private async confirmStatement(s: Extract<Stmt, { kind: 'confirm' }>): Promise<void> {
    const text = this.text(s.text);
    const v = this.io.confirm ? await this.io.confirm(text) : false;
    if (v === null && this.io.nobody) throw this.err(`This run cannot ask "${text}": nobody is there to answer and no answer was given.`, s, 'Give the answers in the call.');
    if (v === null) throw new TaskStop('user', 'You closed the question, so the task stopped.', s.line);
    this.ctx = { kind: 'value', v };
    this.say(`${text} -> ${v ? 'yes' : 'no'}`);
  }

  // ---- film statements, played now

  /** Compile the one statement into cues (the compiler's own code) and play them alone. */
  private async film(s: Stmt): Promise<void> {
    const play = this.io.playLive;
    if (!play) throw this.err(`\`${s.kind === 'flyTo' ? 'fly to' : s.kind}\` needs the viewer, and this run has none.`, s, 'Run the task in the viewer.');
    const before = this.cues.length;
    const errors = this.diags.filter((d) => d.severity === 'error').length;
    this.stmt(s, 0);
    const fresh = this.diags.filter((d) => d.severity === 'error').length > errors;
    const cues = this.cues.splice(before).filter((c) => c.kind !== 'log');
    if (fresh) throw new TaskStop('error', this.diags.filter((d) => d.severity === 'error').pop()!.message, s.line);
    if (cues.length === 0) return;
    cues.sort((a, b) => a.at - b.at);
    await play.call(this.io, cues, scoreEnd(cues), s.line);
    if (this.io.signal.aborted) throw new TaskStop('user', 'You stopped the task.', s.line);
  }
}

type ScriptSpan = { line: number; col: number; end: number };

export { jsonPath };

/**
 * Run a task. Parses, checks (the editor's check: names, operators, parameter names), then runs. Never throws.
 * `opts` is what the film compiler takes (model facts, the operator catalogue, libraries, parameters).
 */
export async function runTask(text: string, opts: CompileOptions, io: TaskIo, o: TaskOptions = {}): Promise<TaskResult> {
  const parsed = parseScript(text, opts.vars?.keys() ?? []);
  if (!parsed.program.task) return { ok: false, stopped: 'error', message: 'This script is not a task: its first line is not `script task`.', steps: 0, diagnostics: parsed.errors, log: [], ops: [] };
  // the check and the run use the same statement limit: the option of the run, else the compile option (the setting), else the default
  const maxSteps = o.maxSteps ?? opts.taskMaxSteps ?? TASK_LIMITS.maxSteps;
  o = { ...o, maxSteps };
  const check = compileProgram(parsed.program, parsed.errors, text, { ...opts, taskMaxSteps: maxSteps });
  const first = check.errors.find((e) => e.severity === 'error');
  if (first) return { ok: false, stopped: 'error', message: formatDiagnostic(first), steps: 0, diagnostics: check.errors, log: [], ops: [], line: first.line };
  const runner = new TaskRunner(opts, text, io, o);
  let stop: TaskStop | null = null;
  try {
    runner.hoist(parsed.program);
    stop = await runner.main(parsed.program);
  } catch (e) {
    const d = internalDiagnostic(e, { line: 1 }, 'run', splitSource(text));
    runner.diags.push(d);
    stop = new TaskStop('error', d.message);
  }
  const sum = runner.summary();
  const diagnostics = [...check.errors.filter((d) => d.severity !== 'error'), ...sum.diags];
  const found = sum.run.checks.length ? { checks: sum.run.checks, results: sum.run.results } : {};
  const nOps = sum.ops.length;
  const failed = sum.ops.filter((x) => !x.ok).length;
  const tail = `${plural(sum.steps, 'step')}, ${plural(nOps, 'operator')}${failed ? `, ${failed} refused` : ''}`;
  if (!stop) return { ok: true, stopped: 'finished', message: `The task finished: ${tail}.`, steps: sum.steps, diagnostics, log: sum.log, ops: sum.ops, vars: sum.vars, ...found };
  const where = stop.line ?? sum.line;
  const ok = stop.why === 'task';
  const message = stop.why === 'task' ? `The task stopped itself on line ${where}${stop.message ? `: ${stop.message}` : ''} (${tail}).` : `The task stopped on line ${where}: ${stop.message ?? 'stopped'} (${tail}).`;
  return { ok, stopped: stop.why, message, steps: sum.steps, diagnostics, log: sum.log, ops: sum.ops, line: where, vars: sum.vars, ...found };
}
