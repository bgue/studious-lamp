// Tag prefix scheme (design 4.4). Pure, deterministic, no DOM.
//
// The unit segment of an engineering tag is inferred and scored by how compact its groups are in plan; the user confirms once, which stores
// the pattern as `PartitionParams.tagPattern`. Handles `20-P-101`, `P-2001A` (first digits) and KKS-like codes (`1HLA10AP001`).
// Generator functions yield between candidates so that the caller can slice the work; `runSync` drives one to the end.

import type { PartitionInput, PartitionParams } from './types';

export const TAG_PATTERN_MAX = 200;
const TAG_TEXT_MAX = 120;
const MAX_SEGMENTS = 6;
const TOKEN = /\p{L}+|[0-9]+/gu;

/** Drive a generator to its end. */
export function runSync<T>(g: Generator<void, T>): T {
  for (;;) { const r = g.next(); if (r.done) return r.value; }
}

/** Tag per element: the stored tag, else the name when it looks like a tag (2 to 6 parts of letters and digits, at least one digit). */
export function tagOf(input: PartitionInput, i: number): string | undefined {
  const t = input.tags[i];
  if (t !== undefined && t.trim() !== '') return t.trim().slice(0, TAG_TEXT_MAX);
  const n = input.names[i];
  if (n === undefined) return undefined;
  const s = n.trim();
  if (s.length < 3 || s.length > 40 || !/[0-9]/.test(s)) return undefined;
  const parts = s.split(/[-_./]/);
  if (parts.length < 2 || parts.length > MAX_SEGMENTS) return undefined;
  return parts.every((p) => /^[\p{L}0-9]+$/u.test(p)) ? s : undefined;
}

export function tokensOf(tag: string): string[] {
  return (tag.match(TOKEN) ?? []).slice(0, MAX_SEGMENTS);
}

interface Candidate { id: string; label: string; pattern: string; pick(tok: string[]): string | undefined }

const SEP = '[^\\p{L}0-9]*';
const TOK = '(?:\\p{L}+(?!\\p{L})|[0-9]+(?![0-9]))';
const segPattern = (k: number): string => `^(?:${SEP}${TOK}){${k}}${SEP}(?<unit>${TOK})`;
const firstNumber = (tok: string[]): string | undefined => tok.find((t) => /^[0-9]/.test(t));

export const TAG_CANDIDATES: readonly Candidate[] = [
  { id: 'seg0', label: 'first part', pattern: segPattern(0), pick: (t) => t[0] },
  { id: 'seg1', label: 'second part', pattern: segPattern(1), pick: (t) => t[1] },
  { id: 'seg2', label: 'third part', pattern: segPattern(2), pick: (t) => t[2] },
  { id: 'num2', label: 'first two digits of the first number', pattern: '^[^0-9]*(?<unit>[0-9]{1,2})', pick: (t) => firstNumber(t)?.slice(0, 2) },
  { id: 'num1', label: 'first digit of the first number', pattern: '^[^0-9]*(?<unit>[0-9])', pick: (t) => firstNumber(t)?.slice(0, 1) },
];

export interface TagSuggestion {
  id: string;
  label: string;
  /** Goes to `PartitionParams.tagPattern` when the user confirms. */
  pattern: string;
  score: number;
  /** Score of the best other candidate that was not rejected, or 0. */
  next: number;
  /** Per cell, up to three example tags. */
  cells: Array<{ value: string; count: number; examples: string[] }>;
}

export interface TagAssignment {
  /** Per element: index into `names`, or -1. */
  assign: Int32Array;
  names: string[];
}

export interface TagResult {
  /** Per element: has a tag (stored or name-like). */
  tagged: Uint8Array;
  taggedCount: number;
  skipped: string | null;
  /** Inferred suggestion (no pattern configured). Never in the path until confirmed. */
  suggestion: TagSuggestion | null;
  /** The unit scheme: from the configured pattern, or the suggestion. Null when skipped. */
  unit: (TagAssignment & { confirmed: boolean; confidence: number }) | null;
  /** `tagPrefix:area`, only from a configured pattern with an `area` group. */
  area: TagAssignment | null;
  /** The regular expression text that maps a tag to its unit: the configured pattern or the suggestion's. */
  rule: string | null;
}

const compiled = new Map<string, RegExp | null>();
export function compilePattern(pattern: string): RegExp | null {
  if (pattern.length > TAG_PATTERN_MAX) return null;
  if (compiled.has(pattern)) return compiled.get(pattern)!;
  let re: RegExp | null = null;
  try { re = new RegExp(pattern, 'u'); } catch { re = null; }
  if (compiled.size > 50) compiled.clear();
  compiled.set(pattern, re);
  return re;
}

/** Unit and area of a tag text under a pattern (a user pattern or a suggestion's). */
export function applyTagRule(pattern: string, tag: string): { unit?: string; area?: string } {
  const re = compilePattern(pattern);
  if (!re) return {};
  const m = re.exec(tag.slice(0, TAG_TEXT_MAX));
  const g = m?.groups;
  if (!g) return {};
  const out: { unit?: string; area?: string } = {};
  if (g.unit) out.unit = g.unit;
  if (g.area) out.area = g.area;
  return out;
}

const emptyResult = (tagged: Uint8Array, taggedCount: number, skipped: string | null): TagResult => ({ tagged, taggedCount, skipped, suggestion: null, unit: null, area: null, rule: null });

/** Plan area of [minx, miny, maxx, maxy]; 0 for an empty group. */
function planArea(b: number[]): number {
  return b[0]! <= b[2]! ? Math.max(0, b[2]! - b[0]!) * Math.max(0, b[3]! - b[1]!) : 0;
}

export function* tagPrefixSteps(input: PartitionInput, params: PartitionParams): Generator<void, TagResult> {
  const n = input.globalIds.length;
  const tags: Array<string | undefined> = new Array(n);
  const tagged = new Uint8Array(n);
  let taggedCount = 0;
  for (let i = 0; i < n; i++) {
    const t = tagOf(input, i);
    tags[i] = t;
    if (t !== undefined) { tagged[i] = 1; taggedCount++; }
  }
  if (n === 0 || taggedCount < 0.2 * n) return emptyResult(tagged, taggedCount, 'fewer than 20 % of the elements carry a tag');
  yield;

  // ---- configured pattern
  if (params.tagPattern) {
    const re = compilePattern(params.tagPattern);
    if (!re) return emptyResult(tagged, taggedCount, 'the tag pattern is not a valid expression');
    const unitIx = new Map<string, number>();
    const areaIx = new Map<string, number>();
    const unit = new Int32Array(n).fill(-1);
    const area = new Int32Array(n).fill(-1);
    let hasArea = false;
    for (let i = 0; i < n; i++) {
      const t = tags[i];
      if (t === undefined) continue;
      const m = re.exec(t);
      const g = m?.groups;
      if (!g) continue;
      if (g.unit) { let v = unitIx.get(g.unit); if (v === undefined) unitIx.set(g.unit, (v = unitIx.size)); unit[i] = v; }
      if (g.area) { hasArea = true; let v = areaIx.get(g.area); if (v === undefined) areaIx.set(g.area, (v = areaIx.size)); area[i] = v; }
    }
    if (unitIx.size === 0) return emptyResult(tagged, taggedCount, 'the tag pattern matches no tag');
    return {
      tagged, taggedCount, skipped: null, suggestion: null, rule: params.tagPattern,
      unit: { assign: unit, names: [...unitIx.keys()], confirmed: true, confidence: 1 },
      area: hasArea ? { assign: area, names: [...areaIx.keys()] } : null,
    };
  }

  // ---- inference
  const tok: Array<string[] | null> = new Array(n);
  for (let i = 0; i < n; i++) { const t = tags[i]; tok[i] = t === undefined ? null : tokensOf(t); }
  yield;
  // overall plan bounds
  const all = [Infinity, Infinity, -Infinity, -Infinity];
  for (let i = 0; i < n; i++) {
    const o = i * 6;
    const b = input.boxes;
    if (!Number.isFinite(b[o]! + b[o + 3]! + b[o + 1]! + b[o + 4]!)) continue;
    if (b[o]! < all[0]!) all[0] = b[o]!;
    if (b[o + 1]! < all[1]!) all[1] = b[o + 1]!;
    if (b[o + 3]! > all[2]!) all[2] = b[o + 3]!;
    if (b[o + 4]! > all[3]!) all[3] = b[o + 4]!;
  }
  const allArea = Math.max(1e-9, Math.max(0, all[2]! - all[0]!) * Math.max(0, all[3]! - all[1]!));

  interface Scored { c: Candidate; assign: Int32Array; names: string[]; counts: number[]; score: number; signature: string }
  const scored: Scored[] = [];
  for (const c of TAG_CANDIDATES) {
    const ix = new Map<string, number>();
    const assign = new Int32Array(n).fill(-1);
    const counts: number[] = [];
    const bounds: number[][] = [];
    let withValue = 0;
    for (let i = 0; i < n; i++) {
      const t = tok[i];
      if (!t) continue;
      const v = c.pick(t);
      if (v === undefined) continue;
      withValue++;
      let k = ix.get(v);
      if (k === undefined) { k = ix.size; ix.set(v, k); counts.push(0); bounds.push([Infinity, Infinity, -Infinity, -Infinity]); }
      assign[i] = k;
      counts[k]!++;
      const o = i * 6;
      const b = input.boxes;
      const g = bounds[k]!;
      if (Number.isFinite(b[o]! + b[o + 3]! + b[o + 1]! + b[o + 4]!)) {
        if (b[o]! < g[0]!) g[0] = b[o]!;
        if (b[o + 1]! < g[1]!) g[1] = b[o + 1]!;
        if (b[o + 3]! > g[2]!) g[2] = b[o + 3]!;
        if (b[o + 4]! > g[3]!) g[3] = b[o + 4]!;
      }
    }
    yield;
    const values = ix.size;
    if (values < 2 || values > 60) continue;
    if (withValue < 0.6 * taggedCount) continue;
    if (Math.max(...counts) > 0.9 * withValue) continue;
    let weighted = 0;
    for (let k = 0; k < values; k++) weighted += counts[k]! * planArea(bounds[k]!) / allArea;
    const score = Math.max(0, 1 - weighted / withValue);
    // partitions that are the same grouping under another candidate are one candidate
    const first = new Map<number, number>();
    let signature = '';
    for (let i = 0; i < n; i++) {
      const a = assign[i]!;
      if (a < 0) { signature += '-,'; continue; }
      let r = first.get(a);
      if (r === undefined) { r = first.size; first.set(a, r); }
      signature += r + ',';
    }
    const signatureHash = `${withValue}:${signature.length}:${signature.slice(0, 64)}:${hashText(signature)}`;
    if (scored.some((s) => s.signature === signatureHash)) continue;
    scored.push({ c, assign, names: [...ix.keys()], counts, score, signature: signatureHash });
  }
  if (scored.length === 0) return emptyResult(tagged, taggedCount, 'no part of the tags separates the site');
  scored.sort((a, b) => b.score - a.score || (a.c.id < b.c.id ? -1 : 1));
  const best = scored[0]!;
  const next = scored[1]?.score ?? 0;
  if (best.score < 0.5 || best.score - next < 0.1) return emptyResult(tagged, taggedCount, 'no part of the tags separates the site');

  const examples = best.names.map(() => [] as string[]);
  const order: number[] = [];
  for (let i = 0; i < n; i++) if (best.assign[i]! >= 0) order.push(i);
  order.sort((a, b) => (tags[a]! < tags[b]! ? -1 : tags[a]! > tags[b]! ? 1 : 0));
  for (const i of order) { const e = examples[best.assign[i]!]!; if (e.length < 3 && !e.includes(tags[i]!)) e.push(tags[i]!); }
  const suggestion: TagSuggestion = {
    id: best.c.id, label: best.c.label, pattern: best.c.pattern, score: best.score, next,
    cells: best.names.map((value, k) => ({ value, count: best.counts[k]!, examples: examples[k]! })),
  };
  return {
    tagged, taggedCount, skipped: null, suggestion, rule: best.c.pattern, area: null,
    unit: { assign: best.assign, names: best.names, confirmed: false, confidence: best.score },
  };
}

function hashText(s: string): number {
  let h = 0x811c9dc5;
  for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 0x01000193); }
  return h >>> 0;
}

export const inferTagPrefix = (input: PartitionInput, params: PartitionParams): TagResult => runSync(tagPrefixSteps(input, params));
