// The task runner (src/anim/script/task.ts): `script task` scripts run statement by statement against an io; here a fake one.
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { compileScript } from '../src/anim/script/compiler';
import type { CompileOptions, OpCatalog } from '../src/anim/script/compiler';
import { runTask } from '../src/anim/script/task';
import type { TaskIo, TaskResult } from '../src/anim/script/task';
import type { Cue } from '../src/anim/score';
import type { OpOutcome, OpParams, OpSchema } from '../src/ops/types';

const any: OpSchema = { type: 'object', properties: { n: { type: 'integer' }, name: { type: 'string' }, status: { type: 'string' } }, additionalProperties: false };
const none: OpSchema = { type: 'object', properties: {}, additionalProperties: false };
const OPS: Record<string, { effect: string; surfaces: string[]; params: OpSchema }> = {
  'model.info': { effect: 'read', surfaces: ['script', 'mcp'], params: none },
  'thing.set': { effect: 'write', surfaces: ['palette'], params: any },
  'thing.bad': { effect: 'write', surfaces: ['palette'], params: none },
  'thing.wipe': { effect: 'destructive', surfaces: ['palette'], params: none },
  'thing.export': { effect: 'export', surfaces: ['palette'], params: none },
  'thing.hidden': { effect: 'read', surfaces: [], params: none },
  'config.reset': { effect: 'destructive', surfaces: ['palette'], params: none },
};
const catalog: OpCatalog = { get: (id) => OPS[id], list: () => Object.keys(OPS).map((id) => ({ id })) };

interface Fake { io: TaskIo; calls: Array<{ id: string; params: OpParams; exported: boolean; confirmed: boolean }>; played: Cue[][]; logs: string[]; ctl: AbortController; asked: string[] }
function fake(over: Partial<TaskIo> = {}, results: Record<string, OpOutcome | ((p: OpParams) => OpOutcome)> = {}): Fake {
  const calls: Fake['calls'] = [];
  const played: Cue[][] = [];
  const logs: string[] = [];
  const asked: string[] = [];
  const ctl = new AbortController();
  let clock = 0;
  const io: TaskIo = {
    async runOp(id, params, o) {
      calls.push({ id, params, exported: o.exported, confirmed: o.confirmed });
      const r = results[id];
      if (!r) return { ok: true, value: { id, ...params } };
      return typeof r === 'function' ? r(params) : r;
    },
    say: (l) => logs.push(l),
    sleep: async (ms) => { clock += ms; },
    now: () => clock,
    signal: ctl.signal,
    async playLive(cues) { played.push(cues); },
    ...over,
  };
  return { io, calls, played, logs, ctl, asked };
}
const OPTS: CompileOptions = { ops: catalog, resolve: () => ['g1', 'g2'], elementField: () => 'x' };
const run = (text: string, f = fake(), o: CompileOptions = OPTS): Promise<TaskResult> => runTask(`script task\n${text}`, o, f.io);

describe('task: the first line', () => {
  it('a script that starts with `script task` (after comments) is a task, and compiles to no score', () => {
    const r = compileScript('-- hello\n# more\nscript task\nlog "hi"');
    expect(r.task).toBe(true);
    expect(r.score).toBeNull();
    expect(r.errors).toEqual([]);
  });
  it('`script task` anywhere else is an error', () => {
    expect(compileScript('wait 1 second\nscript task').errors[0]!.message).toMatch(/only the first line/);
  });
  it('a film refuses the task statements with one message each', () => {
    for (const line of ['ask "x"', 'answer "x"', 'confirm "x"', 'stop task', 'stop on error', 'on error continue', 'put the result into x', 'run model.info into x']) {
      const r = compileScript(line);
      expect(r.errors.filter((e) => e.severity === 'error').length, line).toBe(1);
    }
    expect(compileScript('put 1 into x\nrun model.info into x', { ops: catalog }).errors[0]!.message).toMatch(/into/);
  });
  it('runTask refuses a script that is not a task', async () => {
    const r = await runTask('log "x"', OPTS, fake().io);
    expect(r.ok).toBe(false);
    expect(r.message).toMatch(/not a task/);
  });
});

describe('task: run', () => {
  it('runs the operator now and `the result` holds the value; fields read with `the <field> of the result`', async () => {
    const f = fake({}, { 'model.info': { ok: true, value: { name: 'Plant', counts: { walls: 4 }, items: ['a', 'b'], n: 3 } } });
    const r = await run('run model.info\nlog the name of the result & "/" & the n of the result + 1 & "/" & the counts.walls of the result & "/" & the number of lines in the items of the result\nlog the result', f);
    expect(r.message).toMatch(/finished/);
    expect(f.logs[0]).toBe('Plant/4/4/2');
    expect(f.logs[1]).toBe('name: Plant\ncounts: {"walls":4}\nitems: ["a","b"]\nn: 3');
  });
  it('`into` keeps the result in a name: a number stays a number, a record is key: value lines', async () => {
    const f = fake({}, { 'model.info': { ok: true, value: { a: 1, b: 'two' } }, 'thing.set': { ok: true, value: 7 } });
    const r = await run('run model.info into info\nrun thing.set(n = 1) into seven\nput value "b" of info & (seven + 1) into out\nlog out\nput the keys of info into ks\nlog ks', f);
    expect(r.ok).toBe(true);
    expect(f.logs).toEqual(['two8', 'a\nb']);
  });
  it('a refusal stops the task on that line, naming it (stop on error is the default)', async () => {
    const f = fake({}, { 'thing.bad': { ok: false, error: { code: 'failed', message: 'It broke.' } } });
    const r = await run('log "a"\nrun thing.bad\nlog "never"', f);
    expect(r.ok).toBe(false);
    expect(r.stopped).toBe('error');
    expect(r.line).toBe(3);
    expect(r.message).toMatch(/line 3.*thing\.bad did not run: It broke\./);
    expect(f.logs).not.toContain('never');
    expect(r.diagnostics.some((d) => d.severity === 'error' && d.line === 3)).toBe(true);
  });
  it('`on error continue`: the result is empty, `the error` holds the message', async () => {
    const f = fake({}, { 'thing.bad': { ok: false, error: { code: 'failed', message: 'It broke.' } } });
    const r = await run('on error continue\nrun thing.bad\nlog "result=" & the result & " error=" & the error & " code=" & the code of the error\nstop on error\nrun thing.bad\nlog "never"', f);
    expect(f.logs[0]).toBe('thing.bad refused: It broke.');
    expect(f.logs[1]).toBe('result= error=It broke. code=failed');
    expect(r.ok).toBe(false);
    expect(f.logs).not.toContain('never');
    expect(r.ops.map((o) => o.ok)).toEqual([false, false]);
  });
  it('refuses what a task may not run: hidden operators, config.reset, an export behind `run`, a run behind `export`', async () => {
    for (const [stmt, re] of [
      ['run thing.hidden', /not offered/],
      ['run config.reset', /whole configuration/],
      ['run thing.export', /export thing\.export/],
      ['export thing.set', /does not hand out a file/],
      ['run nope.nothing', /There is no operator/],
    ] as const) {
      const r = await runTask(`script task\n${stmt}`, OPTS, fake().io);
      expect(r.ok, stmt).toBe(false);
      expect(r.message, stmt).toMatch(re);
    }
  });
  it('an export statement runs an export operator with the export flag', async () => {
    const f = fake();
    await run('export thing.export', f);
    expect(f.calls).toEqual([{ id: 'thing.export', params: {}, exported: true, confirmed: false }]);
  });
  it('checks parameter names and types as the film does', async () => {
    const r = await run('run thing.set(nme = "x")');
    expect(r.ok).toBe(false);
    expect(r.message).toMatch(/nme/);
    const r2 = await run('run thing.set(n = "x")');
    expect(r2.ok).toBe(false);
  });
  it('a destructive operator asks first; refused without an answer', async () => {
    const asked: string[] = [];
    const f = fake({ confirmOp: async (op) => { asked.push(op); return true; } });
    await run('run thing.wipe', f);
    expect(asked).toEqual(['thing.wipe']);
    expect(f.calls[0]!.confirmed).toBe(true);
    const g = fake({ confirmOp: async () => false });
    const r = await run('run thing.wipe', g);
    expect(r.ok).toBe(false);
    expect(g.calls).toEqual([]);
    const h = await run('run thing.wipe', fake());
    expect(h.message).toMatch(/destructive/);
  });
});

describe('task: flow at run time', () => {
  it('if, repeat forms, handlers, functions and exit/next decide on what the operators gave back', async () => {
    const f = fake({}, { 'model.info': { ok: true, value: { open: 3 } } });
    const r = await run(`run model.info
put the open of the result into n
function twice x
  return x * 2
end twice
on bump amount
  global total
  add amount to total
end bump
put 0 into total
if n > 2 then
  repeat with i from 1 to n
    if i = 2 then next repeat
    bump twice(i)
  end repeat
else
  log "few"
end if
log "total=" & total
repeat for each item w in "a,b,c"
  if w = "b" then exit repeat
  log w
end repeat
put 0 into k
repeat until k >= 3
  add 1 to k
end repeat
log "k=" & k
repeat 2 times
  log "r" & index
end repeat`, f);
    expect(r.message).toMatch(/finished/);
    expect(f.logs.filter((l) => !l.startsWith('model.info'))).toEqual(['total=8', 'a', 'k=3', 'r1', 'r2']);
  });
  it('a loop over the elements of the model runs its body once for each', async () => {
    const f = fake();
    const r = await run('repeat for each element in everything\n  run thing.set(name = the name of it)\nend repeat', f);
    expect(r.ok).toBe(true);
    expect(f.calls.map((c) => c.params['name'])).toEqual(['x', 'x']);
  });
  it('a runtime error names the line and stops', async () => {
    const r = await run('put 1 into a\nput a / 0 into b\nlog "no"');
    expect(r.ok).toBe(false);
    expect(r.line).toBe(3);
    expect(r.message).toMatch(/divides by zero/);
  });
  it('stop task ends it cleanly with a message', async () => {
    const f = fake();
    const r = await run('log "a"\nstop task "enough"\nlog "b"', f);
    expect(r.ok).toBe(true);
    expect(r.stopped).toBe('task');
    expect(r.message).toMatch(/enough/);
    expect(f.logs).toEqual(['a']);
  });
  it('is stopped after the step limit', async () => {
    const r = await runTask('script task\nrepeat while true\n  add 0 to x\nend repeat', OPTS, fake().io, { maxSteps: 50 });
    expect(r.ok).toBe(false);
  });
  it('and after the wall time', async () => {
    const r = await runTask('script task\nrepeat 100 times\n  wait 10 seconds\nend repeat', OPTS, fake().io, { maxSeconds: 60 });
    expect(r.stopped).toBe('time');
    expect(r.message).toMatch(/scripts\.task\.maxSeconds/);
  });
  it('the Stop button ends it between statements', async () => {
    const f = fake();
    let n = 0;
    const say = f.io.say;
    f.io.say = (l, ln) => { say(l, ln); if (++n === 2) f.ctl.abort(); };
    const r = await run('log "1"\nlog "2"\nlog "3"', f);
    expect(r.stopped).toBe('user');
    expect(f.logs).toEqual(['1', '2']);
  });
  it('global names are the script-level ones in a handler', async () => {
    const f = fake();
    await run('put 1 into a\non go\n  global a, b\n  put a + 1 into a\n  put 5 into b\nend go\ngo\nlog a & "," & b', f);
    expect(f.logs).toEqual(['2,5']);
  });
});

describe('task: the person', () => {
  it('ask, answer and confirm put the answer in `it`', async () => {
    const f = fake({ ask: async (q, d) => `${q}!${d}`, answer: async (_t, b) => b[1]!, confirm: async () => true });
    const r = await run('ask "Name" default "d"\nlog it\nanswer "Which?" with "A", "B"\nlog it\nconfirm "Sure?"\nif it then\n  log "yes"\nelse\n  log "no"\nend if', f);
    expect(r.message).toMatch(/finished/);
    expect(f.logs.filter((l) => !l.includes('->'))).toEqual(['Name!d', 'B', 'yes']);
  });
  it('without a person, ask uses its default and answer the first button; ask without a default is an error; confirm is no', async () => {
    const f = fake({ ask: undefined, answer: undefined, confirm: undefined });
    const r = await run('ask "Name" default "d"\nlog it\nanswer "Which?" with "A", "B"\nlog it\nconfirm "Sure?"\nlog it', f);
    expect(f.logs.filter((l) => !l.includes('->'))).toEqual(['d', 'A', 'false']);
    expect(r.ok).toBe(true);
    const g = await run('ask "Name"', fake({ ask: undefined }));
    expect(g.ok).toBe(false);
    expect(g.message).toMatch(/default/);
  });
  it('cancelling a question stops the task', async () => {
    const r = await run('ask "Name"\nlog "never"', fake({ ask: async () => null }));
    expect(r.stopped).toBe('user');
  });
});

describe('task: film statements live', () => {
  it('fly to, select, show and the like are compiled to cues and played now, one at a time', async () => {
    const f = fake();
    const r = await run('fly to everything over 2 seconds\nselect everything\nlog "after"', f);
    expect(r.ok).toBe(true);
    expect(f.played.map((c) => c.map((x) => x.kind))).toEqual([['camera'], ['select']]);
  });
  it('wait sleeps; together, schedule and at date point to films', async () => {
    const r = await run('wait 3 seconds');
    expect(r.ok).toBe(true);
    for (const s of ['together\n  wait 1 second\nend together', 'speed up 2 times']) {
      const c = compileScript(`script task\n${s}`, OPTS);
      expect(c.errors[0]!.message, s).toMatch(/film's timeline/);
    }
  });
  it('without a viewer a film statement is an error', async () => {
    const r = await run('select everything', fake({ playLive: undefined }));
    expect(r.ok).toBe(false);
    expect(r.message).toMatch(/needs the viewer/);
  });
});

describe('task: the language additions', () => {
  it('key-value text, in films too', () => {
    const r = compileScript('put "a: 1" into row\nput "x" into value "b" of row\nput value "b" of row & the number of lines in row into out\nrepeat for each line l in the keys of row\n  log l\nend repeat\nlog out');
    expect(r.errors).toEqual([]);
    expect(r.score!.cues.filter((c) => c.kind === 'log').map((c) => (c as { text: string }).text)).toEqual(['a', 'b', 'x2']);
  });
  it('text, maths and date functions', () => {
    const src = 'log length("héllo") & "|" & upper("ab") & lower("AB") & trim("  x ") & replace("a-b-c", "-", "+") & offset("b", "abc") & pad(7, 3) & format(3.14159, 2) & round(sin(rad(90))) & round(deg(atan2(1, 1))) & addDays("2027-02-27", 3) & daysBetween("2027-03-01", "2027-03-31") & weekday("2027-03-01")';
    const r = compileScript(src);
    expect(r.errors).toEqual([]);
    expect((r.score!.cues[0] as { text: string }).text).toBe('5|ABabxa+b+c2007' + '3.141' + '45' + '2027-03-02' + '30' + 'Monday'.replace('', ''));
  });
  it('today() is for tasks; a film refuses it', async () => {
    expect(compileScript('log today()').errors[0]!.message).toMatch(/not allowed in a film/);
    const f = fake();
    await run('log today()', f);
    expect(f.logs[0]).toMatch(/^\d{4}-\d{2}-\d{2}$/);
  });
  it('a script function of the same name wins over a built-in', () => {
    const r = compileScript('function length x\n  return 42\nend length\nlog length("abc")');
    expect(r.errors).toEqual([]);
    expect((r.score!.cues[0] as { text: string }).text).toBe('42');
  });
});

describe('list and record parameters from text', () => {
  const schema = { properties: { ids: { type: 'array', items: { type: 'string' } }, nums: { type: 'array', items: { type: 'number' } }, fields: { type: 'object' } } };
  it('splits lines or commas into a list and reads key: value lines or JSON into a record', async () => {
    const { listParams } = await import('../src/ops/taskRule');
    expect(listParams(schema, { ids: '#1\n#2', nums: '1, 2.5', fields: 'status: Closed\npriority: High\ncount: 3' })).toEqual({ ids: ['#1', '#2'], nums: [1, 2.5], fields: { status: 'Closed', priority: 'High', count: 3 } });
    expect(listParams(schema, { ids: 'a,b', fields: '{"x":1}' })).toEqual({ ids: ['a', 'b'], fields: { x: 1 } });
    expect(listParams(schema, { ids: '' })).toEqual({ ids: [] });
  });
});

describe('docs: every xraytask block checks as a task against the real operators', () => {
  for (const page of ['docs-features/animation-script-grammar.md', 'docs-features/script-tasks.md', 'docs-features/script-checks.md']) {
    it(`${page}`, async () => {
      const { opRegistry } = await import('../src/ops/default');
      const { registerBuiltinOps } = await import('../src/ops/builtin');
      registerBuiltinOps(opRegistry);
      const text = readFileSync(resolve(__dirname, '..', page), 'utf8');
      const blocks = [...text.matchAll(/^```xraytask\n([\s\S]*?)^```$/gm)].map((m) => m[1]!);
      expect(blocks.length).toBeGreaterThan(0);
      for (const b of blocks) {
        const r = compileScript(b, { ops: opRegistry as never, resolve: () => ['g1'], setNames: () => [], issues: null });
        expect(r.task, b).toBe(true);
        expect(r.errors.filter((e) => e.severity === 'error').map((e) => `${e.line}: ${e.message}`), b).toEqual([]);
      }
    });
  }
});

describe('names carried from one run to the next (xray live)', () => {
  it('a task hands back its names, and the next run starts with them', async () => {
    const a = await runTask('script task\nput 2 into n\nput [1, 2, 3] into xs', OPTS, fake().io);
    expect(a.ok).toBe(true);
    expect(a.vars?.get('n')).toBe(2);
    const b = await runTask('script task\nadd 1 to n\nput item 3 of xs into k', { ...OPTS, vars: a.vars }, fake().io);
    expect(b.ok).toBe(true);
    expect(b.vars?.get('n')).toBe(3);
    expect(b.vars?.get('k')).toBe(3);
  });

  it('without the names the same text is an unknown name', async () => {
    const r = await runTask('script task\nadd 1 to n', OPTS, fake().io);
    expect(r.ok).toBe(false);
    expect(r.message).toMatch(/do not know the name `n`/);
  });

  it('a film compile can read carried names', () => {
    const r = compileScript('wait n', { ...OPTS, vars: new Map([['n', 1.5]]) });
    expect(r.errors.filter((e) => e.severity === 'error')).toEqual([]);
    expect(r.score?.duration).toBeCloseTo(1.5);
  });
});

describe('task limits: the check before the run uses the task limits, the statements are a setting', () => {
  const many = Array.from({ length: 5000 }, (_, i) => `g${i}`);
  const big: CompileOptions = { ...OPTS, resolve: () => many };
  it('a loop over 5000 elements runs (the check used the film limit of 500 passes)', async () => {
    const r = await runTask('script task\nput 0 into n\nrepeat for each element in class IfcWall\n  add 1 to n\nend repeat', big, fake().io);
    expect(r.ok, r.message).toBe(true);
    expect(r.vars?.get('n')).toBe(5000);
  });
  it('a counted loop of 600 passes runs', async () => {
    const r = await runTask('script task\nput 0 into n\nrepeat with i from 1 to 600\n  add i to n\nend repeat', OPTS, fake().io);
    expect(r.ok, r.message).toBe(true);
    expect(r.vars?.get('n')).toBe(180300);
  });
  it('maxSteps lowers the limit for the whole task and for one loop, and the message names the setting', async () => {
    const loop = await runTask('script task\nrepeat for each element in class IfcWall\n  log "x"\nend repeat', big, fake().io, { maxSteps: 2000 });
    expect(loop.ok).toBe(false);
    expect(loop.message).toMatch(/at most 2000/);
    const steps = await runTask('script task\nput 0 into n\nrepeat with i from 1 to 1500\n  add 1 to n\n  add 1 to n\nend repeat', OPTS, fake().io, { maxSteps: 2000 });
    expect(steps.ok).toBe(false);
    expect(steps.message).toMatch(/more than 2000 statements.*scripts\.task\.maxSteps/);
  });
  it('compileScript checks a task with the task limits (the Script tab and xray live check this way), and taskMaxSteps sets them', () => {
    const task = 'script task\nrepeat for each element in class IfcWall\n  log "x"\nend repeat';
    expect(compileScript(task, big).errors.filter((e) => e.severity === 'error')).toEqual([]);
    expect(compileScript(task, { ...big, taskMaxSteps: 2000 }).errors.map((e) => e.message).join(' ')).toMatch(/at most 2000/);
    // a film keeps its own limit
    expect(compileScript('repeat for each element in class IfcWall\n  wait 0.01\nend repeat', big).errors.map((e) => e.message).join(' ')).toMatch(/at most 500/);
  });
  it('maxSteps raises the limit past the default of 100 000', async () => {
    const r = await runTask('script task\nput 0 into n\nrepeat with i from 1 to 150000\n  add 1 to n\nend repeat', OPTS, fake().io, { maxSteps: 400_000 });
    expect(r.ok, r.message).toBe(true);
    expect(r.vars?.get('n')).toBe(150000);
  });
});

describe('a property set the model does not have (a task)', () => {
  const withCols: CompileOptions = { ...OPTS, elementField: () => null, fieldNames: () => ['name', 'class', 'Pset_WallCommon.IsExternal'] };
  it('is a warning, the task runs and the property reads empty; a film keeps the error', async () => {
    const r = await runTask('script task\nput property "Qto_DoorBaseQuantities.Width" of "g1" into w\nif w is empty then log "missing"', withCols, fake().io);
    expect(r.ok, r.message).toBe(true);
    expect(r.log.join('\n')).toContain('missing');
    expect(r.diagnostics.some((d) => d.severity === 'warning' && d.code === 'name.namespace-unknown')).toBe(true);
    const film = compileScript('caption property "Qto_DoorBaseQuantities.Width" of "g1"', withCols);
    expect(film.errors.some((d) => d.severity === 'error' && d.code === 'name.namespace-unknown')).toBe(true);
  });
});
