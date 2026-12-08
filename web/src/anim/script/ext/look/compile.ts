// Compilers of the look statements: `ghost`, `desaturate`, `highlight`, `clear look`, `legend` and `tint ... by`
// (docs/design/script-extensions.md A.10, C.3). The kernel parses them into tree nodes; the compiler hands each to a function here.
//   ghost, desaturate, highlight, clear look  ->  one `look` cue (plus one more that ends a `highlight ... for N`)
//   tint ... by <field>                       ->  one plain `tint` cue per bucket, nothing else
//   legend                                    ->  one `legend` cue; its entries are the last `tint ... by`, or listed by hand

import type { Cue, CompileCtx, Elements, Num, Span } from '../types';
import type { Stmt, Text } from '../../ast';
import { editDistance, nearest } from '../../diagnostics';
import { makeError } from '../registry';
import { MAX_BUCKETS, MAX_STEPS, MIN_STEPS, DEFAULT_STEPS, bucketCategories, bucketNumbers, formatNumber, numberOf } from './bucket';
import type { Raw } from './bucket';
import { COLOUR_NAMES, OTHER_COLOUR, RAMP_NAMES, isPalette, isRamp, mixHex, paletteColours, rampColours } from './ramps';

type LookNode = Extract<Stmt, { kind: 'look' }>;
type LegendNode = Extract<Stmt, { kind: 'legend' }>;
type TintNode = Extract<Stmt, { kind: 'tint' }>;

export interface LegendEntry {
  colour: string;
  label: string;
}

/** What the last `tint ... by` of this compile left for a `legend` after it. */
interface LookState {
  last: { title: string; entries: LegendEntry[] } | null;
}
const states = new WeakMap<object, LookState>();
const stateOf = (c: CompileCtx): LookState => {
  let s = states.get(c);
  if (!s) states.set(c, (s = { last: null }));
  return s;
};

/** The colour a script text names: `#rrggbb` or one of the colour names. */
export function colourOf(t: Text): string | null {
  const v = t.v.trim().toLowerCase();
  if (/^#[0-9a-f]{6}$/.test(v)) return v;
  return COLOUR_NAMES[v] ?? null;
}

function colour(t: Text): string {
  const hit = colourOf(t);
  if (hit) return hit;
  const names = Object.keys(COLOUR_NAMES);
  throw makeError('look.colour-unknown', { name: t.v, names: names.join(', ') }, t, { suggestions: nearest(t.v, names) });
}

const ease = 'inOut' as const;

/** A percentage 0..100 as a fraction; `dflt` when the statement gives none. */
function percent(c: CompileCtx, n: Num | undefined, dflt: number, stmt: string, effect: string): number {
  if (!n) return dflt / 100;
  const v = c.num(n);
  if (!(v >= 0 && v <= 100)) throw makeError('look.percent-range', { n: formatNumber(v), stmt, effect }, n);
  return v / 100;
}

/** `ghost`, `desaturate`, `highlight`, `clear look`. */
export function compileLook(s: LookNode, c: CompileCtx, t: number): number {
  const dur = c.secs(s.fading, 0, 'The fading time');
  const at = (cue: Omit<Extract<Cue, { kind: 'look' }>, 'kind' | 'at' | 'dur' | 'ease' | 'line'>, when: number, d: number): void =>
    c.emit({ kind: 'look', at: when, dur: d, ease, ...cue } as Cue, s);
  if (s.op === 'clear') {
    at({ elements: s.target ? c.ref(s.target) : null, clear: true }, t, dur);
    return t + dur;
  }
  const elements = c.ref(s.target as Elements);
  c.noMatch(s.target as Elements, s.op === 'ghost' ? 'ghosted' : s.op === 'desaturate' ? 'desaturated' : 'highlighted', s.op);
  if (s.op === 'ghost') {
    at({ elements, ghost: s.off ? null : percent(c, s.amount, 85, 'ghost', 'see-through') }, t, dur);
    return t + dur;
  }
  if (s.op === 'desaturate') {
    const amount = s.off ? 0 : percent(c, s.amount, 100, 'desaturate', 'grey');
    at({ elements, saturation: s.off ? null : 1 - amount }, t, dur);
    return t + dur;
  }
  // highlight
  const rgb = s.off ? null : colour(s.colour ?? { v: 'yellow', line: s.line, col: s.col, end: s.end });
  at({ elements, highlight: rgb }, t, dur);
  if (s.for && rgb) {
    const hold = c.secs(s.for, 0, 'The time');
    at({ elements, highlight: null }, t + hold, dur);
    return t + Math.max(hold, dur);
  }
  return t + dur;
}

// ---------------------------------------------------------------- tint by

const titleOf = (field: string): string => {
  const last = field.split('.').pop() ?? field;
  return last.charAt(0).toUpperCase() + last.slice(1);
};

/** Colours of a custom list spread over `n` steps (the list is the stops of a ramp). */
function spread(list: readonly string[], n: number): string[] {
  if (list.length === 0) return [];
  if (n <= 1) return [list[0]!];
  return Array.from({ length: n }, (_, i) => {
    const p = (i / (n - 1)) * (list.length - 1);
    const j = Math.min(list.length - 2, Math.floor(p));
    return list.length === 1 ? list[0]! : mixHex(list[j]!, list[j + 1]!, p - j);
  });
}

/** The column or property names nearest to a field that has no values: by edit distance of the whole name or of the part after the last dot (nearest() would also count every name that shares three first letters, which is noise for `Pset_...` keys). */
function closestFields(field: string, names: readonly string[]): string[] {
  const w = field.toLowerCase();
  const limit = Math.max(2, Math.floor(w.length / 4));
  const scored = names
    .map((n) => {
      const l = n.toLowerCase();
      const last = l.includes('.') ? l.slice(l.lastIndexOf('.') + 1) : l;
      return { n, s: Math.min(editDistance(w, l), editDistance(w, last) + 0.25) };
    })
    .filter((x) => x.s <= limit)
    .sort((a, b) => a.s - b.s || a.n.length - b.n.length);
  return scored.length ? scored.slice(0, 3).map((x) => x.n) : nearest(field, names).filter((n) => n.toLowerCase().startsWith(w.slice(0, 5)));
}

export function compileTintBy(s: TintNode, c: CompileCtx, t: number): number {
  const by = s.by!;
  const field = by.field;
  const at: Span = by.fieldSpan;
  const dur = c.secs(s.fading, 0, 'The fading time');

  // the options, checked before the model is read
  const rampName = by.ramp?.v.trim().toLowerCase();
  if (by.ramp && rampName && !RAMP_NAMES.includes(rampName)) throw makeError('look.ramp-unknown', { name: by.ramp.v, ramps: RAMP_NAMES.filter(isRamp).join(', ') }, by.ramp, { suggestions: nearest(rampName, RAMP_NAMES) });
  if (by.ramp && by.colours) throw makeError('look.ramp-and-colours', {}, by.ramp);
  const custom = by.colours?.map(colour);
  let steps = DEFAULT_STEPS;
  if (by.steps) {
    const n = c.num(by.steps);
    if (!Number.isInteger(n) || n < MIN_STEPS || n > MAX_STEPS) throw makeError('look.steps-range', { n: formatNumber(n) }, by.steps);
    steps = n;
  } else if (custom && custom.length >= MIN_STEPS && custom.length <= MAX_STEPS) steps = custom.length;
  const from = by.from ? c.num(by.from) : undefined;
  const to = by.to ? c.num(by.to) : undefined;

  c.column(field, at);
  const ids = c.ids(s.target, 'listed');
  if (ids.length === 0) {
    c.warn('look.nothing-matched', s.target, { done: 'tinted', stmt: 'tint' });
    return t + dur;
  }
  const rows: Array<[string, Raw]> = ids.map((id) => [id, c.fact(id, field)]);
  const present = rows.filter((r) => r[1] !== null && r[1] !== undefined && String(r[1]).trim() !== '');
  if (present.length === 0) throw makeError('look.tint-field-empty', { field }, at, { suggestions: closestFields(field, c.columnNames()) });
  const sample = String(present[0]![1]);

  // categories or numbers
  const everyNumber = present.every((r) => typeof r[1] === 'number');
  const asNumbers = by.as === 'numbers' || (by.as === undefined && everyNumber);
  let buckets: Array<{ label: string; ids: string[]; colour: string }>;
  if (asNumbers) {
    const nums: Array<[string, number | null]> = rows.map(([id, v]) => [id, numberOf(v, true)]);
    if (nums.every((r) => r[1] === null)) throw makeError('look.not-numbers', { field, sample }, at);
    const r = bucketNumbers(nums, { steps, ...(from !== undefined ? { from } : {}), ...(to !== undefined ? { to } : {}) });
    const name = rampName ?? 'viridis';
    const palette = custom ?? (isPalette(name) ? paletteColours(name, r.steps) : rampColours(name, r.steps));
    let cols = custom ? spread(custom, r.steps) : palette;
    if (by.reversed) cols = [...cols].reverse();
    buckets = r.buckets.map((b) => ({ label: b.label, ids: b.ids, colour: cols[b.index]! }));
  } else {
    if (rampName && isRamp(rampName) && by.as === undefined) {
      const rs = by.rampSpan ?? by.ramp!;
      // the edit takes the blank before the word `ramp` with it
      throw makeError('look.ramp-needs-numbers', { ramp: by.ramp!.v, field, sample }, by.ramp!, { fix: [{ line: rs.line, col: rs.col - 1, end: rs.end, text: '' }] });
    }
    if (from !== undefined || to !== undefined) throw makeError('look.from-to-text', { from: formatNumber(from ?? 0), to: formatNumber(to ?? 0), field, sample }, by.from ?? by.to ?? at);
    const r = bucketCategories(rows);
    if (r.distinct > MAX_BUCKETS) c.warn('look.too-many-values', at, { field, count: r.distinct, shown: MAX_BUCKETS - 1 });
    const n = r.buckets.length;
    let cols: string[];
    if (custom) {
      cols = r.buckets.map((_, i) => custom[i] ?? OTHER_COLOUR);
      if (custom.length < r.buckets.filter((b) => !b.other).length) c.warn('look.colours-few', at, { given: custom.length, field, count: r.distinct });
    } else if (rampName && isRamp(rampName)) cols = rampColours(rampName, n);
    else cols = paletteColours(rampName ?? 'safe', n);
    if (by.reversed) cols = [...cols].reverse();
    buckets = r.buckets.map((b, i) => ({ label: b.label, ids: b.ids, colour: b.other ? OTHER_COLOUR : cols[i]! }));
  }

  for (const b of buckets) c.emit({ kind: 'tint', at: t, dur, ease, elements: { globalIds: b.ids }, colour: b.colour } as Cue, s);
  stateOf(c).last = { title: titleOf(field), entries: buckets.map((b) => ({ colour: b.colour, label: b.label })) };
  return t + dur;
}

// ---------------------------------------------------------------- legend

export function compileLegend(s: LegendNode, c: CompileCtx, t: number): number {
  if (s.off) {
    c.emit({ kind: 'legend', at: t, dur: 0, entries: null } as Cue, s);
    return t;
  }
  let title = s.title ? c.text(s.title) : undefined;
  let entries: LegendEntry[] | undefined;
  if (s.entries) entries = s.entries.map((e) => ({ colour: colour(e.colour), label: c.text(e.label) }));
  else {
    const last = stateOf(c).last;
    if (last) {
      entries = last.entries;
      title ??= last.title;
    }
  }
  if (!entries || entries.length === 0) throw makeError('look.legend-empty', {}, s);
  const dur = s.for ? c.secs(s.for, 0, 'The time') : 0;
  c.emit({ kind: 'legend', at: t, dur, ...(title ? { title } : {}), entries } as Cue, s);
  return t;
}
