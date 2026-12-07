// prepareScript: the async step before a compile (docs/design/script-extensions.md A.8).
// parse -> collect needs -> prepare (per extension, cached) -> compile (sync). Pure: it uses only what the host hands it.

import type { Program } from './ast';
import { extension, findCollection, findColumn, isAmbiguous } from './ext/registry';
import './ext';
import type { ExtData, ExtHost, ExtNeed, Unavailable } from './ext/types';
import { isUnavailable } from './ext/types';

/** Per extension, its option values and the words the script uses; only extensions that have a `prepare`. */
export function collectNeeds(program: Program): ExtNeed[] {
  const needs = new Map<string, ExtNeed>();
  const need = (ns: string): ExtNeed | null => {
    if (!extension(ns)?.prepare) return null;
    let n = needs.get(ns);
    if (!n) needs.set(ns, (n = { ns, options: {}, used: [] }));
    return n;
  };
  /** Qualified columns of an extension inside a piece of query text (`revision.new`, `fourd.percent < 50`); text in quotes is a value, not a column. */
  const scanText = (text: string): void => {
    const bare = text.replace(/"[^"]*"|'[^']*'/g, ' ');
    for (const m of bare.matchAll(/(^|[^\w.])([A-Za-z_]\w*)\.([A-Za-z_]\w*)/g)) {
      const hit = findColumn(`${m[2]}.${m[3]}`);
      if (hit && !isAmbiguous(hit) && hit.ext.ns === m[2]!.toLowerCase()) need(hit.ext.ns)?.used.push(`${m[2]}.${m[3]}`);
    }
  };
  const seen = new Set<object>();
  const walk = (v: unknown): void => {
    if (Array.isArray(v)) {
      for (const x of v) walk(x);
      return;
    }
    if (typeof v !== 'object' || v === null || seen.has(v)) return;
    seen.add(v);
    const o = v as Record<string, unknown>;
    if (o.kind === 'useExt' && typeof o.ext === 'string') {
      const n = need(o.ext);
      if (n) for (const op of (o.options as Array<{ name: string; value: unknown }>) ?? []) n.options[op.name] = op.value;
    } else if (o.kind === 'ext' && typeof o.ext === 'string') need(o.ext)?.used.push(String(o.stmt ?? ''));
    else if (o.k === 'ext' && typeof o.ext === 'string') need(o.ext)?.used.push(String(o.set ?? ''));
    else if (typeof o.rel === 'string' && typeof o.ext === 'string') need(o.ext)?.used.push(o.rel);
    else if ((o.kind === 'forEachIn' || o.k === 'countRows') && typeof o.collection === 'string') {
      const c = findCollection(o.collection);
      if (c) need(c.hit.ext.ns)?.used.push(o.collection);
    }
    // the places where a column name is written: query text, `tint ... by <field>`, `in order of <field>`, `the <field> of it`, `label ... with <fields>`
    if (o.k === 'query' && typeof o.query === 'string') scanText(o.query);
    if (typeof o.field === 'string' && (o.k === 'prop' || 'fieldSpan' in o)) scanText(o.field);
    if (typeof o.by === 'string') scanText(o.by);
    if (o.kind === 'label' && Array.isArray(o.fields)) for (const f of o.fields) if (typeof f === 'string') scanText(f);
    for (const k of Object.keys(o)) walk(o[k]);
  };
  walk(program.body);
  return [...needs.values()];
}

const cache = new Map<string, ExtData | Unavailable>();
const CACHE_MAX = 64;
const tokens = new WeakMap<object, number>();
let nextToken = 1;
/** A number for one loaded model object: a reload or a switch gives a new one, even when the file name and identity are the same. */
export function modelToken(host: Pick<ExtHost, 'model'>): number {
  const m = host.model;
  if (!m) return 0;
  const o = (m.scene ?? m) as object;
  let t = tokens.get(o);
  if (t === undefined) tokens.set(o, (t = nextToken++));
  return t;
}

/** Forget what was prepared (a new model was opened, or a test). */
export function clearPrepared(): void {
  cache.clear();
}

/** Prepare what the script needs. The key of the cache is the extension, its options and the model identity; an unavailable answer is never cached. */
export async function prepareScript(program: Program, host: ExtHost): Promise<Record<string, ExtData | Unavailable>> {
  const out: Record<string, ExtData | Unavailable> = {};
  for (const n of collectNeeds(program)) {
    if (host.signal.aborted) break;
    const ext = extension(n.ns)!;
    const key = host.modelKey ? `${n.ns}|${JSON.stringify(n.options, (_k, v) => (typeof v === 'function' ? undefined : v))}|${host.modelKey}|${modelToken(host)}` : null;
    const hit = key ? cache.get(key) : undefined;
    if (hit) {
      out[n.ns] = hit;
      continue;
    }
    let r: ExtData | Unavailable;
    try {
      r = await ext.prepare!(n, host);
    } catch (e) {
      r = { unavailable: e instanceof Error ? e.message : String(e) };
    }
    out[n.ns] = r;
    if (key && !isUnavailable(r)) {
      cache.set(key, r);
      if (cache.size > CACHE_MAX) cache.delete(cache.keys().next().value as string);
    }
  }
  return out;
}
