// The pure parts of `xray live` (tools/xray/live.mjs): dot-command parsing, whether a chunk of xrayanim is complete, the session prelude
// (what persists between chunks), the history file and the completion lists. No browser, no files except where a function says so.

import { readFileSync, writeFileSync } from 'node:fs';

// ---------------------------------------------------------------- words (tab completion)

/** The statement words of the language (src/anim/script/parser.ts STATEMENT_WORDS), the modes and a few words that start clauses. */
export const KEYWORDS = [
  'fly', 'orbit', 'set', 'mode', 'apply', 'show', 'hide', 'isolate', 'select', 'caption', 'label', 'hover', 'wait', 'together', 'repeat', 'put', 'schedule', 'at',
  'tint', 'explode', 'collapse', 'focus', 'section', 'run', 'export', 'if', 'else', 'on', 'function', 'return', 'fade', 'param', 'use', 'exit', 'next', 'walk',
  'examine', 'complete', 'add', 'subtract', 'log', 'speed', 'cut', 'global', 'ask', 'answer', 'confirm', 'stop', 'append', 'prepend', 'insert', 'delete', 'try', 'catch', 'throw', 'check', 'expect', 'end',
  'camera', 'zone', 'route', 'chapter', 'subtitle', 'picture', 'storeys', 'storey', 'element', 'system', 'view', 'issue', 'file', 'elements', 'where', 'class', 'name', 'around', 'box', 'top', 'fit', 'model',
  'azimuth', 'elevation', 'fov', 'distance', 'margin', 'over', 'seconds', 'for', 'each', 'in', 'with', 'from', 'to', 'by', 'then', 'into', 'the', 'of', 'it',
  'ghost', 'solid', 'radiograph', 'glow', 'cutaway', 'seethrough', 'default', 'times', 'while', 'until', 'down', 'everything', 'selection', 'matches', 'exactly', 'minutes',
  'warning', 'failures', 'results', 'checks', 'host', 'fillers', 'openings', 'parent', 'parts', 'connected', 'systems', 'height', 'width', 'depth', 'volume', 'property',
];

export const DOT_COMMANDS = [
  '.help', '.load', '.check', '.open', '.shot', '.camera', '.ops', '.op', '.out', '.verbose', '.realtime', '.mode', '.reset', '.vars', '.js', '.jsfile', '.set', '.quit', '.exit',
];

/** Completion for readline: [hits, the part that was completed]. `files` lists the names of a folder for the commands that take a file. */
export function complete(line, files = () => []) {
  if (line.startsWith('.')) {
    const sp = line.search(/\s/);
    if (sp < 0) {
      const hits = DOT_COMMANDS.filter((c) => c.startsWith(line));
      return [hits, line];
    }
    const cmd = line.slice(0, sp);
    const rest = line.slice(sp).replace(/^\s+/, '');
    if (['.load', '.check', '.open', '.jsfile'].includes(cmd)) {
      const part = rest.split(/\s+/).pop() ?? '';
      const extra = cmd === '.check' ? ['on', 'off'] : [];
      return [[...extra, ...files(part)].filter((n) => n.startsWith(part)), part];
    }
    if (cmd === '.mode') return [['task', 'film'].filter((w) => w.startsWith(rest)), rest];
    if (['.verbose', '.realtime'].includes(cmd)) return [['on', 'off'].filter((w) => w.startsWith(rest)), rest];
    return [[], line];
  }
  const m = /[A-Za-z_][A-Za-z0-9_]*$/.exec(line);
  const part = m ? m[0] : '';
  if (part === '') return [[], ''];
  return [KEYWORDS.filter((k) => k.startsWith(part.toLowerCase())), part];
}

// ---------------------------------------------------------------- dot commands

/** Split on white space; double quotes keep a token together (and are dropped); a backslash before a quote keeps it. */
export function tokenize(text) {
  const out = [];
  let cur = '';
  let inQ = false;
  let has = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (ch === '\\' && text[i + 1] === '"') { cur += '"'; i++; has = true; continue; }
    if (ch === '"') { inQ = !inQ; has = true; continue; }
    if (!inQ && /\s/.test(ch)) { if (has) out.push(cur); cur = ''; has = false; continue; }
    cur += ch;
    has = true;
  }
  if (has) out.push(cur);
  return out;
}

/** A line that starts with a dot and a letter is a dot command; null for anything else (xrayanim never starts a line with a dot). */
export function parseDot(line) {
  const t = line.trim();
  if (!/^\.[A-Za-z]/.test(t)) return null;
  const m = /^(\.[A-Za-z]+)\s*([\s\S]*)$/.exec(t);
  const cmd = m[1].toLowerCase();
  const rest = m[2];
  return { cmd: cmd === '.exit' ? '.quit' : cmd, rest, args: tokenize(rest) };
}

/** `k=v` tokens into an object: the value is JSON when it parses (numbers, true, "text", lists), else the text. */
export function parseKv(tokens) {
  const out = {};
  for (const t of tokens) {
    const eq = t.indexOf('=');
    if (eq < 1) throw new Error(`expected name=value, got "${t}"`);
    const k = t.slice(0, eq);
    const v = t.slice(eq + 1);
    try { out[k] = JSON.parse(v); } catch { out[k] = v; }
  }
  return out;
}

export function parseSize(text) {
  const m = /^(\d{2,5})x(\d{2,5})$/i.exec(text ?? '');
  return m ? { width: Number(m[1]), height: Number(m[2]) } : null;
}

/** `.on` / `.off` words: true, false, or null for anything else. */
export function parseOnOff(w) {
  const x = String(w ?? '').toLowerCase();
  return x === 'on' || x === 'yes' || x === 'true' ? true : x === 'off' || x === 'no' || x === 'false' ? false : null;
}

// ---------------------------------------------------------------- chunks

/** A line without its comment (`--` or `#` that is not a colour) and without the text inside double quotes. */
export function stripLine(line) {
  let out = '';
  let inQ = false;
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (ch === '"') { inQ = !inQ; out += '""'; continue; }
    if (inQ) continue;
    if (ch === '-' && line[i + 1] === '-') break;
    if (ch === '#' && !/^#[0-9a-fA-F]{6}(?![A-Za-z0-9_])/.test(line.slice(i))) break;
    out += ch;
  }
  return out.trim();
}

/** The block a line opens, from its first words: 'repeat' | 'together' | 'try' | 'if' | 'on' | 'function' | null. */
export function opens(code) {
  const w = code.split(/\s+/);
  const first = (w[0] ?? '').toLowerCase();
  if (first === 'repeat' || first === 'together' || first === 'try' || (first === 'check' && /^check\s+"/i.test(code))) return first;
  if (first === 'function' && w[1]) return 'function';
  if (first === 'on' && w[1] && !['error'].includes(w[1].toLowerCase())) return 'on';
  if (first === 'if' && /\bthen$/i.test(code)) return 'if';
  return null;
}

/** The fallback for "is this chunk complete": block depth by keywords (openers minus `end` lines). Above 0: a block is still open. */
export function blockDepth(text) {
  let depth = 0;
  for (const raw of text.split(/\r?\n/)) {
    const code = stripLine(raw);
    if (code === '') continue;
    if (/^end(\s|$)/i.test(code)) depth = Math.max(0, depth - 1);
    else if (opens(code)) depth++;
  }
  return depth;
}

/** The compiler says a block is open with the code `block.unclosed-*` ("The `repeat` on line 1 has no `end repeat`"). */
export function isIncomplete(diagnostics) {
  return (diagnostics ?? []).some((d) => d.severity === 'error' && typeof d.code === 'string' && d.code.startsWith('block.unclosed'));
}

/** Whether a text has nothing to run: blank lines and comments only. */
export const isBlank = (text) => text.split(/\r?\n/).every((l) => stripLine(l) === '');

// ---------------------------------------------------------------- the prelude

/**
 * The definitions of a chunk that outlive it: `use` lines, `param` lines, and the `on` and `function` blocks (top level only). Returns
 * [{ kind: 'use'|'param'|'on'|'function', name, text }]; the name of a `use` is its line text, of a `param` its word.
 */
export function extractDefinitions(text) {
  const lines = text.split(/\r?\n/);
  const defs = [];
  let depth = 0;
  let cur = null;
  for (const raw of lines) {
    const code = stripLine(raw);
    if (code === '') { if (cur) cur.lines.push(raw); continue; }
    const w = code.split(/\s+/);
    const first = w[0].toLowerCase();
    if (depth === 0) {
      if (first === 'use' && w.length > 1) { defs.push({ kind: 'use', name: raw.trim().replace(/\s*(--|#).*$/, '').toLowerCase(), text: raw.trim() }); continue; }
      if (first === 'param' && w[1]) { defs.push({ kind: 'param', name: w[1].toLowerCase(), text: raw.trim() }); continue; }
    }
    if (/^end(\s|$)/i.test(code)) {
      depth = Math.max(0, depth - 1);
      if (cur) cur.lines.push(raw);
      if (depth === 0 && cur) { defs.push({ kind: cur.kind, name: cur.name, text: cur.lines.join('\n') }); cur = null; }
      continue;
    }
    const o = opens(code);
    if (o) {
      if (depth === 0 && (o === 'on' || o === 'function')) cur = { kind: o, name: w[1].toLowerCase(), lines: [] };
      depth++;
    }
    if (cur) cur.lines.push(raw);
  }
  return defs;
}

const clean = (t) => (t.endsWith('\n') ? t : `${t}\n`);

/** What persists between chunks: handlers, functions, `use` and `param` lines. Prepended to each chunk that is compiled. */
export class Prelude {
  constructor() { this.defs = []; }

  get size() { return this.defs.length; }

  names() { return this.defs.map((d) => (d.kind === 'on' || d.kind === 'function' ? `${d.kind} ${d.name}` : d.kind === 'param' ? `param ${d.name}` : d.text)); }

  reset() { this.defs = []; }

  /** Set or replace a `param name default value` line made by `.set`. */
  setParam(name, valueText) {
    this.defs = this.defs.filter((d) => !(d.kind === 'param' && d.name === name.toLowerCase()));
    this.defs.push({ kind: 'param', name: name.toLowerCase(), text: `param ${name} default ${valueText}` });
  }

  /** The prelude entries that a chunk does not define again (a new `on foo` replaces the old one), in the order use, param, definitions. */
  active(chunkText) {
    const mine = extractDefinitions(chunkText);
    const key = (d) => `${d.kind === 'function' || d.kind === 'on' ? 'def' : d.kind}:${d.name}`;
    const taken = new Set(mine.map(key));
    const keep = this.defs.filter((d) => !taken.has(key(d)));
    const rank = { use: 0, param: 1, on: 2, function: 2 };
    return keep.map((d, i) => ({ d, i })).sort((a, b) => rank[a.d.kind] - rank[b.d.kind] || a.i - b.i).map((x) => x.d);
  }

  /** The text to compile: the prelude, then the chunk. `offset` is the number of lines the prelude adds (diagnostics subtract it). */
  compose(chunkText) {
    const act = this.active(chunkText);
    if (act.length === 0) return { text: chunkText, offset: 0 };
    const head = act.map((d) => clean(d.text)).join('');
    return { text: head + chunkText, offset: head.split('\n').length - 1 };
  }

  /** After a chunk compiled and ran cleanly: its definitions replace those of the same name. */
  absorb(chunkText) {
    const mine = extractDefinitions(chunkText);
    if (mine.length === 0) return 0;
    const key = (d) => `${d.kind === 'function' || d.kind === 'on' ? 'def' : d.kind}:${d.name}`;
    const taken = new Set(mine.map(key));
    this.defs = [...this.defs.filter((d) => !taken.has(key(d))), ...mine];
    return mine.length;
  }
}

/** The line of a diagnostic in the chunk, or null when it lies in the prelude. */
export const chunkLine = (line, offset) => (line > offset ? line - offset : null);

// ---------------------------------------------------------------- history

export const HISTORY_CAP = 1000;

/** The lines of a history file, oldest first. */
export const parseHistory = (text) => text.split(/\r?\n/).filter((l) => l !== '');

/** The lines to keep: the newest `cap`. */
export const capHistory = (lines, cap = HISTORY_CAP) => (lines.length > cap ? lines.slice(lines.length - cap) : lines.slice());

export const formatHistory = (lines, cap = HISTORY_CAP) => (capHistory(lines, cap).length ? `${capHistory(lines, cap).join('\n')}\n` : '');

/** Read the history file (oldest first); an unreadable file is an empty history. */
export function loadHistory(file, cap = HISTORY_CAP) {
  try { return capHistory(parseHistory(readFileSync(file, 'utf8')), cap); } catch { return []; }
}

/** Write the history file, capped. Never throws. */
export function saveHistory(file, lines, cap = HISTORY_CAP) {
  try { writeFileSync(file, formatHistory(lines, cap), { mode: 0o600 }); return true; } catch { return false; }
}

/** What goes into the history: not blank lines, not a repeat of the last line. */
export function pushHistory(lines, line) {
  const t = line.replace(/\s+$/, '');
  if (t.trim() === '' || lines[lines.length - 1] === t) return lines;
  return [...lines, t];
}

// ---------------------------------------------------------------- results

/** A JSON text for the screen: compact, cut at `max` characters (0: not cut). */
export function compactJson(value, max = 600) {
  let s;
  try { s = value === undefined ? 'undefined' : JSON.stringify(value) ?? String(value); } catch { s = String(value); }
  return max > 0 && s.length > max ? `${s.slice(0, max)}... (${s.length} characters; .verbose on shows all)` : s;
}

/** The value of `.set name = ...` as the text of a `param` default, or an error text. */
export function paramText(value) {
  if (typeof value === 'string') return { text: JSON.stringify(value) };
  if (typeof value === 'number' && Number.isFinite(value)) return { text: String(value) };
  if (typeof value === 'boolean') return { text: value ? 'yes' : 'no' };
  return { error: '.set takes text, a number or true/false' };
}
