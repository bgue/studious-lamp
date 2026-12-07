// docs-features/animation-script-errors.md holds a table of every message of the catalogues (the kernel's and each extension's),
// generated from the code and compared by this test. Regenerate on purpose: UPDATE_DOCS=1 npx vitest run tests/animscript-errors-doc.test.ts
import { readFileSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { BUILTIN_EXTENSIONS } from '../src/anim/script/ext';
import { allDiagnostics, withRegistry } from '../src/anim/script/ext/registry';
import { WEB } from './revision-helpers';

const FILE = resolve(WEB, 'docs-features/animation-script-errors.md');
const BEGIN = '<!-- errors:begin -->';
const END = '<!-- errors:end -->';
const cell = (t: string): string => t.replace(/\|/g, '\\|').replace(/\n/g, ' ');

function table(): string {
  const rows = withRegistry(BUILTIN_EXTENSIONS, () => allDiagnostics()).sort((a, b) => (a.code < b.code ? -1 : 1));
  const head = '| Code | Kind | Message | Hint | Fix |\n| --- | --- | --- | --- | --- |';
  return [head, ...rows.map((r) => `| \`${r.code}\` | ${r.template.severity} | ${cell(r.template.message)} | ${cell(r.template.hint ?? '')} | ${cell(r.template.fix ?? '')} |`)].join('\n');
}

const PAGE = `# Animation script: messages

Every message the script compiler can give has a stable code, \`<area>.<name>\`, and comes from a template: the kernel's (areas \`syntax\`, \`name\`, \`block\`, \`value\`, \`ext\`, \`collection\`) and each extension's. \`{name}\` marks a part that is filled in. A hint may say what could stand instead (did you mean ...). A fix is a one-click edit in the editor. Messages of the older statements keep their wording and have no code yet.

${BEGIN}
`;

describe('animation-script-errors.md', () => {
  if (process.env.UPDATE_DOCS) {
    it('writes the page', () => writeFileSync(FILE, `${PAGE}${table()}\n${END}\n`));
    return;
  }
  const text = readFileSync(FILE, 'utf8');
  it('holds the table generated from the catalogues', () => {
    const i = text.indexOf(BEGIN);
    const j = text.indexOf(END);
    expect(i).toBeGreaterThan(0);
    expect(text.slice(i + BEGIN.length, j).trim()).toBe(table());
  });
  it('lists every code once', () => {
    const codes = withRegistry(BUILTIN_EXTENSIONS, () => allDiagnostics()).map((d) => d.code);
    expect(new Set(codes).size).toBe(codes.length);
    for (const c of codes) expect(text).toContain(`\`${c}\``);
  });
});
