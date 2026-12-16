// Parts D and E of the script objects design: `matches`, units on numbers, `in <unit>` and fire ratings (docs/design/script-objects-checks.md).
import { describe, expect, it } from 'vitest';
import { compileScript } from '../src/anim/script/compiler';
import type { CompileOptions } from '../src/anim/script/compiler';
import { parseScript } from '../src/anim/script/parser';
import { highlightLine } from '../src/anim/script/highlight';
import { lexLine } from '../src/anim/script/lexer';
import { runTask } from '../src/anim/script/task';
import type { TaskIo } from '../src/anim/script/task';
import { compareRatings, compilePattern, isPatternFault, matchPattern, readRating } from '../src/anim/script/units';
import type { Cue, ElementRef, Score } from '../src/anim/score';
import type { OpOutcome, OpParams } from '../src/ops/types';

const FIELDS: Record<string, Record<string, string | number | boolean>> = {
  d1: { class: 'IfcDoor', name: 'D-101', 'Pset.Rating': 'EI 60', 'Qto.Width': 0.9, 'Qto.Area': 1.8 },
  d2: { class: 'IfcDoor', name: 'd-12', 'Pset.Rating': 'E 60', 'Qto.Width': '0.85' },
  w1: { class: 'IfcWall', name: 'W-EXT-1', 'Pset.Rating': 'REI 90' },
};
const resolve = (ref: ElementRef): string[] | null => ('all' in ref ? Object.keys(FIELDS) : 'globalIds' in ref ? ref.globalIds : 'query' in ref && ref.query.includes('IfcDoor') ? ['d1', 'd2'] : []);
const elementField = (gid: string, field: string): string | number | boolean | null => FIELDS[gid]?.[field] ?? FIELDS[gid]?.[field.toLowerCase()] ?? null;
const MODEL: CompileOptions = { resolve, elementField };

const titles = (s: Score): string[] => s.cues.filter((c): c is Extract<Cue, { kind: 'caption' }> => c.kind === 'caption').map((c) => c.title ?? '');
const errs = (src: string) => compileScript(src, MODEL).errors.filter((e) => e.severity === 'error');
const code = (src: string): string | undefined => errs(src)[0]?.code;

const IFELSE = (cond: string, pre = ''): string => `${pre}if ${cond} then\n  caption "Y"\nelse\n  caption "N"\nend if`;

/** The condition in a film (decided while compiling) and in a task (at run time): both must agree. */
async function both(cond: string, pre = ''): Promise<boolean> {
  const f = compileScript(IFELSE(cond, pre), MODEL);
  expect(f.errors.filter((e) => e.severity === 'error'), cond).toEqual([]);
  const fv = titles(f.score!)[0] === 'Y';
  const logs: string[] = [];
  const io: TaskIo = {
    async runOp(id: string, params: OpParams): Promise<OpOutcome> {
      return { ok: true, value: { id, ...params } };
    },
    say: (l) => logs.push(l),
    sleep: async () => {},
    now: () => 0,
    signal: new AbortController().signal,
  };
  const r = await runTask(`script task\n${pre}if ${cond} then\n  log "Y"\nelse\n  log "N"\nend if`, MODEL, io);
  expect(r.diagnostics.filter((e) => e.severity === 'error'), cond).toEqual([]);
  expect(logs.includes('Y'), `task and film agree on ${cond}`).toBe(fv);
  return fv;
}

describe('patterns: the matcher', () => {
  const m = (pat: string, text: string, exact = false): boolean => {
    const p = compilePattern(pat);
    if (isPatternFault(p)) throw new Error(p.why);
    return matchPattern(p, text, exact);
  };
  it('# is a digit, @ a letter, ? one character, * a run (also none)', () => {
    expect(m('D-###', 'D-101')).toBe(true);
    expect(m('D-###', 'D-1011')).toBe(false);
    expect(m('D-###', 'D-10')).toBe(false);
    expect(m('@@#', 'ab1')).toBe(true);
    expect(m('@@#', 'a11')).toBe(false);
    expect(m('?', 'x')).toBe(true);
    expect(m('?', '')).toBe(false);
    expect(m('*-EXT-*', 'W-EXT-1')).toBe(true);
    expect(m('*-EXT-*', '-EXT-')).toBe(true);
    expect(m('*', '')).toBe(true);
    expect(m('', '')).toBe(true);
    expect(m('', 'a')).toBe(false);
    expect(m('a*', 'a')).toBe(true);
    expect(m('a**b', 'axxb')).toBe(true);
  });
  it('sets and ranges', () => {
    expect(m('[A-D]##.@', 'B12.x')).toBe(true);
    expect(m('[A-D]##.@', 'E12.x')).toBe(false);
    expect(m('[XYZ]', 'Y')).toBe(true);
    expect(m('[XYZ]', 'W')).toBe(false);
    expect(m('[a-c-]', '-')).toBe(true);
    expect(m('[A-C]*', 'Cat')).toBe(true);
  });
  it('is case blind unless exact', () => {
    expect(m('d-###', 'D-101')).toBe(true);
    expect(m('d-###', 'D-101', true)).toBe(false);
    expect(m('[a-c]', 'B')).toBe(true);
    expect(m('[a-c]', 'B', true)).toBe(false);
    expect(m('D-###', 'D-101', true)).toBe(true);
  });
  it('backslash makes a sign literal', () => {
    expect(m('\\#\\*', '#*')).toBe(true);
    expect(m('\\#\\*', '1x')).toBe(false);
    expect(m('a\\?', 'a?')).toBe(true);
    expect(m('a\\?', 'ab')).toBe(false);
    expect(m('[\\]]', ']')).toBe(true);
    expect(m('\\\\', '\\')).toBe(true);
  });
  it('non-ASCII letters and characters', () => {
    expect(m('@@@', 'Ärö')).toBe(true);
    expect(m('?', '😀')).toBe(true);
  });
  it('bad patterns are faults, not exceptions', () => {
    for (const bad of ['[A-C', '[]', '[C-A]', 'abc\\', '[\\', 'x'.repeat(201)]) expect(isPatternFault(compilePattern(bad)), bad).toBe(true);
  });
  it('takes linear time on a long text and on a nasty pattern', () => {
    const text = 'a'.repeat(100_000);
    const t0 = Date.now();
    expect(m('*a*a*a*a*a*a*a*a*b', text)).toBe(false);
    expect(m('*a*a*a*a*a*a*a*a*a', text)).toBe(true);
    expect(m('a*' + 'a?'.repeat(40) + '*b', text)).toBe(false);
    expect(Date.now() - t0).toBeLessThan(5000);
  });
});

describe('matches: in scripts', () => {
  it('works in conditions, films and tasks', async () => {
    expect(await both('"D-101" matches "D-###"')).toBe(true);
    expect(await both('"D-1x" matches "D-###"')).toBe(false);
    expect(await both('"d-101" matches exactly "D-###"')).toBe(false);
    expect(await both('"D-101" matches exactly "D-###"')).toBe(true);
    expect(await both('not "D-101" matches "X*"')).toBe(true);
    expect(await both('"D-101" matches "D-###" and 1 < 2')).toBe(true);
    expect(await both('name matches "d*"', 'put "Door" into name\n')).toBe(true);
  });
  it('reads numbers as text and a pattern from a name', async () => {
    expect(await both('12 matches "##"')).toBe(true);
    expect(await both('"D-12" matches p', 'put "D-#" & "#" into p\n')).toBe(true);
  });
  it('reads the text of a property of a loop element', () => {
    const r = compileScript('repeat for each element in class IfcDoor\n  if the name of it matches "D-###" then caption "hit " & the name of it\nend repeat', MODEL);
    expect(r.errors.filter((e) => e.severity === 'error')).toEqual([]);
    expect(titles(r.score!)).toEqual(['hit D-101']);
  });
  it('repeat while takes it too', () => {
    const r = compileScript('put "a" into s\nrepeat while not s matches "aaa"\n  put s & "a" into s\nend repeat\ncaption s', MODEL);
    expect(titles(r.score!)).toEqual(['aaa']);
  });
  it('a bad literal pattern is a check-time error with a code, a hint and a place', () => {
    const e = errs('if "x" matches "[A-C" then caption "a"')[0]!;
    expect(e.code).toBe('pattern.bad');
    expect(e.message).toContain('never closed');
    expect(e.hint).toBeTruthy();
    expect(e.line).toBe(1);
    expect(e.col).toBe(16);
    expect(code('if "x" matches "[]" then caption "a"')).toBe('pattern.bad');
    expect(code('if "x" matches "ab\\" then caption "a"')).toBe('pattern.bad');
  });
  it('a bad pattern from a name is a run-time error', async () => {
    expect(code('put "[A" into p\nif "x" matches p then caption "a"')).toBe('pattern.bad');
    const logs: string[] = [];
    const io: TaskIo = { runOp: async () => ({ ok: true, value: {} }), say: (l) => logs.push(l), sleep: async () => {}, now: () => 0, signal: new AbortController().signal };
    const r = await runTask('script task\nput "[A" into p\ntry\n  if "x" matches p then log "yes"\ncatch e\n  log the code of e\nend try', MODEL, io);
    expect(r.ok).toBe(true);
    expect(logs).toContain('pattern.bad');
  });
  it('two comparisons in a row, and a missing pattern, are errors', () => {
    expect(errs('if "a" matches "a" = 1 then caption "x"').length).toBe(1);
    expect(errs('if "a" matches then caption "x"').length).toBe(1);
  });
  it('highlight and grammar: the word is a condition word', () => {
    const hl = highlightLine('if name matches exactly "D-###" then');
    expect(hl.map((p) => p.text).join('')).toBe('if name matches exactly "D-###" then');
  });
});

describe('units: the lexer and the parser', () => {
  it('reads every unit glued to a number', () => {
    for (const [txt, key] of [['2m', 'length'], ['900mm', 'length'], ['90cm', 'length'], ['12m2', 'quantity'], ['12m²', 'quantity'], ['0.5m3', 'quantity'], ['0.5m³', 'quantity'], ['30kg', 'quantity']] as const) {
      const t = lexLine(`put ${txt} into x`, 1);
      expect(Array.isArray(t), txt).toBe(true);
      const n = (t as Array<{ type: string; length?: string; quantity?: string }>)[1]!;
      expect(n.type).toBe('number');
      expect(n[key], txt).toBeTruthy();
    }
  });
  it('time units and plain numbers are untouched', () => {
    const t = lexLine('wait 2s 3min 2seconds 5', 1) as Array<{ unit?: string; length?: unknown; quantity?: unknown }>;
    expect(t.slice(1).map((x) => x.unit)).toEqual(['s', 'min', 's', undefined]);
    expect(t.every((x) => !x.length && !x.quantity)).toBe(true);
  });
});

describe('units: values in SI', () => {
  const put = async (expr: string): Promise<number> => {
    const f = compileScript(`put ${expr} into v\ncaption v`, MODEL);
    expect(f.errors.filter((e) => e.severity === 'error'), expr).toEqual([]);
    const logs: string[] = [];
    const io: TaskIo = { runOp: async () => ({ ok: true, value: {} }), say: (l) => logs.push(l), sleep: async () => {}, now: () => 0, signal: new AbortController().signal };
    const r = await runTask(`script task\nput ${expr} into v\nlog v`, MODEL, io);
    expect(r.ok, expr).toBe(true);
    expect(Number(logs[0]), `task: ${expr}`).toBe(Number(titles(f.score!)[0]));
    return Number(titles(f.score!)[0]);
  };
  it('each unit becomes an SI number', async () => {
    expect(await put('2.1 m')).toBe(2.1);
    expect(await put('900 mm')).toBe(0.9);
    expect(await put('90 cm')).toBe(0.9);
    expect(await put('12 m2')).toBe(12);
    expect(await put('12 m²')).toBe(12);
    expect(await put('0.5 m3')).toBe(0.5);
    expect(await put('0.5 m³')).toBe(0.5);
    expect(await put('30 kg')).toBe(30);
    expect(await put('2 metres')).toBe(2);
    expect(await put('2 meters')).toBe(2);
    expect(await put('900mm')).toBe(0.9);
    expect(await put('2m')).toBe(2);
    expect(await put('30kg')).toBe(30);
    expect(await put('12m2')).toBe(12);
    expect(await put('-900 mm')).toBe(-0.9);
    expect(await put('2 m + 50 cm')).toBe(2.5);
    expect(await put('2 m * 3')).toBe(6);
    expect(await put('(900 + 100) * 1 mm')).toBe(1);
  });
  it('compares in SI, with units and with bare numbers', async () => {
    expect(await both('900 mm = 0.9')).toBe(true);
    expect(await both('900 mm = 90 cm')).toBe(true);
    expect(await both('2.1 m >= 900 mm')).toBe(true);
    expect(await both('899 mm >= 900 mm')).toBe(false);
    expect(await both('property "Qto.Width" of "d1" >= 900 mm')).toBe(true);
    expect(await both('property "Qto.Width" of "d2" >= 900 mm')).toBe(false);
    expect(await both('12 m2 > 11 m2')).toBe(true);
    expect(await both('0.5 m3 < 600 kg / 1000')).toBe(true);
    expect(await both('30 kg is 30 kg')).toBe(true);
    expect(await both('30 kg is not 31 kg')).toBe(true);
    expect(await both('30 kg is not 30 kg')).toBe(false);
  });
  it('in <unit> converts a number', async () => {
    expect(await put('2.1 m in mm')).toBe(2100);
    expect(await put('0.9 in cm')).toBe(90);
    expect(await put('900 mm in m')).toBe(0.9);
    expect(await put('12 m2 in m2')).toBe(12);
    expect(await put('2 m + 50 cm in mm')).toBe(2500);
    expect(await put('5 in kg')).toBe(5);
    expect(await both('0.9 in mm = 900')).toBe(true);
    expect(await both('"x" & (0.9 in mm) = "x900"')).toBe(true);
    expect(await both('property "Qto.Width" of "d1" in mm = 900')).toBe(true);
  });
  it('different kinds in one comparison, sum or conversion are check-time errors', () => {
    for (const bad of ['2 m > 3 m2', '2 m = 30 kg', '12 m2 <= 1 m3', '2 m + 3 m2 > 1', 'put 2 m - 1 kg into x', '2 m in kg > 1', '-2 m > 1 m2', '(2 m + 1 m) < 1 m3', '1 m2 is 1 m3']) {
      expect(code(bad.startsWith('put') ? bad : `if ${bad} then caption "a"`), bad).toBe('unit.kind-mismatch');
    }
    const e = errs('if 2 m > 3 m2 then caption "a"')[0]!;
    expect(e.message).toBe('A length cannot be compared with an area.');
    expect(e.hint).toBeTruthy();
    expect(e.line).toBe(1);
  });
  it('same kind and units against bare or unknown values make no error (kinds are only known from the text)', () => {
    for (const ok of ['2 m > 3 mm', '2 m > 3', 'property "Qto.Width" of "d1" > 3 m2', '2 m * 3 m > 1 m2', '12 m2 / 2 m < 1 m']) expect(errs(`if ${ok} then caption "a"`), ok).toEqual([]);
  });
  it('units do not read where a plain number or a distance stands', () => {
    expect(code('wait 2 m')).toBeDefined();
    expect(code('wait 2kg')).toBeDefined();
    expect(code('put 12m2 into x')).toBeUndefined();
    expect(code('wait 2kg')).toBe('unit.not-here');
  });
});

describe('units: nothing else breaks', () => {
  it('distances of the element relations still read', () => {
    for (const src of ['select class IfcDoor within 1 m of class IfcWall', 'select class IfcDoor within 20 cm of class IfcWall', 'select class IfcDoor within 20mm of class IfcWall', 'select class IfcDoor within 0.5 metres of class IfcWall']) {
      expect(parseScript(src).errors, src).toEqual([]);
    }
    const r = parseScript('select class IfcDoor within 1 m of class IfcWall');
    expect(JSON.stringify(r.program.body)).toContain('"unit":"m"');
  });
  it('seconds and minutes still read', () => {
    const r = compileScript('wait 2s\nwait 2 seconds\nwait 1 minute\nwait 1min', MODEL);
    expect(r.errors.filter((e) => e.severity === 'error')).toEqual([]);
    expect(r.score!.duration).toBeCloseTo(2 + 2 + 60 + 60, 5);
  });
  it('is in, repeat for each x in, the number of items in, the count of elements in still read', () => {
    expect(compileScript('if "a" is in "abc" then caption "yes"', MODEL).errors).toEqual([]);
    const r = compileScript('put "a,b,c" into list\nrepeat for each item x in list\n  caption x\nend repeat\ncaption the number of items in list\nif the count of elements in class IfcDoor = 2 then caption "doors"', MODEL);
    expect(r.errors.filter((e) => e.severity === 'error')).toEqual([]);
    expect(titles(r.score!)).toEqual(['a', 'b', 'c', '3', 'doors']);
  });
  it('a name called m or kg still works as a name', () => {
    const r = compileScript('put 5 into m\nput 6 into kg\ncaption m & kg', MODEL);
    expect(r.errors.filter((e) => e.severity === 'error')).toEqual([]);
    expect(titles(r.score!)).toEqual(['56']);
  });
});

describe('fire ratings', () => {
  it('reads the forms', () => {
    const r = (v: string | number) => readRating(v);
    expect(r('EI 60')).toEqual({ minutes: 60, letters: 'EI', plain: false });
    expect(r('REI 90')).toEqual({ minutes: 90, letters: 'EIR', plain: false });
    expect(r('E 30')).toEqual({ minutes: 30, letters: 'E', plain: false });
    expect(r('F60')).toEqual({ minutes: 60, letters: 'F', plain: false });
    expect(r('F 60')).toEqual({ minutes: 60, letters: 'F', plain: false });
    expect(r('EI60')).toEqual({ minutes: 60, letters: 'EI', plain: false });
    expect(r('ei-60')).toEqual({ minutes: 60, letters: 'EI', plain: false });
    expect(r('REI 60 min')?.minutes).toBe(60);
    expect(r('60 min')).toEqual({ minutes: 60, letters: '', plain: false });
    expect(r('60min')?.minutes).toBe(60);
    expect(r('1 h')).toEqual({ minutes: 60, letters: '', plain: false });
    expect(r('1 hr')?.minutes).toBe(60);
    expect(r('2 HR')?.minutes).toBe(120);
    expect(r('1.5 hours')?.minutes).toBe(90);
    expect(r('60')).toEqual({ minutes: 60, letters: '', plain: true });
    expect(r(60)).toEqual({ minutes: 60, letters: '', plain: true });
  });
  it('does not read other text', () => {
    for (const t of ['', 'n/a', 'Level 2', 'Wall', 'EI', '60 EI', 'EI 60 90', 'ABC 60', 'EI x', 'REIWS-MCF 60', '-5', 'true']) expect(readRating(t), t).toBeNull();
    expect(readRating(true)).toBeNull();
    expect(readRating(-1)).toBeNull();
  });
  it('compares by minutes with the letters rule', () => {
    expect(compareRatings('REI 60', 'EI 60', '>=')).toBe(true);
    expect(compareRatings('E 60', 'EI 60', '>=')).toBe(false);
    expect(compareRatings('REI 90', 'EI 60', '>')).toBe(true);
    expect(compareRatings('EI 90', 'EI 60', '>')).toBe(true);
    expect(compareRatings('EI 60', 'EI 60', '>')).toBe(false);
    expect(compareRatings('E 120', 'EI 60', '>')).toBe(false);
    expect(compareRatings('EI 30', 'EI 60', '<')).toBe(true);
    expect(compareRatings('EI 30', 'REI 60', '<=')).toBe(true);
    expect(compareRatings('REI 30', 'E 60', '<=')).toBe(false);
    expect(compareRatings('EI 60', 'EI60', '=')).toBe(true);
    expect(compareRatings('EI 60', 'REI 60', '=')).toBe(false);
    expect(compareRatings('EI 60', 'REI 60', '<>')).toBe(true);
    expect(compareRatings('1 h', '60 min', '=')).toBe(true);
    expect(compareRatings('2 HR', '90 min', '>')).toBe(true);
    expect(compareRatings('F 90', 'F60', '>=')).toBe(true);
  });
  it('a plain number is minutes next to a rating with letters or a unit, and a number compare next to another plain number', () => {
    expect(compareRatings('EI 60', 60, '=')).toBe(true);
    expect(compareRatings('EI 90', 60, '>=')).toBe(true);
    expect(compareRatings(30, 'EI 60', '<')).toBe(true);
    expect(compareRatings('60', '60 min', '=')).toBe(true);
    expect(compareRatings(60, 60, '=')).toBeUndefined();
    expect(compareRatings('60', '90', '<')).toBeUndefined();
    expect(compareRatings('EI 60', 'Wall', '=')).toBeUndefined();
  });
  it('works in conditions, with property values, in films and tasks', async () => {
    expect(await both('property "Pset.Rating" of "d1" >= "EI 60"')).toBe(true);
    expect(await both('property "Pset.Rating" of "d2" >= "EI 60"')).toBe(false);
    expect(await both('property "Pset.Rating" of "w1" >= "EI 60"')).toBe(true);
    expect(await both('property "Pset.Rating" of "w1" > property "Pset.Rating" of "d1"')).toBe(true);
    expect(await both('property "Pset.Rating" of "d1" is "1 h"')).toBe(false);
    expect(await both('property "Pset.Rating" of "d1" = "EI60"')).toBe(true);
    expect(await both('property "Pset.Rating" of "d1" is not "EI 90"')).toBe(true);
    expect(await both('property "Pset.Rating" of "d1" < "2 HR"')).toBe(false);
    expect(await both('"EI 60" < "2 HR"')).toBe(false); // the class EI is not in a plain duration
    expect(await both('"60 min" < "2 HR"')).toBe(true);
    expect(await both('"EI 60" >= 60')).toBe(true);
    expect(await both('"EI 60" is one of "REI 60", "EI 60"')).toBe(true);
  });
  it('a plain 60 against 60 stays a number compare; other text compares as before', async () => {
    expect(await both('60 = 60')).toBe(true);
    expect(await both('"60" < "9"')).toBe(false); // natural order of text, as before
    expect(await both('"Level 2" < "Level 10"')).toBe(true);
    expect(await both('"n/a" = "N/A"')).toBe(true);
    expect(await both('"EI 60" >= "Wall"')).toBe(false);
  });
  it('the minutes of a rating, empty when it is none', async () => {
    const m = async (v: string): Promise<string> => {
      const f = compileScript(`caption the minutes of ${v}`, MODEL);
      expect(f.errors.filter((e) => e.severity === 'error'), v).toEqual([]);
      const logs: string[] = [];
      const io: TaskIo = { runOp: async () => ({ ok: true, value: {} }), say: (l) => logs.push(l), sleep: async () => {}, now: () => 0, signal: new AbortController().signal };
      await runTask(`script task\nlog the minutes of ${v}`, MODEL, io);
      expect(logs[0] ?? '').toBe(titles(f.score!)[0] ?? '');
      return titles(f.score!)[0] ?? '';
    };
    expect(await m('"EI 60"')).toBe('60');
    expect(await m('"1 h"')).toBe('60');
    expect(await m('"2 HR"')).toBe('120');
    expect(await m('"1.5 h"')).toBe('90');
    expect(await m('"F60"')).toBe('60');
    expect(await m('"n/a"')).toBe('');
    expect(await m('""')).toBe('');
    expect(await m('property "Pset.Rating" of "w1"')).toBe('90');
    expect(await both('the minutes of "REI 90" >= 60')).toBe(true);
    expect(await both('the minutes of "n/a" is empty')).toBe(true);
  });
});

describe('`in <unit>` binds tighter than `&`', () => {
  it('"Width " & w in mm converts w, not the joined text; sums convert whole', async () => {
    const { runTask } = await import('../src/anim/script/task');
    let c = 0;
    const io = { async runOp() { return { ok: true, value: {} }; }, say() {}, sleep: async (ms: number) => { c += ms; }, now: () => c, signal: new AbortController().signal, async playLive() {} };
    const r = await runTask('script task\nput 0.9 into w\nput "Width " & w in mm & " mm" into s\nput 2.1 m + 50 cm in mm into t', {}, io as never);
    expect(r.ok, r.message).toBe(true);
    expect(r.vars?.get('s')).toBe('Width 900 mm');
    expect(r.vars?.get('t')).toBe(2600);
  });
});

describe('units in text values (log, captions)', () => {
  it('log "…" & 2.1 m + 50 cm in mm works, and a caption takes a unit too', async () => {
    const { runTask } = await import('../src/anim/script/task');
    const { compileScript } = await import('../src/anim/script/compiler');
    const said: string[] = [];
    let c = 0;
    const io = { async runOp() { return { ok: true, value: {} }; }, say: (l: string) => said.push(l), sleep: async (ms: number) => { c += ms; }, now: () => c, signal: new AbortController().signal, async playLive() {} };
    const r = await runTask('script task\nput 0.9 into w\nlog "sum " & 2.1 m + 50 cm in mm & ", w " & w in mm', {}, io as never);
    expect(r.ok, r.message).toBe(true);
    expect(said.join('\n')).toContain('sum 2600, w 900');
    expect(compileScript('caption "Door " & 0.9 in mm & " mm"').errors.filter((e) => e.severity === 'error')).toEqual([]);
  });
});

describe('fire ratings with EN 13501-2 suffixes', () => {
  it('reads the class, the minutes and ignores the suffix', () => {
    expect(readRating('EI 30CS')).toMatchObject({ minutes: 30, letters: 'EI' });
    expect(readRating('EI 30-C')).toMatchObject({ minutes: 30, letters: 'EI' });
    expect(readRating('EI30-CS')).toMatchObject({ minutes: 30, letters: 'EI' });
    expect(readRating('EI2 30-Sa')).toMatchObject({ minutes: 30, letters: 'EI' });
    expect(readRating('EI 60 S200')).toMatchObject({ minutes: 60, letters: 'EI' });
    expect(readRating('EI 90-C5Sa')).toMatchObject({ minutes: 90, letters: 'EI' });
    expect(readRating('E 30 (o->i)')).toMatchObject({ minutes: 30, letters: 'E' });
    expect(readRating('EW 60')).toMatchObject({ minutes: 60, letters: 'EW' });
    expect(readRating('EI 30 something')).toBeNull();
  });
  it('compares by minutes, so EI 120 is above EI 60 (text would say otherwise)', () => {
    expect(compareRatings('EI 120-C', 'EI 60', '>')).toBe(true);
    expect(compareRatings('EI 30CS', 'EI 60', '<')).toBe(true);
    expect(compareRatings('EI2 60-Sa', 'EI 60', '>=')).toBe(true);
  });
});
