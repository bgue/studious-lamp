// Bucketing of the values of `tint ... by` (docs/design/script-extensions.md A.8). Pure: values in, buckets out.
//   categories: one bucket per value, the most common first, ties by value; at most MAX_BUCKETS, the rest in a grey "Other"
//   numbers:    equal steps from the lowest to the highest value (or from A to B; values outside are clamped); empty steps are left out
//   NULL:       no value, no bucket, the element is not tinted

export type Raw = string | number | boolean | null | undefined;

/** Most buckets a categorical tint makes, the grey "Other" included. */
export const MAX_BUCKETS = 12;
export const MIN_STEPS = 2;
export const MAX_STEPS = 9;
export const DEFAULT_STEPS = 5;

export interface Bucket {
  label: string;
  /** GlobalIds in the order they came in. */
  ids: string[];
  /** The grey bucket of everything past the colours. */
  other?: true;
}

export interface Categories {
  buckets: Bucket[];
  /** How many different values there were. */
  distinct: number;
  /** Elements that had no value. */
  empty: number;
}

/** The text a value is grouped and labelled by; null for no value. */
export function categoryOf(v: Raw): string | null {
  if (v === null || v === undefined) return null;
  if (typeof v === 'boolean') return v ? 'Yes' : 'No';
  const s = String(v).trim();
  return s === '' ? null : s;
}

export function bucketCategories(rows: ReadonlyArray<readonly [string, Raw]>): Categories {
  const groups = new Map<string, string[]>();
  let empty = 0;
  for (const [id, raw] of rows) {
    const key = categoryOf(raw);
    if (key === null) {
      empty++;
      continue;
    }
    const g = groups.get(key);
    if (g) g.push(id);
    else groups.set(key, [id]);
  }
  const sorted = [...groups.entries()].sort((a, b) => b[1].length - a[1].length || (a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0));
  const distinct = sorted.length;
  const keep = distinct > MAX_BUCKETS ? MAX_BUCKETS - 1 : distinct;
  const buckets: Bucket[] = sorted.slice(0, keep).map(([label, ids]) => ({ label, ids }));
  if (distinct > keep) buckets.push({ label: 'Other', ids: sorted.slice(keep).flatMap(([, ids]) => ids), other: true });
  return { buckets, distinct, empty };
}

/** The number a value stands for, or null. A text counts when it reads as a number (`as numbers`). */
export function numberOf(v: Raw, lenient: boolean): number | null {
  if (typeof v === 'number') return Number.isFinite(v) ? v : null;
  if (lenient && typeof v === 'string' && v.trim() !== '') {
    const n = Number(v.trim().replace(',', '.'));
    return Number.isFinite(n) ? n : null;
  }
  return null;
}

/** `12`, `0.5`, `1 250`: at most three decimals, none when whole; thousands set apart with a thin space. */
export function formatNumber(n: number): string {
  const r = Math.round(n * 1000) / 1000;
  const s = String(r);
  const [i, f] = s.split('.');
  const head = Math.abs(Number(i)) > 999 ? i!.replace(/\B(?=(\d{3})+(?!\d))/g, ' ') : i!;
  return f ? `${head}.${f}` : head;
}

export interface Steps {
  /** Non-empty steps, lowest first. */
  buckets: Array<Bucket & { index: number; from: number; to: number }>;
  /** How many steps there are in all (the colours of the ramp are spread over them). */
  steps: number;
  min: number;
  max: number;
  empty: number;
}

export function bucketNumbers(rows: ReadonlyArray<readonly [string, number | null]>, o: { steps: number; from?: number; to?: number }): Steps {
  const nums = rows.filter((r): r is readonly [string, number] => r[1] !== null);
  const empty = rows.length - nums.length;
  const lo = o.from ?? Math.min(...nums.map((r) => r[1]));
  const hi = o.to ?? Math.max(...nums.map((r) => r[1]));
  const lowest = Math.min(lo, hi);
  const highest = Math.max(lo, hi);
  const steps = highest > lowest ? o.steps : 1;
  const width = (highest - lowest) / steps;
  const groups: string[][] = Array.from({ length: steps }, () => []);
  for (const [id, v] of nums) {
    const i = steps === 1 ? 0 : Math.min(steps - 1, Math.max(0, Math.floor((v - lowest) / width)));
    groups[i]!.push(id);
  }
  const buckets: Steps['buckets'] = [];
  groups.forEach((ids, i) => {
    if (ids.length === 0) return;
    const from = lowest + i * width;
    const to = i === steps - 1 ? highest : lowest + (i + 1) * width;
    const label = steps === 1 ? formatNumber(lowest) : `${formatNumber(from)} to ${formatNumber(to)}`;
    buckets.push({ label, ids, index: i, from, to });
  });
  return { buckets, steps, min: lowest, max: highest, empty };
}
