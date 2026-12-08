// Golden cases of the diagnostics (docs/design/script-extensions.md B.3): one file per case in tests/animscript-errors/, with the
// script, the host fixture (tests/scriptk-helpers.ts HOSTS) and the exact list of diagnostics. An extra diagnostic fails the test
// (the cascade guard). Regenerate the expect part of a case on purpose: UPDATE_CASES=1 npx vitest run tests/animscript-errors.test.ts
import { readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import type { ScriptDiagnostic } from '../src/anim/script/diagnostics';
import { allDiagnostics, withRegistry } from '../src/anim/script/ext/registry';
import { HOSTS, compileOn } from './scriptk-helpers';
import { WEB } from './revision-helpers';

const DIR = resolve(WEB, 'tests/animscript-errors');

interface Case { file: string; script: string; host: string; expect: string[]; /** The optional `--- trace` section: one line per diagnostic, see `traceLine`; null when the case has none. */ trace: string[] | null }

function parseCase(file: string): Case {
  const text = readFileSync(resolve(DIR, file), 'utf8');
  const parts = text.split(/^--- (script|host|expect|trace)\n/m);
  const get = (k: string): string => {
    const i = parts.indexOf(k);
    return i < 0 ? '' : parts[i + 1]!.replace(/\n$/, '');
  };
  return { file, script: get('script'), host: get('host').trim() || 'none', expect: get('expect').split('\n').filter(Boolean), trace: parts.indexOf('trace') < 0 ? null : get('trace').split('\n').filter(Boolean) };
}

const line = (d: ScriptDiagnostic): string => [d.severity, d.code ?? '', `${d.line}:${d.col}-${d.end}`, d.message, d.hint ?? '', d.fix?.title ?? ''].join(' | ');

/** The technical part of a diagnostic on one line: phase | rule path | found | expected (what a `--- trace` section holds). */
const traceLine = (d: ScriptDiagnostic): string => {
  const t = d.trace;
  const f = t?.found;
  return [`${d.line}:${d.col}`, t?.phase ?? '', t?.rule?.join(' > ') ?? '', f ? (f.text === undefined ? f.kind : `${f.kind} ${f.text}`) : '', t?.stmt ?? '', t?.resolving ? JSON.stringify(t.resolving) : '', t?.expected?.join(', ') ?? ''].join(' | ');
};

export const cases = (): Case[] => readdirSync(DIR).filter((f) => f.endsWith('.case')).sort().map(parseCase);

describe('error golden cases', () => {
  const all = cases();
  if (process.env.UPDATE_CASES) {
    it('writes the expectations', () => {
      for (const c of all) {
        const r = compileOn(c.host, c.script);
        const trace = c.trace ? `--- trace\n${r.errors.map(traceLine).join('\n')}\n` : '';
        writeFileSync(resolve(DIR, c.file), `--- script\n${c.script}\n--- host\n${c.host}\n--- expect\n${r.errors.map(line).join('\n')}\n${trace}`);
      }
    });
    return;
  }

  it('has cases', () => {
    expect(all.length).toBeGreaterThan(25);
    for (const c of all) expect(Object.keys(HOSTS), c.file).toContain(c.host);
  });

  for (const c of all) {
    it(`${c.file}: the exact list of diagnostics`, () => {
      expect(compileOn(c.host, c.script).errors.map(line)).toEqual(c.expect);
    });
  }

  for (const c of all.filter((x) => x.trace)) {
    it(`${c.file}: the trace of each diagnostic`, () => {
      expect(compileOn(c.host, c.script).errors.map(traceLine)).toEqual(c.trace);
    });
  }

  // ---- invariants over the whole corpus
  const results = all.map((c) => ({ c, r: compileOn(c.host, c.script) }));

  it('every code of the kernel catalogue has at least one case', () => {
    const used = new Set(results.flatMap((x) => x.r.errors.map((e) => e.code)));
    const core = withRegistry(HOSTS.none!().list, () => allDiagnostics().filter((d) => d.ns === 'core').map((d) => d.code));
    expect(core.filter((code) => !used.has(code))).toEqual([]);
  });

  it('every message ends with a full stop, holds no placeholder junk and is at most 200 characters', () => {
    for (const { c, r } of results) {
      for (const e of r.errors) {
        expect(e.message, c.file).toMatch(/[.?]$/);
        expect(e.message + (e.hint ?? ''), c.file).not.toMatch(/undefined|\bnull\b|\[object|NaN|\{[a-z]+\}/);
        expect(e.message.length, c.file).toBeLessThanOrEqual(200);
      }
    }
  });

  it('every span lies inside its line and covers at least one character', () => {
    for (const { c, r } of results) {
      const lines = c.script.split('\n');
      for (const e of r.errors) {
        if (e.code === 'syntax.more-errors') continue;
        const len = (lines[e.line - 1] ?? '').length;
        expect(e.line, c.file).toBeGreaterThanOrEqual(1);
        expect(e.col, c.file).toBeGreaterThanOrEqual(1);
        expect(e.end, c.file).toBeGreaterThan(e.col);
        expect(e.end - 1, `${c.file} ${line(e)}`).toBeLessThanOrEqual(len + 1);
      }
    }
  });

  it('every fix, applied to the script, removes that diagnostic (fix round trip)', () => {
    for (const { c, r } of results) {
      for (const e of r.errors) {
        if (!e.fix) continue;
        const lines = c.script.split('\n');
        for (const ed of [...e.fix.edits].sort((a, b) => b.line - a.line || b.col - a.col)) {
          const l = lines[ed.line - 1] ?? '';
          lines[ed.line - 1] = l.slice(0, ed.col - 1) + ed.text + l.slice(ed.end - 1);
        }
        const again = compileOn(c.host, lines.join('\n')).errors.filter((x) => x.code === e.code && x.line === e.line);
        expect(again.map(line), `${c.file} after "${e.fix.title}"`).toEqual([]);
      }
    }
  });

  it('N independent mistakes on N lines give exactly N errors (cases joined)', () => {
    const single = results.filter(({ c, r }) => c.host === 'none' && !c.script.includes('\n') && r.errors.filter((e) => e.severity === 'error').length === 1);
    expect(single.length).toBeGreaterThan(3);
    const script = single.map((x) => x.c.script).join('\n');
    const errs = compileOn('none', script).errors.filter((e) => e.severity === 'error');
    expect(errs.map((e) => e.line)).toEqual(single.map((_, i) => i + 1));
  });
});
