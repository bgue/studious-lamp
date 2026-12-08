// The technical trace of a diagnostic (`ScriptDiagnostic.trace`): the excerpt of the source, what the parser found, what it expected,
// what the compiler was resolving, and the internal-error diagnostic. Pure module: no DOM, no storage, no network.

import { lexLine } from './lexer';
import { ScriptError } from './diagnostics';
import { fill, template } from './ext/registry';
import type { DiagnosticTrace, ScriptDiagnostic, TraceFound, TracePhase, TraceResolving } from './diagnostics';

export const splitSource = (source: string): string[] => source.split(/\r\n|\r|\n/);

const WINDOW = 120;

/**
 * The source line with a line-number gutter and a caret line under the columns `col`..`end`, plus one line of context before and after
 * when those lines have text. Empty when the line is not in the source.
 */
export function buildExcerpt(lines: readonly string[], line: number, col: number, end: number): string {
  const text = lines[line - 1];
  if (text === undefined) return '';
  const show = [line - 1, line, line + 1].filter((n) => n >= 1 && n <= lines.length && (n === line || (lines[n - 1] ?? '').trim() !== ''));
  const w = String(show[show.length - 1]).length;
  const clean = (t: string): string => t.replace(/\t/g, ' ').replace(/\s+$/, '');
  const out: string[] = [];
  for (const n of show) {
    let shown = clean(lines[n - 1] ?? '');
    let shift = 0;
    if (n === line) {
      const c = Math.min(Math.max(col, 1), shown.length + 1);
      let from = 0;
      if (shown.length > WINDOW) from = Math.max(0, Math.min(c - 1 - 30, shown.length - WINDOW));
      const cut = shown.length > from + WINDOW;
      shown = (from > 0 ? '…' : '') + shown.slice(from, from + WINDOW) + (cut ? '…' : '');
      shift = (from > 0 ? 1 : 0) - from;
      out.push(`${String(n).padStart(w)} | ${shown}`);
      const startAt = c - 1 + shift;
      const stop = Math.max(end, c + 1) - 1 + shift;
      const width = Math.max(1, Math.min(stop, shown.length + 1) - startAt);
      out.push(`${' '.repeat(w)} | ${' '.repeat(Math.max(0, startAt))}${'^'.repeat(width)}`);
    } else {
      out.push(`${String(n).padStart(w)} | ${shown.length > WINDOW ? `${shown.slice(0, WINDOW)}…` : shown}`);
    }
  }
  return out.join('\n');
}

/** The token at a column of a source line (re-lexed), or the end of the line. */
export function foundAt(lines: readonly string[], line: number, col: number): TraceFound {
  const text = lines[line - 1] ?? '';
  const toks = lexLine(text, line);
  if (toks instanceof ScriptError) {
    const ch = text[col - 1];
    return ch === undefined ? { kind: 'end-of-line', line, col } : { kind: 'character', text: ch, line, col };
  }
  const t = toks.find((x) => col >= x.col && col < x.end);
  if (t) return { kind: t.type, text: t.text, line, col: t.col };
  let lastLine = lines.length;
  while (lastLine > 1 && (lines[lastLine - 1] ?? '').trim() === '') lastLine--;
  return { kind: line >= lastLine ? 'end-of-input' : 'end-of-line', line, col };
}

/** The words an `Expected ...` message names, when it names a short list: ``Expected `to` after `fly` `` gives `to`; `Expected on, off or auto ...` gives three. */
export function expectedFromMessage(message: string): string[] | undefined {
  const m = /^Expected (.+?)(?: after | before | in | at | and |, found | here|\.|$)/.exec(message);
  if (!m) return undefined;
  const raw = m[1]!.split(/, | or /).map((p) => p.trim()).filter(Boolean);
  // only words and quoted words: `which elements` or `a number` is a description, not something to type
  if (raw.length === 0 || raw.length > 8 || raw.some((p) => !/^`[^`]+`$|^[A-Za-z]+$/.test(p) || /^(which|a|an|the|what|some|how)$/i.test(p))) return undefined;
  return raw.map((p) => p.replace(/^`|`$/g, ''));
}

export interface TraceInput {
  phase: TracePhase;
  rule?: string[];
  stmt?: string;
  resolving?: TraceResolving;
  internal?: DiagnosticTrace['internal'];
}

/** Put the trace on `d`. `lines` is the source split into lines. */
export function attachTrace(d: ScriptDiagnostic, lines: readonly string[], input: TraceInput): ScriptDiagnostic {
  const t: DiagnosticTrace = { phase: input.phase };
  if (input.rule?.length) t.rule = input.rule;
  if (d.line > 0 && (input.phase === 'lex' || input.phase === 'parse')) {
    if (input.phase === 'lex' && /no closing quote/.test(d.message)) t.found = { kind: 'end-of-line', line: d.line, col: (lines[d.line - 1] ?? '').length + 1 };
    else t.found = foundAt(lines, d.line, d.col);
  }
  const expected = d.expected?.length ? d.expected : input.phase === 'parse' ? expectedFromMessage(d.message) : undefined;
  if (expected?.length) t.expected = expected.slice(0, 8);
  if (input.stmt) t.stmt = input.stmt;
  if (input.resolving) t.resolving = input.resolving;
  if (input.internal) t.internal = input.internal;
  const ex = d.line > 0 ? buildExcerpt(lines, d.line, d.col, d.end) : '';
  if (ex) t.excerpt = ex;
  d.trace = t;
  return d;
}

/** The frames of an error stack that lie in src/anim/script, as `Function (src/anim/script/file.ts:line:col)`; at most 12. */
export function trimStack(stack: string | undefined): string[] {
  if (!stack) return [];
  const frames = stack.split('\n').filter((l) => /^\s+at /.test(l)).map((l) => l.trim().replace(/^at /, ''));
  const mine: string[] = [];
  for (const f of frames) {
    const m = /^(?:(.*?) \()?.*?(src\/anim\/script\/[^:()\s]+):(\d+):(\d+)\)?$/.exec(f);
    if (m) mine.push(`${m[1] ? `${m[1]} ` : ''}(${m[2]}:${m[3]}:${m[4]})`.trim());
  }
  if (mine.length) return mine.slice(0, 12);
  return frames.slice(0, 4).map((f) => f.replace(/\/[^\s()]*\//g, ''));
}

/** The diagnostic for a bug: the compiler or the parser threw something that is not a `ScriptError`. */
export function internalDiagnostic(err: unknown, at: { line: number; col?: number; end?: number }, phase: TracePhase, lines: readonly string[], stmt?: string): ScriptDiagnostic {
  const e = err instanceof Error ? err : null;
  const line = Math.max(1, at.line);
  const col = at.col ?? 1;
  const t = template('internal.error')!;
  const d: ScriptDiagnostic = {
    severity: 'error',
    line,
    col,
    end: Math.max(at.end ?? col + 1, col + 1),
    message: fill(t.message, { line }),
    hint: t.hint!,
    code: 'internal.error',
  };
  return attachTrace(d, lines, {
    phase,
    ...(stmt ? { stmt } : {}),
    internal: { name: e?.name ?? typeof err, message: e ? e.message : String(err), stack: trimStack(e?.stack) },
  });
}

/** The resolving facts of a catalogue error, from its code and the arguments of its template. */
export function resolvingOf(code: string, args: Record<string, string | number>): TraceResolving | undefined {
  const str = (k: string): string | undefined => (args[k] === undefined ? undefined : String(args[k]));
  const prefix = code.split('.')[0]!;
  const name = str('name');
  if (prefix === 'op') return { kind: 'operator', ...(str('op') ? { op: str('op')! } : {}), ...(name ? { param: name } : {}) };
  if (code === 'collection.field-unknown' || code === 'select.field-unknown' || (prefix === 'name' && /column/.test(code))) {
    const item = str('item');
    if (code === 'collection.field-unknown') return { kind: 'collection', ...(item ? { collection: item } : {}), ...(name ? { field: name } : {}) };
    const dot = name?.indexOf('.') ?? -1;
    return { kind: 'column', namespace: dot > 0 ? name!.slice(0, dot) : '(none)', column: dot > 0 ? name!.slice(dot + 1) : (name ?? '') };
  }
  if (prefix === 'collection') return { kind: 'collection', ...(str('plural') ?? str('item') ? { collection: (str('plural') ?? str('item'))! } : {}), ...(name ? { field: name } : {}) };
  if (prefix === 'ext') {
    const keep: TraceResolving = { kind: 'ext' };
    for (const k of ['use', 'ns', 'reason', 'word']) if (args[k] !== undefined && String(args[k]).length <= 80) keep[k] = String(args[k]);
    return keep;
  }
  if (prefix === 'name' && name) return { kind: 'name', name };
  return undefined;
}
