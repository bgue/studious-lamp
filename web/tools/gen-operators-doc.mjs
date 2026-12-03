// Generates the operator reference of docs/manual/36-operators.md from the registry: every operator with its effect, needs, surfaces and
// parameters. Usage: node tools/gen-operators-doc.mjs [--check]   (npm run docs:operators)
// The text between the markers <!-- operators:begin --> and <!-- operators:end --> is replaced; the rest of the chapter is hand-written.
// --check exits 1 when the file is out of date (a test runs it).
import { readFileSync, writeFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { run } from './xray.mjs';

const here = dirname(fileURLToPath(import.meta.url));
export const CHAPTER = resolve(here, '../../docs/manual/36-operators.md');
const BEGIN = '<!-- operators:begin -->';
const END = '<!-- operators:end -->';

const cell = (s) => String(s ?? '').replace(/\|/g, '\\|').replace(/\n/g, ' ');

function paramLine(name, s, required) {
  const bits = [s.type ?? 'any'];
  if (s.enum) bits.push(s.enum.map((v) => `\`${v}\``).join(' / '));
  if (s.format) bits.push(s.format === 'file' ? 'a file' : s.format);
  if (s['x-unit']) bits.push(s['x-unit']);
  if (s.minimum !== undefined || s.maximum !== undefined) bits.push(`${s.minimum ?? ''}..${s.maximum ?? ''}`);
  bits.push(required ? 'required' : s.default !== undefined ? `default \`${JSON.stringify(s.default)}\`` : 'optional');
  return `\`${name}\` (${bits.join(', ')}): ${cell(s.description ?? '')}`;
}

export async function operatorsMarkdown() {
  let out = '';
  const code = await run(['ops', 'list', '--json'], { out: (s) => { out += s; }, err: () => undefined });
  if (code !== 0) throw new Error('xray ops list failed');
  const ops = JSON.parse(out);
  const groups = new Map();
  for (const o of ops) { if (!groups.has(o.group)) groups.set(o.group, []); groups.get(o.group).push(o); }
  const lines = [];
  const headless = (o) => !o.needs.includes('viewer');
  lines.push(`${ops.length} operators, ${ops.filter(headless).length} of them run without the viewer.`, '');
  for (const g of [...groups.keys()].sort()) {
    lines.push(`### ${g}`, '', '| Operator | Effect | Without the viewer | Offered in |', '| --- | --- | --- | --- |');
    for (const o of groups.get(g).sort((a, b) => (a.id < b.id ? -1 : 1))) {
      lines.push(`| \`${o.id}\` | ${o.effect} | ${headless(o) ? 'yes' : 'no'} | ${o.surfaces.join(', ')} |`);
    }
    lines.push('');
    for (const o of groups.get(g).sort((a, b) => (a.id < b.id ? -1 : 1))) {
      lines.push(`**\`${o.id}\`**: ${cell(o.label)}. ${cell(o.description ?? '')}`, '');
      const props = Object.entries(o.params.properties ?? {});
      const need = o.needs.length ? `Needs: ${o.needs.join(', ')}.` : 'Needs nothing but itself.';
      if (props.length) for (const [n, s] of props) lines.push(`- ${paramLine(n, s, (o.params.required ?? []).includes(n))}`);
      else lines.push('- No parameters.');
      lines.push('', need, '');
    }
  }
  return lines.join('\n').replace(/\n{3,}/g, '\n\n').trimEnd();
}

export async function main(argv) {
  const text = readFileSync(CHAPTER, 'utf8');
  const i = text.indexOf(BEGIN);
  const j = text.indexOf(END);
  if (i < 0 || j < i) throw new Error(`${CHAPTER} has no operators markers`);
  const next = `${text.slice(0, i + BEGIN.length)}\n\n${await operatorsMarkdown()}\n\n${text.slice(j)}`;
  if (argv.includes('--check')) return next === text ? 0 : 1;
  if (next !== text) writeFileSync(CHAPTER, next);
  return 0;
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main(process.argv.slice(2)).then((c) => process.exit(c), (e) => { console.error(e.message); process.exit(3); });
}
