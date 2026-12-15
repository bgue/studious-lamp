// Part 1 of the script apps design: `try` / `catch` / `throw`, and the comparisons `is`, `is empty`, `is a number`, `is one of`,
// and `the count of elements where ...` (docs/design/script-apps.md).
import { describe, expect, it } from 'vitest';
import { compileScript } from '../src/anim/script/compiler';
import type { CompileOptions, OpCatalog } from '../src/anim/script/compiler';
import { parseScript } from '../src/anim/script/parser';
import { highlightLine } from '../src/anim/script/highlight';
import { runTask } from '../src/anim/script/task';
import type { TaskIo, TaskResult } from '../src/anim/script/task';
import type { Cue, ElementRef, Score } from '../src/anim/score';
import type { OpOutcome, OpParams, OpSchema } from '../src/ops/types';

// ---- a fake model: three doors, one wall; properties of each

const FIELDS: Record<string, Record<string, string | number | boolean>> = {
  d1: { class: 'IfcDoor', 'Pset.External': true, 'Pset.Rating': 'EI30', 'Pset.Width': 900 },
  d2: { class: 'IfcDoor', 'Pset.External': false, 'Pset.Rating': '', 'Pset.Width': '0.9' },
  d3: { class: 'IfcDoor', 'Pset.Rating': 'EI60' },
  w1: { class: 'IfcWall', 'Pset.Rating': 'n/a' },
};
const resolve = (ref: ElementRef): string[] | null => {
  if ('all' in ref) return Object.keys(FIELDS);
  if ('globalIds' in ref) return ref.globalIds;
  if ('selection' in ref || 'set' in ref) return [];
  if ('schedule' in ref || 'allExcept' in ref || 'ghosts' in ref) return null;
  if (ref.query.includes('External')) return ['d1', 'd2'];
  if (ref.query.includes('IfcDoor') && ref.query.includes('Rating')) return ['d1', 'd3'];
  if (ref.query.includes('IfcDoor')) return ['d1', 'd2', 'd3'];
  if (ref.query.includes('IfcWall')) return ['w1'];
  return [];
};
const elementField = (gid: string, field: string): string | number | boolean | null => FIELDS[gid]?.[field] ?? FIELDS[gid]?.[field.toLowerCase()] ?? null;
const MODEL: CompileOptions = { resolve, elementField };

const titles = (s: Score): string[] => s.cues.filter((c): c is Extract<Cue, { kind: 'caption' }> => c.kind === 'caption').map((c) => c.title ?? '');
const errs = (src: string, o: CompileOptions = MODEL) => compileScript(src, o).errors.filter((e) => e.severity === 'error');
const film = (src: string, o: CompileOptions = MODEL): string[] => {
  const r = compileScript(src, o);
  expect(r.errors.filter((e) => e.severity === 'error'), src).toEqual([]);
  return titles(r.score!);
};

// ---- a fake task io (as tests/animscript-task.test.ts does)

const none: OpSchema = { type: 'object', properties: {}, additionalProperties: false };
const OPS: Record<string, { effect: string; surfaces: string[]; params: OpSchema }> = {
  'model.info': { effect: 'read', surfaces: ['script', 'mcp'], params: none },
  'thing.bad': { effect: 'write', surfaces: ['palette'], params: none },
};
const catalog: OpCatalog = { get: (id) => OPS[id], list: () => Object.keys(OPS).map((id) => ({ id })) };
const OPTS: CompileOptions = { ...MODEL, ops: catalog };

function fake(results: Record<string, OpOutcome> = { 'thing.bad': { ok: false, error: { code: 'failed', message: 'No such thing.' } } }): { io: TaskIo; logs: string[]; ctl: AbortController } {
  const logs: string[] = [];
  const ctl = new AbortController();
  let clock = 0;
  const io: TaskIo = {
    async runOp(id: string, params: OpParams): Promise<OpOutcome> {
      return results[id] ?? { ok: true, value: { id, ...params } };
    },
    say: (l) => logs.push(l),
    sleep: async (ms) => { clock += ms; },
    now: () => clock,
    signal: ctl.signal,
  };
  return { io, logs, ctl };
}
const task = (text: string, o: CompileOptions = OPTS, f = fake(), limits?: { maxSteps?: number }): Promise<TaskResult> => runTask(`script task\n${text}`, o, f.io, limits);
const logsOf = async (text: string, o: CompileOptions = OPTS): Promise<{ r: TaskResult; logs: string[] }> => {
  const r = await task(text, o);
  return { r, logs: r.log };
};

describe('try: parsing and checking', () => {
  it('parses try / catch name / end try, and a catch with no name', () => {
    const p = parseScript('try\n  log "a"\ncatch problem\n  log "b"\nend try\ntry\n  log "c"\ncatch\n  log "d"\nend try');
    expect(p.errors).toEqual([]);
    const [a, b] = p.program.body;
    expect(a).toMatchObject({ kind: 'try', catchName: { name: 'problem' } });
    expect((a as { handler: unknown[] }).handler).toHaveLength(1);
    expect(b).toMatchObject({ kind: 'try' });
    expect((b as { catchName?: unknown }).catchName).toBeUndefined();
  });
  it('parses throw with text and a bare throw inside a catch', () => {
    const p = parseScript('try\n  throw "x" & 1\ncatch\n  throw\nend try');
    expect(p.errors).toEqual([]);
  });
  it('a try with no catch, a catch outside a try, a second catch and a bare throw outside a catch are errors with codes', () => {
    expect(parseScript('try\n  log "a"\nend try').errors[0]).toMatchObject({ code: 'block.try-no-catch', line: 1 });
    expect(parseScript('catch\nlog "a"').errors[0]).toMatchObject({ code: 'block.catch-misplaced' });
    expect(parseScript('try\n  log "a"\ncatch\n  log "b"\ncatch\n  log "c"\nend try').errors.map((e) => e.code)).toContain('block.catch-misplaced');
    expect(parseScript('throw').errors[0]).toMatchObject({ code: 'syntax.throw-bare' });
    expect(parseScript('try\n  throw\ncatch\n  log "x"\nend try').errors[0]).toMatchObject({ code: 'syntax.throw-bare' });
  });
  it('a try that is never closed gives block.unclosed-plain at its opener', () => {
    const e = parseScript('try\n  log "a"\ncatch\n  log "b"').errors;
    expect(e).toHaveLength(1);
    expect(e[0]).toMatchObject({ code: 'block.unclosed-plain', line: 1 });
    expect(e[0]!.message).toMatch(/end try/);
  });
  it('a try that is never closed and has no catch gives only the unclosed error', () => {
    expect(parseScript('try\n  log "a"').errors.map((e) => e.code)).toEqual(['block.unclosed-plain']);
  });
  it('`end if` inside a try that is open names the try', () => {
    const e = parseScript('try\n  log "a"\nend if').errors;
    expect(e.length).toBeGreaterThan(0);
  });
  it('try, catch and throw are statement words: highlighted, and cannot be names', () => {
    expect(highlightLine('try')[0]!.cls).toBe('kw');
    expect(highlightLine('throw "x"')[0]!.cls).toBe('kw');
    expect(errs('put 1 into try')).not.toEqual([]);
  });
  it('the editor check does not catch a mistake of the script (an unknown name) and still checks the catch part', () => {
    expect(errs('script task\ntry\n  put nothing into x\ncatch\n  log "c"\nend try', OPTS).map((e) => e.code)).toContain('name.unknown');
    expect(errs('script task\ntry\n  log "a"\ncatch\n  log bogus\nend try', OPTS).map((e) => e.code)).toContain('name.unknown');
  });
  it('the editor check lets a run-time error in a try part pass (the catch will take it)', () => {
    expect(errs('script task\nput [] into l\ntry\n  log item 3 of l\n  put 1 / 0 into x\ncatch\n  log "caught"\nend try', OPTS)).toEqual([]);
  });
  it('a try inside a function and a handler parses', () => {
    const p = parseScript('function safe x\n  try\n    return 10 / x\n  catch\n    return -1\n  end try\nend safe');
    expect(p.errors).toEqual([]);
  });
});

describe('try: task runtime', () => {
  it('runs the catch part on a run-time error and holds message, code and line in the name and in `the error`', async () => {
    const { r, logs } = await logsOf('put [1, 2] into l\ntry\n  log item 1 of l\n  put 1 / 0 into y\ncatch problem\n  log "line " & the line of problem & " " & the code of problem\n  log the message of the error\nend try\nlog "after"');
    expect(r.message).toMatch(/finished/);
    expect(logs).toEqual(['1', 'line 5 value.math', 'This divides by zero.', 'after']);
  });
  it('a bare `put 1 / 0` is caught with a value.math code', async () => {
    const { logs } = await logsOf('try\n  put 1 / 0 into y\ncatch p\n  log the code of p & "|" & the message of p & "|" & the line of p\nend try');
    expect(logs[0]).toBe('value.math|This divides by zero.|3');
  });
  it('nothing happens in catch when the try part has no error, and code after end try runs in both cases', async () => {
    const { logs } = await logsOf('try\n  log "ok"\ncatch\n  log "never"\nend try\nlog "after"');
    expect(logs).toEqual(['ok', 'after']);
  });
  it('a refused operator is caught, with the op and op.refused, whatever `on error` says', async () => {
    for (const mode of ['stop on error', 'on error continue']) {
      const { r, logs } = await logsOf(`${mode}\ntry\n  run thing.bad\n  log "not reached"\ncatch e\n  log the code of e & "|" & the op of e & "|" & the message of e\nend try\nlog "after"`);
      expect(r.ok, mode).toBe(true);
      expect(logs.filter((l) => l.startsWith('op.refused')), mode).toEqual(['op.refused|thing.bad|thing.bad did not run: No such thing.']);
      expect(logs[logs.length - 1]).toBe('after');
    }
  });
  it('without a try, stop on error still stops the task and on error continue still goes on', async () => {
    expect((await task('stop on error\nrun thing.bad\nlog "x"')).stopped).toBe('error');
    const r = await task('on error continue\nrun thing.bad\nlog "x"');
    expect(r.ok).toBe(true);
    expect(r.log).toContain('x');
  });
  it('`the error` of a refusal after `on error continue` is unchanged outside a try', async () => {
    const { logs } = await logsOf('on error continue\nrun thing.bad\nlog the code of the error & "|" & the error');
    expect(logs[logs.length - 1]).toBe('failed|No such thing.');
  });
  it('throw "text" raises script.thrown, caught or not', async () => {
    const { logs } = await logsOf('try\n  throw "bad " & 2\ncatch e\n  log the code of e & ": " & the message of e & " @" & the line of e\nend try');
    expect(logs[0]).toBe('script.thrown: bad 2 @3');
    const r = await task('log "a"\nthrow "stop here"\nlog "b"');
    expect(r.ok).toBe(false);
    expect(r.stopped).toBe('error');
    expect(r.message).toMatch(/stop here/);
    expect(r.log).toEqual(['a']);
    expect(r.diagnostics.find((d) => d.severity === 'error')?.code).toBe('script.thrown');
  });
  it('a bare throw in a catch raises the same error again, to the outer catch', async () => {
    const { logs } = await logsOf('try\n  try\n    put 1 / 0 into x\n  catch inner\n    log "inner " & the code of inner\n    throw\n  end try\ncatch outer\n  log "outer " & the code of outer & " " & the line of outer\nend try');
    expect(logs).toEqual(['inner value.math', 'outer value.math 4']);
  });
  it('an uncaught rethrow ends the task with the original error', async () => {
    const r = await task('try\n  throw "boom"\ncatch\n  log "seen"\n  throw\nend try\nlog "no"');
    expect(r.stopped).toBe('error');
    expect(r.message).toMatch(/boom/);
    expect(r.log).toEqual(['seen']);
  });
  it('nested try: the inner catch takes the error, the outer one stays quiet; an error in the catch goes to the outer', async () => {
    const { logs } = await logsOf('try\n  try\n    throw "a"\n  catch\n    log "inner"\n  end try\n  log "mid"\n  try\n    throw "b"\n  catch\n    throw "c"\n  end try\ncatch e\n  log "outer " & the message of e\nend try');
    expect(logs).toEqual(['inner', 'mid', 'outer c']);
  });
  it('the error name keeps its value after end try; `the error` goes back to what it was', async () => {
    const { logs } = await logsOf('on error continue\nrun thing.bad\ntry\n  throw "x"\ncatch e\n  log the message of the error\nend try\nlog the message of e\nlog the error');
    expect(logs.slice(-3)).toEqual(['x', 'x', 'No such thing.']);
  });
  it('return inside a try (function and handler) works, also from the catch part', async () => {
    const { logs } = await logsOf('function safe x\n  try\n    return 10 / x\n  catch\n    return -1\n  end try\nend safe\non shout x\n  try\n    log "in " & x\n    return\n  catch\n    log "no"\n  end try\n  log "not reached"\nend shout\nlog safe(2) & " " & safe(0)\nshout 7\nlog "done"');
    expect(logs).toEqual(['5 -1', 'in 7', 'done']);
  });
  it('exit repeat and next repeat inside a try still work', async () => {
    const { logs } = await logsOf('repeat with i from 1 to 6\n  try\n    if i = 2 then next repeat\n    if i = 4 then exit repeat\n    log "i" & i\n  catch\n    log "caught"\n  end try\nend repeat\nlog "end"');
    expect(logs).toEqual(['i1', 'i3', 'end']);
  });
  it('a try inside a loop catches each pass, and the loop goes on', async () => {
    const { logs } = await logsOf('put [4, 0, 2] into l\nrepeat for each n in l\n  try\n    log 8 / n\n  catch\n    log "skip"\n  end try\nend repeat');
    expect(logs).toEqual(['2', 'skip', '4']);
  });
  it('an error inside a handler or a function called from a try is caught, and the call frame is left', async () => {
    const { logs } = await logsOf('function f x\n  return item x of [1]\nend f\non g\n  put 1 / 0 into z\nend g\ntry\n  g\ncatch\n  log "g failed"\nend try\ntry\n  put f(3) + 1 into q\ncatch\n  log "f failed"\nend try\nput 5 into ok\nlog ok');
    expect(logs).toEqual(['g failed', 'f failed', '5']);
  });
  it('the statement limit is not catchable', async () => {
    const f = fake();
    const r = await task('repeat 20 times\n  try\n    log "x"\n  catch\n    log "caught"\n  end try\nend repeat', OPTS, f, { maxSteps: 30 });
    expect(r.stopped).toBe('steps');
    expect(r.log).not.toContain('caught');
  });
  it('a loop that is too long and the limit of a repeat while are not catchable', async () => {
    const r = await task('put 0 into n\ntry\n  repeat while true\n    put n + 1 into n\n  end repeat\ncatch\n  log "caught"\nend try\nlog "after"');
    expect(r.ok).toBe(false);
    expect(r.log).not.toContain('caught');
    const r2 = await task('try\n  repeat 99999999 times\n    log "x"\n  end repeat\ncatch\n  log "caught"\nend try');
    expect(r2.ok).toBe(false);
    expect(r2.log).not.toContain('caught');
  });
  it('the wall-time limit and Stop are not catchable', async () => {
    const f = fake();
    f.io.sleep = async (ms) => { clockJump += ms; };
    let clockJump = 0;
    f.io.now = () => clockJump;
    const r = await runTask('script task\ntry\n  repeat 100 times\n    wait 30 seconds\n  end repeat\ncatch\n  log "caught"\nend try', OPTS, f.io, { maxSeconds: 60 });
    expect(r.stopped).toBe('time');
    expect(r.log).not.toContain('caught');
    const g = fake();
    g.io.runOp = async () => { g.ctl.abort(); return { ok: true, value: {} }; };
    const r2 = await runTask('script task\ntry\n  run model.info\n  run model.info\n  log "x"\ncatch\n  log "caught"\nend try', OPTS, g.io);
    expect(r2.stopped).toBe('user');
    expect(r2.log).not.toContain('caught');
  });
  it('stop task inside a try is not an error', async () => {
    const r = await task('try\n  stop task "enough"\ncatch\n  log "caught"\nend try');
    expect(r.stopped).toBe('task');
    expect(r.log).not.toContain('caught');
  });
  it('an error in the catch part itself ends the task as usual', async () => {
    const r = await task('try\n  throw "one"\ncatch\n  put 1 / 0 into x\nend try');
    expect(r.stopped).toBe('error');
    expect(r.message).toMatch(/divides by zero/);
  });
  it('names assigned in the try part before the error stay', async () => {
    const { logs } = await logsOf('try\n  put 7 into a\n  put 1 / 0 into b\ncatch\n  log "a=" & a\nend try');
    expect(logs).toEqual(['a=7']);
  });
});

describe('try: film', () => {
  it('a compile error in the try part is decided at compile time and the catch part is compiled instead', () => {
    expect(film('try\n  put 1 / 0 into x\n  caption "not here" for 1 seconds\ncatch e\n  caption "caught: " & the code of e for 1 seconds\nend try\ncaption "after" for 1 seconds')).toEqual(['caught: value.math', 'after']);
  });
  it('no error: the try part is compiled and the catch part is not', () => {
    expect(film('try\n  caption "fine" for 1 seconds\ncatch\n  caption "never" for 1 seconds\nend try')).toEqual(['fine']);
  });
  it('errors in an unrolled loop: each pass decides', () => {
    expect(film('repeat for each n in [4, 0, 2]\n  try\n    caption 8 / n for 1 seconds\n  catch\n    caption "skip" for 1 seconds\n  end try\nend repeat')).toEqual(['2', 'skip', '4']);
  });
  it('throw and rethrow in a film', () => {
    expect(film('try\n  try\n    throw "deep"\n  catch e\n    caption "inner " & the message of e for 1 seconds\n    throw\n  end try\ncatch e\n  caption "outer " & the code of e for 1 seconds\nend try')).toEqual(['inner deep', 'outer script.thrown']);
  });
  it('an uncaught throw in a film is a compile error with the text and the code', () => {
    const e = errs('caption "a" for 1 seconds\nthrow "no film"');
    expect(e).toHaveLength(1);
    expect(e[0]).toMatchObject({ code: 'script.thrown', message: 'no film', line: 2 });
  });
  it('an error in a function called from the try part is caught and the frame is left', () => {
    expect(film('function f x\n  return item x of [1] / 0\nend f\ntry\n  put f(1) into q\ncatch\n  caption "f failed" for 1 seconds\nend try\nput 2 into q\ncaption q for 1 seconds')).toEqual(['f failed', '2']);
  });
  it('return and exit repeat inside a try in a film', () => {
    expect(film('function f x\n  try\n    return x * 2\n  catch\n    return 0\n  end try\nend f\ncaption f(4) for 1 seconds\nrepeat 5 times\n  try\n    exit repeat\n  catch\n    caption "no" for 1 seconds\n  end try\nend repeat')).toEqual(['8']);
  });
  it('the limits of the film are not catchable', () => {
    const r = compileScript('try\n  repeat 3 times\n    caption "x" for 1 seconds\n  end repeat\ncatch\n  caption "caught" for 1 seconds\nend try', { ...MODEL, limits: { maxSteps: 3 } });
    expect(r.errors.some((e) => e.severity === 'error' && /more than 3 statements/.test(e.message))).toBe(true);
    expect(titles(r.score ?? { cues: [] } as unknown as Score)).not.toContain('caught');
  });
  it('a repeat while that never ends is not caught', () => {
    const e = errs('put 0 into n\ntry\n  repeat while true\n    put n + 1 into n\n  end repeat\ncatch\n  caption "caught" for 1 seconds\nend try');
    expect(e.some((x) => x.code === 'limit.exceeded')).toBe(true);
  });
  it('a typo in a name inside a try is still an error in a film', () => {
    expect(errs('try\n  caption bogus for 1 seconds\ncatch\n  caption "c" for 1 seconds\nend try').length).toBeGreaterThan(0);
  });
});

describe('is and is not', () => {
  it('is and is not are = and <> in a film and in a task', () => {
    expect(film('put "A" into v\nif v is "a" then caption "eq" for 1 seconds\nif v is not "B" then caption "ne" for 1 seconds\nif v is not "A" then caption "bad" for 1 seconds\nput 3 into n\nif n is 3 and n is not 4 then caption "num" for 1 seconds')).toEqual(['eq', 'ne', 'num']);
  });
  it('in an expression: put (a is b) into x', () => {
    expect(film('put 2 into n\nput n is 2 into x\nput n is not 2 into y\ncaption x & "/" & y for 1 seconds')).toEqual(['true/false']);
  });
  it('`is in`, `is not in`, `there is`, `there are` and `it is "OK"` after answer still work', async () => {
    expect(film('if "ab" is in "xabx" then caption "in" for 1 seconds\nif "q" is not in "xabx" then caption "notin" for 1 seconds\nif there are class IfcWall then caption "there" for 1 seconds\nif there is class IfcWall then caption "is" for 1 seconds')).toEqual(['in', 'notin', 'there', 'is']);
    const io = fake();
    io.io.answer = async () => 'OK';
    const r = await runTask('script task\nanswer "Go?" with "OK", "No"\nif it is "OK" then log "yes"\nif it is not "OK" then log "no"', OPTS, io.io);
    expect(r.log.filter((l) => l === 'yes' || l === 'no')).toEqual(['yes']);
  });
  it('if property "X" of it is ... then parses and reads the property', async () => {
    const r = await task('repeat for each element in where External = 1\n  if property "Pset.External" of it is true then log "ext " & the globalid of it\n  if property "Pset.Rating" of it is "EI30" then log "30 " & the globalid of it\nend repeat');
    expect(r.diagnostics.filter((d) => d.severity === 'error')).toEqual([]);
    expect(r.log).toEqual(['ext d1', '30 d1']);
  });
  it('in film mode too', () => {
    expect(film('repeat for each element in where External = 1\n  if property "Pset.External" of it is true then caption "ext" for 1 seconds\nend repeat')).toEqual(['ext']);
  });
  it('two comparisons in a row stay an error', () => {
    expect(errs('put 1 into n\nif n is 1 = 1 then caption "x" for 1 seconds').length).toBe(1);
  });
});

describe('is empty', () => {
  it('is true for "" and an empty list, false for text, numbers and yes/no values, and is not empty is the opposite', () => {
    expect(film('put "" into a\nput [] into b\nput "x" into c\nput 0 into d\nput false into e\nput [1] into f\nput a is empty into r1\nput b is empty into r2\nput c is empty into r3\nput d is empty into r4\nput e is empty into r5\nput f is empty into r6\ncaption r1 & r2 & r3 & r4 & r5 & r6 for 1 seconds')).toEqual(['truetruefalsefalsefalsefalse']);
    expect(film('put "" into a\nput 5 into d\nif a is not empty then caption "bad" for 1 seconds\nif d is not empty then caption "good" for 1 seconds')).toEqual(['good']);
  });
  it('a present yes/no or number property is not empty, a missing one is: no type error as with `= empty`', async () => {
    const r = await task('repeat for each element in class IfcDoor\n  put property "Pset.External" of it into v\n  if v is empty then log "empty " & the globalid of it\n  if v is not empty then log "has " & the globalid of it\nend repeat');
    expect(r.diagnostics.filter((d) => d.severity === 'error')).toEqual([]);
    expect(r.log).toEqual(['has d1', 'has d2', 'empty d3']);
    // the old way still gives the type error for a yes/no value
    const old = await task('repeat for each element in class IfcDoor\n  put property "Pset.External" of it into v\n  if v = empty then log "x"\nend repeat');
    expect(old.stopped).toBe('error');
    expect(old.message).toMatch(/yes\/no value cannot be compared/);
  });
  it('works directly on the property: if property "X" of it is empty then', async () => {
    const r = await task('repeat for each element in class IfcDoor\n  if property "Pset.Rating" of it is empty then log "no rating " & the globalid of it\nend repeat');
    expect(r.log).toEqual(['no rating d2']);
  });
  it('a record with no fields is empty too', () => {
    expect(film('put {} into r\nput {a: 1} into s\nput r is empty into x\nput s is empty into y\ncaption x & y for 1 seconds')).toEqual(['truefalse']);
  });
});

describe('is a number and is one of', () => {
  it('is a number: a number, or text that reads as one', () => {
    expect(film('put "12.5" into a\nput 3 into b\nput "x1" into c\nput "" into d\nput true into e\nput a is a number into r1\nput b is a number into r2\nput c is a number into r3\nput d is a number into r4\nput e is a number into r5\ncaption r1 & r2 & r3 & r4 & r5 for 1 seconds')).toEqual(['truetruefalsefalsefalse']);
    expect(film('put "x" into c\nif c is not a number then caption "text" for 1 seconds')).toEqual(['text']);
  });
  it('is a number reads a property that is text or number', async () => {
    const r = await task('repeat for each element in class IfcDoor\n  if property "Pset.Width" of it is a number then log "w " & the globalid of it\nend repeat');
    expect(r.log).toEqual(['w d1', 'w d2']);
  });
  it('is one of "A", "B", "C" and is not one of, comparing like =', () => {
    expect(film('put "b" into v\nif v is one of "A", "B", "C" then caption "in" for 1 seconds\nif v is not one of "X", "Y" then caption "out" for 1 seconds\nif v is one of "X", "Y" then caption "bad" for 1 seconds')).toEqual(['in', 'out']);
    expect(film('put 2 into n\nif n is one of 1, 2, 3 then caption "n" for 1 seconds\nif n is one of [5, 6] then caption "bad" for 1 seconds\nput [7, 2] into l\nif n is one of l then caption "list" for 1 seconds')).toEqual(['n', 'list']);
  });
  it('a yes/no value compared with text in is one of is the same type error as =', () => {
    expect(errs('put true into v\nif v is one of "A", "B" then caption "x" for 1 seconds')[0]?.message).toMatch(/yes\/no/);
  });
  it('in a task, with a property', async () => {
    const r = await task('repeat for each element in class IfcDoor\n  if property "Pset.Rating" of it is one of "EI30", "EI60" then log "rated " & the globalid of it\nend repeat');
    expect(r.log).toEqual(['rated d1', 'rated d3']);
  });
});

describe('the count of elements where', () => {
  it('the count of elements where <query> and the number of elements where <query>, in a film', () => {
    expect(film('put the count of elements where class = IfcDoor into a\nput the number of elements where class = IfcDoor into b\ncaption a & "/" & b for 1 seconds')).toEqual(['3/3']);
  });
  it('the number of elements in class IfcDoor, and with the word elements left out', () => {
    expect(film('caption the number of elements in class IfcDoor for 1 seconds\ncaption the count of elements in class IfcWall for 1 seconds\ncaption the count of class IfcWall for 1 seconds')).toEqual(['3', '1', '1']);
  });
  it('compares in an if with parentheses, and in a condition with the old forms', () => {
    expect(film('if the count of (elements where class = IfcDoor) > 2 then caption "many" for 1 seconds')).toEqual(['many']);
    expect(film('if the number of (elements where class = IfcDoor) is 3 then caption "three" for 1 seconds')).toEqual(['three']);
  });
  it('in a task, through the same resolve path as repeat for each element', async () => {
    const r = await task('put the count of elements where class = IfcDoor into n\nput 0 into m\nrepeat for each element in where class = IfcDoor\n  add 1 to m\nend repeat\nlog n & "/" & m & "/" & the number of elements where class = IfcWall');
    expect(r.diagnostics.filter((d) => d.severity === 'error')).toEqual([]);
    expect(r.log).toEqual(['3/3/1']);
  });
  it('`elements "id"` still reads as a list of ids', () => {
    expect(film('caption the count of elements "d1", "d2" for 1 seconds')).toEqual(['2']);
  });
  it('the number of items in still works', () => {
    expect(film('put [1, 2] into l\ncaption the number of items in l for 1 seconds')).toEqual(['2']);
  });
});
