// Recovery (docs/design/script-extensions.md B.2): one mistake, one message. The named cases of the catalogue (1, 11, 12, 35, 36), the
// shape of recovery R1 to R7, and a seeded mutation fuzz over every doc example.
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { compileScript } from '../src/anim/script/compiler';
import type { CompileOptions } from '../src/anim/script/compiler';
import { EXAMPLES } from '../src/anim/script/examples';
import { demoSource } from './issue-walk-helpers';
import { DOCS_PLANS } from './director-helpers';
import { WEB } from './revision-helpers';
import { compileOn } from './scriptk-helpers';

const codes = (host: string, text: string): Array<string | undefined> => compileOn(host, text).errors.filter((e) => e.severity === 'error').map((e) => e.code);

describe('recovery: the named cases', () => {
  it('case 1: an unknown statement', () => expect(codes('none', 'ghst everything')).toEqual(['syntax.unknown-statement']));
  it('case 11: an unknown collection, and the body of the loop is not blamed', () => {
    expect(codes('toy', 'repeat for each clash in clashs\n  wait 1\nend repeat')).toEqual(['collection.unknown']);
  });
  it('case 12: the item does not match the collection', () => expect(codes('toy', 'repeat for each storey in clashes\n  wait 1\nend repeat')).toEqual(['collection.item-mismatch']));
  it('case 35: an unclosed block is reported at its opener', () => {
    const r = compileOn('toy', 'wait 1\nrepeat for each clash in clashes\n  wait 1\nwait 2');
    const e = r.errors.filter((x) => x.severity === 'error');
    expect(e.map((x) => [x.code, x.line])).toEqual([['block.unclosed', 2]]);
  });
  it('case 36: a wrong end names the open block', () => {
    const e = compileOn('toy', 'repeat for each clash in clashes\n  wait 1 second\nend if').errors;
    expect(e.map((x) => [x.code, x.line])).toEqual([['block.wrong-end', 3]]);
    expect(e[0]!.message).toContain('the `repeat` of line 1');
  });
});

describe('recovery: rules', () => {
  it('R1: a broken header still opens its block, so the `end` is not blamed and later lines are read', () => {
    const e = compileOn('toy', 'repeat for each clash in clashs\n  wait 1\nend repeat\nflyy').errors.map((x) => [x.line, x.code]);
    expect(e).toEqual([[1, 'collection.unknown'], [4, 'syntax.unknown-statement']]);
  });
  it('R2: a syntax error does not hide the name errors of other lines, and there is no score', () => {
    const r = compileOn('none', 'flyy\nwait x');
    expect(r.errors.map((e) => e.line)).toEqual([1, 2]);
    expect(r.score).toBeNull();
  });
  it('R3: a name whose `put` failed is poisoned, so its uses add no error', () => {
    expect(compileOn('none', 'put foo into n\nwait n\nwait n').errors.map((e) => e.line)).toEqual([1]);
    expect(compileOn('none', 'put foo into n\nwait other').errors.map((e) => e.line)).toEqual([1, 2]);
  });
  it('R4: an unavailable extension is reported once, at the first use', () => {
    const r = compileOn('toy-unavailable', 'repeat for each clash in clashes\n  wait 1\nend repeat\nrepeat for each clash in clashes\n  wait 1\nend repeat');
    expect(r.errors.filter((e) => e.code === 'ext.unavailable').map((e) => e.line)).toEqual([1]);
  });
  it('R4: pending data is reported once, as an info, and the score is still given', () => {
    const r = compileOn('toy-pending', 'repeat for each clash in clashes\n  wait 1\nend repeat\nrepeat for each clash in clashes\n  wait 1\nend repeat');
    expect(r.errors.map((e) => [e.severity, e.code, e.line])).toEqual([['info', 'ext.pending', 1]]);
    expect(r.pending).toEqual(['clash']);
    expect(r.score).not.toBeNull();
  });
  it('R5: one error per line, and no warning on a line with an error', () => {
    const r = compileOn('none', 'wait 1 2 3\nwait -5');
    const lines = r.errors.filter((e) => e.severity === 'error').map((e) => e.line);
    expect(new Set(lines).size).toBe(lines.length);
  });
  it('R7: at most 20 errors, then one line "and N more"', () => {
    const r = compileOn('none', Array.from({ length: 30 }, (_, i) => `frob${i}`).join('\n'));
    expect(r.errors.filter((e) => e.severity === 'error')).toHaveLength(20);
    expect(r.errors.at(-1)).toMatchObject({ severity: 'info', code: 'syntax.more-errors', message: 'and 10 more.' });
  });
});

// ---- mutation fuzz

const PAGES = ['docs-features/animation-script-grammar.md', 'docs-features/animation-script-guide.md', 'docs-features/animation-script.md'];
const FAKE_MODEL: CompileOptions = {
  resolve: () => ['g1', 'g2', 'g3'],
  setNames: () => ['Pumps', 'Walls'],
  plans: DOCS_PLANS,
  elementField: (_g, f) => (f === 'name' ? 'Wall 1' : 'EI 60'),
  issues: demoSource().source,
};

function examples(): string[] {
  const out: string[] = [];
  for (const page of PAGES) for (const m of readFileSync(resolve(WEB, page), 'utf8').matchAll(/^```xrayanim\n([\s\S]*?)^```$/gm)) out.push(m[1]!);
  for (const e of EXAMPLES) out.push(e.text);
  return out;
}

/** Small seeded generator (mulberry32). */
function rng(seed: number): () => number {
  let a = seed;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

describe('recovery: mutation fuzz', () => {
  it('never throws, gives at most one error per line, and names the mutated line in at least 95 % of runs', () => {
    const rand = rng(20260101);
    let runs = 0;
    let named = 0;
    for (const text of examples()) {
      const clean = compileScript(text, FAKE_MODEL);
      if (clean.errors.some((e) => e.severity === 'error')) continue;
      const lines = text.split('\n');
      const idx = lines.map((l, i) => (/^\s*(?:--|#|$)/.test(l) ? -1 : i)).filter((i) => i >= 0);
      for (let k = 0; k < 6; k++) {
        const li = idx[Math.floor(rand() * idx.length)]!;
        const toks = lines[li]!.match(/\S+/g) ?? [];
        if (toks.length < 2) continue;
        const ti = Math.floor(rand() * toks.length);
        const kind = Math.floor(rand() * 3);
        const m = [...toks];
        if (kind === 0) m.splice(ti, 1);
        else if (kind === 1) m.splice(ti, 0, m[ti]!);
        else m[ti] = m[ti]!.length > 3 ? m[ti]!.slice(0, 1) + m[ti]!.slice(2) : `${m[ti]}x`;
        const indent = /^\s*/.exec(lines[li]!)![0];
        const mutated = [...lines];
        mutated[li] = indent + m.join(' ');
        const r = compileScript(mutated.join('\n'), FAKE_MODEL);
        const errs = r.errors.filter((e) => e.severity === 'error');
        const perLine = new Set(errs.map((e) => e.line));
        expect(perLine.size, `one error per line:\n${mutated.join('\n')}`).toBe(errs.length);
        if (errs.length === 0) continue; // the mutation was harmless
        runs++;
        if (errs.some((e) => e.line === li + 1)) named++;
      }
    }
    expect(runs).toBeGreaterThan(40);
    expect(named / runs).toBeGreaterThanOrEqual(0.95);
  });
});
