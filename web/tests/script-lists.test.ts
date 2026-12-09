// Lists and records in the script language: literals, access, change statements, functions, loops, in films and in tasks.
import { describe, expect, it } from 'vitest';
import { compileScript } from '../src/anim/script/compiler';
import type { CompileOptions, OpCatalog } from '../src/anim/script/compiler';
import { parseScript } from '../src/anim/script/parser';
import { runTask } from '../src/anim/script/task';
import type { TaskIo, TaskResult } from '../src/anim/script/task';
import type { OpOutcome, OpParams, OpSchema } from '../src/ops/types';

const any: OpSchema = { type: 'object', properties: { ids: { type: 'array', items: { type: 'integer' } }, fields: { type: 'object' }, name: { type: 'string' } }, additionalProperties: false };
const OPS: Record<string, { effect: string; surfaces: string[]; params: OpSchema }> = {
  'thing.bulk': { effect: 'write', surfaces: ['palette'], params: any },
  'thing.list': { effect: 'read', surfaces: ['script', 'mcp'], params: { type: 'object', properties: {}, additionalProperties: false } },
};
const catalog: OpCatalog = { get: (id) => OPS[id], list: () => Object.keys(OPS).map((id) => ({ id })) };

interface Run { r: TaskResult; logs: string[]; calls: Array<{ id: string; params: OpParams }> }
async function task(text: string, results: Record<string, OpOutcome> = {}): Promise<Run> {
  const logs: string[] = [];
  const calls: Run['calls'] = [];
  const ctl = new AbortController();
  const io: TaskIo = {
    async runOp(id, params) {
      calls.push({ id, params });
      return results[id] ?? { ok: true, value: { id, ...params } };
    },
    say: (l) => logs.push(l),
    sleep: async () => undefined,
    now: () => 0,
    signal: ctl.signal,
  };
  const r = await runTask(`script task\n${text}`, { ops: catalog, resolve: () => ['g1'], elementField: () => 'x' }, io);
  return { r, logs, calls };
}
/** The log lines of a task that is expected to finish. */
async function logs(text: string, results: Record<string, OpOutcome> = {}): Promise<string[]> {
  const { r, logs: l } = await task(text, results);
  expect(r.diagnostics.filter((d) => d.severity === 'error').map((d) => `${d.line}: ${d.message}`)).toEqual([]);
  expect(r.ok).toBe(true);
  return l.filter((x) => !x.includes(' refused'));
}
const err = (text: string, o: CompileOptions = {}): string[] => compileScript(`script task\n${text}`, o).errors.filter((e) => e.severity === 'error').map((e) => `${e.line}: ${e.message}`);
const warn = (text: string): string[] => compileScript(text, {}).errors.filter((e) => e.severity === 'warning').map((e) => `${e.line}: ${e.message}`);

describe('literals and display', () => {
  it('lists and records, nested, empty, with quoted keys', async () => {
    expect(await logs('log [1, "two", true]\nlog []\nlog {a: 1, "b c": [2, 3], d: {}}\nlog {}')).toEqual(['[1, two, true]', '[]', '{a: 1, b c: [2, 3], d: {}}', '{}']);
  });
  it('items are worked out: names, it, arithmetic', async () => {
    expect(await logs('put 4 into n\nput [n, n * 2, "n" & n] into L\nlog L\nask "q" default "x"\nlog [it]')).toEqual(['[4, 8, n4]', 'q -> x', '[x]']);
  });
  it('& shows a list as [a, b] and a record as {k: v}', async () => {
    expect(await logs('put {s: "Closed"} into r\nlog "r=" & r & " l=" & [1, 2]')).toEqual(['r={s: Closed} l=[1, 2]']);
  });
  it('a record with a field twice, a missing colon, an unclosed list are parse errors', () => {
    expect(err('log {a: 1, a: 2}')[0]).toMatch(/given twice/);
    expect(err('log {a 1}')[0]).toMatch(/Expected `:`/);
    expect(err('log [1, 2')[0]).toMatch(/Expected `,` or `\]`/);
    expect(err('log {1: 2}')[0]).toMatch(/Expected a field name/);
  });
});

describe('access', () => {
  it('item, from the end, ranges, first, last, count', async () => {
    const out = await logs('put ["a", "b", "c", "d"] into L\nlog item 2 of L\nlog item -1 of L\nlog items 2 to 3 of L\nlog items 3 to 9 of L\nlog the first of L & the last of L\nlog the number of items in L\nlog count(L)\nlog item 9 of L & "|"');
    expect(out).toEqual(['b', 'd', '[b, c]', '[c, d]', 'ad', '4', '4', '|']);
  });
  it('item of a text keeps its old meaning; a name with commas is safe in a list', async () => {
    expect(await logs('put "a, b, c" into t\nlog item 2 of t\nput ["Wall, north", "Slab"] into L\nlog item 1 of L\nlog the number of items in L')).toEqual(['b', 'Wall, north', '2']);
  });
  it('fields: the f of R, field k of R, has field, keys, values, dotted names', async () => {
    const out = await logs('put {status: "Open", n: 3, in: {deep: 7}} into R\nlog the status of R\nput "n" into k\nlog field k of R\nlog field "in.deep" of R\nput R has field "status" into h1\nput R has field "nope" into h2\nlog h1\nlog h2\nlog keys(R)\nlog values(R)\nlog the keys of R\nlog value "status" of R');
    expect(out).toEqual(['Open', '3', '7', 'true', 'false', '[status, n, in]', '[Open, 3, {deep: 7}]', '[status, n, in]', 'Open']);
  });
  it('a missing item or field is empty text; a film warns where it is knowable', () => {
    expect(warn('put [1] into L\nput item 3 of L into x\nput {a: 1} into R\nput the b of R into y')).toEqual([
      '2: The list has 1 item, so item 3 is empty text.',
      '4: The record has no field `b`, so this is empty text.',
    ]);
  });
  it('item 0 and an item that is not a number are errors', () => {
    expect(err('put [1] into L\nlog item 0 of L')[0]).toMatch(/there is no item 0/);
    expect(err('put [1] into L\nput "x" into p\nlog item p of L')[0]).toBe('4: The place of an item must be a whole number, and this is the text "x".');
    expect(err('put [1] into L\nlog item 1.5 of L')[0]).toMatch(/the number 1.5/);
  });
});

describe('changes copy: no aliasing', () => {
  it('put, append, prepend, insert, delete', async () => {
    const out = await logs('put [1, 2, 3] into L\nput L into M\nput 20 into item 2 of L\nappend 4 to L\nprepend 0 to L\ninsert 99 into L at 3\ndelete item -1 of L\nlog L\nlog M');
    expect(out).toEqual(['[0, 1, 99, 20, 3]', '[1, 2, 3]']);
  });
  it('records: put into the f of R, into field, delete field; nested places', async () => {
    const out = await logs('put {a: 1, ids: [1, 2]} into R\nput R into S\nput 5 into the a of R\nput "x" into field "b" of R\nappend 3 to the ids of R\nput 9 into item 1 of the ids of R\ndelete field "a" of R\nlog R\nlog S\ndelete item 2 of the ids of R\nlog R');
    expect(out).toEqual(['{ids: [9, 2, 3], b: x}', '{a: 1, ids: [1, 2]}', '{ids: [9, 3], b: x}']);
  });
  it('a list inside a list is not changed by a change of the copy', async () => {
    expect(await logs('put [[1], [2]] into L\nput item 1 of L into inner\nappend 5 to inner\nlog L\nlog inner')).toEqual(['[[1], [2]]', '[1, 5]']);
  });
  it('errors: out of range, wrong kind, unknown name', () => {
    expect(err('put [1] into L\nput 5 into item 3 of L')[0]).toMatch(/there is no item 3/);
    expect(err('put [1] into L\ndelete item 2 of L')[0]).toMatch(/there is no item 2/);
    expect(err('put "t" into x\nappend 1 to x')[0]).toBe('3: `x` is text, not a list.');
    expect(err('put [1] into x\nput 1 into the a of x')[0]).toBe('3: `x` is a list, not a record.');
    expect(err('append 1 to nothing')[0]).toMatch(/I do not know the name `nothing`/);
    expect(err('put [1] into L\ninsert 5 into L at 4')[0]).toMatch(/there is no item 4/);
  });
});

describe('tests and functions', () => {
  it('contains, is in, is not in', async () => {
    expect(await logs('put ["Wall", "Slab", 3] into L\nput L contains "wall" into a\nput "Door" is in L into b\nput "Door" is not in L into c\nput L contains 3 into d\nput L contains "3" into e\nlog a & b & c & d & e')).toEqual(['truefalsetruetruetrue']);
  });
  it('sort: text, numerically, descending, by a field', async () => {
    const out = await logs('put [10, 9, 100] into n\nlog sort n\nlog sort n descending\nput ["b", "a10", "a9"] into t\nlog sort t\nput [{n: "x", p: 2}, {n: "y", p: 1}] into rows\nlog sort rows by p\nlog sort rows by "p" descending\nput ["10", "9"] into s\nlog sort s numerically');
    expect(out).toEqual(['[9, 10, 100]', '[100, 10, 9]', '[a9, a10, b]', '[{n: y, p: 1}, {n: x, p: 2}]', '[{n: x, p: 2}, {n: y, p: 1}]', '[9, 10]']);
  });
  it('reverse, unique, join, split, sum, min, max, count, list, keys, values', async () => {
    const out = await logs('log reverse([1, 2, 3])\nlog unique(["a", "A", "b", "a"])\nlog join(["a", "b"], "-")\nlog join([1, 2])\nlog split("a,b,,c", ",")\nlog sum([1, 2.5])\nlog min([3, 1, 2]) & max([3, 1, 2])\nlog min(4, 2)\nlog count([])\nlog list(1, "x")\nlog keys({a: 1})\nlog values({a: 1})');
    expect(out).toEqual(['[3, 2, 1]', '[a, b]', 'a-b', '1, 2', '[a, b, , c]', '3.5', '13', '2', '0', '[1, x]', '[a]', '[1]']);
  });
  it('json and fromJson round trip', async () => {
    const out = await logs('put {a: [1, "x"], b: true} into R\nput json(R) into t\nlog t\nput fromJson(t) into R2\nput R2 = R into same\nlog same\nlog the a of R2');
    expect(out).toEqual(['{"a":[1,"x"],"b":true}', 'true', '[1, x]']);
    expect(err('put fromJson("{no") into x')[0]).toMatch(/is not JSON text/);
  });
  it('a list where a number goes is an error with a clear message', () => {
    expect(err('put [1, 2] into L\nput L + 1 into x')).toEqual(['3: `L` is a list, not a number.']);
    expect(err('wait [1]')[0]).toBe('2: This is a list, not a number.');
    expect(err('put {a: 1} into R\nif R then\nlog 1\nend if')[0]).toBe('3: This is a record, not a yes/no condition.');
    expect(err('log sum(["a"])')[0]).toMatch(/is not a number/);
    expect(err('log join("x")')[0]).toMatch(/`join` needs a list, and this is text/);
  });
  it('lists compare with = and <> only', async () => {
    expect(await logs('put [1, "A"] = [1, "a"] into a\nput [1] <> [2] into b\nlog a\nlog b')).toEqual(['true', 'true']);
    expect(err('put [1] < [2] into x')[0]).toMatch(/can only be compared with = and <>/);
  });
  it('functions can take and give lists', async () => {
    expect(await logs('function twice l\n  return join(l, "") & join(l, "")\nend twice\nlog twice(["a", "b"])')).toEqual(['abab']);
  });
});

describe('loops', () => {
  it('repeat for each v in L, with index; k, v in R; k, v in a list', async () => {
    const out = await logs('repeat for each v in ["a", "b"]\n  log index & v\nend repeat\nrepeat for each k, v in {x: 1, y: 2}\n  log k & "=" & v\nend repeat\nrepeat for each i, v in ["p"]\n  log i & v\nend repeat');
    expect(out).toEqual(['1a', '2b', 'x=1', 'y=2', '1p']);
  });
  it('the old text loops stay; a text is not a list for the new loop', async () => {
    expect(await logs('repeat for each item v in "a, b"\n  log v\nend repeat')).toEqual(['a', 'b']);
    expect(err('repeat for each v in "a, b"\n  log v\nend repeat')[0]).toMatch(/`repeat for each` needs a list or a record, and this is text/);
  });
  it('records of records: the f of v', async () => {
    expect(await logs('put [{n: "A", p: 2}, {n: "B", p: 1}] into rows\nrepeat for each v in sort rows by p\n  log the n of v\nend repeat')).toEqual(['B', 'A']);
  });
  it('a film unrolls it at compile time', () => {
    const r = compileScript('put [1, 2, 3] into L\nrepeat for each v in L\n  wait v seconds\nend repeat');
    expect(r.errors).toEqual([]);
    expect(r.score!.duration).toBe(6);
  });
  it('exit and next repeat work', async () => {
    expect(await logs('repeat for each v in [1, 2, 3, 4]\n  if v = 2 then next repeat\n  if v = 4 then exit repeat\n  log v\nend repeat')).toEqual(['1', '3']);
  });
});

describe('limits', () => {
  it('a list holds at most 10 000 items: split, list literal growth and append all say so on their line', () => {
    const grow = 'put "1," into t\nrepeat 14 times\n  put t & t into t\nend repeat\n';
    expect(err(`${grow}put split(t, ",") into big`)[0]).toMatch(/^6: A list can hold at most 10000 items \(this one has 16385\)/);
    const near = 'put "1," into t\nrepeat 13 times\n  put t & t into t\nend repeat\nput split(t, ",") into L\n';
    expect(err(`${near}append 1 to L`)).toEqual([]);
  });
  it('append stops at the limit', () => {
    const src = 'put "1," into t\nrepeat 13 times\n  put t & t into t\nend repeat\nput split(t, ",") into L\nrepeat 2000 times\n  append 1 to L\nend repeat';
    const errs = compileScript(`script task\n${src}`, { }).errors.filter((e) => e.severity === 'error');
    expect(errs.length).toBeGreaterThan(0);
  });
  it('nesting is 16 deep', () => {
    expect(err(`put ${'['.repeat(17)}${']'.repeat(17)} into x`)[0]).toMatch(/^2: Lists and records can be nested at most 16 deep/);
    expect(err(`put ${'['.repeat(16)}${']'.repeat(16)} into x`)).toEqual([]);
  });
  it('a record holds at most 1 000 fields', () => {
    const rec = `{${Array.from({ length: 1001 }, (_, i) => `k${i}: ${i}`).join(', ')}}`;
    expect(err(`put ${rec} into R`)[0]).toMatch(/^2: A record can hold at most 1000 fields \(this one has 1001\)/);
  });
});

describe('operators', () => {
  it('the result is the real value: items, fields, count; and still text where text was used', async () => {
    const results: Record<string, OpOutcome> = { 'thing.list': { ok: true, value: { labels: ['a', 'b'], n: 2, rows: [{ id: 1 }, { id: 2 }] } } };
    const out = await logs('run thing.list into r\nlog item 2 of the labels of r\nlog the number of items in the labels of r\nlog the n of the result\nlog the first of the rows of r\nlog r\nlog line 1 of the result\nput the result contains "labels" into has\nlog has\nlog keys(r)', results);
    expect(out).toEqual(['b', '2', '2', '{id: 1}', 'labels: ["a","b"]\nn: 2\nrows: [{"id":1},{"id":2}]', 'labels: ["a","b"]', 'true', '[labels, n, rows]']);
  });
  it('a list result works as a list and as text', async () => {
    const results: Record<string, OpOutcome> = { 'thing.list': { ok: true, value: ['x', 'y', 'z'] } };
    expect(await logs('run thing.list\nlog the result\nlog item -1 of the result\nlog line 2 of the result\nlog the number of lines in the result\nlog the number of items in the result\nrepeat for each v in the result\n  log v\nend repeat', results)).toEqual(['x\ny\nz', 'z', 'y', '3', '3', 'x', 'y', 'z']);
  });
  it('parameters take lists and records directly; text forms keep working', async () => {
    const { calls } = await task('put 14 into b\nrun thing.bulk(ids = [12, b], fields = {status: "Closed", n: [1]})\nrun thing.bulk(ids = "12, 14", fields = "status: Closed")');
    expect(calls[0]!.params).toEqual({ ids: [12, 14], fields: { status: 'Closed', n: [1] } });
    expect(calls[1]!.params).toEqual({ ids: [12, 14], fields: { status: 'Closed' } });
  });
  it('a result over a limit stays text', async () => {
    const big = Array.from({ length: 10_001 }, (_, i) => i);
    const out = await logs('run thing.list\nlog the number of lines in the result', { 'thing.list': { ok: true, value: big } });
    expect(out).toEqual(['10001']);
  });
  it('films: run parameters take lists and records', () => {
    const r = compileScript('run thing.bulk(ids = [1, 2], fields = {status: "Closed"})', { ops: { get: (id: string) => ({ ...OPS[id]!, effect: 'read', surfaces: ['script'] }), list: () => [] } as never });
    expect(r.errors).toEqual([]);
    expect(r.score!.cues[0]).toMatchObject({ kind: 'op', params: { ids: [1, 2], fields: { status: 'Closed' } } });
  });
});

describe('parser', () => {
  it('keeps names that look like the new words as variables when there is no statement', () => {
    expect(parseScript('put 1 into first\nput 2 into last\nlog first & last').errors).toEqual([]);
  });
  it('items, values and keys are still ordinary names', async () => {
    expect(await logs('put [3, 1] into items\nput sort items into sorted\nlog sorted')).toEqual(['[1, 3]']);
  });
});
