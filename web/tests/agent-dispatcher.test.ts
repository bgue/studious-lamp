import { describe, expect, it } from 'vitest';
import { AgentDispatcher } from '../src/agent/dispatcher';
import type { AgentDeps, Params, StartRunResult } from '../src/agent/dispatcher';
import type { AgentIssues } from '../src/agent/issuesPort';
import { PACING } from '../src/mcp/protocol';
import type { BridgeError, ScriptCheckResult } from '../src/mcp/protocol';

interface Fake {
  deps: AgentDeps;
  log: string[];
  sleeps: number[];
  hooks: { onLine(l: number | null): void; onEnd(): void } | null;
  s: { key: string | null; busy: boolean; allow: boolean; time: number; clock: number; issues: AgentIssues | null; check: ScriptCheckResult; start: StartRunResult; hang: boolean; onSleep: (() => void) | null };
}

function fake(): Fake {
  const log: string[] = [];
  const sleeps: number[] = [];
  const f: Fake = {
    log,
    sleeps,
    hooks: null,
    s: { key: 'm1', busy: false, allow: false, time: 0, clock: 1000, issues: null, check: { ok: true, errors: [], duration: 4, cues: 3 }, start: { ok: true, duration: 4 }, hang: false, onSleep: null },
    deps: null as never,
  };
  f.deps = {
    modelKey: () => f.s.key,
    modelInfo: () => ({ modelSetId: null, models: [] }),
    query: (c) => (c === 'bad' ? { error: 'syntax' } : { ids: Array.from({ length: 5 }, (_, i) => `G${i}`) }),
    check: () => f.s.check,
    playerBusy: () => f.s.busy,
    startRun: (_t: string, _p: Params | undefined, leave: boolean, hooks) => {
      log.push(`start leave=${leave}`);
      f.hooks = hooks;
      return f.s.start;
    },
    runTime: () => f.s.time,
    stopPlayer: (restore) => log.push(`stop restore=${restore}`),
    showSay: (t) => log.push(`say:${t}`),
    hideSay: () => log.push('hide'),
    sleep: (ms) => {
      sleeps.push(ms);
      f.s.clock += ms;
      f.s.onSleep?.();
      return f.s.hang ? new Promise<void>(() => undefined) : Promise.resolve();
    },
    now: () => f.s.clock,
    screenshot: async (w) => ({ data: 'AAAA', width: w, height: 10 }),
    screenshotsAllowed: () => f.s.allow,
    issues: () => f.s.issues,
  };
  return f;
}

const err = (r: { ok: boolean; error?: BridgeError }): string => (r.ok ? 'ok' : r.error!.code);

describe('agent dispatcher: arguments', () => {
  it('rejects an unknown tool and non-object args with bad_args', async () => {
    const d = new AgentDispatcher(fake().deps);
    expect(err(await d.call('nope', {}))).toBe('bad_args');
    expect(err(await d.call('query', [] as never))).toBe('bad_args');
    expect(err(await d.call('query', {}))).toBe('bad_args');
    expect(err(await d.call('script_status', {}))).toBe('bad_args');
    expect(err(await d.call('script_check', { text: '' }))).toBe('bad_args');
    expect(err(await d.call('script_check', { text: 'x', params: { a: {} } }))).toBe('bad_args');
  });

  it('query: limit default 200, at most 2000, count and truncated, query errors are bad_args', async () => {
    const f = fake();
    const d = new AgentDispatcher(f.deps);
    const r = await d.call('query', { criteria: 'class = IfcWall', limit: 2 });
    expect(r).toEqual({ ok: true, result: { count: 5, globalIds: ['G0', 'G1'], truncated: true } });
    const all = await d.call('query', { criteria: 'x' });
    expect(all).toEqual({ ok: true, result: { count: 5, globalIds: ['G0', 'G1', 'G2', 'G3', 'G4'], truncated: false } });
    for (const limit of [0, 2001, 1.5, '5']) expect(err(await d.call('query', { criteria: 'x', limit }))).toBe('bad_args');
    expect(err(await d.call('query', { criteria: 'bad' }))).toBe('bad_args');
    f.s.key = null;
    expect(err(await d.call('query', { criteria: 'x' }))).toBe('no_model');
  });

  it('the mutating tools need a non-empty say', async () => {
    const f = fake();
    f.s.issues = { propose: async () => ({ proposalId: 'p', deduped: false, pending: 1 }), list: () => ({ issues: [], truncated: false }) };
    const d = new AgentDispatcher(f.deps);
    for (const say of [undefined, '', '   ', 5]) {
      expect(err(await d.call('script_run', { text: 'wait 1 second', say }))).toBe('bad_args');
      expect(err(await d.call('script_stop', { say }))).toBe('bad_args');
      expect(err(await d.call('issue_propose', { title: 't', say }))).toBe('bad_args');
    }
    expect(f.log).toEqual([]);
    expect(err(await d.call('script_stop', { say: 'Stopping the demo.' }))).toBe('ok');
  });

  it('screenshot width is at most 1280', async () => {
    const f = fake();
    f.s.allow = true;
    const d = new AgentDispatcher(f.deps);
    expect(err(await d.call('screenshot', { width: 1281 }))).toBe('bad_args');
    const ok = await d.call('screenshot', {});
    expect(ok.ok && (ok.result as { width: number }).width).toBe(1024);
  });
});

describe('agent dispatcher: pacing', () => {
  it('shows the say, waits the dwell, writes, then keeps the caption for the minimum time', async () => {
    const f = fake();
    const d = new AgentDispatcher(f.deps);
    const r = await d.call('script_run', { text: 'wait 1 second', say: 'Flying to the pump room.' });
    expect(r.ok && (r.result as { runId: string }).runId).toBe('r1');
    expect(f.log.slice(0, 2)).toEqual(['say:Flying to the pump room.', 'start leave=false']);
    expect(f.sleeps[0]).toBe(PACING.dwellBeforeWriteMs);
    expect(f.sleeps[1]).toBe(PACING.sayMinMs - PACING.dwellBeforeWriteMs);
    await Promise.resolve();
    await Promise.resolve();
    expect(f.log).toContain('hide');
  });

  it('a newer say keeps an older caption timer from hiding it', async () => {
    const f = fake();
    const timers: Array<() => void> = [];
    const base = f.deps.sleep;
    f.deps.sleep = (ms) => (ms === PACING.dwellBeforeWriteMs ? base(ms) : new Promise<void>((r) => timers.push(r)));
    const d = new AgentDispatcher(f.deps);
    await d.call('script_stop', { say: 'one' });
    await d.call('script_stop', { say: 'two' });
    timers[0]!();
    await Promise.resolve();
    await Promise.resolve();
    expect(f.log).not.toContain('hide');
    timers[1]!();
    await Promise.resolve();
    await Promise.resolve();
    expect(f.log.filter((x) => x === 'hide').length).toBe(1);
  });
});

describe('agent dispatcher: script_run', () => {
  it('fails with busy when the player plays; nothing starts', async () => {
    const f = fake();
    f.s.busy = true;
    const d = new AgentDispatcher(f.deps);
    expect(err(await d.call('script_run', { text: 't', say: 's' }))).toBe('busy');
    expect(f.log).toEqual([]);
  });

  it('busy again after the caption: a user script started meanwhile', async () => {
    const f = fake();
    f.s.onSleep = () => {
      f.s.busy = true;
    };
    const d = new AgentDispatcher(f.deps);
    expect(err(await d.call('script_run', { text: 't', say: 's' }))).toBe('busy');
    expect(f.log).not.toContain('start leave=false');
  });

  it('compile errors and limits', async () => {
    const f = fake();
    const d = new AgentDispatcher(f.deps);
    f.s.check = { ok: false, errors: [{ line: 2, severity: 'error', message: 'Unknown word' }], duration: null, cues: 0 };
    expect(err(await d.call('script_run', { text: 't', say: 's' }))).toBe('compile_error');
    f.s.check = { ok: false, errors: [{ line: 1, severity: 'error', message: 'The script runs longer than 120 seconds.' }], duration: null, cues: 0 };
    expect(err(await d.call('script_run', { text: 't', say: 's' }))).toBe('limit');
    f.s.check = { ok: true, errors: [], duration: 500, cues: 1 };
    expect(err(await d.call('script_run', { text: 't', say: 's' }))).toBe('limit');
    expect(f.log.filter((x) => x.startsWith('say:'))).toEqual([]);
  });

  it('a compile_error carries the diagnostics with their trace, and script_check passes them through', async () => {
    const f = fake();
    const d = new AgentDispatcher(f.deps);
    const diag = { line: 2, col: 5, severity: 'error' as const, message: 'Unknown word', code: 'syntax.unexpected', trace: { phase: 'parse' as const, rule: ['Script', 'Statement'], excerpt: '2 | x' } };
    f.s.check = { ok: false, errors: [diag], duration: null, cues: 0 };
    const r = await d.call('script_run', { text: 't', say: 's' });
    expect(r.ok).toBe(false);
    if (!r.ok) expect(r.error.diagnostics).toEqual([diag]);
    const c = await d.call('script_check', { text: 't' });
    expect(c.ok && (c.result as { errors: unknown[] }).errors).toEqual([diag]);
  });

  it('leave maps through to the player', async () => {
    const f = fake();
    const d = new AgentDispatcher(f.deps);
    await d.call('script_run', { text: 't', say: 's', leave: true });
    expect(f.log).toContain('start leave=true');
    expect(err(await d.call('script_run', { text: 't', say: 's', leave: 'yes' }))).toBe('bad_args');
  });

  it('answers model_changed when the model set changes during the dwell', async () => {
    const f = fake();
    f.s.onSleep = () => {
      f.s.key = 'm2';
    };
    const d = new AgentDispatcher(f.deps);
    expect(err(await d.call('script_run', { text: 't', say: 's' }))).toBe('model_changed');
    expect(f.log.some((x) => x.startsWith('start'))).toBe(false);
  });

  it('a start failure is returned and leaves no run behind', async () => {
    const f = fake();
    f.s.start = { ok: false, error: { code: 'busy', message: 'The player did not start.' } };
    const d = new AgentDispatcher(f.deps);
    expect(err(await d.call('script_run', { text: 't', say: 's' }))).toBe('busy');
    expect(d.lastRun()).toBeNull();
  });
});

describe('agent dispatcher: run state', () => {
  const start = async (f: Fake, d: AgentDispatcher): Promise<string> => {
    const r = await d.call('script_run', { text: 't', say: 's' });
    return (r as { result: { runId: string } }).result.runId;
  };
  const status = async (d: AgentDispatcher, runId: string): Promise<{ state: string; line: number | null; t: number; duration: number; error?: BridgeError }> => (await d.call('script_status', { runId }) as never as { result: never }).result;

  it('running with line and time, then done', async () => {
    const f = fake();
    const d = new AgentDispatcher(f.deps);
    const id = await start(f, d);
    f.s.time = 1.5;
    f.hooks!.onLine(7);
    expect(await status(d, id)).toMatchObject({ state: 'running', line: 7, t: 1.5, duration: 4 });
    f.s.time = 4;
    f.hooks!.onLine(null);
    f.hooks!.onEnd();
    expect(await status(d, id)).toMatchObject({ state: 'done', line: 7, t: 4 });
    expect(d.activeRun()).toBeNull();
  });

  it('an end before the duration is stopped', async () => {
    const f = fake();
    const d = new AgentDispatcher(f.deps);
    const id = await start(f, d);
    f.s.time = 1;
    f.hooks!.onEnd();
    expect((await status(d, id)).state).toBe('stopped');
  });

  it('script_stop stops with the run options and reports it; a second stop says false', async () => {
    const f = fake();
    const d = new AgentDispatcher(f.deps);
    const id = await start(f, d);
    expect(await d.call('script_stop', { say: 'Done looking.', runId: id })).toEqual({ ok: true, result: { stopped: true } });
    expect(f.log).toContain('stop restore=true');
    expect((await status(d, id)).state).toBe('stopped');
    expect(await d.call('script_stop', { say: 'again' })).toEqual({ ok: true, result: { stopped: false } });
    expect(err(await d.call('script_stop', { say: 'x', runId: 'nope' }))).toBe('unknown_run');
    expect(err(await d.call('script_status', { runId: 'nope' }))).toBe('unknown_run');
  });

  it('take-over stops without restore, sets took_over and is the final state', async () => {
    const f = fake();
    const d = new AgentDispatcher(f.deps);
    const id = await start(f, d);
    expect(d.busyForTakeOver()).toBe(true);
    expect(d.takeOver()).toBe(true);
    expect(f.log).toContain('stop restore=false');
    f.hooks!.onEnd(); // the player's end callback arrives after
    const s = await status(d, id);
    expect(s.state).toBe('took_over');
    expect(s.error?.code).toBe('user_took_over');
    expect(d.takeOver()).toBe(false);
  });

  it('the model changing under a run fails it with model_changed', async () => {
    const f = fake();
    const d = new AgentDispatcher(f.deps);
    const id = await start(f, d);
    f.s.key = 'm2';
    d.onModelChanged();
    f.hooks!.onEnd();
    const s = await status(d, id);
    expect(s.state).toBe('failed');
    expect(s.error?.code).toBe('model_changed');
  });

  it('a take-over fails the waiting calls with user_took_over, queued ones too', async () => {
    const f = fake();
    f.s.hang = true;
    const d = new AgentDispatcher(f.deps);
    const a = d.call('script_run', { text: 't', say: 'first' });
    const b = d.call('script_stop', { say: 'second' });
    await Promise.resolve();
    await new Promise((r) => setTimeout(r, 0));
    expect(d.pendingCount()).toBe(1);
    expect(d.busyForTakeOver()).toBe(true);
    expect(d.takeOver()).toBe(true);
    expect(err(await a)).toBe('user_took_over');
    expect(err(await b)).toBe('user_took_over');
    expect(f.log.some((x) => x.startsWith('start'))).toBe(false);
    expect(d.tookOver).toBe(true);
  });
});

describe('agent dispatcher: screenshot', () => {
  it('consent_required until the toggle is on, and no caption is shown before the refusal', async () => {
    const f = fake();
    const d = new AgentDispatcher(f.deps);
    expect(err(await d.call('screenshot', { say: 'Looking.' }))).toBe('consent_required');
    expect(f.log).toEqual([]);
    f.s.allow = true;
    const r = await d.call('screenshot', { say: 'Looking.', width: 640 });
    expect(r).toEqual({ ok: true, result: { mimeType: 'image/png', data: 'AAAA', width: 640, height: 10 } });
  });

  it('model_changed during the capture', async () => {
    const f = fake();
    f.s.allow = true;
    f.s.onSleep = () => {
      f.s.key = 'm2';
    };
    const d = new AgentDispatcher(f.deps);
    expect(err(await d.call('screenshot', { say: 'Looking.' }))).toBe('model_changed');
  });
});

describe('agent dispatcher: issues through the port', () => {
  it('answers internal when the port is missing', async () => {
    const d = new AgentDispatcher(fake().deps);
    expect(await d.call('issue_propose', { title: 'Clash', say: 'Proposing.' })).toEqual({ ok: false, error: { code: 'internal', message: 'issue proposals not available' } });
    expect(err(await d.call('issue_list', {}))).toBe('internal');
  });

  it('passes the arguments, results and errors of the port', async () => {
    const f = fake();
    const seen: unknown[] = [];
    f.s.issues = {
      propose: async (a) => {
        seen.push(a);
        return a.title === 'cap' ? { code: 'limit', message: 'too many' } : { proposalId: 'p1', deduped: false, pending: 1 };
      },
      list: (a) => ({ issues: [{ id: 'i', title: 'T', status: 'Open', labels: [], elements: 0, kind: 'topic' }], truncated: a.limit === 1 }),
    };
    const d = new AgentDispatcher(f.deps);
    const ok = await d.call('issue_propose', { title: 'Clash', say: 'Proposing.', globalIds: ['G1'], priority: 'High' });
    expect(ok).toEqual({ ok: true, result: { proposalId: 'p1', deduped: false, pending: 1 } });
    expect(seen[0]).toEqual({ title: 'Clash', say: 'Proposing.', globalIds: ['G1'], priority: 'High' });
    expect(err(await d.call('issue_propose', { title: 'cap', say: 'Proposing.' }))).toBe('limit');
    expect(err(await d.call('issue_propose', { title: 'x', say: 's', priority: 'Urgent' }))).toBe('bad_args');
    expect(err(await d.call('issue_propose', { title: 'x', say: 's', globalIds: [1] }))).toBe('bad_args');
    const l = await d.call('issue_list', { limit: 1 });
    expect(l.ok && (l.result as { truncated: boolean }).truncated).toBe(true);
  });
});
