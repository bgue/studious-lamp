// Units, fire ratings and text patterns of the script language. Pure: no DOM, no storage, no network, no eval, no RegExp built from
// a script's text. Used by the parser (the unit words, the static checks) and the compiler (conversion, `matches`, rating compares).

// ---------------------------------------------------------------- units

export type UnitKind = 'length' | 'area' | 'volume' | 'mass';
export type UnitName = 'm' | 'cm' | 'mm' | 'm2' | 'm3' | 'kg';

export interface UnitDef {
  name: UnitName;
  kind: UnitKind;
  /** How many SI units (m, m2, m3, kg) one of this unit is. */
  factor: number;
}

const U = (name: UnitName, kind: UnitKind, factor: number): UnitDef => ({ name, kind, factor });

/** The words that stand for a unit after a number (lower case). The glued forms `2m`, `12m2`, `30kg` read the same. */
export const UNIT_WORDS: ReadonlyMap<string, UnitDef> = new Map<string, UnitDef>([
  ['m', U('m', 'length', 1)],
  ['metre', U('m', 'length', 1)],
  ['metres', U('m', 'length', 1)],
  ['meter', U('m', 'length', 1)],
  ['meters', U('m', 'length', 1)],
  ['cm', U('cm', 'length', 0.01)],
  ['mm', U('mm', 'length', 0.001)],
  ['m2', U('m2', 'area', 1)],
  ['m²', U('m2', 'area', 1)],
  ['m3', U('m3', 'volume', 1)],
  ['m³', U('m3', 'volume', 1)],
  ['kg', U('kg', 'mass', 1)],
  ['kilogram', U('kg', 'mass', 1)],
  ['kilograms', U('kg', 'mass', 1)],
]);

export const unitOf = (word: string): UnitDef | undefined => UNIT_WORDS.get(word.toLowerCase());

/** What a kind is called in a message. */
export const KIND_NAME: Record<UnitKind, string> = { length: 'a length', area: 'an area', volume: 'a volume', mass: 'a mass' };

/** Round off the noise of a conversion (900 mm is 0.9, not 0.9000000000000001). */
export const cleanNumber = (x: number): number => (Number.isFinite(x) ? Number(x.toPrecision(12)) : x);

// ---------------------------------------------------------------- fire ratings

export interface Rating {
  /** The rating on a scale of minutes. */
  minutes: number;
  /** The letters of the class (`REI` gives `EIR`, sorted), '' when the text names none (`60 min`, `1 h`). */
  letters: string;
  /** A bare number with no letters and no unit (`60`): a rating only next to a rating that has letters or a unit. */
  plain: boolean;
}

const CLASS_LETTERS = 'REIWSMCF';
// EN 13501-2 suffixes after the minutes: self-closing (C, C0..C5), smoke (S, Sa, Sm, S200), mechanical (M), and a direction ((i->o), (o<->i)).
// They are read so the rating is one, and ignored when ratings compare (minutes and class letters decide).
const RATING_SUFFIX = String.raw`(?:\s*-?\s*(?:C\d?|S(?:a|m|200)?|M))*(?:\s*\(\s*[io]\s*(?:->|<->|→|↔)\s*[io]\s*\))?`;
// a class may carry a performance digit (EI1, EI2, EW) written apart from the minutes: `EI2 30`, `EI2-30`
const RATING_CLASS = new RegExp(String.raw`^([${CLASS_LETTERS}]{1,4})(?:[12](?=[\s-]))?\s*-?\s*(\d{1,4}(?:\.\d+)?)(?:\s*min(?:s|utes?)?)?` + RATING_SUFFIX + '$', 'i');
const RATING_MIN = /^(\d{1,4}(?:\.\d+)?)\s*(?:min|mins|minute|minutes)$/i;
const RATING_HOUR = /^(\d{1,3}(?:\.\d+)?)\s*(?:h|hr|hrs|hour|hours)$/i;
const RATING_PLAIN = /^\d{1,4}(?:\.\d+)?$/;

/** Does a value read as a fire rating? Numbers and numeric text read as plain minutes. */
export function readRating(v: unknown): Rating | null {
  if (typeof v === 'number') return Number.isFinite(v) && v >= 0 ? { minutes: v, letters: '', plain: true } : null;
  if (typeof v !== 'string') return null;
  const s = v.trim();
  if (s === '' || s.length > 32) return null;
  const hour = RATING_HOUR.exec(s);
  if (hour) return { minutes: Number(hour[1]) * 60, letters: '', plain: false };
  const min = RATING_MIN.exec(s);
  if (min) return { minutes: Number(min[1]), letters: '', plain: false };
  const cls = RATING_CLASS.exec(s);
  if (cls) return { minutes: Number(cls[2]), letters: [...new Set(cls[1]!.toUpperCase())].sort().join(''), plain: false };
  if (RATING_PLAIN.test(s)) return { minutes: Number(s), letters: '', plain: true };
  return null;
}

type CmpOp = '=' | '<>' | '<' | '>' | '<=' | '>=';

/** Compare two values as fire ratings, or `undefined` when they do not both read as one (or are both plain numbers): the caller compares as before. */
export function compareRatings(a: unknown, b: unknown, op: CmpOp): boolean | undefined {
  const x = readRating(a);
  const y = readRating(b);
  if (!x || !y || (x.plain && y.plain)) return undefined;
  const has = (big: Rating, small: Rating): boolean => [...small.letters].every((l) => big.letters.includes(l));
  // a plain number is only minutes: it has no class to lack
  const covers = (big: Rating, small: Rating): boolean => big.plain || small.plain || has(big, small);
  const same = x.plain || y.plain || x.letters === y.letters;
  const m = Math.abs(x.minutes - y.minutes) < 1e-9 ? 0 : x.minutes < y.minutes ? -1 : 1;
  switch (op) {
    case '=':
      return m === 0 && same;
    case '<>':
      return !(m === 0 && same);
    case '>':
      return m > 0 && covers(x, y);
    case '>=':
      return m >= 0 && covers(x, y);
    case '<':
      return m < 0 && covers(y, x);
    case '<=':
      return m <= 0 && covers(y, x);
  }
}

// ---------------------------------------------------------------- patterns (matches)

type Item =
  | { t: 'lit'; c: string }
  | { t: 'digit' }
  | { t: 'letter' }
  | { t: 'one' }
  | { t: 'star' }
  | { t: 'set'; chars: string[]; ranges: Array<[string, string]> };

export interface Pattern {
  items: Item[];
}
export interface PatternFault {
  /** A short sentence for the message, ending with no full stop. */
  why: string;
}

/** The longest pattern accepted. */
export const MAX_PATTERN = 200;

/** Read a pattern. Never builds a RegExp. */
export function compilePattern(src: string): Pattern | PatternFault {
  const cs = Array.from(src);
  if (cs.length > MAX_PATTERN) return { why: `the pattern is longer than ${MAX_PATTERN} characters` };
  const items: Item[] = [];
  for (let i = 0; i < cs.length; i++) {
    const c = cs[i]!;
    if (c === '\\') {
      if (i + 1 >= cs.length) return { why: 'it ends with a lone `\\`' };
      items.push({ t: 'lit', c: cs[++i]! });
    } else if (c === '#') items.push({ t: 'digit' });
    else if (c === '@') items.push({ t: 'letter' });
    else if (c === '?') items.push({ t: 'one' });
    else if (c === '*') {
      if (items[items.length - 1]?.t !== 'star') items.push({ t: 'star' });
    } else if (c === '[') {
      const set: Extract<Item, { t: 'set' }> = { t: 'set', chars: [], ranges: [] };
      let closed = false;
      for (i++; i < cs.length; i++) {
        let d = cs[i]!;
        if (d === ']') {
          closed = true;
          break;
        }
        if (d === '\\') {
          if (i + 1 >= cs.length) break;
          d = cs[++i]!;
        }
        if (cs[i + 1] === '-' && i + 2 < cs.length && cs[i + 2] !== ']') {
          let e = cs[i + 2]!;
          i += 2;
          if (e === '\\') {
            if (i + 1 >= cs.length) break;
            e = cs[++i]!;
          }
          if (e.codePointAt(0)! < d.codePointAt(0)!) return { why: `the range \`${d}-${e}\` runs backwards` };
          set.ranges.push([d, e]);
        } else set.chars.push(d);
      }
      if (!closed) return { why: 'a `[` is never closed with `]`' };
      if (!set.chars.length && !set.ranges.length) return { why: 'a set `[]` is empty' };
      items.push(set);
    } else if (c === ']') items.push({ t: 'lit', c });
    else items.push({ t: 'lit', c });
  }
  return { items };
}

export const isPatternFault = (p: Pattern | PatternFault): p is PatternFault => 'why' in p;

const LETTER = /^\p{L}$/u;
const sameChar = (a: string, b: string, exact: boolean): boolean => a === b || (!exact && a.toLowerCase() === b.toLowerCase());

function itemTakes(it: Item, ch: string, exact: boolean): boolean {
  switch (it.t) {
    case 'lit':
      return sameChar(it.c, ch, exact);
    case 'digit':
      return ch >= '0' && ch <= '9';
    case 'letter':
      return LETTER.test(ch);
    case 'one':
      return true;
    case 'set': {
      const tries = exact ? [ch] : [ch, ch.toLowerCase(), ch.toUpperCase()];
      return tries.some((x) => it.chars.includes(x) || it.ranges.some(([lo, hi]) => x >= lo && x <= hi));
    }
    case 'star':
      return true;
  }
}

/** Does the whole text match? Linear in the text for each pattern item at worst (greedy star with one backtrack point): O(text x pattern). */
export function matchPattern(p: Pattern, text: string, exact: boolean): boolean {
  const t = Array.from(text);
  const items = p.items;
  let i = 0; // in text
  let j = 0; // in pattern
  let starJ = -1;
  let starI = 0;
  while (i < t.length) {
    const it = items[j];
    if (it && it.t === 'star') {
      starJ = j++;
      starI = i;
    } else if (it && itemTakes(it, t[i]!, exact)) {
      i++;
      j++;
    } else if (starJ >= 0) {
      j = starJ + 1;
      i = ++starI;
    } else return false;
  }
  while (items[j]?.t === 'star') j++;
  return j === items.length;
}
