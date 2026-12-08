// The technical trace of a diagnostic (ScriptDiagnostic.trace): phase, grammar rule path, found, expected, what the compiler was
// resolving, the excerpt with a caret, and the internal.error diagnostic for a bug. The rule names are checked against the grammar page.
import { readFileSync, readdirSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { compileScript } from '../src/anim/script/compiler';
import { diagnosticJson, formatDiagnostic, formatDiagnosticDetail, formatDiagnosticsText } from '../src/anim/script/diagnostics';
import type { ScriptDiagnostic } from '../src/anim/script/diagnostics';
import { BUILTIN_EXTENSIONS } from '../src/anim/script/ext';
import { withRegistry } from '../src/anim/script/ext/registry';
import { parseScript, TRACE_RULES } from '../src/anim/script/parser';
import { buildExcerpt } from '../src/anim/script/trace';
import { ebnfBlocks, readRules } from './ebnf-helpers';
import { WEB } from './revision-helpers';
import { TOY_BOOM, compileOn } from './scriptk-helpers';

const GRAMMAR = readFileSync(resolve(WEB, 'docs-features/animation-script-grammar.md'), 'utf8');
const NONTERMINALS = new Set(readRules(ebnfBlocks(GRAMMAR)).map((r) => r.name));

/** The golden cases of tests/animscript-errors (script and host), read here so the other test file is not run twice. */
const cases = (): Array<{ file: string; host: string; script: string }> =>
  readdirSync(resolve(WEB, 'tests/animscript-errors')).filter((f) => f.endsWith('.case')).sort().map((file) => {
    const parts = readFileSync(resolve(WEB, 'tests/animscript-errors', file), 'utf8').split(/^--- (script|host|expect)\n/m);
    const get = (k: string): string => (parts.indexOf(k) < 0 ? '' : parts[parts.indexOf(k) + 1]!.replace(/\n$/, ''));
    return { file, host: get('host').trim() || 'none', script: get('script') };
  });

const first = (ds: ScriptDiagnostic[]): ScriptDiagnostic => ds.find((d) => d.severity === 'error') ?? ds[0]!;

describe('trace: the rule names are nonterminals of the grammar', () => {
  it('every name the parser can put in a rule path is defined in animation-script-grammar.md', () => {
    const missing = [...TRACE_RULES].filter((r) => !NONTERMINALS.has(r));
    expect(missing).toEqual([]);
  });
  it('every rule path of every golden case and of a set of broken scripts uses only grammar names, outermost first', () => {
    const seen = new Set<string>();
    const scripts = [...cases().map((c) => ({ host: c.host, script: c.script })), ...BROKEN.map((script) => ({ host: 'none', script }))];
    for (const { host, script } of scripts) {
      for (const d of compileOn(host, script).errors) for (const r of d.trace?.rule ?? []) seen.add(r);
    }
    expect([...seen].filter((r) => !NONTERMINALS.has(r))).toEqual([]);
    expect(seen.has('Script') && seen.has('Statement') && seen.has('Elements')).toBe(true);
  });
  it('a rule path starts at Script and, for a statement, goes Script > Statement', () => {
    for (const script of BROKEN) {
      for (const d of parseScript(script).errors) {
        if (d.trace?.phase !== 'parse' || !d.trace.rule) continue;
        expect(d.trace.rule[0], script).toBe('Script');
      }
    }
  });
});

const BROKEN = [
  'fly to',
  'select class IfcPump withn storey "L1"',
  'wait',
  'wait 2x',
  'caption "abc',
  "caption 'abc'",
  'put 1 + into x',
  'repeat 2 times\n  wait 1',
  'end repeat',
  'tint class IfcWall',
  'orbit',
  'foo bar',
  'if 1 then',
  'put (1 into x',
  'repeat for each element in',
  'fly to where',
  'set x',
  'label class IfcWall with',
  'on go\n  wait 1',
  'show everything fading',
];

describe('trace: lex errors', () => {
  it('an unterminated string: phase lex, rule Script > Token > String, found end-of-line', () => {
    const d = first(parseScript('wait 1\ncaption "abc\nwait 2').errors);
    expect(d.trace?.phase).toBe('lex');
    expect(d.trace?.rule).toEqual(['Script', 'Token', 'String']);
    expect(d.trace?.found).toEqual({ kind: 'end-of-line', line: 2, col: 13 });
    expect(d.trace?.excerpt).toBe(['1 | wait 1', '2 | caption "abc', '  |         ^^^^', '3 | wait 2'].join('\n'));
  });
  it('a letter glued to a number: rule Script > Token > Number, found the character', () => {
    const d = first(parseScript('wait 2x').errors);
    expect(d.trace?.rule).toEqual(['Script', 'Token', 'Number']);
    expect(d.trace?.found).toEqual({ kind: 'character', text: 'x', line: 1, col: 7 });
  });
  it('an unexpected character: rule Script > Token', () => {
    const d = first(parseScript("fly to 'x'").errors);
    expect(d.trace?.phase).toBe('lex');
    expect(d.trace?.rule).toEqual(['Script', 'Token']);
    expect(d.trace?.found?.text).toBe("'");
  });
});

describe('trace: parse errors', () => {
  it('a misspelt relation: the path ends in Elements > Relation, found is the word, expected lists the relation words', () => {
    const d = first(parseScript('select class IfcPump withn storey "L1"').errors);
    expect(d.code).toBe('syntax.unexpected');
    expect(d.trace?.phase).toBe('parse');
    expect(d.trace?.rule).toEqual(['Script', 'Statement', 'Simple', 'SelectStmt', 'Elements', 'Relation']);
    expect(d.trace?.found).toEqual({ kind: 'word', text: 'withn', line: 1, col: 22 });
    expect(d.trace?.expected).toContain('within');
    expect(d.trace?.expected!.length).toBeLessThanOrEqual(8);
  });
  it('the line ends too soon: found end-of-input on the last line, the elements words are expected', () => {
    const d = first(parseScript('fly to').errors);
    expect(d.trace?.rule).toEqual(['Script', 'Statement', 'Simple', 'Fly', 'Elements']);
    expect(d.trace?.found).toEqual({ kind: 'end-of-input', line: 1, col: 7 });
    expect(d.trace?.expected).toContain('class');
  });
  it('end-of-line when more lines follow', () => {
    const d = first(parseScript('fly to\nwait 1').errors);
    expect(d.trace?.found?.kind).toBe('end-of-line');
  });
  it('a block that is not closed: the path runs through the block statement and its Script', () => {
    const d = first(parseScript('repeat 2 times\n  wait 1').errors);
    expect(d.trace?.rule).toEqual(['Script', 'Statement', 'Repeat', 'Script']);
  });
  it('a nested statement has the whole path: Script > Statement > Together > Script > Statement > Simple > Fly', () => {
    const d = first(parseScript('together\n  fly to\nend together').errors);
    expect(d.trace?.rule).toEqual(['Script', 'Statement', 'Together', 'Script', 'Statement', 'Simple', 'Fly', 'Elements']);
  });
  it('an expression: the path includes the expression rules', () => {
    const d = first(parseScript('put (1 + into x').errors);
    expect(d.trace?.rule?.slice(0, 4)).toEqual(['Script', 'Statement', 'Simple', 'Put']);
    expect(d.trace?.rule).toContain('Primary');
  });
  it('an Expected `word` message gives that word as expected', () => {
    const d = first(parseScript('fly x').errors);
    expect(d.message).toMatch(/Expected `to`/);
    expect(d.trace?.expected).toEqual(['to']);
  });
  it('the excerpt puts the caret under col..end and has no context for blank neighbours', () => {
    const d = first(parseScript('\nselect class IfcPump withn storey "L1"\n').errors);
    expect(d.trace?.excerpt).toBe(['2 | select class IfcPump withn storey "L1"', '  |                      ^^^^^'].join('\n'));
  });
});

describe('trace: compile errors', () => {
  it('an operator argument of the wrong type: the statement, the operator, the schema path and the keyword', () => {
    const d = first(compileOn('fzk-ops', 'run select.where(criteria = "x", n = "two")').errors);
    expect(d.code).toBe('op.param-type');
    expect(d.trace?.phase).toBe('compile');
    expect(d.trace?.stmt).toBe('run');
    expect(d.trace?.resolving).toEqual({ kind: 'operator', op: 'select.where', param: 'n', schema: '/properties/n', keyword: 'type' });
    expect(d.trace?.excerpt).toBe(['1 | run select.where(criteria = "x", n = "two")', '  |                                  ^^^^^^^^^'].join('\n'));
    expect(d.trace?.found).toBeUndefined();
  });
  it('an unknown operator parameter and a missing one name their keyword', () => {
    const u = first(compileOn('fzk-ops', 'run select.where(criteria = "x", nn = 3)').errors);
    expect(u.trace?.resolving).toMatchObject({ kind: 'operator', op: 'select.where', param: 'nn', schema: '/additionalProperties', keyword: 'additionalProperties' });
    const m = first(compileOn('fzk-ops', 'run select.where(n = 3)').errors);
    expect(m.trace?.resolving).toMatchObject({ kind: 'operator', schema: '/required', keyword: 'required' });
  });
  it('an unknown column: the namespace and the column', () => {
    const d = first(compileOn('fzk', 'select where fourd.percnt < 50').errors);
    expect(d.code).toBe('name.column-unknown');
    expect(d.trace?.resolving).toEqual({ kind: 'column', namespace: 'fourd', column: 'percnt' });
    expect(d.trace?.stmt).toBe('select');
  });
  it('an unknown field of a collection: the collection and the field', () => {
    const d = first(compileOn('toy', 'repeat for each clash in clashes where colour = "red"\n  wait 1\nend repeat').errors);
    expect(d.code).toBe('collection.field-unknown');
    expect(d.trace?.resolving).toMatchObject({ kind: 'collection', collection: 'clash', field: 'colour' });
  });
  it('an extension that is unavailable is a prepare-phase diagnostic', () => {
    const d = first(compileOn('toy-unavailable', 'repeat for each clash in clashes\n  wait 1\nend repeat').errors);
    expect(d.code).toBe('ext.unavailable');
    expect(d.trace?.phase).toBe('prepare');
    expect(d.trace?.resolving).toMatchObject({ kind: 'ext', ns: 'clash', reason: 'no model is open' });
  });
  it('a warning has a trace too', () => {
    const d = compileOn('empty', 'select class IfcBeam').errors[0]!;
    expect(d.severity).toBe('warning');
    expect(d.trace?.phase).toBe('compile');
    expect(d.trace?.stmt).toBe('select');
  });
  it('every diagnostic of every golden case has a trace with an excerpt whose caret lies on its line', () => {
    for (const c of cases()) {
      for (const d of compileOn(c.host, c.script).errors) {
        if (d.code === 'syntax.more-errors') continue;
        expect(d.trace, `${c.file} ${d.code}`).toBeDefined();
        expect(d.trace!.excerpt, `${c.file} ${d.code}`).toContain(`${d.line} | `);
        expect(d.trace!.excerpt, `${c.file} ${d.code}`).toMatch(/\^/);
      }
    }
  });
});

describe('trace: excerpt', () => {
  const src = ['alpha', 'beta line', 'gamma', '', 'delta'];
  it('shows a line before and after, with a gutter as wide as the largest number', () => {
    expect(buildExcerpt(['a', 'b', 'c', 'd', 'e', 'f', 'g', 'h', 'i', 'j', 'k'], 10, 1, 2)).toBe([' 9 | i', '10 | j', '   | ^', '11 | k'].join('\n'));
  });
  it('leaves out blank neighbours', () => {
    expect(buildExcerpt(src, 3, 2, 4)).toBe(['2 | beta line', '3 | gamma', '  |  ^^', ].join('\n'));
  });
  it('a caret one past the end of the line marks the end', () => {
    expect(buildExcerpt(['wait'], 1, 5, 6)).toBe(['1 | wait', '  |     ^'].join('\n'));
  });
  it('a long line is cut around the mark and the caret still lies under it', () => {
    const line = `${'x '.repeat(100)}BAD ${'y '.repeat(100)}`;
    const col = line.indexOf('BAD') + 1;
    const lines = buildExcerpt([line], 1, col, col + 3).split('\n');
    const caret = lines[1]!.indexOf('^');
    expect(lines[0]!.slice(caret, caret + 3)).toBe('BAD');
    expect(lines[0]!.length).toBeLessThan(140);
  });
  it('a line that is not in the source gives no excerpt', () => {
    expect(buildExcerpt(['a'], 5, 1, 2)).toBe('');
  });
});

// ---------------------------------------------------------------- internal errors

const BOOM = TOY_BOOM;
const run = (text: string, opts = {}) => withRegistry([...BUILTIN_EXTENSIONS, BOOM], () => compileScript(text, opts));

describe('internal errors', () => {
  it('a throwing compile function becomes internal.error with the JS error and a trimmed stack; the other lines still compile', () => {
    const r = run('wait 1\nexplode2\nfoo\nwait 1');
    const bug = r.errors.find((d) => d.code === 'internal.error')!;
    expect(bug.severity).toBe('error');
    expect(bug.line).toBe(2);
    expect(bug.message).toBe('Something went wrong inside the script compiler at line 2.');
    expect(bug.trace?.phase).toBe('compile');
    expect(bug.trace?.stmt).toBe('ext');
    expect(bug.trace?.internal?.name).toBe('TypeError');
    expect(bug.trace?.internal?.message).toBe('compile boom');
    const stack = bug.trace!.internal!.stack;
    expect(stack.length).toBeGreaterThan(0);
    for (const f of stack) expect(f).toMatch(/src\/anim\/script\/.+:\d+:\d+\)$/);
    expect(stack.join('\n')).not.toContain('node_modules');
    // `foo` on line 3 is a normal error: the compile went on
    expect(r.errors.some((d) => d.line === 3 && d.code !== 'internal.error')).toBe(true);
    expect(r.score).toBeNull();
  });
  it('a throwing parse function becomes an internal.error in the parse phase with the rule path', () => {
    const r = run('wait 1\nparseboom\nwait 1');
    const bug = r.errors.find((d) => d.code === 'internal.error')!;
    expect(bug.line).toBe(2);
    expect(bug.trace?.phase).toBe('parse');
    expect(bug.trace?.internal).toMatchObject({ name: 'RangeError', message: 'parse boom' });
    expect(bug.trace?.rule?.slice(0, 3)).toEqual(['Script', 'Statement', 'Simple']);
    expect(bug.trace?.excerpt).toContain('2 | parseboom');
  });
  it('it is never swallowed into a vague message: the detail block shows the error and its frames', () => {
    const bug = run('explode2').errors.find((d) => d.code === 'internal.error')!;
    const text = formatDiagnosticDetail(bug);
    expect(text).toContain('error[internal.error] line 1, col 1');
    expect(text).toContain('internal: TypeError: compile boom');
    expect(text).toMatch(/\n {2}at .*src\/anim\/script\//);
  });
});

// ---------------------------------------------------------------- formats

describe('formatDiagnostic stays one human line; the detail and JSON forms add the rest', () => {
  const d = first(parseScript('select class IfcPump withn storey "L1"').errors);
  it('formatDiagnostic is unchanged', () => {
    expect(formatDiagnostic(d)).toBe(`Line 1, column 22: ${d.message} ${d.hint}`);
    expect(formatDiagnostic(d)).not.toContain('\n');
  });
  it('the detail block has the code, the place, the excerpt, the rule, found, expected and the hint', () => {
    const lines = formatDiagnosticDetail(d).split('\n');
    expect(lines[0]).toBe('error[syntax.unexpected] line 1, col 22');
    expect(lines).toContain('rule: Script > Statement > Simple > SelectStmt > Elements > Relation');
    expect(lines).toContain('found: word "withn"');
    expect(lines.some((l) => /^expected: within \| /.test(l))).toBe(true);
    expect(lines.some((l) => l.startsWith('hint: '))).toBe(true);
  });
  it('a diagnostic without a trace still formats', () => {
    expect(formatDiagnosticDetail({ severity: 'warning', line: 0, col: 0, end: 1, message: 'x.', code: 'a.b' })).toBe('warning[a.b]');
  });
  it('diagnosticJson is the object, trace included, as plain JSON data', () => {
    const j = diagnosticJson(d);
    expect(j).toEqual(JSON.parse(JSON.stringify(d)));
    expect(j.trace?.rule?.[0]).toBe('Script');
    expect(j).not.toBe(d);
  });
  it('formatDiagnosticsText gives the human line and the block for each diagnostic', () => {
    const t = formatDiagnosticsText([d, d]);
    expect(t.split('\n\n')).toHaveLength(2);
    expect(t.startsWith('Line 1, column 22: ')).toBe(true);
  });
});

// ---------------------------------------------------------------- snapshots of the detail block

const SNAP: Array<{ title: string; host: string; script: string }> = [
  { title: 'lex: no closing quote', host: 'none', script: 'wait 1\ncaption "abc\nwait 2' },
  { title: 'lex: a letter after a number', host: 'none', script: 'fly to everything\nwait 2x' },
  { title: 'parse: a misspelt relation word', host: 'none', script: 'select class IfcPump withn storey "L1"' },
  { title: 'parse: the line ends too soon', host: 'none', script: 'wait 1\nfly to' },
  { title: 'parse: a word where `to` is expected', host: 'none', script: 'fly x everything' },
  { title: 'parse: a block that is never closed (context on both sides)', host: 'none', script: 'wait 1\nrepeat 2 times\n  wait 1\nwait 2' },
  { title: 'parse: an unknown statement', host: 'none', script: 'flyy to everything' },
  { title: 'compile: an operator argument of the wrong type', host: 'fzk-ops', script: 'run select.where(criteria = "x", n = "two")' },
  { title: 'compile: an unknown column', host: 'fzk', script: 'wait 1\nselect where fourd.percnt < 50\nwait 1' },
  { title: 'compile: a warning, nothing matches', host: 'empty', script: 'select class IfcBeam' },
];

describe('snapshots of formatDiagnosticDetail', () => {
  it('the representative errors give a stable block', async () => {
    const parts = SNAP.map((s) => {
      const d = first(compileOn(s.host, s.script).errors);
      return `### ${s.title}\n${s.script.replace(/^/gm, '    ')}\n---\n${formatDiagnosticDetail(d)}\n`;
    });
    await expect(parts.join('\n')).toMatchFileSnapshot('./animscript-errors/detail-blocks.txt');
  });
});

describe('the detail block is deterministic', () => {
  it('two compiles of the same script give the same blocks', () => {
    const a = compileOn('fzk', 'select where fourd.percnt < 50\nfly to').errors.map(formatDiagnosticDetail);
    const b = compileOn('fzk', 'select where fourd.percnt < 50\nfly to').errors.map(formatDiagnosticDetail);
    expect(a).toEqual(b);
    expect(readdirSync(resolve(WEB, 'tests/animscript-errors')).length).toBeGreaterThan(10);
  });
});
