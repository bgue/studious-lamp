// Pure helpers of the script language shared by films and tasks: key-value text (`value "k" of x`), the text of an operator result,
// and the text, maths and date functions. No DOM, no storage, no clock: `today()` is given its date by the caller.

export type Val = number | string | boolean;

/** A built-in refused its arguments: the compiler turns it into a diagnostic at the call. */
export class FnError extends Error {
  constructor(
    message: string,
    readonly hint?: string,
  ) {
    super(message);
  }
}

const num = (n: number): string => (Number.isInteger(n) ? String(n) : String(Math.round(n * 1e6) / 1e6));

/** A JSON value as script text: a scalar as itself, a list as lines, an object as `key: value` lines (nested values as compact JSON). */
export function renderJson(v: unknown): string {
  if (v === null || v === undefined) return '';
  if (typeof v === 'string') return v;
  if (typeof v === 'number') return num(v);
  if (typeof v === 'boolean') return v ? 'true' : 'false';
  const one = (x: unknown): string => (typeof x === 'object' && x !== null ? JSON.stringify(x) : renderJson(x));
  if (Array.isArray(v)) return v.map(one).join('\n');
  return Object.entries(v as Record<string, unknown>).map(([k, x]) => `${k}: ${one(x)}`).join('\n');
}

/** The object a text holds when it is JSON (`{...}`), else null. */
function jsonObject(text: string): Record<string, unknown> | null {
  const t = text.trim();
  if (!t.startsWith('{')) return null;
  try {
    const o = JSON.parse(t) as unknown;
    return o !== null && typeof o === 'object' && !Array.isArray(o) ? (o as Record<string, unknown>) : null;
  } catch {
    return null;
  }
}

/** A field of a JSON value by a dotted path (`counts.open`, `items.0.name`); the whole key is tried first. */
export function jsonPath(root: unknown, path: string): unknown {
  if (root !== null && typeof root === 'object' && !Array.isArray(root) && path in (root as Record<string, unknown>)) return (root as Record<string, unknown>)[path];
  let cur: unknown = root;
  for (const part of path.split('.')) {
    if (cur === null || typeof cur !== 'object') return undefined;
    const rec = cur as Record<string, unknown>;
    const hit = Array.isArray(cur) ? (cur as unknown[])[Number(part)] : part in rec ? rec[part] : Object.entries(rec).find(([k]) => k.toLowerCase() === part.toLowerCase())?.[1];
    cur = hit;
  }
  return cur;
}

const splitLines = (text: string): string[] => (text === '' ? [] : text.split(/\r\n|\r|\n/));
const colon = (line: string): number => line.indexOf(':');

/** `value "k" of x`: the text after `k:` on the first line of x that starts with `k:` (case-insensitive); empty when there is none. A JSON object text works too. */
export function kvGet(text: string, key: string): string {
  const obj = jsonObject(text);
  if (obj) return renderJson(jsonPath(obj, key));
  const want = key.trim().toLowerCase();
  for (const line of splitLines(text)) {
    const i = colon(line);
    if (i > 0 && line.slice(0, i).trim().toLowerCase() === want) return line.slice(i + 1).trim();
  }
  return '';
}

/** `the keys of x`: the keys, in order. */
export function kvKeys(text: string): string[] {
  const obj = jsonObject(text);
  if (obj) return Object.keys(obj);
  const out: string[] = [];
  for (const line of splitLines(text)) {
    const i = colon(line);
    if (i > 0) out.push(line.slice(0, i).trim());
  }
  return out;
}

/** `put "v" into value "k" of x`: x with the line `k: v` replaced (or added at the end). */
export function kvSet(text: string, key: string, value: string): string {
  const obj = jsonObject(text);
  if (obj) {
    obj[key] = value;
    return JSON.stringify(obj);
  }
  const want = key.trim().toLowerCase();
  const lines = splitLines(text);
  const at = lines.findIndex((l) => {
    const i = colon(l);
    return i > 0 && l.slice(0, i).trim().toLowerCase() === want;
  });
  const row = `${key.trim()}: ${value.replace(/\r\n|\r|\n/g, ' ')}`;
  if (at >= 0) lines[at] = row;
  else lines.push(row);
  return lines.join('\n');
}

// ---------------------------------------------------------------- dates as YYYY-MM-DD text

const DAY = 86_400_000;
const WEEKDAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];

/** Days since 1970-01-01 of a `YYYY-MM-DD` text; null when it is not a real date. */
export function dayNumber(text: string): number | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(text.trim());
  if (!m) return null;
  const [y, mo, d] = [Number(m[1]), Number(m[2]), Number(m[3])];
  const t = Date.UTC(y, mo - 1, d);
  const back = new Date(t);
  if (back.getUTCFullYear() !== y || back.getUTCMonth() !== mo - 1 || back.getUTCDate() !== d) return null;
  return Math.round(t / DAY);
}

export const dayText = (n: number): string => new Date(n * DAY).toISOString().slice(0, 10);

/** Today as `YYYY-MM-DD`, in local time. */
export function todayText(now: Date = new Date()): string {
  const p = (n: number): string => String(n).padStart(2, '0');
  return `${now.getFullYear()}-${p(now.getMonth() + 1)}-${p(now.getDate())}`;
}

function date(v: Val, what: string): number {
  const d = typeof v === 'string' ? dayNumber(v) : null;
  if (d === null) throw new FnError(`${typeof v === 'string' ? `"${v}"` : String(v)} is not a date.`, `${what} takes a date written "YYYY-MM-DD", like "2027-03-01".`);
  return d;
}

const fmtVal = (v: Val): string => (typeof v === 'string' ? v : typeof v === 'boolean' ? (v ? 'true' : 'false') : num(v));
const number = (v: Val, what: string): number => {
  if (typeof v !== 'number') throw new FnError(`${what} needs a number, and this is ${typeof v === 'string' ? 'text' : 'a yes/no value'}.`);
  return v;
};

/** The functions of this file: name -> [fewest, most arguments, usage]. `today` is the only one that reads the clock. */
export const EXTRA_FUNCTIONS: Readonly<Record<string, readonly [number, number, string]>> = {
  length: [1, 1, 'length(text)'],
  upper: [1, 1, 'upper(text)'],
  lower: [1, 1, 'lower(text)'],
  trim: [1, 1, 'trim(text)'],
  replace: [3, 3, 'replace(text, find, with)'],
  offset: [2, 2, 'offset(find, text)'],
  pad: [2, 2, 'pad(n, width)'],
  format: [2, 2, 'format(n, decimals)'],
  sin: [1, 1, 'sin(radians)'],
  cos: [1, 1, 'cos(radians)'],
  tan: [1, 1, 'tan(radians)'],
  atan2: [2, 2, 'atan2(y, x)'],
  deg: [1, 1, 'deg(radians)'],
  rad: [1, 1, 'rad(degrees)'],
  addDays: [2, 2, 'addDays(date, n)'],
  daysBetween: [2, 2, 'daysBetween(a, b)'],
  weekday: [1, 1, 'weekday(date)'],
  today: [0, 0, 'today()'],
};

/** Run one of the functions of this file on worked-out arguments. `today` is given the date text by the caller. */
export function callExtra(name: string, a: Val[], today: () => string): Val {
  switch (name) {
    case 'length':
      return Array.from(fmtVal(a[0]!)).length;
    case 'upper':
      return fmtVal(a[0]!).toUpperCase();
    case 'lower':
      return fmtVal(a[0]!).toLowerCase();
    case 'trim':
      return fmtVal(a[0]!).trim();
    case 'replace': {
      const find = fmtVal(a[1]!);
      if (find === '') throw new FnError('The text to find is empty.', 'Give the text to replace, like replace(name, "Wall", "Slab").');
      return fmtVal(a[0]!).split(find).join(fmtVal(a[2]!));
    }
    case 'offset':
      return fmtVal(a[1]!).toLowerCase().indexOf(fmtVal(a[0]!).toLowerCase()) + 1;
    case 'pad': {
      const n = number(a[0]!, 'pad');
      const w = number(a[1]!, 'The width of pad');
      if (!Number.isInteger(w) || w < 0 || w > 40) throw new FnError(`The width of \`pad\` must be a whole number from 0 to 40 (it is ${num(w)}).`);
      const neg = n < 0;
      return (neg ? '-' : '') + num(Math.abs(n)).padStart(w, '0');
    }
    case 'format': {
      const n = number(a[0]!, 'format');
      const d = number(a[1]!, 'The decimals of format');
      if (!Number.isInteger(d) || d < 0 || d > 10) throw new FnError(`The decimals of \`format\` must be a whole number from 0 to 10 (it is ${num(d)}).`);
      return n.toFixed(d);
    }
    case 'sin':
      return Math.sin(number(a[0]!, 'sin'));
    case 'cos':
      return Math.cos(number(a[0]!, 'cos'));
    case 'tan': {
      const r = Math.tan(number(a[0]!, 'tan'));
      if (!Number.isFinite(r) || Math.abs(r) > 1e15) throw new FnError('The tangent of this angle is too large.');
      return r;
    }
    case 'atan2':
      return Math.atan2(number(a[0]!, 'atan2'), number(a[1]!, 'atan2'));
    case 'deg':
      return (number(a[0]!, 'deg') * 180) / Math.PI;
    case 'rad':
      return (number(a[0]!, 'rad') * Math.PI) / 180;
    case 'addDays': {
      const d = date(a[0]!, 'addDays');
      const n = number(a[1]!, 'The days of addDays');
      if (!Number.isInteger(n)) throw new FnError(`The days of \`addDays\` must be a whole number (it is ${num(n)}).`);
      return dayText(d + n);
    }
    case 'daysBetween':
      return date(a[1]!, 'daysBetween') - date(a[0]!, 'daysBetween');
    case 'weekday':
      return WEEKDAYS[(((date(a[0]!, 'weekday') + 4) % 7) + 7) % 7]!;
    case 'today':
      return today();
  }
  throw new FnError(`No function ${name}.`);
}
