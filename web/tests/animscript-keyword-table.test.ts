// The keyword table of the grammar page (section 9) has one row per extension, written from `ext.grammar.keywords` of the registry.
// UPDATE_DOCS=1 npx vitest run tests/animscript-keyword-table.test.ts rewrites the rows.
import { readFileSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { extensions } from '../src/anim/script/ext/registry';
import '../src/anim/script/ext';
import { WEB } from './revision-helpers';

const PAGE = resolve(WEB, 'docs-features/animation-script-grammar.md');
const BEGIN = '<!-- extension-keywords:begin -->';
const END = '<!-- extension-keywords:end -->';

const rows = (): string =>
  extensions()
    .filter((e) => e.grammar.keywords.length > 0)
    .sort((a, b) => (a.ns < b.ns ? -1 : 1))
    .map((e) => `| Extension ${e.ns} | ${e.grammar.keywords.map((k) => `\`${k}\``).join(', ')} |`)
    .join('\n');

describe('grammar page: the keyword rows of the extensions', () => {
  it('match the keywords the registered extensions declare', () => {
    let text = readFileSync(PAGE, 'utf8');
    const a = text.indexOf(BEGIN);
    const b = text.indexOf(END);
    expect(a, 'begin marker').toBeGreaterThan(0);
    expect(b, 'end marker').toBeGreaterThan(a);
    const want = `${BEGIN}\n${rows()}\n${END}`;
    if (process.env.UPDATE_DOCS) {
      text = text.slice(0, a) + want + text.slice(b + END.length);
      writeFileSync(PAGE, text);
      return;
    }
    expect(text.slice(a, b + END.length)).toBe(want);
  });
});
