// Pure helpers of the script language shared by films and tasks: key-value text (`value "k" of x`), the text of an operator result,
// and the text, maths and date functions. No DOM, no storage, no clock: `today()` is given its date by the caller.

/** A value of the language: a number, text, a yes/no, a list (ordered, any values) or a record (text keys to values, in the order they were added). Lists and records are never changed in place: a change makes a copy. */
export type Val = number | string | boolean | VList | VRec | VUnknown | VObj;
/**
 * A thing of the model the script can name and ask (docs-features/animation-script.md, "Objects and relations"). Pure data: the kind, a
 * stable `key` (the GlobalId of an element, the guid of an issue, else the name) and the `name` it reads as text, worked out when the
 * object is made. It holds no reference to the model, so it can be kept in a name, put in a list, shown by `json()` and carried from
 * one chunk of an `xray live` session to the next.
 */
export type ObjKind = 'element' | 'storey' | 'type' | 'set' | 'system' | 'view' | 'issue' | 'file' | 'model' | 'node';
export interface VObj { readonly obj: ObjKind; readonly key: string; readonly name: string }
export const OBJ_KINDS: readonly ObjKind[] = ['element', 'storey', 'type', 'set', 'system', 'view', 'issue', 'file', 'model', 'node'];
export const mkObj = (obj: ObjKind, key: string, name: string = key): VObj => Object.freeze({ obj, key, name });
export const isObj = (v: unknown): v is VObj => typeof v === 'object' && v !== null && typeof (v as VObj).obj === 'string' && typeof (v as VObj).key === 'string';
/** The text an object gives where text is expected: the name of an element (its GlobalId when it has none), the name of the others (the title of an issue). */
export const objText = (v: VObj): string => v.name;
/**
 * A property the viewer cannot know: the element has no source file, or the full property index is off, failed or still building, and the
 * kept record does not hold the key. It reads as empty text ("") wherever text is needed, `is empty` is false for it, `is unknown` true.
 */
export interface VUnknown { readonly unknown: true }
export const UNKNOWN: VUnknown = Object.freeze({ unknown: true as const });
export const isUnknown = (v: unknown): v is VUnknown => v === UNKNOWN;
export type VList = readonly Val[];
export type VRec = ReadonlyMap<string, Val>;

/** A built-in refused its arguments: the compiler turns it into a diagnostic at the call (`code`: one of the `list.*` codes of the catalogue). */
export class FnError extends Error {
  constructor(
    message: string,
    readonly hint?: string,
    readonly code?: string,
    readonly args?: Record<string, string | number>,
  ) {
    super(message);
  }
}

const num = (n: number): string => (Number.isInteger(n) ? String(n) : String(Math.round(n * 1e6) / 1e6));

// ---------------------------------------------------------------- lists and records

/** The limits of a list or record value. */
export const LIST_LIMITS = { items: 10_000, depth: 16, keys: 1000 } as const;

export const isList = (v: unknown): v is VList => Array.isArray(v);
export const isRec = (v: unknown): v is VRec => v instanceof Map;
export const isContainer = (v: unknown): v is VList | VRec => Array.isArray(v) || v instanceof Map;

/** The operator result a list or record was made from: such a value shows itself as `renderJson` always did (lines), so a script that treated `the result` as text keeps working. */
const origins = new WeakMap<object, unknown>();
export const isFromOp = (v: Val): boolean => typeof v === 'object' && origins.has(v);

/** A short name of a kind of value, for messages: `a number`, `text`, `a yes/no value`, `a list`, `a record`. */
export const typeName = (v: Val): string => (typeof v === 'number' ? 'a number' : typeof v === 'string' ? 'text' : typeof v === 'boolean' ? 'a yes/no value' : isUnknown(v) ? 'an unknown value' : isObj(v) ? objKindName(v.obj) : isList(v) ? 'a list' : 'a record');
/** `an element`, `a storey`, `the model`: the name of a kind for messages. */
export const objKindName = (k: ObjKind): string => (k === 'model' ? 'the model' : `${/^[aeiou]/.test(k) ? 'an' : 'a'} ${k}`);

export const tooLong = (n: number): FnError => new FnError(`A list can hold at most ${LIST_LIMITS.items} items (this one has ${n}).`, 'Work on part of it with `items 1 to 100 of`, or keep only what you need.', 'list.too-long', { max: LIST_LIMITS.items, n });
const tooDeep = (): FnError => new FnError(`Lists and records can be nested at most ${LIST_LIMITS.depth} deep.`, 'Flatten the value: keep the inner list in its own name.', 'list.too-deep', { max: LIST_LIMITS.depth });
const tooManyKeys = (n: number): FnError => new FnError(`A record can hold at most ${LIST_LIMITS.keys} fields (this one has ${n}).`, 'Use a list of records instead of one record with a field for each row.', 'list.too-many-keys', { max: LIST_LIMITS.keys, n });

/** Check the limits of a value built by the script (length, fields, nesting; `depth` is how deep the value already sits). Throws a FnError. */
export function checkLimits(v: Val, depth = 1): void {
  if (!isContainer(v)) return;
  if (depth > LIST_LIMITS.depth) throw tooDeep();
  if (isList(v)) {
    if (v.length > LIST_LIMITS.items) throw tooLong(v.length);
    for (const x of v) checkLimits(x, depth + 1);
  } else {
    if (v.size > LIST_LIMITS.keys) throw tooManyKeys(v.size);
    for (const x of v.values()) checkLimits(x, depth + 1);
  }
}

/** The depth of nesting of a value: 0 for a scalar, 1 for a list of scalars. */
export function depthOf(v: Val): number {
  if (!isContainer(v)) return 0;
  let m = 0;
  for (const x of isList(v) ? v : v.values()) m = Math.max(m, depthOf(x));
  return m + 1;
}

/** A JSON value as a value of the language (null is empty text). Throws a FnError when it is over a limit. */
export function valOf(json: unknown, depth = 1): Val {
  if (json === null || json === undefined) return '';
  if (typeof json === 'string' || typeof json === 'boolean') return json;
  if (typeof json === 'number') return Number.isFinite(json) ? json : String(json);
  if (Array.isArray(json)) {
    if (depth > LIST_LIMITS.depth) throw tooDeep();
    if (json.length > LIST_LIMITS.items) throw tooLong(json.length);
    return json.map((x) => valOf(x, depth + 1));
  }
  if (typeof json === 'object') {
    if (depth > LIST_LIMITS.depth) throw tooDeep();
    const entries = Object.entries(json as Record<string, unknown>);
    if (entries.length > LIST_LIMITS.keys) throw tooManyKeys(entries.length);
    return new Map(entries.map(([k, x]) => [k, valOf(x, depth + 1)]));
  }
  return String(json);
}

/** The value of an operator result (`the result`): a number, text or yes/no as itself; a list or record as the real value, which still reads as text exactly as `renderJson` does. A result over a limit stays that text. */
export function resultVal(json: unknown): Val {
  if (json === null || typeof json !== 'object') return valOf(json);
  try {
    const v = valOf(json);
    origins.set(v as object, json);
    return v;
  } catch (e) {
    if (e instanceof FnError) return renderJson(json);
    throw e;
  }
}

/** A value as JSON (a record is an object, a list an array); what an operator is given. A value made from an operator result gives that result back. */
export function jsonOfVal(v: Val): unknown {
  if (typeof v !== 'object') return v;
  if (isUnknown(v)) return '';
  if (isObj(v)) return { kind: v.obj, name: v.name, key: v.key };
  if (origins.has(v)) return origins.get(v);
  if (isList(v)) return v.map(jsonOfVal);
  return Object.fromEntries([...v.entries()].map(([k, x]) => [k, jsonOfVal(x)]));
}

/**
 * A value as the parameter of an operator: like `jsonOfVal`, but an object is what operators take for it. An element is its GlobalId, an
 * issue its guid (operators accept the guid or `#number`), the others (storey, type, set, system, view, file, model) their name.
 */
export function paramOfVal(v: Val): unknown {
  if (typeof v !== 'object') return v;
  if (isObj(v)) return v.obj === 'element' || v.obj === 'issue' ? v.key : v.name;
  if (isUnknown(v) || origins.has(v)) return jsonOfVal(v);
  if (isList(v)) return v.map(paramOfVal);
  return Object.fromEntries([...v.entries()].map(([k, x]) => [k, paramOfVal(x)]));
}

/** A value as text: a list as `[a, b]`, a record as `{k: v}` (text without quotes); a list or record of an operator result as lines, as `renderJson` writes it. */
export function showVal(v: Val): string {
  if (typeof v === 'string') return v;
  if (typeof v === 'boolean') return v ? 'true' : 'false';
  if (typeof v === 'number') return num(v);
  if (isUnknown(v)) return '';
  if (isObj(v)) return objText(v);
  if (origins.has(v)) return renderJson(origins.get(v));
  if (isList(v)) return `[${v.map(showVal).join(', ')}]`;
  return `{${[...v.entries()].map(([k, x]) => `${k}: ${showVal(x)}`).join(', ')}}`;
}
const fmtVal = showVal;

/** A value as it would be written in a script: text in quotes. For messages. */
export const writeVal = (v: Val): string => (typeof v === 'string' ? `"${v}"` : isObj(v) ? (v.obj === 'model' ? 'the model' : `${v.obj} "${v.obj === 'issue' ? v.name : v.key}"`) : isList(v) ? `[${v.map(writeVal).join(', ')}]` : isRec(v) ? `{${[...v.entries()].map(([k, x]) => `${k}: ${writeVal(x)}`).join(', ')}}` : showVal(v));

/** Whether two values are the same: text without regard to case, numbers by value, a number and the text of it alike, lists and records by their parts. */
export function sameVal(a: Val, b: Val): boolean {
  if (isUnknown(a)) a = '';
  if (isUnknown(b)) b = '';
  // two objects are the same object when they are of one kind and have one key; an object and anything else compare as the text of the object
  if (isObj(a) && isObj(b)) return a.obj === b.obj && a.key === b.key;
  // an element is also equal to its GlobalId as text (`it` is that text), so old comparisons and `list contains it` keep working
  if (isObj(a) && a.obj === 'element' && typeof b === 'string' && b.toLowerCase() === a.key.toLowerCase()) return true;
  if (isObj(b) && b.obj === 'element' && typeof a === 'string' && a.toLowerCase() === b.key.toLowerCase()) return true;
  if (isObj(a)) a = objText(a);
  if (isObj(b)) b = objText(b);
  if (typeof a === 'object' && origins.has(a) && typeof b === 'string') return showVal(a).toLowerCase() === b.toLowerCase();
  if (typeof b === 'object' && origins.has(b) && typeof a === 'string') return showVal(b).toLowerCase() === a.toLowerCase();
  if (isList(a) && isList(b)) return a.length === b.length && a.every((x, i) => sameVal(x, b[i]!));
  if (isRec(a) && isRec(b)) return a.size === b.size && [...a.entries()].every(([k, x]) => b.has(k) && sameVal(x, b.get(k)!));
  if (isContainer(a) || isContainer(b)) return false;
  if (typeof a === 'boolean' || typeof b === 'boolean') return a === b;
  if (typeof a === 'number' && typeof b === 'number') return Math.abs(a - b) < 1e-9;
  if (typeof a === 'string' && typeof b === 'string') return a.toLowerCase() === b.toLowerCase();
  const n = typeof a === 'number' ? a : Number(a);
  const m = typeof b === 'number' ? b : Number(b);
  return (typeof a === 'string' ? a.trim() !== '' : true) && (typeof b === 'string' ? b.trim() !== '' : true) && Math.abs(n - m) < 1e-9;
}

/** Counting from 1, or from the end with a negative number (-1 is the last): the 0-based place, or null when outside a list of `length` items. */
export function placeOf(index: number, length: number): number | null {
  const i = index < 0 ? length + index : index - 1;
  return i >= 0 && i < length ? i : null;
}

const notAList = (v: Val, what: string): FnError => new FnError(`${what} needs a list, and this is ${typeName(v)}.`, 'Make one with [1, 2, 3], list(1, 2, 3) or split("a,b", ",").', 'list.not-a-list', { what, got: typeName(v) });
export const listOf = (v: Val, what: string): VList => {
  if (!isList(v)) throw notAList(v, what);
  return v;
};
export const recOf = (v: Val, what: string): VRec => {
  if (!isRec(v)) throw new FnError(`${what} needs a record, and this is ${typeName(v)}.`, 'Make one with {name: "Wall", height: 3}.', 'list.not-a-record', { what, got: typeName(v) });
  return v;
};

/** The field of a record by name: exactly, else without regard to case. undefined when it has none. */
export function recGet(r: VRec, key: string): Val | undefined {
  const hit = r.get(key);
  if (hit !== undefined) return hit;
  const lower = key.toLowerCase();
  for (const [k, x] of r) if (k.toLowerCase() === lower) return x;
  return undefined;
}
/** The key a record already has for a name (without regard to case), or the name itself. */
export function recKey(r: VRec, key: string): string {
  if (r.has(key)) return key;
  const lower = key.toLowerCase();
  for (const k of r.keys()) if (k.toLowerCase() === lower) return k;
  return key;
}

export interface SortOptions {
  descending?: boolean;
  numeric?: boolean;
  /** Records: sort by this field. */
  by?: string;
}

/** The items sorted: numbers as numbers, text in natural order without regard to case; with `by`, the records by a field. The sort is stable. */
export function sortList(l: VList, o: SortOptions): VList {
  const key = (x: Val, i: number): Val => {
    if (o.by === undefined) return x;
    if (!isRec(x)) throw new FnError(`Item ${i + 1} is ${typeName(x)}, so the list cannot be sorted by \`${o.by}\`.`, 'Sorting by a field needs a list of records, like sort rows by status.', 'list.not-a-record', { what: `Sorting by ${o.by}`, got: typeName(x) });
    return recGet(x, o.by) ?? '';
  };
  const keyed = l.map((x, i) => ({ x, k: key(x, i) }));
  if (o.by !== undefined && l.length > 0 && !l.some((x) => isRec(x) && recGet(x, o.by!) !== undefined)) {
    const fields = [...new Set(l.flatMap((x) => (isRec(x) ? [...x.keys()] : [])))];
    throw new FnError(`No record of the list has a field \`${o.by}\`.`, `${nearestOf(o.by, fields)}The fields are ${fields.slice(0, 8).join(', ') || '(none)'}.`.trim(), 'list.field-unknown', { name: o.by, list: fields.slice(0, 8).join(', ') });
  }
  const numOf = (v: Val): number => {
    const n = typeof v === 'number' ? v : typeof v === 'string' && v.trim() !== '' ? Number(v) : NaN;
    if (Number.isNaN(n)) throw new FnError(`${writeVal(v)} is not a number, so the list cannot be sorted numerically.`, 'Leave out `numerically` to sort as text.', 'list.sort-number', { value: writeVal(v) });
    return n;
  };
  let sorted: typeof keyed;
  if (o.numeric) sorted = keyed.map((e) => ({ ...e, n: numOf(e.k) })).sort((a, b) => a.n - b.n);
  else {
    const allNum = keyed.every((e) => typeof e.k === 'number');
    sorted = [...keyed].sort((a, b) => {
      if (allNum) return (a.k as number) - (b.k as number);
      const x = showVal(a.k);
      const y = showVal(b.k);
      return x.localeCompare(y, 'en', { numeric: true, sensitivity: 'base' }) || (x < y ? -1 : x > y ? 1 : 0);
    });
  }
  if (o.descending) sorted.reverse();
  return sorted.map((e) => e.x);
}

function nearestOf(word: string, names: string[]): string {
  const w = word.toLowerCase();
  const near = names.filter((n) => n.toLowerCase().startsWith(w.slice(0, 3)) || w.startsWith(n.toLowerCase().slice(0, 3)));
  return near.length ? `Did you mean \`${near[0]}\`? ` : '';
}

/** The functions of lists and records: name -> [fewest, most arguments, usage]. */
export const LIST_FUNCTIONS: Readonly<Record<string, readonly [number, number, string]>> = {
  list: [0, 255, 'list(a, b, ...)'],
  reverse: [1, 1, 'reverse(list)'],
  unique: [1, 1, 'unique(list)'],
  join: [1, 2, 'join(list) or join(list, separator)'],
  split: [1, 2, 'split(text) or split(text, separator)'],
  sum: [1, 1, 'sum(list)'],
  count: [1, 1, 'count(list)'],
  keys: [1, 1, 'keys(record)'],
  values: [1, 1, 'values(record)'],
  json: [1, 1, 'json(x)'],
  fromJson: [1, 1, 'fromJson(text)'],
};

/** Run one of the functions of lists on worked-out arguments. */
export function callList(name: string, a: Val[]): Val {
  switch (name) {
    case 'list':
      checkLimits(a);
      return a;
    case 'reverse':
      return [...listOf(a[0]!, '`reverse`')].reverse();
    case 'unique': {
      const out: Val[] = [];
      for (const x of listOf(a[0]!, '`unique`')) if (!out.some((y) => sameVal(x, y) && typeof x === typeof y)) out.push(x);
      return out;
    }
    case 'join':
      return listOf(a[0]!, '`join`').map(showVal).join(a.length > 1 ? showVal(a[1]!) : ', ');
    case 'split': {
      const text = showVal(a[0]!);
      const sep = a.length > 1 ? showVal(a[1]!) : ',';
      if (sep === '') throw new FnError('The separator of `split` is empty.', 'Give the text to split at, like split(names, ",").');
      const parts = text === '' ? [] : text.split(sep);
      if (parts.length > LIST_LIMITS.items) throw tooLong(parts.length);
      return parts;
    }
    case 'sum': {
      let total = 0;
      for (const x of listOf(a[0]!, '`sum`')) {
        const n = typeof x === 'number' ? x : typeof x === 'string' && x.trim() !== '' ? Number(x) : NaN;
        if (Number.isNaN(n)) throw new FnError(`${writeVal(x)} is not a number, so the list cannot be added up.`, 'Add up a list of numbers: sum([1, 2, 3]).', 'list.as-number', { what: writeVal(x) });
        total += n;
      }
      return total;
    }
    case 'count':
      return isRec(a[0]!) ? (a[0] as VRec).size : listOf(a[0]!, '`count`').length;
    case 'keys':
      return [...recOf(a[0]!, '`keys`').keys()];
    case 'values':
      return [...recOf(a[0]!, '`values`').values()];
    case 'json':
      return JSON.stringify(jsonOfVal(a[0]!));
    case 'fromJson': {
      const text = showVal(a[0]!);
      let parsed: unknown;
      try {
        parsed = JSON.parse(text);
      } catch {
        throw new FnError(`"${text.length > 30 ? `${text.slice(0, 30)}...` : text}" is not JSON text.`, 'JSON writes text in double quotes: [1, 2] or {"name": "Wall"}. Inside a script text write a double quote twice, or build the text with json(x).', 'list.json', { text: text.slice(0, 30) });
      }
      return valOf(parsed);
    }
  }
  throw new FnError(`No function ${name}.`);
}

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

const number = (v: Val, what: string): number => {
  if (typeof v !== 'number') throw new FnError(`${what} needs a number, and this is ${typeName(v)}.`, isContainer(v) ? 'Take one item out first: item 1 of it, or add them up with sum(it).' : undefined, isContainer(v) ? 'list.as-number' : undefined, isContainer(v) ? { what: typeName(v) } : undefined);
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
