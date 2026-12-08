// The animation script docs: the formal grammar and the coordinator guide. Every ```xrayanim block of the two pages must
// compile with the real compiler, every keyword of the language must appear in the grammar, and the limits table must
// state the values the code uses.
import { readFileSync } from 'node:fs';
import { demoSource } from './issue-walk-helpers';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { compileScript, LIMITS, RESERVED, LABEL_FIELDS } from '../src/anim/script/compiler';
import { GROUP_ALIASES } from '../src/query/aggregate';
import { parseQuery } from '../src/query/parser';
import { lexLine } from '../src/anim/script/lexer';
import { ebnfBlocks, readRules, termsOf } from './ebnf-helpers';
import type { CompileOptions } from '../src/anim/script/compiler';
import { STATEMENT_WORDS, MODE_WORDS, MAX_NESTING, STOP_WORDS } from '../src/anim/script/parser';
import { MAX_SOURCE_CHARS, MAX_SOURCE_LINES } from '../src/anim/script/lexer';
import { KEYWORDS as QUERY_KEYWORDS } from '../src/query/lexer';
import { WEB } from './revision-helpers';
import { DOCS_PLANS } from './director-helpers';
import { EXAMPLES } from '../src/anim/script/examples';

const GRAMMAR = 'docs-features/animation-script-grammar.md';
const GUIDE = 'docs-features/animation-script-guide.md';
const read = (f: string): string => readFileSync(resolve(WEB, f), 'utf8');

/** The fenced blocks marked xrayanim of a page, with the line they start on. */
function xrayBlocks(text: string): Array<{ code: string; line: number }> {
  const out: Array<{ code: string; line: number }> = [];
  const re = /^```xrayanim\n([\s\S]*?)^```$/gm;
  for (const m of text.matchAll(re)) {
    const line = text.slice(0, m.index).split('\n').length;
    out.push({ code: m[1]!, line });
  }
  return out;
}

/** The fenced blocks of language ebnf of a page. */
function ebnfText(text: string): string {
  return [...text.matchAll(/^```ebnf\n([\s\S]*?)^```$/gm)].map((m) => m[1]).join('\n');
}

// Example compile options: a fake model with three elements and two selection sets. Without a model `repeat for each`
// cannot run, so the examples are compiled against these names. Setting paths are not checked (a warning, not an error).
const FAKE_MODEL: CompileOptions = {
  resolve: () => ['g1', 'g2', 'g3'],
  setNames: () => ['Pumps', 'Walls'],
  plans: DOCS_PLANS,
  elementField: (_g, f) => (f === 'name' ? 'Wall 1' : 'EI 60'),
  issues: demoSource().source,
  library: (n) => (n === 'Floor helpers' ? EXAMPLES.find((x) => x.library)!.library!.text : null),
};

describe('animation script docs: every example compiles', () => {
  for (const page of [GRAMMAR, GUIDE]) {
    it(`${page}: every xrayanim block compiles with zero errors`, () => {
      const blocks = xrayBlocks(read(page));
      expect(blocks.length, 'at least one example block').toBeGreaterThan(0);
      for (const b of blocks) {
        const r = compileScript(b.code, FAKE_MODEL);
        const errors = r.errors.filter((e) => e.severity === 'error');
        expect(errors, `${page} line ${b.line}:\n${b.code}`).toEqual([]);
        expect(r.score, `${page} line ${b.line}`).not.toBeNull();
      }
    });
  }

  it('the guide has between six and eight recipes, each a complete script', () => {
    const recipes = read(GUIDE).match(/^### 11\.\d+ .+$/gm) ?? [];
    expect(recipes.length).toBeGreaterThanOrEqual(6);
    expect(recipes.length).toBeLessThanOrEqual(8);
    expect(xrayBlocks(read(GUIDE)).length).toBeGreaterThanOrEqual(recipes.length + 3);
  });

  it('the first script of the guide is three lines of statements plus a comment', () => {
    const first = xrayBlocks(read(GUIDE))[0]!.code.split('\n').filter((l) => l.trim() !== '' && !l.trim().startsWith('--'));
    expect(first).toHaveLength(3);
  });
});

/** Words of the language that the grammar must show as quoted keywords. The statement, mode and criteria words come from the
 *  source; the others are the option, unit, element and loop words that the parser matches by name. */
const PARSER_WORDS = [
  'to', 'view', 'preset', 'over', 'ease', 'margin', 'fading', 'for', 'with', 'about', 'into', 'times', 'time', 'in', 'each',
  'linear', 'out', 'inout', 'inoutsine', 's', 'sec', 'secs', 'second', 'seconds', 'degree', 'degrees', 'deg',
  'where', 'class', 'classes', 'set', 'sets', 'the', 'selection', 'everything', 'it', 'elements', 'element', 'nothing', 'none',
  'index', 'true', 'false', 'on', 'off', 'yes', 'no', 'end', 'together',
  // 4D
  // decisions, loops, commands and playback
  'then', 'while', 'until', 'down', 'new', 'instantly', 'instant', 'issues', 'drawings', 'count', 'of', 'there', 'is', 'are', 'and', 'or', 'not',
  'date', 'milestone', 'around', 'storey', 'storeys', 'radial', 'box', 'by', 'from', 'active', 'completed', 'critical', 'planned', 'actual', 'variance',
];

describe('animation script grammar: keywords and limits', () => {
  const grammar = read(GRAMMAR);
  const ebnf = ebnfText(grammar);

  it('quotes every keyword of the language in an ebnf block', () => {
    const keywords = new Set<string>([...STATEMENT_WORDS, ...MODE_WORDS, ...QUERY_KEYWORDS.values(), ...PARSER_WORDS].map((w) => w.toLowerCase()));
    const missing = [...keywords].filter((w) => !new RegExp(`"${w}"`, 'i').test(ebnf));
    expect(missing).toEqual([]);
  });

  it('lists no stale keyword: each word of the explicit list is in the parser, lexer or compiler source', () => {
    const src = ['parser.ts', 'lexer.ts', 'compiler.ts'].map((f) => read(`src/anim/script/${f}`)).join('\n') + read('src/query/parser.ts');
    const query = new Set([...QUERY_KEYWORDS].map((w) => w.toLowerCase()));
    const stale = PARSER_WORDS.filter((w) => !query.has(w) && !src.includes(`'${w}'`));
    expect(stale).toEqual([]);
  });

  it('states the limits of the code', () => {
    // A value may be written with a space as thousands separator (20 000) or with none (20000).
    const values = [LIMITS.maxIterations, LIMITS.maxSteps, LIMITS.maxCues, LIMITS.maxDuration, MAX_SOURCE_CHARS, MAX_SOURCE_LINES, MAX_NESTING];
    for (const v of values) {
      const pattern = String(v).replace(/\B(?=(\d{3})+$)/g, '[ ,\u00a0]?');
      expect(new RegExp(pattern).test(grammar), String(v)).toBe(true);
    }
  });

  it('has the timing table and the criteria rules', () => {
    expect(grammar).toMatch(/Each statement starts when the one before it has ended/);
    expect(grammar).toMatch(/## 8\. Criteria/);
    expect(grammar).toMatch(/### 8\.1 Summaries/);
  });

  const rules = readRules(ebnf);
  const lower = (xs: Iterable<string>): string[] => [...xs].map((w) => w.toLowerCase()).sort();

  it('quotes numerically, and every reserved name and every stop word of the code', () => {
    const missing = ['numerically', ...RESERVED, ...STOP_WORDS].filter((w) => !new RegExp(`"${w}"`, 'i').test(ebnf));
    expect(missing).toEqual([]);
  });

  it('the ReservedName rule is the exported RESERVED set, no more and no less', () => {
    expect(lower(new Set(termsOf(rules, 'ReservedName')))).toEqual(lower(RESERVED));
  });

  it('the StopWord rule is the exported STOP_WORDS set', () => {
    expect(lower(termsOf(rules, 'StopWord'))).toEqual(lower(STOP_WORDS));
  });

  it('the GroupAlias rule lists the by-aliases of the summaries', () => {
    expect(lower(termsOf(rules, 'GroupAlias'))).toEqual(lower(Object.keys(GROUP_ALIASES)));
  });

  it('the label fields of the compiler are in the Field comment and in the reference', () => {
    const field = grammar.split('\n').find((l) => l.startsWith('Field '))!;
    const ref = read('docs-features/animation-script.md');
    for (const f of LABEL_FIELDS) {
      expect(field, f).toContain(f);
      expect(ref, f).toContain(f);
    }
  });

  it('the reserved words that the code does not reserve are not listed', () => {
    const listed = new Set(termsOf(rules, 'ReservedName'));
    for (const w of ['default', 'contains', 'begins', 'ends']) expect(listed.has(w), w).toBe(false);
  });

  it('states that the criteria end at a tint colour, that there is no continuation line and that durations are seconds or minutes', () => {
    expect(ebnf).toMatch(/In a tint only: a tint colour/);
    expect(grammar).toMatch(/\*\*No line continuation\.\*\*/);
    expect(grammar).toMatch(/\*\*Durations are in seconds or minutes\.\*\*/);
    expect(grammar).toMatch(/`5--3`/);
  });
});

describe('animation script grammar: what the notes say is what the code does', () => {
  it('the query lexer takes an exponent and the script lexer does not', () => {
    expect(parseQuery('area > 1e3')).toMatchObject({ kind: 'cmp', right: { value: 1000 } });
    expect(parseQuery('area > 2.5E-2')).toMatchObject({ kind: 'cmp', right: { value: 0.025 } });
    const r = compileScript('select where area > 1e3', {});
    expect(r.errors.map((e) => e.message)).toEqual(['Unexpected `e3` right after the number 1.']);
    expect(read(GRAMMAR)).toMatch(/Exponent\s+::= \[eE\]/);
  });
  it('5--3 starts a comment, a glued ≠ is a lexical error, durations are seconds only', () => {
    expect((lexLine('wait 5--3', 1) as Array<{ text: string }>).map((t) => t.text)).toEqual(['wait', '5']);
    expect(compileScript('wait 3≠4', {}).errors[0]!.message).toBe('Unexpected `≠` right after the number 3.');
    expect(compileScript('wait 2x', {}).errors[0]!.message).toBe('Unexpected `x` right after the number 2.');
    expect(compileScript('wait 2minutes', {}).errors).toEqual([]);
    expect(compileScript('wait 2secs', {}).errors).toEqual([]);
    expect(compileScript('wait 1 \\\n 2', {}).errors.length).toBeGreaterThan(0);
  });
  it('U+2007 and U+202F are spaces', () => {
    for (const sp of ['\u00a0', '\u2007', '\u202f']) expect((lexLine(`wait${sp}2`, 1) as Array<{ text: string }>).map((t) => t.text), JSON.stringify(sp)).toEqual(['wait', '2']);
  });
  it('the error shown for 2x in the guide is the message of the code', () => {
    const lex = lexLine('wait 2x', 2);
    const e = lex as { message: string; col: number; hint?: string };
    const guide = read(GUIDE);
    expect(guide).toContain(`Line 2, column ${e.col}: ${e.message}`);
    expect(guide).toContain(`  -> ${e.hint}`);
  });
});

describe('the query pages say what the query code does', () => {
  const sets = read('docs-features/sets-query.md');
  const manual = read('../docs/manual/08-sets-and-queries.md');
  it('CONTAINS is documented in the grammar, the sets page and the manual, and the parser accepts it', () => {
    expect(parseQuery("name CONTAINS 'xd'")).toMatchObject({ kind: 'like', pattern: { value: '%xd%' } });
    for (const [name, text] of [['grammar', read(GRAMMAR)], ['sets-query.md', sets], ['manual 08', manual]] as const) expect(text, name).toMatch(/CONTAINS/);
  });
  it('the summaries are described: aliases, the (none) group, the leading ?, either order, not in scripts', () => {
    for (const [name, text] of [['sets-query.md', sets], ['manual 08', manual]] as const) {
      for (const a of Object.keys(GROUP_ALIASES)) expect(text, `${name}: ${a}`).toContain(`\`${a}\``);
      expect(text, name).toContain('(none)');
      expect(text, name).toMatch(/either order/);
      expect(text, name).toMatch(/`\?`|\? in front|\? \[|\[ \? \]/);
    }
    expect(sets).toMatch(/not available in animation scripts/);
    expect(manual).toMatch(/search bar only/);
  });
  it('the column resolution lists the aliases type and guid and the facet shortcuts', () => {
    for (const [name, text] of [['sets-query.md', sets], ['manual 08', manual]] as const) {
      expect(text, name).toMatch(/`type`/);
      expect(text, name).toMatch(/`guid`/);
      expect(text, name).toMatch(/`trade`/);
    }
    expect(sets).toMatch(/XR_Trade\.Code/);
    expect(sets).toMatch(/bare property name/i);
  });
});

describe('links and pointers', () => {
  it('the reference links both new pages', () => {
    const ref = read('docs-features/animation-script.md');
    expect(ref).toContain('animation-script-grammar.md');
    expect(ref).toContain('animation-script-guide.md');
  });
  it('the README names both pages in one line', () => {
    const lines = read('../README.md').split('\n').filter((l) => l.includes('animation-script-grammar.md') && l.includes('animation-script-guide.md'));
    expect(lines).toHaveLength(1);
  });
});
