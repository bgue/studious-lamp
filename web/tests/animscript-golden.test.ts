// Golden scores (spec A.5 gate): every xrayanim block of the three script doc pages and every examples.ts entry compiles to the
// same Score JSON and the same formatted diagnostics as before the kernel piece. The goldens carry their own source text, so a
// docs edit does not move them. Regenerate on purpose only: UPDATE_GOLDEN=1 npx vitest run tests/animscript-golden.test.ts
import { readFileSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { compileScript } from '../src/anim/script/compiler';
import type { CompileOptions } from '../src/anim/script/compiler';
import { formatDiagnostic } from '../src/anim/script/diagnostics';
import { EXAMPLES } from '../src/anim/script/examples';
import { demoSource } from './issue-walk-helpers';
import { DOCS_PLANS } from './director-helpers';
import { WEB } from './revision-helpers';

const PAGES = ['docs-features/animation-script-grammar.md', 'docs-features/animation-script-guide.md', 'docs-features/animation-script.md'];
const FILE = resolve(WEB, 'tests/goldens/animscript-scores.json');
const read = (f: string): string => readFileSync(resolve(WEB, f), 'utf8');

const FAKE_MODEL: CompileOptions = {
  resolve: () => ['g1', 'g2', 'g3'],
  setNames: () => ['Pumps', 'Walls'],
  plans: DOCS_PLANS,
  elementField: (_g, f) => (f === 'name' ? 'Wall 1' : 'EI 60'),
  issues: demoSource().source,
  library: (n) => (n === 'Floor helpers' ? EXAMPLES.find((x) => x.library)!.library!.text : null),
};

interface Golden { id: string; code: string; score: unknown; diagnostics: string[] }

function compile(id: string, code: string): Golden {
  const r = compileScript(code, FAKE_MODEL);
  return { id, code, score: r.score ? JSON.parse(JSON.stringify(r.score)) : null, diagnostics: r.errors.map(formatDiagnostic) };
}

function collect(): Golden[] {
  const out: Golden[] = [];
  for (const page of PAGES) {
    let n = 0;
    for (const m of read(page).matchAll(/^```xrayanim\n([\s\S]*?)^```$/gm)) out.push(compile(`${page}#${n++}`, m[1]!));
  }
  for (const e of EXAMPLES) out.push(compile(`examples:${e.id}`, e.text));
  return out;
}

describe('golden scores', () => {
  if (process.env.UPDATE_GOLDEN) {
    it('writes the goldens', () => { writeFileSync(FILE, JSON.stringify(collect(), null, 1) + '\n'); });
    return;
  }
  const goldens = JSON.parse(readFileSync(FILE, 'utf8')) as Golden[];
  it('has goldens for the doc blocks and the examples', () => {
    expect(goldens.length).toBeGreaterThan(40);
    expect(goldens.filter((g) => g.id.startsWith('examples:')).length).toBe(EXAMPLES.length);
  });
  for (const g of goldens) {
    it(`${g.id} gives the recorded score`, () => {
      const now = compile(g.id, g.code);
      expect(now.diagnostics).toEqual(g.diagnostics);
      expect(now.score).toEqual(g.score);
    });
  }
});
