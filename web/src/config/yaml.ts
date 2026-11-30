// A small YAML 1.2 subset reader and writer (no dependency). Supported:
//   block maps and sequences (2+ space indent), flow maps and sequences, plain and quoted scalars (core schema: only true/false/null),
//   `|` and `>` block scalars, comments, `---` start marker, anchors (&a), aliases (*a) and merge keys (<<).
// Refused with a line number: custom tags, multiple documents, multi-line quoted scalars, tabs as indentation, duplicate keys,
// `__proto__` keys, non-finite numbers, complex keys.

export class YamlError extends Error {
  constructor(message: string, readonly line: number) { super(`YAML line ${line}: ${message}`); }
}

type Obj = Record<string, unknown>;
interface Line { n: number; raw: string; indent: number }

const isKey = (k: string): boolean => k !== '__proto__';

function stripComment(s: string): string {
  let q = '';
  for (let i = 0; i < s.length; i++) {
    const c = s[i] as string;
    const prev = i === 0 ? ' ' : (s[i - 1] as string);
    if (q) {
      if (q === '"' && c === '\\') i++;
      else if (c === q) { if (q === "'" && s[i + 1] === "'") i++; else q = ''; }
    } else if ((c === '"' || c === "'") && /[\s[{,:]/.test(prev)) q = c;
    else if (c === '#' && /\s/.test(prev)) return s.slice(0, i);
  }
  return s;
}

function unquoteDouble(s: string, n: number): string {
  let out = '';
  for (let i = 0; i < s.length; i++) {
    const c = s[i] as string;
    if (c !== '\\') { out += c; continue; }
    const e = s[++i];
    const simple: Record<string, string> = { n: '\n', t: '\t', r: '\r', '0': '\0', '"': '"', '\\': '\\', '/': '/', ' ': ' ', b: '\b', f: '\f' };
    if (e !== undefined && e in simple) out += simple[e];
    else if (e === 'u' || e === 'x') {
      const len = e === 'u' ? 4 : 2;
      const hex = s.slice(i + 1, i + 1 + len);
      if (!new RegExp(`^[0-9a-fA-F]{${len}}$`).test(hex)) throw new YamlError('bad escape', n);
      out += String.fromCharCode(parseInt(hex, 16));
      i += len;
    } else throw new YamlError('bad escape', n);
  }
  return out;
}

function plainScalar(t: string, n: number): unknown {
  if (t === '' || t === '~' || /^(null|Null|NULL)$/.test(t)) return null;
  if (/^(true|True|TRUE)$/.test(t)) return true;
  if (/^(false|False|FALSE)$/.test(t)) return false;
  if (/^[-+]?(0|[1-9][0-9]*)$/.test(t)) return Number(t);
  if (/^0x[0-9a-fA-F]+$/.test(t)) return parseInt(t.slice(2), 16);
  if (/^0o[0-7]+$/.test(t)) return parseInt(t.slice(2), 8);
  if (/^[-+]?(\.[0-9]+|[0-9]+(\.[0-9]*)?)([eE][-+]?[0-9]+)?$/.test(t)) return Number(t);
  if (/^[-+]?\.(inf|Inf|INF)$|^\.(nan|NaN|NAN)$/.test(t)) throw new YamlError('non-finite numbers are not allowed', n);
  return t;
}

class Parser {
  lines: Line[];
  i = 0;
  anchors = new Map<string, unknown>();

  constructor(text: string) {
    this.lines = text.replace(/^﻿/, '').split(/\r?\n/).map((raw, k) => {
      const m = /^( *)/.exec(raw);
      if (/^ *\t/.test(raw) && stripComment(raw).trim() !== '') throw new YamlError('tabs cannot indent', k + 1);
      return { n: k + 1, raw, indent: m ? (m[1] as string).length : 0 };
    });
  }

  /** Index of the next line with content, or -1. */
  next(from = this.i): number {
    for (let k = from; k < this.lines.length; k++) {
      const t = stripComment((this.lines[k] as Line).raw).trim();
      if (t !== '') return k;
    }
    return -1;
  }
  text(k: number): string { return stripComment((this.lines[k] as Line).raw).trim(); }

  document(): unknown {
    let k = this.next();
    if (k >= 0 && this.text(k) === '---') { this.i = k + 1; k = this.next(); }
    if (k < 0) return null;
    const v = this.node(0);
    const rest = this.next();
    if (rest >= 0) {
      if (this.text(rest) === '---' || this.text(rest) === '...') throw new YamlError('only one document is supported', (this.lines[rest] as Line).n);
      throw new YamlError('unexpected content', (this.lines[rest] as Line).n);
    }
    return v;
  }

  node(minIndent: number): unknown {
    const k = this.next();
    if (k < 0) return null;
    const L = this.lines[k] as Line;
    if (L.indent < minIndent) return null;
    const t = this.text(k);
    this.i = k;
    if (t === '-' || t.startsWith('- ')) return this.seq(L.indent);
    if (this.splitKey(t, L.n)) return this.map(L.indent);
    this.i = k + 1;
    return this.inline(t, L.n, k);
  }

  /** key and rest of a `key: rest` line, or null. */
  splitKey(t: string, n: number): { key: string; rest: string } | null {
    let key: string; let after: number;
    const c = t[0];
    if (c === '"' || c === "'") {
      let j = 1;
      for (; j < t.length; j++) {
        if (c === '"' && t[j] === '\\') j++;
        else if (t[j] === c) { if (c === "'" && t[j + 1] === "'") j++; else break; }
      }
      if (j >= t.length) return null;
      const body = t.slice(1, j);
      key = c === '"' ? unquoteDouble(body, n) : body.replace(/''/g, "'");
      after = j + 1;
      if (t[after] !== ':' || (after + 1 < t.length && t[after + 1] !== ' ')) return null;
    } else {
      if (c === '{' || c === '[' || c === '*' || c === '&' || c === '!' || c === '|' || c === '>' || c === '?') {
        if (c === '&' || c === '*') { /* anchored key lines are not supported */ }
        return null;
      }
      const m = /^(.*?):(?: +(.*))?$/.exec(t);
      if (!m) return null;
      key = (m[1] as string).trimEnd();
      if (key === '') return null;
      return { key, rest: (m[2] ?? '').trim() };
    }
    return { key, rest: t.slice(after + 1).trim() };
  }

  props(rest: string, n: number): { anchor?: string; rest: string } {
    if (rest.startsWith('!')) throw new YamlError('custom tags are not allowed', n);
    const m = /^&([^\s,\[\]{}]+)\s*(.*)$/.exec(rest);
    if (m) {
      if ((m[2] as string).startsWith('!')) throw new YamlError('custom tags are not allowed', n);
      return { anchor: m[1] as string, rest: m[2] as string };
    }
    return { rest };
  }

  /** Value after `key:` or `- `: inline, nested block, or block scalar. `k` is the index of the line that holds it. */
  value(rest0: string, n: number, k: number, parentIndent: number, seqLike = false): unknown {
    const { anchor, rest } = this.props(rest0, n);
    let v: unknown;
    if (rest === '') {
      const nx = this.next(k + 1);
      if (nx >= 0 && (this.lines[nx] as Line).indent > parentIndent) { this.i = nx; v = this.node(parentIndent + 1); }
      else if (!seqLike && nx >= 0 && (this.lines[nx] as Line).indent === parentIndent && /^-( |$)/.test(this.text(nx))) { this.i = nx; v = this.seq(parentIndent); }
      else { this.i = k + 1; v = null; }
    } else if (/^[|>][-+]?[0-9]?$/.test(rest)) v = this.blockScalar(rest, k, parentIndent);
    else { this.i = k + 1; v = this.inline(rest, n, k); }
    if (anchor !== undefined) this.anchors.set(anchor, v);
    return v;
  }

  map(indent: number): Obj {
    const out: Obj = {};
    const merges: Obj[] = [];
    for (;;) {
      const k = this.next();
      if (k < 0) break;
      const L = this.lines[k] as Line;
      if (L.indent !== indent) { if (L.indent > indent) throw new YamlError('bad indentation', L.n); break; }
      const t = this.text(k);
      if (t === '-' || t.startsWith('- ')) break;
      const kv = this.splitKey(t, L.n);
      if (!kv) throw new YamlError('expected "key: value"', L.n);
      this.i = k;
      const v = this.value(kv.rest, L.n, k, indent);
      if (kv.key === '<<') {
        for (const m of Array.isArray(v) ? v : [v]) { if (m === null || typeof m !== 'object' || Array.isArray(m)) throw new YamlError('merge key needs a map', L.n); merges.push(m as Obj); }
        continue;
      }
      if (!isKey(kv.key)) throw new YamlError('key not allowed', L.n);
      if (Object.prototype.hasOwnProperty.call(out, kv.key)) throw new YamlError(`duplicate key "${kv.key}"`, L.n);
      out[kv.key] = v;
    }
    for (const m of merges) for (const [mk, mv] of Object.entries(m)) if (!Object.prototype.hasOwnProperty.call(out, mk)) out[mk] = mv;
    return out;
  }

  seq(indent: number): unknown[] {
    const out: unknown[] = [];
    for (;;) {
      const k = this.next();
      if (k < 0) break;
      const L = this.lines[k] as Line;
      if (L.indent !== indent) { if (L.indent > indent) throw new YamlError('bad indentation', L.n); break; }
      const t = this.text(k);
      if (!(t === '-' || t.startsWith('- '))) break;
      const content = t.slice(1).trim();
      const offset = L.raw.indexOf('-') + 1 + (L.raw.slice(L.raw.indexOf('-') + 1).length - L.raw.slice(L.raw.indexOf('-') + 1).trimStart().length);
      const { anchor, rest } = this.props(content, L.n);
      if (rest !== '' && (/^-( |$)/.test(rest) || this.splitKey(rest, L.n))) {
        // compact nested block: rewrite the line so the content sits at its own indent
        (this.lines[k] as Line).raw = ' '.repeat(offset) + stripComment(L.raw.slice(offset)).replace(/^&\S+\s*/, '');
        (this.lines[k] as Line).indent = offset;
        this.i = k;
        const v = this.node(offset);
        if (anchor !== undefined) this.anchors.set(anchor, v);
        out.push(v);
      } else out.push(this.value(content, L.n, k, indent, true));
    }
    return out;
  }

  blockScalar(header: string, k: number, parentIndent: number): string {
    const fold = header[0] === '>';
    const chomp = /-/.test(header) ? 'strip' : /\+/.test(header) ? 'keep' : 'clip';
    const body: string[] = [];
    let j = k + 1;
    let ind = -1;
    for (; j < this.lines.length; j++) {
      const L = this.lines[j] as Line;
      if (L.raw.trim() === '') { body.push(''); continue; }
      if (ind < 0) { if (L.indent <= parentIndent) break; ind = L.indent; }
      if (L.indent < ind) break;
      body.push(L.raw.slice(ind));
    }
    this.i = j;
    while (body.length && body[body.length - 1] === '' && chomp !== 'keep') body.pop();
    let text = '';
    if (fold) {
      body.forEach((l, idx) => { text += l; if (idx < body.length - 1) text += l === '' || body[idx + 1] === '' || /^\s/.test(l) || /^\s/.test(body[idx + 1] as string) ? '\n' : ' '; });
    } else text = body.join('\n');
    if (chomp !== 'strip' && body.length) text += '\n';
    return text;
  }

  /** A flow collection (possibly over several lines), a quoted scalar, an alias, or a plain scalar. */
  inline(t: string, n: number, k: number): unknown {
    if (t.startsWith('!')) throw new YamlError('custom tags are not allowed', n);
    if (t[0] === '{' || t[0] === '[') {
      let s = t;
      let j = k;
      while (!this.balanced(s)) {
        j++;
        if (j >= this.lines.length) throw new YamlError('unclosed flow collection', n);
        s += ' ' + stripComment((this.lines[j] as Line).raw).trim();
      }
      this.i = j + 1;
      const f = new Flow(s, n, this);
      const v = f.value();
      f.end();
      return v;
    }
    const f = new Flow(t, n, this);
    const v = f.scalar(false);
    f.end();
    return v;
  }

  balanced(s: string): boolean {
    let depth = 0; let q = '';
    for (let i = 0; i < s.length; i++) {
      const c = s[i] as string;
      if (q) { if (q === '"' && c === '\\') i++; else if (c === q) q = ''; }
      else if (c === '"' || c === "'") { if (i === 0 || /[\s[{,:]/.test(s[i - 1] as string)) q = c; }
      else if (c === '{' || c === '[') depth++;
      else if (c === '}' || c === ']') depth--;
    }
    return depth <= 0;
  }
}

class Flow {
  p = 0;
  constructor(readonly s: string, readonly n: number, readonly parser: Parser) {}
  ws(): void { while (this.p < this.s.length && /\s/.test(this.s[this.p] as string)) this.p++; }
  end(): void { this.ws(); if (this.p < this.s.length) throw new YamlError('unexpected text after value', this.n); }
  value(): unknown {
    this.ws();
    const c = this.s[this.p];
    if (c === '{') return this.obj();
    if (c === '[') return this.arr();
    return this.scalar(true);
  }
  obj(): Obj {
    this.p++;
    const out: Obj = {};
    for (;;) {
      this.ws();
      if (this.s[this.p] === '}') { this.p++; return out; }
      const key = String(this.scalar(true, true) ?? '');
      this.ws();
      let v: unknown = null;
      if (this.s[this.p] === ':') { this.p++; this.ws(); if (this.s[this.p] !== ',' && this.s[this.p] !== '}') v = this.value(); }
      if (!isKey(key)) throw new YamlError('key not allowed', this.n);
      if (key === '<<') { if (v === null || typeof v !== 'object' || Array.isArray(v)) throw new YamlError('merge key needs a map', this.n); for (const [mk, mv] of Object.entries(v as Obj)) if (!(mk in out)) out[mk] = mv; }
      else { if (Object.prototype.hasOwnProperty.call(out, key)) throw new YamlError(`duplicate key "${key}"`, this.n); out[key] = v; }
      this.ws();
      if (this.s[this.p] === ',') this.p++;
      else if (this.s[this.p] !== '}') throw new YamlError('expected , or }', this.n);
    }
  }
  arr(): unknown[] {
    this.p++;
    const out: unknown[] = [];
    for (;;) {
      this.ws();
      if (this.s[this.p] === ']') { this.p++; return out; }
      if (this.p >= this.s.length) throw new YamlError('unclosed flow sequence', this.n);
      out.push(this.value());
      this.ws();
      if (this.s[this.p] === ',') this.p++;
      else if (this.s[this.p] !== ']') throw new YamlError('expected , or ]', this.n);
    }
  }
  scalar(inFlow: boolean, isKeyPos = false): unknown {
    this.ws();
    const c = this.s[this.p];
    if (c === '"' || c === "'") {
      let j = this.p + 1;
      for (; j < this.s.length; j++) {
        if (c === '"' && this.s[j] === '\\') j++;
        else if (this.s[j] === c) { if (c === "'" && this.s[j + 1] === "'") j++; else break; }
      }
      if (j >= this.s.length) throw new YamlError('unclosed quote', this.n);
      const body = this.s.slice(this.p + 1, j);
      this.p = j + 1;
      return c === '"' ? unquoteDouble(body, this.n) : body.replace(/''/g, "'");
    }
    if (c === '!') throw new YamlError('custom tags are not allowed', this.n);
    if (c === '*') {
      const m = /^\*([^\s,\[\]{}]+)/.exec(this.s.slice(this.p));
      if (!m) throw new YamlError('bad alias', this.n);
      this.p += m[0].length;
      const name = m[1] as string;
      if (!this.parser.anchors.has(name)) throw new YamlError(`unknown anchor "${name}"`, this.n);
      return structuredClone(this.parser.anchors.get(name));
    }
    if (c === '&') {
      const m = /^&([^\s,\[\]{}]+)\s*/.exec(this.s.slice(this.p));
      if (!m) throw new YamlError('bad anchor', this.n);
      this.p += m[0].length;
      const v = this.value();
      this.parser.anchors.set(m[1] as string, v);
      return v;
    }
    let j = this.p;
    while (j < this.s.length) {
      const d = this.s[j] as string;
      if (inFlow && (d === ',' || d === ']' || d === '}')) break;
      if (inFlow && isKeyPos && d === ':' && (j + 1 >= this.s.length || /[\s,\]}]/.test(this.s[j + 1] as string))) break;
      j++;
    }
    const text = this.s.slice(this.p, j).trim();
    this.p = j;
    return plainScalar(text, this.n);
  }
}

export function parseYaml(text: string): unknown {
  return new Parser(text).document();
}

// ---------- writer ----------

const SAFE_PLAIN = /^[A-Za-z_./][A-Za-z0-9_./@+-]*(?: [A-Za-z0-9_./@+-]+)*$/;

function scalarText(v: unknown): string {
  if (v === null) return 'null';
  if (typeof v === 'boolean') return v ? 'true' : 'false';
  if (typeof v === 'number') {
    if (!Number.isFinite(v)) throw new Error('Cannot write NaN or Infinity.');
    return Object.is(v, -0) ? '0' : String(v);
  }
  const s = String(v);
  if (SAFE_PLAIN.test(s) && typeof plainScalar(s, 0) === 'string' && s !== '<<') return s;
  return JSON.stringify(s);
}

const keyText = (k: string): string => (SAFE_PLAIN.test(k) && typeof plainScalar(k, 0) === 'string' ? k : JSON.stringify(k));
const isObj = (v: unknown): v is Obj => typeof v === 'object' && v !== null && !Array.isArray(v);

function emit(v: unknown, indent: number, out: string[]): void {
  const pad = ' '.repeat(indent);
  if (Array.isArray(v)) {
    for (const x of v) {
      if (Array.isArray(x) ? x.length > 0 : isObj(x) && Object.keys(x).length > 0) {
        const sub: string[] = [];
        emit(x, indent + 2, sub);
        out.push(pad + '- ' + (sub[0] as string).slice(indent + 2), ...sub.slice(1));
      } else out.push(pad + '- ' + inlineEmpty(x));
    }
  } else if (isObj(v)) {
    for (const [k, x] of Object.entries(v)) {
      if (x === undefined) continue;
      if (Array.isArray(x) ? x.length > 0 : isObj(x) && Object.keys(x).length > 0) {
        out.push(`${pad}${keyText(k)}:`);
        emit(x, indent + 2, out);
      } else out.push(`${pad}${keyText(k)}: ${inlineEmpty(x)}`);
    }
  }
}

const inlineEmpty = (x: unknown): string => (Array.isArray(x) ? '[]' : isObj(x) ? '{}' : scalarText(x));

/** Block-style YAML, 2-space indent, strings quoted whenever plain would read back as another type. Round-trips with `parseYaml`. */
export function stringifyYaml(value: unknown): string {
  if (!(Array.isArray(value) ? value.length > 0 : isObj(value) && Object.keys(value).length > 0)) return inlineEmpty(value) + '\n';
  const out: string[] = [];
  emit(value, 0, out);
  return out.join('\n') + '\n';
}
