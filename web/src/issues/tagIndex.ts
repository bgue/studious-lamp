// Field import: find the element property that carries the engineered tag (design 4.4). Pure: no DOM, no three.js.
// The scan is driven by the tags of the import, not by an index of the model: memory is bounded by the rows. One pass over the
// elements, sliced so the browser can paint between slices. `TagSource` is the seam (the loaded model, or a synthetic one in tests).

import { viewerToIfc } from '../bcf/model';
import type { Vec3 } from '../bcf/model';
import type { ElementId, SceneModel } from '../types';
import type { FieldValue, TagCandidate, TagScan, TagSource, TagTier } from './fieldTypes';
import { yieldToUi } from './importParse';

export const TIER_ORDER: readonly TagTier[] = ['exact', 'loose', 'zeros', 'token'];
export const DEFAULT_TIERS: readonly TagTier[] = ['exact', 'loose'];
/** Hits kept per tag and property; the count goes on. */
export const MAX_IDS = 8;
const MAX_TOKENS = 6;
const MAX_VALUE = 200;
const rank = (t: TagTier): number => TIER_ORDER.indexOf(t);

// ---------------------------------------------------------------- normal forms

/** `exact`: trimmed, upper case, runs of white space to one space. `loose`: exact without spaces, `-`, `_`, `/`, `.`. `zeros`: loose without leading zeros of digit runs. */
export function normaliseTag(s: string, tier: 'exact' | 'loose' | 'zeros' = 'exact'): string {
  const exact = s.trim().toUpperCase().replace(/\s+/g, ' ');
  if (tier === 'exact') return exact;
  const loose = exact.replace(/[\s\-_/.]+/g, '');
  if (tier === 'loose') return loose;
  return loose.replace(/\d+/g, (d) => d.replace(/^0+(?=\d)/, ''));
}
const looseOf = (exact: string): string => exact.replace(/[\s\-_/.]+/g, '');
const zerosOf = (loose: string): string => loose.replace(/\d+/g, (d) => d.replace(/^0+(?=\d)/, ''));
const SEP = /[\s,;|]/;
const SPLIT = /[\s,;|]+/;

/** Element rows an extended source can hand out without allocating a pair per value. */
export interface FastTagSource extends TagSource {
  each(id: ElementId, fn: (property: string, value: FieldValue) => void): void;
  name(id: ElementId): string;
}

// ---------------------------------------------------------------- accumulator

interface Entry {
  ids: number[];
  n: number;
  tier: TagTier;
}
type Keyed = number | number[];

/** The key maps of one import and the hits of every scan run against them. A STEP text scan adds to the same accumulator. */
export class TagAccumulator {
  /** Distinct tags, exact form, by index. */
  readonly tags: string[] = [];
  readonly tiers: readonly TagTier[];
  private readonly exactMap = new Map<string, number>();
  private readonly looseMap = new Map<string, Keyed>();
  private readonly zerosMap = new Map<string, Keyed>();
  private readonly useLoose: boolean;
  private readonly useZeros: boolean;
  private readonly useToken: boolean;
  /** Longest exact form among the tags: a value much longer than this cannot be a whole tag, so it is not normalised (token tier aside). */
  private maxLen = 0;
  /** A tag starts outside Latin-1: the gate cannot be used. */
  private gate2 = false;
  /** First characters (upper case, below 256) of the exact and of the loose forms: a value starting with anything else cannot match. */
  private readonly firstExact = new Uint8Array(256);
  private readonly firstLoose = new Uint8Array(256);
  /** The first-character gate is off with the zeros and token tiers (a piece may start anywhere; zeros changes the first digit). */
  private readonly gate: boolean;
  /** tag index -> property -> entry. */
  readonly entries = new Map<number, Map<string, Entry>>();
  /** property -> element -> tag index, or -2 when the element matches two tags through it. */
  private readonly elemTag = new Map<string, Map<number, number>>();
  /** Key map entries, for the memory budget. */
  get keyCount(): number { return this.exactMap.size + this.looseMap.size + this.zerosMap.size; }

  constructor(tags: Iterable<string>, tiers: readonly TagTier[] = DEFAULT_TIERS) {
    this.tiers = tiers;
    this.useLoose = tiers.includes('loose');
    this.useZeros = tiers.includes('zeros');
    this.useToken = tiers.includes('token');
    this.gate = !this.useZeros && !this.useToken;
    for (const raw of tags) {
      if (typeof raw !== 'string') continue;
      const exact = normaliseTag(raw);
      if (!exact || this.exactMap.has(exact)) continue;
      const idx = this.tags.length;
      if (exact.length > this.maxLen) this.maxLen = exact.length;
      const c0 = exact.charCodeAt(0);
      if (c0 < 256) this.firstExact[c0] = 1; else this.gate2 = true;
      const l0 = looseOf(exact).charCodeAt(0);
      if (l0 < 256) this.firstLoose[l0] = 1; else if (!Number.isNaN(l0)) this.gate2 = true;
      this.tags.push(exact);
      this.exactMap.set(exact, idx);
      if (this.useLoose) put(this.looseMap, looseOf(exact), idx);
      if (this.useZeros) put(this.zerosMap, zerosOf(looseOf(exact)), idx);
    }
  }

  indexOf(tag: string): number { return this.exactMap.get(normaliseTag(tag)) ?? -1; }

  /** Calls `hit(tagIndex, tier)` for every tag this property value stands for. The whole value first, then (tier `token`) its pieces. */
  lookup(value: string, hit: (tag: number, tier: TagTier) => void): void {
    const len = value.length;
    if (len === 0 || len > MAX_VALUE) return;
    if (this.gate && !this.gate2 && !this.mayStart(value)) return;
    // a whole-value match needs about the length of a tag (a little more for other separators); longer text only has its pieces looked at
    const whole = len <= 2 * this.maxLen + 8;
    if (!whole && !(this.useToken && SEP.test(value))) return;
    const exact = value.trim().toUpperCase();
    const ex = exact.includes('  ') || /[\t\r\n]/.test(exact) ? exact.replace(/\s+/g, ' ') : exact;
    let found = false;
    const direct = whole ? this.exactMap.get(ex) : undefined;
    if (direct !== undefined) { hit(direct, 'exact'); found = true; }
    else if (whole && (this.useLoose || this.useZeros)) {
      const lo = looseOf(ex);
      if (this.useLoose) found = this.emit(this.looseMap.get(lo), 'loose', hit);
      if (!found && this.useZeros) found = this.emit(this.zerosMap.get(zerosOf(lo)), 'zeros', hit);
    }
    if (!found && this.useToken && SEP.test(ex)) {
      const parts = ex.split(SPLIT);
      for (let i = 0, k = 0; i < parts.length && k < MAX_TOKENS; i++) {
        const p = parts[i]!;
        if (!p) continue;
        k++;
        const d = this.exactMap.get(p);
        if (d !== undefined) hit(d, 'token');
        else if (this.useLoose) this.emit(this.looseMap.get(looseOf(p)), 'token', hit);
      }
    }
  }
  /** Cheap check of the first character, no allocation. */
  private mayStart(v: string): boolean {
    let i = 0;
    const n = v.length;
    while (i < n && v.charCodeAt(i) <= 32) i++;
    if (i === n) return false;
    let c = v.charCodeAt(i);
    if (c > 255) return true;
    if (c >= 97 && c <= 122) c -= 32;
    if (this.firstExact[c]) return true;
    if (!this.useLoose) return false;
    while (i < n) {
      c = v.charCodeAt(i);
      if (c <= 32 || c === 45 || c === 95 || c === 47 || c === 46) i++;
      else break;
    }
    if (i === n) return false;
    if (c > 255) return true;
    if (c >= 97 && c <= 122) c -= 32;
    return this.firstLoose[c] === 1;
  }
  /** Can an integer value (its first character is a digit or a minus) match anything? */
  get acceptsNumbers(): boolean {
    if (!this.gate || this.gate2) return true;
    for (let c = 48; c <= 57; c++) if (this.firstExact[c] || this.firstLoose[c]) return true;
    return this.firstExact[45] === 1;
  }
  private emit(k: Keyed | undefined, tier: TagTier, hit: (tag: number, tier: TagTier) => void): boolean {
    if (k === undefined) return false;
    if (typeof k === 'number') hit(k, tier);
    else for (const t of k) hit(t, tier);
    return true;
  }

  /** Record that element `id` matches tag index `tag` through `property`. Duplicates (the same element reached twice) are not counted twice. */
  add(tag: number, property: string, id: number, tier: TagTier): void {
    let byProp = this.entries.get(tag);
    if (!byProp) this.entries.set(tag, (byProp = new Map()));
    let e = byProp.get(property);
    if (!e) byProp.set(property, (e = { ids: [], n: 0, tier }));
    else if (rank(tier) < rank(e.tier)) e.tier = tier;
    if (e.ids.includes(id)) return;
    e.n++;
    if (e.ids.length < MAX_IDS) e.ids.push(id);
    let et = this.elemTag.get(property);
    if (!et) this.elemTag.set(property, (et = new Map()));
    const prev = et.get(id);
    if (prev === undefined) et.set(id, tag);
    else if (prev !== tag) et.set(id, -2);
  }
  /** Used by `finishScan`. */
  elementTag(property: string, id: number): number | undefined { return this.elemTag.get(property)?.get(id); }
}
function put(m: Map<string, Keyed>, key: string, idx: number): void {
  if (!key) return;
  const cur = m.get(key);
  if (cur === undefined) m.set(key, idx);
  else if (typeof cur === 'number') { if (cur !== idx) m.set(key, [cur, idx]); }
  else cur.push(idx);
}

// ---------------------------------------------------------------- scanning

export interface ScanOptions {
  tiers?: readonly TagTier[];
  /** Elements per slice. Default 5,000. */
  slice?: number;
  yielder?: () => Promise<void>;
  onProgress?: (done: number, total: number) => void;
  signal?: { cancelled: boolean };
  /** Runs against the same accumulator after the model scan (the STEP text scan). */
  extra?: (acc: TagAccumulator) => Promise<void>;
}

export interface TagScanX extends TagScan {
  /** Best tier of the match of `tag` (exact form, as `normaliseTag` gives it) through `property`. */
  tierOf(tag: string, property: string): TagTier | undefined;
  /** The longest slice, ms (the UI must never block longer than that). */
  maxSliceMs: number;
  /** Key map entries (memory budget). */
  keyCount: number;
}

const now = (): number => (typeof performance !== 'undefined' ? performance.now() : Date.now());

/** Scan the elements of `source` into `acc`; returns the longest slice in ms. Cancelled: stops after the slice in hand. */
export async function scanSource(acc: TagAccumulator, source: TagSource, o: ScanOptions = {}): Promise<number> {
  const slice = Math.max(1, o.slice ?? 5000);
  const yielder = o.yielder ?? yieldToUi;
  const fast = 'each' in source ? (source as FastTagSource) : null;
  let longest = 0;
  const n = source.size;
  let property = '';
  let id = 0;
  const numbers = acc.acceptsNumbers;
  const onHit = (tag: number, tier: TagTier): void => acc.add(tag, property, id, tier);
  const onValue = (p: string, v: FieldValue): void => {
    if (typeof v === 'string') { property = p; acc.lookup(v, onHit); }
    else if (numbers && typeof v === 'number' && Number.isInteger(v)) { property = p; acc.lookup(String(v), onHit); }
  };
  for (let from = 0; from < n; from += slice) {
    if (o.signal?.cancelled) break;
    const t0 = now();
    const to = Math.min(n, from + slice);
    for (id = from; id < to; id++) {
      if (fast) fast.each(id, onValue);
      else for (const [p, v] of source.values(id)) onValue(p, v);
    }
    longest = Math.max(longest, now() - t0);
    o.onProgress?.(to, n);
    await yielder();
  }
  return longest;
}

export interface FinishOptions {
  scanned: number;
  ms: number;
  maxSliceMs?: number;
  nameOf?: (id: ElementId) => string;
}

/** Turn the hits into ranked candidates (design 4.4 steps 3 and 4). */
export function finishScan(acc: TagAccumulator, o: FinishOptions): TagScanX {
  const distinct = acc.tags.length;
  interface Stat { property: string; oneToOne: number; ambiguous: number; byTier: Record<TagTier, number>; examples: Array<{ tag: string; element: string }> }
  const stats = new Map<string, Stat>();
  const hits = new Map<string, Map<string, readonly ElementId[]>>();
  const tiers = new Map<string, Map<string, TagTier>>();
  for (const [tag, byProp] of acc.entries) {
    const key = acc.tags[tag]!;
    const hp = new Map<string, readonly ElementId[]>();
    const tp = new Map<string, TagTier>();
    hits.set(key, hp);
    tiers.set(key, tp);
    for (const [property, e] of byProp) {
      hp.set(property, e.ids);
      tp.set(property, e.tier);
      let s = stats.get(property);
      if (!s) stats.set(property, (s = { property, oneToOne: 0, ambiguous: 0, byTier: { exact: 0, loose: 0, zeros: 0, token: 0 }, examples: [] }));
      s.byTier[e.tier]++;
      if (e.n >= 2) s.ambiguous++;
      else if (acc.elementTag(property, e.ids[0]!) === tag) {
        s.oneToOne++;
        if (s.examples.length < 3) s.examples.push({ tag: key, element: o.nameOf?.(e.ids[0]!) ?? `#${e.ids[0]}` });
      }
    }
  }
  const candidates: TagCandidate[] = [...stats.values()]
    .map((s): TagCandidate => ({ ...s, coverage: distinct ? s.oneToOne / distinct : 0 }))
    .sort((a, b) => score(b) - score(a) || a.property.localeCompare(b.property));
  return {
    distinctTags: distinct,
    candidates,
    suggested: suggest(candidates),
    scanned: o.scanned,
    ms: o.ms,
    hits,
    tierOf: (tag, property) => tiers.get(tag)?.get(property),
    maxSliceMs: o.maxSliceMs ?? 0,
    keyCount: acc.keyCount,
  };
}

const score = (c: TagCandidate): number => c.oneToOne - 0.5 * c.ambiguous;

/** The top property when its coverage is at least 0.5 and its score at least twice the next; otherwise none. */
export function suggest(candidates: readonly TagCandidate[]): string[] {
  const top = candidates[0];
  if (!top || top.coverage < 0.5) return [];
  const s = score(top);
  if (s <= 0) return [];
  const next = candidates[1] ? score(candidates[1]) : 0;
  return s >= 2 * next ? [top.property] : [];
}

/** Re-rank (for tests and for a re-ordered candidate list) without scanning again. */
export const rankCandidates = (candidates: readonly TagCandidate[]): TagCandidate[] => [...candidates].sort((a, b) => score(b) - score(a) || a.property.localeCompare(b.property));

/** Scan a source for the distinct tags of an import; `o.extra` can add more hits (STEP text) before ranking. */
export async function scanTags(tags: Iterable<string>, source: TagSource, o: ScanOptions = {}): Promise<TagScanX> {
  const t0 = now();
  const acc = new TagAccumulator(tags, o.tiers ?? DEFAULT_TIERS);
  const maxSliceMs = acc.tags.length ? await scanSource(acc, source, o) : 0;
  if (acc.tags.length && o.extra && !o.signal?.cancelled) await o.extra(acc);
  const named = source as Partial<FastTagSource>;
  return finishScan(acc, { scanned: source.size, ms: Math.round(now() - t0), maxSliceMs, nameOf: named.name ? (i) => named.name!(i) : (i) => source.globalId(i) });
}

// ---------------------------------------------------------------- the loaded model as a TagSource

/** The scene model as a TagSource: `name`, then every string or integer entry of `props` (`Attr.Tag` among them). Element ids are positions. */
export function modelTagSource(model: SceneModel): FastTagSource {
  const els = model.elements;
  const shift = model.originShift as Vec3;
  const aligned = els.every((e, i) => e.id === i);
  const byId = aligned ? null : new Map(els.map((e) => [e.id, e] as const));
  const get = (id: ElementId) => (byId ? byId.get(id)! : els[id]!);
  return {
    size: els.length,
    each(id, fn) {
      const e = get(id);
      if (e.name) fn('name', e.name);
      const p = e.props;
      if (p) for (const k in p) fn(k, p[k]!);
    },
    *values(id) {
      const e = get(id);
      if (e.name) yield ['name', e.name] as const;
      const p = e.props;
      if (p) {
        for (const k in p) {
          const v = p[k]!;
          if (typeof v === 'string' || (typeof v === 'number' && Number.isInteger(v))) yield [k, v] as const;
        }
      }
    },
    centre(id) {
      const b = get(id).bounds;
      return viewerToIfc([(b[0] + b[3]) / 2, (b[1] + b[4]) / 2, (b[2] + b[5]) / 2], shift);
    },
    globalId: (id) => get(id).globalId,
    ifcClass: (id) => get(id).ifcClass,
    name: (id) => get(id).name ?? get(id).globalId,
  };
}
